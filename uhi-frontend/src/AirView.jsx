import { useState, useEffect } from "react";

import {
  ComposedChart, Area, Line, BarChart, Bar, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine, ResponsiveContainer, Legend, LabelList
} from "recharts";

const HOT = "#b03a2e";
const COLD = "#2c6fa8";
const MIST = "#8b95a3";
const LINE = "#dcd8d1";

// colori dei tre mesi per l'istogramma impilato
const MESE_FILL = { 6: "#f0b429", 7: "#de7a22", 8: "#a83e1c" };
const MESE_NOME = { 6: "giugno", 7: "luglio", 8: "agosto" };

const asseY = { tick: { fontSize: 11, fill: MIST }, axisLine: false, tickLine: false };
const asseX = { tick: { fontSize: 11, fill: MIST }, axisLine: { stroke: LINE }, tickLine: false };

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

// Il profilo orario arriva come array paralleli a partire dalle 15:00 (ora solare):
// qui diventa la lista di punti che Recharts si aspetta.
//
// Il confronto e' col massimo DEL GIORNO, non col totale di citta': una stazione
// ferma per l'intero giorno (Zola Predosa a Bologna dal 15 luglio) non e' un buco
// orario, e marcare tutte le 24 ore spegnerebbe il significato del segno. Quel
// caso lo dichiara una riga di testo; il cerchietto resta per l'ora che salta.
function puntiOrari(profilo) {
  if (!profilo) return [];
  const baseUrb = Math.max(...profilo.n_urb);
  const baseRur = Math.max(...profilo.n_rur);
  return profilo.urb.map((u, i) => ({
    ora: `${String((15 + i) % 24).padStart(2, "0")}`,
    urb: u,
    rur: profilo.rur[i],
    uhi: u == null || profilo.rur[i] == null ? null : +(u - profilo.rur[i]).toFixed(1),
    pienoUrb: profilo.n_urb[i] >= baseUrb,
    pienoRur: profilo.n_rur[i] >= baseRur,
    n_urb: profilo.n_urb[i],
    n_rur: profilo.n_rur[i],
  }));
}

// Stazioni che quel giorno non hanno misurato affatto, rispetto alla citta'.
function assentiTuttoIlGiorno(profilo, attesoUrb, attesoRur) {
  if (!profilo || attesoUrb == null || attesoRur == null) return null;
  const u = attesoUrb - Math.max(...profilo.n_urb);
  const r = attesoRur - Math.max(...profilo.n_rur);
  if (u <= 0 && r <= 0) return null;
  const pezzi = [];
  if (u > 0) pezzi.push(`${u} urbana${u > 1 ? "e" : ""}`);
  if (r > 0) pezzi.push(`${r} rurale${r > 1 ? "i" : ""}`);
  return pezzi.join(" e ");
}

// Pallino vuoto solo sulle ore in cui manca una stazione: un segno discreto che
// non sporca la curva ma non lascia credere che tutte le ore pesino uguale.
const segnaBuco = (campo) => ({ cx, cy, payload, index }) =>
  payload[campo] || cx == null
    ? <g key={index} />
    : <circle key={index} cx={cx} cy={cy} r={3.5} fill="#fff"
              stroke={MIST} strokeWidth={1.5} />;

// "2026-07-06" -> "lunedì 6 luglio 2026". Costruita da componenti invece che
// con new Date(stringa), che interpreta l'ISO come UTC e in certi fusi
// restituisce il giorno prima.
function dataItaliana(iso) {
  const [a, m, g] = iso.split("-").map(Number);
  return new Date(a, m - 1, g).toLocaleDateString("it-IT", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
}

export default function AirView({ air }) {
  const mesi = air.summer_months || [6, 7, 8];
  const etichettaMesi = mesi.map((m) => MESE_NOME[m]).join("–");

  // banda giornaliera sull'intera estate: asse X = data (stringa), non il numero
  // del giorno, perche' con 3 mesi i giorni si ripeterebbero.
  const daily = (air.daily || []).map((d) => ({
    ...d,
    banda: [d.rur_min, d.urb_min],
    etichetta: d.data.slice(5),   // "MM-DD" per l'asse
  }));

  // storico: espando notti_mese nei tre campi che le barre impilano
  const storico = (air.storico || []).map((d) => ({
    anno: d.anno,
    n6: d.notti_mese?.["6"] ?? 0,
    n7: d.notti_mese?.["7"] ?? 0,
    n8: d.notti_mese?.["8"] ?? 0,
    tot: d.notti_trop,
    parziale: d.parziale === true,
  }));

  const parziale = air.anno_corrente_completo === false;
  // profilo orario: scaricato al primo click e poi tenuto, sono 28 KB
  const [giorno, setGiorno] = useState(null);
  const [orario, setOrario] = useState(null);
  const [erroreOrario, setErroreOrario] = useState(null);

  useEffect(() => {           // cambio citta': si riparte da zero
    setGiorno(null);
    setOrario(null);
    setErroreOrario(null);
  }, [air.slug]);

  useEffect(() => {
    if (!giorno || orario) return;
    fetch(`data/${air.slug}_orario.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(`HTTP ${r.status}`)))
      .then(setOrario)
      .catch((e) => setErroreOrario(String(e)));
  }, [giorno, orario, air.slug]);

  const profilo = orario?.giorni?.[giorno] ?? null;
  const punti = puntiOrari(profilo, orario?.n_urbane, orario?.n_rurali);
  const buchi = punti.filter((p) => !p.pienoUrb || !p.pienoRur).length;
  const assenti = assentiTuttoIlGiorno(profilo, orario?.n_urbane, orario?.n_rurali);

  return (
    <div className="air">
      {/* riga dei numeri-firma */}
      <Riquadro
        titolo={`Estate ${air.year} (${etichettaMesi}) — l'isola di calore dell'aria è notturna`}
        sottotitolo={`minime giornaliere · media di ${air.n_urban_attive} stazioni urbane contro ${air.n_rural_attive} rurali`}
      >
        <ResponsiveContainer width="100%" height={260}>
          <ComposedChart data={daily} margin={{ top: 8, right: 12, bottom: 4, left: -12 }}
                          onClick={(e) => {
                           const i = Number(e?.activeTooltipIndex ?? e?.activeIndex);
                           if (Number.isInteger(i) && daily[i]) setGiorno(daily[i].data);
                         }}>
            <CartesianGrid stroke={LINE} vertical={false} />
            <XAxis dataKey="etichetta" {...asseX} interval={13} />
            <YAxis unit="°" domain={["auto", "auto"]} {...asseY} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
              labelFormatter={(e) => e}
              formatter={(v, n) => {
                if (n === "banda") return [`${(v[1] - v[0]).toFixed(1)}°C`, "divario"];
                return [`${v}°C`, n === "urb_min" ? "urbana" : "rurale"];
              }}
            />
            <Area dataKey="banda" stroke="none" fill={HOT} fillOpacity={0.16} />
            <Line dataKey="urb_min" stroke={HOT} strokeWidth={2} dot={false} name="urb_min" />
            <Line dataKey="rur_min" stroke={COLD} strokeWidth={1.5} strokeDasharray="4 3"
                  dot={false} name="rur_min" />
            <ReferenceLine y={20} stroke={MIST} strokeDasharray="2 3"
                           label={{ value: "notte tropicale (20°)", position: "insideBottomLeft",
                                    fontSize: 10, fill: MIST }} />
          </ComposedChart>
        </ResponsiveContainer>
        <p className="nota">
          Il divario si apre di <b>notte</b>: la città rilascia il calore accumulato
          mentre la campagna si raffredda in fretta. Di giorno quasi scompare
          ({air.gap_diurno > 0 ? "+" : ""}{air.gap_diurno}°C sulle massime).
        </p>
      </Riquadro>
      {giorno && (
        <Riquadro
          titolo={`Ciclo orario di ${dataItaliana(giorno)}`}
          sottotitolo="dalle 15:00 del giorno prima · ore in ora solare (UTC+1)"
        >
          {erroreOrario ? (
            <p className="nota">Profilo non disponibile ({erroreOrario}).</p>
          ) : !orario ? (
            <p className="nota">Carico il profilo orario…</p>
          ) : !profilo ? (
            <p className="nota">
              Per questo giorno manca il pomeriggio precedente: il primo giorno
              della serie non ha un ciclo completo.
            </p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <ComposedChart data={punti}
                             margin={{ top: 8, right: 12, bottom: 4, left: -12 }}>
                <Line dataKey="urb" stroke={HOT} strokeWidth={2}
                      dot={segnaBuco("pienoUrb")} name="urb" />
                <Line dataKey="rur" stroke={COLD} strokeWidth={1.5} strokeDasharray="4 3"
                      dot={segnaBuco("pienoRur")} name="rur" />
                <CartesianGrid stroke={LINE} vertical={false} />
                <XAxis dataKey="ora" {...asseX} interval={2} tick={false} height={8} />
                <YAxis unit="°" domain={["auto", "auto"]} {...asseY} />
                <Tooltip
                  contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
                  labelFormatter={(o) => `ore ${o}:00`}
                  formatter={(v, n) => [`${v}°C`, n === "urb" ? "urbana" : "rurale"]}
                />
              </ComposedChart>
            </ResponsiveContainer>
          )}
          <ResponsiveContainer width="100%" height={110}>
                <ComposedChart data={puntiOrari(profilo)}
                               margin={{ top: 4, right: 12, bottom: 4, left: -12 }}>
                  <CartesianGrid stroke={LINE} vertical={false} />
                  <XAxis dataKey="ora" {...asseX} interval={2} />
                  <YAxis unit="°" {...asseY} />
                  <Tooltip
                    contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
                    labelFormatter={(o) => `ore ${o}:00`}
                    formatter={(v) => [`${v > 0 ? "+" : ""}${v}°C`, "divario"]}
                  />
                  <ReferenceLine y={0} stroke={MIST} />
                  <Area dataKey="uhi" stroke={HOT} strokeWidth={1.5}
                        fill={HOT} fillOpacity={0.18} />
                </ComposedChart>
          </ResponsiveContainer>
              {buchi > 0 && (
                <p className="nota">
                  {buchi === 1 ? "Il cerchietto segna l'ora" : `I cerchietti segnano le ${buchi} ore`} in
                  cui una stazione, altrove attiva quel giorno, non ha misurato.
                </p>
              )}
              {assenti && (
                <p className="nota">
                  Quel giorno {assenti} non ha trasmesso: la media di classe poggia
                  su una stazione in meno per tutte le 24 ore.
                </p>
              )}
              {orario?.nota && <p className="nota">{orario.nota}</p>}
        </Riquadro>
      )}
      <Riquadro
        titolo="Notti tropicali per estate (minima ≥ 20°C)"
        sottotitolo={`impilate per mese · serie dal ${storico[0]?.anno ?? ""}`}
      >
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={storico} margin={{ top: 8, right: 12, bottom: 4, left: -12 }}>
            <CartesianGrid stroke={LINE} vertical={false} />
            <XAxis dataKey="anno" {...asseX} />
            <YAxis allowDecimals={false} {...asseY} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
              formatter={(v, n) => [`${v} notti`, MESE_NOME[{ n6: 6, n7: 7, n8: 8 }[n]]]}
            />
            <Legend wrapperStyle={{ fontSize: 11 }}
                    formatter={(n) => MESE_NOME[{ n6: 6, n7: 7, n8: 8 }[n]]} />
            {mesi.includes(6) && <Bar dataKey="n6" stackId="a" fill={MESE_FILL[6]} />}
            {mesi.includes(7) && <Bar dataKey="n7" stackId="a" fill={MESE_FILL[7]} />}
            {mesi.includes(8) && (
              <Bar dataKey="n8" stackId="a" fill={MESE_FILL[8]}>
                <LabelList dataKey="tot" position="top"
                           style={{ fontSize: 10, fill: MIST }} />
              </Bar>
            )}
          </BarChart>
        </ResponsiveContainer>
      </Riquadro>
    </div>
  );
}