import { useEffect, useRef, useState } from "react";
import { MapContainer, TileLayer, ImageOverlay, CircleMarker, Tooltip, Popup,
         ZoomControl, useMap, useMapEvents } from "react-leaflet";
import { overlayUrl, storicoUrl, confiniUrl, getValori, getStazioni,
         morfologiaUrl, getMorfologia, getMorfologiaValori } from "./api.js";
import Confini from "./Confini.jsx";
import StrisciaStazioni from "./StrisciaStazioni.jsx";
import StrisciaAnni from "./StrisciaAnni.jsx";

// MappaMilano.jsx — la mappa a tutto schermo e la colonna di lettura.
//
// QUATTRO STRATI, UN CONTENITORE. Isola di calore (anomalia pluriennale),
// Temperatura (assoluta, un anno per volta), Aria (nove stazioni a terra) e
// Forma (il modello della morfologia urbana): grandezze diverse sulla stessa
// geografia. Con lo strato cambiano legenda, popup, comandi e racconto — i
// comandi del tempo esistono solo dove il tempo c'e', l'opacita' solo dove
// c'e' un raster da regolare.
//
// LO STRATO FORMA ha una gerarchia in piu': sei VISTE in due famiglie. "Il
// modello" (osservata, prevista, avanzo) e' il racconto in tre immagini; "le
// variabili" (cielo, costruito, verde) sono i predittori che pesano di piu'.
// Il numero grande non cambia con la vista — e' l'R2 del modello, che e' una
// proprieta' del modello e non dell'immagine che stai guardando. Cambiano
// legenda, didascalia e nota di piede.
//
// REGOLA DI IDENTITA': il colore appartiene ai DATI, la cornice e' neutra.
// Terracotta e blu sono le stazioni, la rampa e' la temperatura; grafite e
// avorio sono l'interfaccia. Nessun accento colorato nei pulsanti — lo stato
// attivo e' inversione carta/inchiostro. Cosi' non si confonde mai un comando
// con una legenda.
const STADIA_KEY = "";

const HOT = "#b03a2e";
const COLD = "#2c6fa8";

// Numeri all'italiana: virgola decimale e spazio fine prima dell'unita'.
const vir = (v, nd = 1, segno = false) =>
  `${segno && v > 0 ? "+" : ""}${v.toFixed(nd).replace(".", ",")}`;
const gradi = (v, segno = false) => `${vir(v, 1, segno)}\u202F°C`;
// Una misura con un numero di decimali e un'unita' decisi dal manifest: le
// viste della forma non hanno tutte la stessa grana (°C a un decimale, SVF e
// NDVI a due) e la legenda deve dire il vero per ognuna.
// Il meno e' quello tipografico (U+2212), non il trattino: e' la stessa
// scelta gia' fatta nelle tacche della legenda divergente, e su una cifra
// allineata a destra il trattino si legge come una lineetta di elenco.
const mis = (v, nd, unita, segno = false) =>
  v == null ? "—"
    : `${vir(v, nd, segno).replace("-", "\u2212")}${unita ? "\u202F" + unita : ""}`;

const INTESTAZIONI = {
  suhii: {
    titolo: () => "Isola di calore superficiale",
    desc: (city) =>
      `Quanto ogni punto è più caldo della campagna intorno. Mediana delle
       estati ${city.start_year}–${city.end_year}, ${city.n_scenes} scene.`,
  },
  lst: {
    titolo: () => "Quarant'anni di estati",
    desc: (city, m) =>
      `La superficie estate per estate, riportata alle
       ${vir(m.correzione_oraria.ora_riferimento_utc, 2)} UTC. Scegli l'anno
       sulla striscia, o con le frecce.`,
  },
  morfologia: {
    titolo: () => "La forma della città",
    desc: (city, m, morf) =>
      morf === false
        ? `Modello non disponibile: copia morf_*.png, morfologia.json e
           morfologia_valori.json da storico/web/ in public/data/storico/.`
        : morf
          ? <>
              {`Le misure coprono tutto il comune:
               ${morf.celle_misura.toLocaleString("it")} celle. Il modello
               ha ${morf.termini} termini e si applica dove la città è maggiormente edificata:
               ${morf.celle.toLocaleString("it")} celle.`}
              <span className="invito">Scegli cosa guardare qui sotto:</span>
            </>
          : "Carico il modello…",
  },
  aria: {
    titolo: () => "L'aria, di notte",
    desc: () =>
      `Misurata a due metri dal suolo: di notte la città resta calda mentre
       la campagna si raffredda. Il divario è la media delle urbane contro
       quella delle rurali.`,
  },
};

function cella(bounds, matrice, lat, lon) {
  const [s, w, n, e] = bounds;
  if (!matrice || lat < s || lat > n || lon < w || lon > e) return null;
  const nr = matrice.length;
  const nc = matrice[0].length;
  const r = Math.min(Math.max(Math.floor(((n - lat) / (n - s)) * nr), 0), nr - 1);
  const c = Math.min(Math.max(Math.floor(((lon - w) / (e - w)) * nc), 0), nc - 1);
  return matrice[r][c];
}

function AscoltaClic({ onClic }) {
  useMapEvents({ click: (ev) => onClic(ev.latlng) });
  return null;
}

// La colonna copre la sinistra dello schermo: si inquadra tenendone conto,
// altrimenti la citta' finisce meta' sotto la colonna.
function FitBounds({ bounds }) {
  const map = useMap();
  useEffect(() => {
    const stretto = window.innerWidth < 760;
    map.fitBounds(bounds, {
      paddingTopLeft: stretto ? [16, 16] : [400, 32],
      paddingBottomRight: stretto ? [16, 260] : [32, 32],
    });
  }, [map, bounds]);
  return null;
}

// Legenda A GRADINI, non a sfumatura. Il gradino e' vero: il prodotto e'
// quantizzato, i pixel sotto tre osservazioni sono trasparenti, la soglia e'
// essa stessa un salto. Un nastro continuo direbbe una cosa falsa.
// `etichette` e' la via d'uscita per le scale che non sono gradi interi: se
// c'e', sostituisce le tre tacche calcolate. Senza, il comportamento resta
// quello di prima — gli strati che c'erano non cambiano di un pixel.
function Legenda({ colori, min, max, divergente, valore, didascalia,
                   etichette }) {
  const pct = valore == null ? null
    : Math.max(0, Math.min(100, ((valore - min) / (max - min)) * 100));
  return (
    <div className="legenda">
      <div className="legenda-scala">
        {colori.map((c, i) => (
          <span key={i} className="passo" style={{ background: c }} />
        ))}
        {pct !== null && <span className="legenda-cursore" style={{ left: `${pct}%` }} />}
      </div>
      <div className="legenda-tacche mis">
        {etichette ? etichette.map((t, i) => <span key={i}>{t}</span>) : (
          <>
            <span>{divergente ? `−${max}°` : `${min}°`}</span>
            <span>{divergente ? "0" : `${Math.round((min + max) / 2)}°`}</span>
            <span>{divergente ? `+${max}°` : `${max}°`}</span>
          </>
        )}
      </div>
      <p className="legenda-nota">{didascalia}</p>
    </div>
  );
}

function LegendaStazioni({ stazioni }) {
  const quante = (c) => (stazioni || []).filter((s) => s.classe === c).length;
  return (
    <div className="legenda">
      <div className="legenda-punti">
        <span><i style={{ background: HOT }} /> urbane <b className="mis">{quante("urbana")}</b></span>
        <span><i style={{ background: COLD }} /> rurali <b className="mis">{quante("rurale")}</b></span>
      </div>
      <p className="legenda-nota">
        il quadrato cresce con la minima media della stazione
      </p>
    </div>
  );
}

export default function MappaMilano({ city, storico, aria, strato, setStrato }) {
  const m = storico.manifest;
  const anni = m.anni;

  const [anno, setAnno] = useState(anni[anni.length - 1].anno);
  const [opacity, setOpacity] = useState(0.8);
  const [riproduci, setRiproduci] = useState(false);
  const [clic, setClic] = useState(null);
  const [valori, setValori] = useState({});
  const [stazioni, setStazioni] = useState(null);
  const [scelta, setScelta] = useState(null);
  const [regime, setRegime] = useState("tutte");
  const [morf, setMorf] = useState(null);          // manifest delle sei viste
  const [vista, setVista] = useState("avanzo");    // l'avanzo e' il motivo
  const [morfVal, setMorfVal] = useState(null);    // le griglie, al primo clic
  const [aperta, setAperta] = useState(true);
  const precaricate = useRef(false);

  const corrente = anni.find((v) => v.anno === anno) || anni[anni.length - 1];
  const [sud, ovest, nord, est] = m.bounds_4326;
  const boundsLst = [[sud, ovest], [nord, est]];

  useEffect(() => {
    if (strato !== "lst" || precaricate.current) return;
    precaricate.current = true;
    anni.forEach((v) => { const i = new Image(); i.src = storicoUrl(v.anno, "corretta"); });
  }, [strato, anni]);

  useEffect(() => {
    if (strato !== "aria" || stazioni !== null) return;
    getStazioni().then((d) => setStazioni(d.stazioni || [])).catch(() => setStazioni([]));
  }, [strato, stazioni]);

  // Il manifest si carica quando lo strato viene aperto la prima volta, non
  // all'avvio: chi guarda solo la SUHII non paga niente.
  useEffect(() => {
    if (strato !== "morfologia" || morf !== null) return;
    getMorfologia().then(setMorf).catch(() => setMorf(false));
  }, [strato, morf]);

  // Le sei griglie pesano 130 KB gzippate: si scaricano al PRIMO CLIC e poi
  // restano, come i valori annuali dello storico. Chi guarda e basta non le
  // scarica mai.
  useEffect(() => {
    if (strato !== "morfologia" || !clic || morfVal !== null) return;
    setMorfVal(false);
    getMorfologiaValori().then(setMorfVal).catch(() => setMorfVal(false));
  }, [strato, clic, morfVal]);

  useEffect(() => {
    if (strato !== "lst" || !clic || valori[anno] !== undefined) return;
    setValori((v) => ({ ...v, [anno]: null }));
    getValori(anno)
      .then((g) => setValori((v) => ({ ...v, [anno]: g })))
      .catch(() => setValori((v) => ({ ...v, [anno]: false })));
  }, [strato, clic, anno, valori]);

  useEffect(() => {
    if (!riproduci || strato !== "lst") return;
    const t = setInterval(() => setAnno((a) => {
      const i = anni.findIndex((v) => v.anno === a);
      if (i >= anni.length - 1) { setRiproduci(false); return anni[0].anno; }
      return anni[i + 1].anno;
    }), 700);
    return () => clearInterval(t);
  }, [riproduci, strato, anni]);

  useEffect(() => {
    if (strato !== "lst") return;
    const passo = (d) => setAnno((a) => {
      const i = anni.findIndex((v) => v.anno === a);
      return anni[Math.min(Math.max(i + d, 0), anni.length - 1)].anno;
    });
    const h = (e) => {
      if (e.key === "ArrowLeft") { setRiproduci(false); passo(-1); }
      if (e.key === "ArrowRight") { setRiproduci(false); passo(1); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [strato, anni]);

  // --- lettura del punto cliccato ------------------------------------------
  const griglia = valori[anno] || null;
  let lettura = null;
  let sguardi = null;
  if (clic && strato === "suhii") {
    lettura = cella(city.grid.bounds, city.grid.anom, clic.lat, clic.lng);
  } else if (clic && strato === "lst") {
    lettura = griglia ? cella(griglia.bounds, griglia.corretta, clic.lat, clic.lng) : undefined;
    sguardi = griglia ? cella(griglia.bounds, griglia.conteggio, clic.lat, clic.lng) : null;
  }

  // La forma legge TUTTE E SEI le grandezze della cella, non solo quella
  // disegnata: il senso dello strato e' il confronto, e un popup che mostra un
  // numero solo costringerebbe a cambiare vista per leggerne un altro — cioe' a
  // perdere il punto su cui si era cliccato.
  const vistaAttiva = morf && morf.viste.find((v) => v.id === vista);
  let celleMorf = null;
  if (strato === "morfologia" && clic) {
    if (morfVal === null || morfVal === false) {
      celleMorf = morfVal === false ? false : undefined;
    } else {
      celleMorf = {};
      morf.viste.forEach((v) => {
        celleMorf[v.id] = cella(morfVal.bounds, morfVal[v.id],
                                clic.lat, clic.lng);
      });
      if (celleMorf.osservata == null) celleMorf = null;   // fuori dal modello
    }
  }
  if (strato === "morfologia") {
    lettura = celleMorf && typeof celleMorf === "object"
      ? celleMorf[vista] : null;
  }

  // --- aria: regime attivo e fusione posizione/numeri -----------------------
  const regimi = aria && aria.regimi;
  const ariaAttiva = regimi ? regimi[regime] : aria;
  const perId = {};
  ((ariaAttiva && ariaAttiva.stazioni) || []).forEach((s2) => { perId[s2.id] = s2; });
  const punti = (stazioni || []).map((st) => ({ ...st, ...(perId[st.id] || {}) }));
  const conValore = punti.filter((p) => p.min_media != null);
  const vmin = conValore.length ? Math.min(...conValore.map((p) => p.min_media)) : 0;
  const vmax = conValore.length ? Math.max(...conValore.map((p) => p.min_media)) : 1;
  const raggio = (p) => (p.min_media == null || vmax === vmin) ? 8
    : 5 + ((p.min_media - vmin) / (vmax - vmin)) * 7;

  let scala = null;
  if (strato === "suhii") {
    scala = { colori: city.legend_colors, min: -city.vlim, max: city.vlim, divergente: true };
  } else if (strato === "lst") {
    scala = { colori: m.scala_colore.colori, min: m.scala_colore.min,
              max: m.scala_colore.max, divergente: false };
  } else if (strato === "morfologia" && vistaAttiva) {
    const sc = vistaAttiva.scala;
    const nd = vistaAttiva.decimali;
    const u = vistaAttiva.unita;
    scala = {
      colori: sc.colori, min: sc.min, max: sc.max,
      divergente: vistaAttiva.divergente,
      // Le tacche vengono dal manifest, non da un arrotondamento a numero
      // intero: lo SVF sta fra 0,30 e 1,00 e "0°" non vorrebbe dire niente.
      etichette: [mis(sc.min, nd, u, vistaAttiva.divergente),
                  mis((sc.min + sc.max) / 2, nd, u, vistaAttiva.divergente),
                  mis(sc.max, nd, u, vistaAttiva.divergente)],
    };
  }

  const parziale = strato === "lst" && corrente.copertura < 0.6;
  const intestazione = INTESTAZIONI[strato];

  return (
    <div className="schermo">
      <MapContainer center={city.center} zoom={11} scrollWheelZoom
                    zoomControl={false} className="map">
        <ZoomControl position="topright" />
        <TileLayer
          attribution='&copy; <a href="https://stadiamaps.com/">Stadia Maps</a> &copy; <a href="https://openmaptiles.org/">OpenMapTiles</a> &copy; OpenStreetMap contributors'
          url={`https://tiles.stadiamaps.com/tiles/alidade_smooth_dark/{z}/{x}/{y}{r}.png${STADIA_KEY ? `?api_key=${STADIA_KEY}` : ""}`}
          maxZoom={20}
        />

        {strato === "suhii" && (
          <ImageOverlay url={overlayUrl(city.overlay)} bounds={city.bounds}
                        opacity={opacity} />
        )}
        {strato === "lst" && (
          <ImageOverlay key={anno} url={storicoUrl(anno, "corretta")}
                        bounds={boundsLst} opacity={opacity} />
        )}
        {strato === "morfologia" && morf && (
          <ImageOverlay key={vista} url={morfologiaUrl(vista)}
                        bounds={[[morf.bounds_4326[0], morf.bounds_4326[1]],
                                 [morf.bounds_4326[2], morf.bounds_4326[3]]]}
                        opacity={opacity} />
        )}
        {strato === "aria" && punti.map((st) => (
          <CircleMarker key={st.id || st.nome} center={[st.lat, st.lon]}
                        radius={raggio(st)}
                        eventHandlers={{ click: () => setScelta(st.id || st.nome) }}
                        pathOptions={{
                          color: "#fff",
                          weight: (scelta === (st.id || st.nome)) ? 3 : 1.5,
                          dashArray: st.nota ? "3 3" : undefined,
                          fillColor: st.classe === "urbana" ? HOT : COLD,
                          fillOpacity: 0.95,
                        }}>
            <Tooltip direction="top" offset={[0, -8]}>{st.nome}</Tooltip>
            <Popup>
              <div className="popup">
                <strong>{st.nome}</strong>
                <br />
                {st.min_media != null && (
                  <>
                    minima media <b className="mis">{gradi(st.min_media)}</b>
                    {st.scarto != null && (
                      <> · <b className="mis">{vir(st.scarto, 1, true)}</b> sulla
                      {" "}media {st.classe}</>
                    )}
                    <br />
                  </>
                )}
                <span className="popup-meta">
                  stazione {st.classe}
                  {st.quota != null ? ` · ${st.quota} m` : ""}
                  {st.dal != null ? ` · dal ${st.dal}` : ""}
                </span>
                {st.nota && <><br /><span className="avviso">{st.nota}</span></>}
              </div>
            </Popup>
          </CircleMarker>
        ))}

        <Confini url={confiniUrl()} tema="scuro" />
        {strato !== "aria" && <AscoltaClic onClic={setClic} />}

        {clic && strato !== "aria" && (
          <Popup position={clic} onClose={() => setClic(null)}>
            <div className="popup">
              {strato === "suhii" && lettura == null && "nessun dato in questo punto"}
              {strato === "suhii" && lettura != null && (
                <><b className="mis">{gradi(lettura, true)}</b> rispetto alla campagna</>
              )}
              {strato === "lst" && lettura === undefined && "carico i valori…"}
              {strato === "lst" && lettura === null && "nessun dato in questo punto"}
              {strato === "lst" && typeof lettura === "number" && (
                <>
                  <b className="mis">{gradi(lettura)}</b> di superficie
                  <br />
                  <span className="popup-meta">
                    estate {corrente.anno} · {sguardi != null ? sguardi : "?"} osservazioni
                  </span>
                </>
              )}
              {strato === "morfologia" && celleMorf === undefined && "carico i valori…"}
              {strato === "morfologia" && celleMorf === false &&
                "valori non disponibili"}
              {strato === "morfologia" && celleMorf === null &&
                "fuori dal comune: qui il DBT non ha dati"}
              {strato === "morfologia" && celleMorf && typeof celleMorf === "object" && (
                <>
                  <div className="popup-conti mis">
                    <span>osservata</span><b>{gradi(celleMorf.osservata)}</b>
                    <span>prevista</span>
                    <b>{celleMorf.prevista == null ? "—"
                        : gradi(celleMorf.prevista)}</b>
                    <span>avanzo</span>
                    <b className={celleMorf.avanzo != null
                                  && Math.abs(celleMorf.avanzo) >= 2 ? "avviso" : ""}>
                      {celleMorf.avanzo == null ? "—"
                       : gradi(celleMorf.avanzo, true)}
                    </b>
                  </div>
                  <span className="popup-meta">
                    cielo <b className="mis">{vir(celleMorf.svf, 2)}</b> ·
                    {" "}costruito <b className="mis">{vir(celleMorf.lambda_p, 2)}</b> ·
                    {" "}verde <b className="mis">{vir(celleMorf.ndvi, 2)}</b>
                  </span>
                  {/* Misura sì, modello no: succede nei parchi e nelle aree
                      agricole. Va detto con una riga, non con un trattino
                      muto — se no sembra un dato che manca invece di un
                      dominio che finisce. */}
                  {celleMorf.prevista == null && (
                    <><br /><span className="avviso">
                      fuori dal modello: il modello si applica dov'è la città è più costruita
                    </span></>
                  )}
                </>
              )}
            </div>
          </Popup>
        )}

        <FitBounds bounds={city.bounds} />
      </MapContainer>

      {/* La linguetta vive FUORI dalla colonna: se stesse dentro se ne
          andrebbe con lei e non ci sarebbe piu' modo di richiamarla. */}
      <button className={`linguetta${aperta ? "" : " chiusa"}`}
              aria-expanded={aperta}
              aria-controls="colonna-lettura"
              title={aperta ? "Nascondi il pannello" : "Mostra il pannello"}
              onClick={() => setAperta(!aperta)}>
        <span aria-hidden="true">{aperta ? "‹" : "›"}</span>
        <span className="solo-lettori">
          {aperta ? "Nascondi il pannello" : "Mostra il pannello"}
        </span>
      </button>

      {/* ---------------------------------------------------- la colonna */}
      <aside id="colonna-lettura" className={`colonna${aperta ? "" : " chiusa"}`}
             aria-hidden={!aperta}>
        <div className="zona">
          <p className="occhiello">Milano · isola di calore urbana</p>
          <h1>{intestazione.titolo()}</h1>
          <div className="strati quattro">
            <button className={`bottone${strato === "suhii" ? " attivo" : ""}`}
                    onClick={() => setStrato("suhii")}>Superficie</button>
            <button className={`bottone${strato === "lst" ? " attivo" : ""}`}
                    onClick={() => setStrato("lst")}>Storico</button>
            <button className={`bottone${strato === "aria" ? " attivo" : ""}`}
                    onClick={() => setStrato("aria")}>Aria</button>
            <button className={`bottone${strato === "morfologia" ? " attivo" : ""}`}
                    onClick={() => setStrato("morfologia")}>Forma</button>
          </div>
          <p className="descrizione">{intestazione.desc(city, m, morf)}</p>

          {/* Le sei viste, in due famiglie. Il gruppo si dichiara con
              un'etichetta invece che con un colore: il colore in questa
              interfaccia appartiene ai dati, mai ai comandi. */}
          {strato === "morfologia" && morf && ["modello", "variabili"].map((fam) => (
            <div key={fam}>
              <p className="etichetta-gruppo">
                {fam === "modello" ? "il modello" : "le variabili"}
              </p>
              <div className="strati sottostrati">
                {morf.viste.filter((v) => v.famiglia === fam).map((v) => (
                  <button key={v.id}
                          className={`bottone${vista === v.id ? " attivo" : ""}`}
                          onClick={() => setVista(v.id)}>{v.etichetta}</button>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div className="zona">
          {scala ? (
            <Legenda {...scala}
                     valore={typeof lettura === "number" ? lettura : null}
                     didascalia={
                       strato === "suhii"
                         ? "anomalia sulla media rurale, per pixel"
                         : strato === "morfologia"
                           ? vistaAttiva.descrizione
                           : `estate ${corrente.anno}, pixel di ${m.risoluzione_m} m`} />
          ) : strato === "aria" ? (
            <LegendaStazioni stazioni={punti} />
          ) : null}
        </div>

        <div className="zona zona-lettura">
          {strato === "suhii" && (
            <>
              <div className="cifra mis">{gradi(city.suhii, true)}</div>
              <p className="sottocifra">
                urbana <b className="mis">{gradi(city.t_urban)}</b> · rurale{" "}
                <b className="mis">{gradi(city.t_rural)}</b> ·{" "}
                <b className="mis">{city.n_scenes}</b> scene
              </p>
            </>
          )}

          {strato === "lst" && (
            <>
              <div className="cifra mis">{corrente.anno}</div>
              <p className="sottocifra">
                urbana <b className="mis">{gradi(corrente.urbana_corretta)}</b> ·
                {" "}isola <b className="mis">{gradi(corrente.suhii, true)}</b> ·
                {" "}<b className="mis">{corrente.scene}</b> scene
                {parziale && (
                  <> · <span className="avviso mis">
                    {Math.round(corrente.copertura * 100)}% di copertura
                  </span></>
                )}
              </p>
              <StrisciaAnni anni={anni} anno={anno}
                            onScegli={(a) => { setRiproduci(false); setAnno(a); }} />
              <button className="bottone largo" onClick={() => setRiproduci(!riproduci)}>
                {riproduci ? "Ferma" : "Scorri gli anni"}
              </button>
            </>
          )}

          {strato === "morfologia" && morf && (
            <>
              {/* Il numero grande NON cambia con la vista: e' l'R2 del
                  modello, che e' una proprieta' del modello. Cambiare numero
                  a ogni bottone farebbe credere che sei modelli diversi si
                  stiano alternando, e invece e' sempre lo stesso. */}
              <div className="cifra mis">
                {Math.round(morf.r2 * 100)}%
              </div>
              <p className="sottocifra">
                  della differenza di temperatura fra le celle dipende da come sono fatte (la forma degli edifici), da quanto verde hanno e da dove si trovano.

                {/* tre gruppi che non si spezzano: se la riga non ci sta,
                    va a capo fra un gruppo e l'altro, mai dentro un gruppo */}
                <span className="conti">
                  <span className="gruppo">
                    <b className="mis">{morf.celle.toLocaleString("it")}</b> celle urbane
                  </span>
                  {" · "}
                  <span className="gruppo">
                    <b className="mis">{morf.termini}</b> termini
                  </span>
                  {" · "}
                  <span className="gruppo">
                    avanzo tipico <b className="mis">
                      {vir(morf.avanzo_tipico, 2)}&#8201;°C
                    </b>
                  </span>
                </span>
              </p>
              <p className="nota">
                La forma da sola aumenta la differenza di quasi{" "}
                <b className="mis">{Math.round(morf.delta_r2_forma * 100)}</b> punti percentuali (dal <b className="mis">
                  {Math.round((morf.r2 - morf.delta_r2_forma) * 100)}%
                </b> al <b className="mis">{Math.round(morf.r2 * 100)}%</b>
                {" "})
              </p>
            </>
          )}

          {strato === "aria" && (
            <>
              {regimi && (
                <div className="strati regimi">
                  <button className={`bottone${regime === "tutte" ? " attivo" : ""}`}
                          onClick={() => setRegime("tutte")}>Tutte le notti</button>
                  <button className={`bottone${regime === "ideali" ? " attivo" : ""}`}
                          onClick={() => setRegime("ideali")}>Serene e calme</button>
                </div>
              )}
              <div className="cifra mis">
                {ariaAttiva && ariaAttiva.gap != null ? gradi(ariaAttiva.gap, true) : "—"}
              </div>
              <p className="sottocifra">
                divario notturno urbano−rurale
                {ariaAttiva && ariaAttiva.err != null && (
                  <> · <span className="mis">±{vir(ariaAttiva.err)}</span></>
                )}
                {regimi && (
                  <><br />estati <span className="mis">{regimi.periodo}</span> ·{" "}
                  <span className="mis">{ariaAttiva.notti}</span> notti
                  {regime === "ideali" && <> su <span className="mis">{regimi.tutte.notti}</span></>}
                  </>
                )}
              </p>
              <StrisciaStazioni stazioni={punti} selezionata={scelta}
                                onScegli={(s2) => setScelta(s2.id || s2.nome)} />
              {regimi && (
                <p className="nota">
                  escursione fra le urbane{" "}
                  <b className="mis">{vir(ariaAttiva.escursione_urbane, 2)}°</b>
                  {regime === "ideali" && (
                    <>, era <span className="mis">{vir(regimi.tutte.escursione_urbane, 2)}°</span></>
                  )}
                </p>
              )}
            </>
          )}

          {strato !== "aria" && (
            <label className="opacita">
              <span>Opacità</span>
              <input type="range" min="0" max="100" value={opacity * 100}
                     onChange={(e) => setOpacity(e.target.value / 100)} />
              <span className="mis">{Math.round(opacity * 100)}%</span>
            </label>
          )}
        </div>

        <div className="zona zona-piede">
          {/* NOTA A PIE' DI COLONNA — disattivata per tutti gli strati: la
              colonna aveva gia' troppo testo. Per riaccenderla basta
              cancellare la riga che apre il commento, subito sopra <p>, e
              quella che lo chiude, subito sotto </p>. Quando la zona resta
              vuota sparisce da sola (.zona-piede:empty in milano.css). */}
          {/*
          <p className="nota">
            {strato === "suhii" &&
              "Clicca un punto per leggerne l'anomalia."}
            {strato === "lst" &&
              `Sotto ${m.soglia_sguardi} osservazioni il pixel resta trasparente: un buco è più onesto di una mediana finta.`}
            {strato === "aria" && regime === "tutte" &&
              "Il satellite vede la superficie alle 10; le stazioni l'aria, e il divario si apre di notte."}
            {strato === "aria" && regime === "ideali" &&
              "Terzili bassi di nuvole e vento: il regime in cui il segnale esiste davvero."}
            {strato === "morfologia" && vista === "avanzo" &&
              `Scala simmetrica sullo zero, ±${vir(morf ? morf.avanzo_limite : 2.5, 1)}\u202F°C, ` +
              "cioè due deviazioni standard: dove il colore si spegne il modello ci prende."}
            {strato === "morfologia" && vista === "prevista" &&
              "Stessa scala dell'osservata, ma si ferma dove finisce la città: è il dominio del modello, disegnato. La previsione è più liscia — il modello non conosce il singolo tetto."}
            {strato === "morfologia" && vista === "osservata" &&
              "Tutto il comune, parchi compresi: è una misura, non una stima. Stessa scala dello strato Storico, così lo stesso colore vale la stessa temperatura nei due strati."}
            {strato === "morfologia" && vistaAttiva &&
              vistaAttiva.famiglia === "variabili" &&
              "Misurata su tutto il comune. Nei parchi λp vale zero, e zero è una misura: di edifici non ce n'è nessuno."}
          </p>
          */}
          {(strato === "lst" || strato === "aria") && (
            <button className="vai-giu"
                    onClick={() => window.scrollTo({ top: window.innerHeight,
                                                     behavior: "smooth" })}>
              {strato === "aria" ? "Le notti, estate per estate ↓"
                                 : "Quarant'anni in un grafico ↓"}
            </button>
          )}
        </div>
      </aside>
    </div>
  );
}
