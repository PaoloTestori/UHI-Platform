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

  return (
    <div className="air">
      {/* riga dei numeri-firma */}
      <div className="air-firma">
        <div className="firma-blocco">
          <span className="firma-num">
            {air.gap_notturno > 0 ? "+" : ""}{air.gap_notturno}
            {air.gap_err != null && <span className="firma-err"> ± {air.gap_err}</span>}°C
          </span>
          <span className="firma-lab">divario notturno urbano–rurale</span>
        </div>
        {air.rank != null && (
          <div className="firma-blocco">
            <span className="firma-num">{air.rank}ª</span>
            <span className="firma-lab">
              estate più calda su {air.anni_totali}
              {parziale && <em> · dato parziale (giu–lug)</em>}
            </span>
          </div>
        )}
        {air.anomalia != null && (
          <div className="firma-blocco">
            <span className="firma-num">
              {air.anomalia > 0 ? "+" : ""}{air.anomalia}°C
            </span>
            <span className="firma-lab">sopra la media di lungo periodo</span>
          </div>
        )}
      </div>

      <Riquadro
        titolo={`Estate ${air.year} (${etichettaMesi}) — l'isola di calore dell'aria è notturna`}
        sottotitolo={`minime giornaliere · media di ${air.n_urban_attive} stazioni urbane contro ${air.n_rural_attive} rurali`}
      >
        <ResponsiveContainer width="100%" height={260}>
          <ComposedChart data={daily} margin={{ top: 8, right: 12, bottom: 4, left: -12 }}>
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