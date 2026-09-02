import { ComposedChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
         Legend, ResponsiveContainer } from "recharts";

// GraficoStorico.jsx — "la città si scalda, l'isola di calore no".
// Due linee sullo stesso grafico, due assi: la LST assoluta sale, la SUHII
// resta piatta. E' il cuore della narrazione satellitare, e sta sotto la
// piega dove ha lo spazio per essere letto — la mappa sopra risponde al
// "dove", questo risponde al "quando".
const HOT = "#b03a2e";
const COLD = "#2c6fa8";
const MIST = "#8b95a3";
const LINE = "#dcd8d1";

const asseY = { tick: { fontSize: 11, fill: MIST }, axisLine: false, tickLine: false };
const asseX = { tick: { fontSize: 11, fill: MIST }, axisLine: { stroke: LINE }, tickLine: false };

// anni sottili: pallino vuoto invece che pieno — stesso segno discreto del
// ramo aria per le ore incomplete: chi conosce l'altra vista lo riconosce.
const puntoAnno = (colore) => ({ cx, cy, payload, index }) =>
  cx == null ? <g key={index} />
    : payload.verdetto === "annuale"
      ? <circle key={index} cx={cx} cy={cy} r={2.5} fill={colore} />
      : <circle key={index} cx={cx} cy={cy} r={3.5} fill="#fff"
                stroke={colore} strokeWidth={1.5} />;

export default function GraficoStorico({ storico }) {
  const m = storico.manifest;
  const punti = storico.serie.punti;

  return (
    <section className="card">
      <header className="card-head">
        <h3>La città si scalda, l'isola di calore no</h3>
        <p>mediana estiva urbana (sinistra) contro divario urbano−rurale (destra)</p>
      </header>

      <ResponsiveContainer width="100%" height={280}>
        <ComposedChart data={punti} margin={{ top: 8, right: 8, bottom: 4, left: -12 }}>
          <CartesianGrid stroke={LINE} vertical={false} />
          <XAxis dataKey="anno" {...asseX} interval={4} />
          <YAxis yAxisId="lst" unit="°" domain={["auto", "auto"]} {...asseY} />
          <YAxis yAxisId="uhi" orientation="right" unit="°" domain={[0, 12]} {...asseY} />
          <Tooltip
            contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
            formatter={(v, n) => [`${v}°C`,
              n === "lst" ? "superficie urbana" : "isola di calore"]}
          />
          <Legend wrapperStyle={{ fontSize: 11 }}
                  formatter={(n) => (n === "lst"
                    ? "superficie urbana (assoluta, corretta)"
                    : "isola di calore (urbano − rurale)")} />
          <Line yAxisId="lst" dataKey="lst" stroke={HOT} strokeWidth={2}
                dot={puntoAnno(HOT)} name="lst" />
          <Line yAxisId="uhi" dataKey="suhii" stroke={COLD} strokeWidth={1.5}
                strokeDasharray="4 3" dot={puntoAnno(COLD)} name="suhii" />
        </ComposedChart>
      </ResponsiveContainer>

      <p className="nota">
        In quarant'anni la superficie urbana è salita di <b>{m.delta.corretto > 0 ? "+" : ""}
        {m.delta.corretto}°C</b> ({m.delta.prima} → {m.delta.dopo}), ma il divario
        con la campagna è rimasto dov'era: <b>l'isola di calore misura una
        differenza fra due luoghi, e può restare ferma mentre entrambi si
        scaldano</b>. Senza correggere l'orario di passaggio del satellite il
        salto sembrerebbe di {m.delta.grezzo}°C: {(m.delta.grezzo - m.delta.corretto).toFixed(1)}°C
        erano l'orologio, non il clima.
      </p>
      <p className="nota">
        I punti vuoti sono le estati con pochi passaggi utili: mostrate lo
        stesso, marcate, mai interpolate.
      </p>
    </section>
  );
}
