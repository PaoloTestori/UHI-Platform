import {
  ComposedChart, Area, Line, BarChart, Bar, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine, ResponsiveContainer,
} from "recharts";

const HOT = "#b03a2e";
const COLD = "#2c6fa8";
const MIST = "#8b95a3";
const LINE = "#dcd8d1";

const MESI = ["", "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
              "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];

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
  // La banda fra rurale e urbana: Recharts disegna un'area "a intervallo" se il
  // dato è una coppia [basso, alto]. È il modo di ottenere il riempimento fra
  // le due curve che in matplotlib facevi con fill_between.
  console.log(air);
  console.log(air.storico.length);
  
  const daily = (air.daily || []).map((d) => ({
    ...d,
    giorno: Number(d.data.slice(8, 10)),
    banda: [d.rur_min, d.urb_min],
  }));
  const storico = air.storico || [];
  const mese = MESI[air.month] || "";

  return (
    <div className="air">
      <Riquadro
        titolo={`${mese.charAt(0).toUpperCase() + mese.slice(1)} ${air.year} — l'isola di calore dell'aria è notturna`}
        sottotitolo={`minime giornaliere · media di ${air.n_urban} stazioni urbane contro ${air.n_rural} rurali`}
      >
        <ResponsiveContainer width="100%" height={260}>
          <ComposedChart data={daily} margin={{ top: 8, right: 12, bottom: 4, left: -12 }}>
            <CartesianGrid stroke={LINE} vertical={false} />
            <XAxis dataKey="giorno" {...asseX} />
            <YAxis unit="°" domain={["auto", "auto"]} {...asseY} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
              labelFormatter={(g) => `${g} ${mese}`}
              formatter={(v, n) => {
                if (n === "banda") return [`${(v[1] - v[0]).toFixed(1)}°C`, "divario"];
                return [`${v}°C`, n === "urb_min" ? "urbana" : "rurale"];
              }}
            />
            {/* la banda: quanto la città resta più calda della campagna, di notte */}
            <Area dataKey="banda" stroke="none" fill={HOT} fillOpacity={0.16} />
            <Line dataKey="urb_min" stroke={HOT} strokeWidth={2} dot={false} name="urb_min" />
            <Line dataKey="rur_min" stroke={COLD} strokeWidth={1.5} strokeDasharray="4 3"
                  dot={false} name="rur_min" />
            {/* soglia notte tropicale */}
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
        titolo={`Notti tropicali a ${mese} (minima ≥ 20°C)`}
        sottotitolo="le notti in cui la città non si raffredda"
      >
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={storico} margin={{ top: 8, right: 12, bottom: 4, left: -12 }}>
            <CartesianGrid stroke={LINE} vertical={false} />
            <XAxis dataKey="anno" {...asseX} />
            <YAxis allowDecimals={false} {...asseY} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 6, border: `1px solid ${LINE}` }}
              formatter={(v) => [`${v} notti`, mese]}
            />
            <Bar dataKey="notti_trop">
              {storico.map((d) => (
                <Cell key={d.anno} fill={d.anno === air.year ? HOT : "#5b8bb0"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Riquadro>
    </div>
  );
}
