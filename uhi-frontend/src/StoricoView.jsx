import { useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, TileLayer, ImageOverlay, Popup, useMap, useMapEvents } from "react-leaflet";
import {
  ComposedChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ReferenceLine, ResponsiveContainer, Legend,
} from "recharts";
import { getStorico, storicoUrl, confiniUrl, getValori } from "./api.js";
import Confini from "./Confini.jsx";

const HOT = "#b03a2e";
const COLD = "#2c6fa8";
const MIST = "#8b95a3";
const LINE = "#dcd8d1";

const asseY = { tick: { fontSize: 11, fill: MIST }, axisLine: false, tickLine: false };
const asseX = { tick: { fontSize: 11, fill: MIST }, axisLine: { stroke: LINE }, tickLine: false };

const MODI = {
  corretta: "riportata alle 10:12 UTC",
  grezza: "come osservata",
  copertura: "sguardi validi per pixel",
};

function Riquadro({ titolo, sottotitolo, children }) {
  return (
    <section className="card">
      <header className="card-head">
        <h3>{titolo}</h3>
        {sottotitolo && <p>{sottotitolo}</p>}
      </header>
      {children}
    </section>
  );
}

// Dalla latitudine/longitudine alla cella della griglia congelata: stessa
// aritmetica di CityMap, cambia solo cosa c'e' dentro le celle.
function cellaAt(griglia, campo, lat, lon) {
  if (!griglia) return null;
  const [s, w, n, e] = griglia.bounds;
  if (lat < s || lat > n || lon < w || lon > e) return null;
  const m = griglia[campo];
  const nr = m.length, nc = m[0].length;
  const r = Math.min(Math.max(Math.floor(((n - lat) / (n - s)) * nr), 0), nr - 1);
  const c = Math.min(Math.max(Math.floor(((lon - w) / (e - w)) * nc), 0), nc - 1);
  return m[r][c];
}

// Il clic non tiene lo stato qui: lo riporta in alto, cosi' il punto scelto
// sopravvive al cambio d'anno e la legenda puo' mostrarne il cursore.
function AscoltaClic({ onClic }) {
  useMapEvents({ click: (ev) => onClic(ev.latlng) });
  return null;
}

function FitBounds({ bounds }) {
  const map = useMap();
  useEffect(() => { map.fitBounds(bounds); }, [map, bounds]);
  return null;
}

// Legenda SEQUENZIALE: qui il colore e' una temperatura assoluta, non
// un'anomalia rispetto a uno zero. Percio' niente centro e niente segno,
// a differenza della legenda divergente di CityMap: due prodotti, due
// grammatiche cromatiche, cosi' non si confondono a colpo d'occhio.
function LegendaScala({ scala, etichetta, valore }) {
  const gradiente = `linear-gradient(to right, ${scala.colori.join(",")})`;
  const mezzo = Math.round((scala.min + scala.max) / 2);
  // cursore sul valore cliccato: stessa idea della legenda di CityMap
  const pct = valore == null ? null
    : Math.max(0, Math.min(100,
        ((valore - scala.min) / (scala.max - scala.min)) * 100));
  return (
    <div className="legend">
      <div className="legend-bar" style={{ background: gradiente }}>
        {pct !== null && (
          <span className="legend-cursor" style={{ left: `${pct}%` }} />
        )}
      </div>
      <div className="legend-ticks">
        <span>{scala.min}{scala.unita === "°C" ? "°" : ""}</span>
        <span>{mezzo}</span>
        <span>{scala.max}{scala.unita === "°C" ? "°" : ""}</span>
      </div>
      <p className="legend-cap">{etichetta}</p>
    </div>
  );
}

// Anni sottili o poco coperti: pallino vuoto invece che pieno. Stesso segno
// discreto usato per le ore incomplete nel ramo aria — chi conosce l'altra
// vista lo riconosce senza spiegazioni.
const puntoAnno = (campo, colore) => ({ cx, cy, payload, index }) =>
  cx == null ? <g key={index} />
    : payload[campo]
      ? <circle key={index} cx={cx} cy={cy} r={2.5} fill={colore} />
      : <circle key={index} cx={cx} cy={cy} r={3.5} fill="#fff"
                stroke={colore} strokeWidth={1.5} />;

export default function StoricoView() {
  const [dati, setDati] = useState(null);
  const [errore, setErrore] = useState(null);
  const [anno, setAnno] = useState(null);
  const [modo, setModo] = useState("corretta");
  const [opacity, setOpacity] = useState(0.85);
  const [riproduci, setRiproduci] = useState(false);
  const [clic, setClic] = useState(null);        // punto scelto, in gradi
  const [valori, setValori] = useState({});      // anno -> griglia congelata
  const precaricate = useRef(new Set());

  useEffect(() => {
    getStorico().then((d) => {
      setDati(d);
      setAnno(d.manifest.anni[d.manifest.anni.length - 1].anno);
    }).catch((e) => setErrore(String(e)));
  }, []);

  const anni = dati?.manifest.anni ?? [];
  const indice = anni.findIndex((v) => v.anno === anno);
  const corrente = indice >= 0 ? anni[indice] : null;

  // Precarico i PNG del modo attivo: senza, trascinando lo slider si vede un
  // lampo bianco a ogni anno mentre l'immagine arriva. Sono ~150 KB l'una e
  // il browser le tiene in cache, quindi si paga una volta sola per modo.
  useEffect(() => {
    if (!anni.length) return;
    anni.forEach((v) => {
      const url = storicoUrl(v.anno, modo);
      if (precaricate.current.has(url)) return;
      precaricate.current.add(url);
      const img = new Image();
      img.src = url;
    });
  }, [anni, modo]);

  // Riproduzione: un anno ogni 700 ms, si ferma da sola in fondo alla serie.
  useEffect(() => {
    if (!riproduci || !anni.length) return;
    const t = setInterval(() => {
      setAnno((a) => {
        const i = anni.findIndex((v) => v.anno === a);
        if (i >= anni.length - 1) { setRiproduci(false); return anni[0].anno; }
        return anni[i + 1].anno;
      });
    }, 700);
    return () => clearInterval(t);
  }, [riproduci, anni]);

  // I valori di un anno si scaricano al PRIMO clic su quell'anno e restano in
  // stato: scorrendo lo slider con un punto selezionato si accumulano solo gli
  // anni davvero visitati, non tutti e 43.
  useEffect(() => {
    if (!clic || !anno || valori[anno] !== undefined) return;
    setValori((v) => ({ ...v, [anno]: null }));   // segnaposto: non richiedere due volte
    getValori(anno)
      .then((g) => setValori((v) => ({ ...v, [anno]: g })))
      .catch(() => setValori((v) => ({ ...v, [anno]: false })));
  }, [clic, anno, valori]);

  const punti = useMemo(
    () => (dati?.serie.punti ?? []).map((p) => ({
      ...p, pieno: p.verdetto === "annuale",
    })), [dati]);

  if (errore) return <p className="nota">Storico non disponibile ({errore}).</p>;
  if (!dati || !corrente) return <p className="nota">Carico la serie storica…</p>;

  const m = dati.manifest;
  const [sud, ovest, nord, est] = m.bounds_4326;
  const bounds = [[sud, ovest], [nord, est]];
  const scala = modo === "copertura" ? m.scala_copertura : m.scala_colore;
  const parziale = corrente.copertura < 0.6;
  const griglia = valori[anno] || null;
  const lettura = clic
    ? cellaAt(griglia, modo === "copertura" ? "conteggio" : modo,
              clic.lat, clic.lng)
    : null;
  const sguardi = clic ? cellaAt(griglia, "conteggio", clic.lat, clic.lng) : null;

  return (
    <div className="storico">
      <Riquadro
        titolo={`Temperatura di superficie, estate ${corrente.anno}`}
        sottotitolo={`${m.prodotto} · ${m.risoluzione_m} m · ${MODI[modo]}`}
      >
        <div className="map-wrap">
          <MapContainer center={[(sud + nord) / 2, (ovest + est) / 2]}
                        zoom={11} scrollWheelZoom className="map">
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <ImageOverlay
              key={`${corrente.anno}-${modo}`}   // forza lo swap dell'immagine
              url={storicoUrl(corrente.anno, modo)}
              bounds={bounds}
              opacity={opacity}
            />
            {/* dopo l'ImageOverlay: in Leaflet l'ordine di montaggio decide
                chi sta sopra, e i confini devono restare visibili */}
            <Confini url={confiniUrl()} anello />
            <AscoltaClic onClic={setClic} />
            {clic && (
              <Popup position={clic} onClose={() => setClic(null)}>
                <div className="popup">
                  {lettura == null ? (
                    valori[anno] === undefined || valori[anno] === null
                      ? "carico i valori…"
                      : "nessun dato in questo punto"
                  ) : modo === "copertura" ? (
                    <><strong>{lettura} sguardi</strong> nell'estate {corrente.anno}</>
                  ) : (
                    <>
                      <strong>{lettura.toFixed(1)}°C</strong> di superficie
                      <br />
                      <span className="popup-lst">
                        estate {corrente.anno} · {sguardi ?? "?"} sguardi
                      </span>
                    </>
                  )}
                </div>
              </Popup>
            )}
            <FitBounds bounds={bounds} />
          </MapContainer>

          {parziale && (
            <div className="banner">
              Copertura {Math.round(corrente.copertura * 100)}%: in
              quell'estate il satellite ha guardato Milano poche volte. I
              pixel con meno di {m.soglia_sguardi} osservazioni restano
              trasparenti — un buco è più onesto di una mediana finta.
            </div>
          )}

          {/* opacita' e legenda stanno DENTRO map-wrap, come in CityMap:
              la classe .controls e' posizionata in modo assoluto rispetto a
              quel contenitore, e fuori finirebbe a fluttuare sulla pagina. */}
          <div className="controls">
            <label>
              Opacità
              <input type="range" min="0" max="100" value={opacity * 100}
                     onChange={(e) => setOpacity(e.target.value / 100)} />
            </label>
            <LegendaScala
              scala={scala}
              valore={lettura}
              etichetta={modo === "copertura"
                ? "Osservazioni valide per pixel"
                : "Mediana estiva della temperatura di superficie"}
            />
          </div>
        </div>

        {/* barra del tempo: sotto la mappa, in flusso normale. Classe propria
            perche' .controls e' sovrapposta alla mappa e qui serve spazio. */}
        <div className="storico-barra">
          <label className="slider-anno">
            <span>{corrente.anno}</span>
            <input type="range"
                   min={anni[0].anno} max={anni[anni.length - 1].anno} step={1}
                   value={corrente.anno}
                   onChange={(e) => { setRiproduci(false); setAnno(+e.target.value); }} />
          </label>

          <button className="toggle" onClick={() => setRiproduci(!riproduci)}>
            {riproduci ? "Pausa" : "Riproduci"}
          </button>

          <div className="modi">
            {Object.keys(MODI).map((k) => (
              <button key={k}
                      className={`toggle ${modo === k ? "attivo" : ""}`}
                      onClick={() => setModo(k)}>
                {k}
              </button>
            ))}
          </div>
        </div>

        <p className="nota">
          {corrente.scene} scene · passaggio medio alle {corrente.ora_utc} UTC ·
          copertura {Math.round(corrente.copertura * 100)}% ·
          urbana {corrente.urbana_corretta}°C, campagna {corrente.rurale}°C.
          {modo === "corretta" && (
            <> La correzione riporta ogni scena alle {m.correzione_oraria.ora_riferimento_utc} UTC
            ({m.correzione_oraria.tasso_c_per_ora} ± {m.correzione_oraria.incertezza_c_per_ora} °C/ora):
            è additiva e uniforme, quindi <b>non altera l'isola di calore</b>.</>
          )}
        </p>
      </Riquadro>

      <Riquadro
        titolo="La città si scalda, l'isola di calore no"
        sottotitolo="mediana estiva urbana (sinistra) contro divario urbano−rurale (destra)"
      >
        <ResponsiveContainer width="100%" height={260}>
          <ComposedChart data={punti} margin={{ top: 8, right: 8, bottom: 4, left: -12 }}
                         onClick={(e) => {
                           const i = Number(e?.activeTooltipIndex ?? e?.activeIndex);
                           if (Number.isInteger(i) && punti[i]) {
                             setRiproduci(false);
                             setAnno(punti[i].anno);
                           }
                         }}>
            <CartesianGrid stroke={LINE} vertical={false} />
            <XAxis dataKey="anno" {...asseX} interval={4} />
            <YAxis yAxisId="lst" unit="°" domain={["auto", "auto"]} {...asseY} />
            <YAxis yAxisId="uhi" orientation="right" unit="°"
                   domain={[0, 12]} {...asseY} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
              formatter={(v, n) => [`${v}°C`,
                n === "lst" ? "superficie urbana" : "isola di calore"]}
            />
            <Legend wrapperStyle={{ fontSize: 11 }}
                    formatter={(n) => (n === "lst"
                      ? "superficie urbana (assoluta)"
                      : "isola di calore (urbano − rurale)")} />
            <ReferenceLine x={corrente.anno} stroke={MIST} strokeDasharray="3 3"
                           yAxisId="lst" />
            <Line yAxisId="lst" dataKey="lst" stroke={HOT} strokeWidth={2}
                  dot={puntoAnno("pieno", HOT)} name="lst" />
            <Line yAxisId="uhi" dataKey="suhii" stroke={COLD} strokeWidth={1.5}
                  strokeDasharray="4 3" dot={puntoAnno("pieno", COLD)} name="suhii" />
          </ComposedChart>
        </ResponsiveContainer>

        <p className="nota">
          In quarant'anni la superficie urbana è salita di <b>{m.delta.corretto > 0 ? "+" : ""}
          {m.delta.corretto}°C</b> ({m.delta.prima} → {m.delta.dopo}), ma il divario
          con la campagna è rimasto dov'era: <b>l'isola di calore misura una
          differenza fra due luoghi, e può restare ferma mentre entrambi si
          scaldano</b>. Senza correggere l'orario di passaggio il salto
          sembrerebbe di {m.delta.grezzo}°C: {(m.delta.grezzo - m.delta.corretto).toFixed(1)}°C
          erano l'orologio del satellite, non il clima.
        </p>
        <p className="nota">
          I punti vuoti sono le estati con pochi passaggi utili: si mostrano
          lo stesso, marcate, invece di essere interpolate.
        </p>
      </Riquadro>
    </div>
  );
}
