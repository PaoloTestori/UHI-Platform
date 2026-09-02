// StrisciaAnni.jsx — di cosa e' fatta la serie storica.
//
// Sostituisce il cursore: 43 tacche, una per estate, alte quanto la copertura
// di quell'anno. Un cursore dice solo "dove sei"; queste dicono anche quanto
// regge ogni fotogramma — e che il 1987 e il 2012 sono mezzi vuoti. E' la
// stessa idea della striscia delle stazioni: ogni numero mostra i suoi pezzi.
export default function StrisciaAnni({ anni, anno, onScegli }) {
  if (!anni || anni.length < 5) return null;
  return (
    <div className="striscia-anni">
      <div className="tacche">
        {anni.map((v) => (
          <button
            key={v.anno}
            className={`tacca${v.anno === anno ? " attiva" : ""}` +
                       `${v.verdetto !== "annuale" ? " sottile" : ""}`}
            aria-label={`${v.anno}`}
            onClick={() => onScegli(v.anno)}
          >
            <span style={{ height: `${Math.max(10, (v.copertura || 0) * 100)}%` }} />
          </button>
        ))}
      </div>
      <div className="striscia-piede">
        <span className="mis">{anni[0].anno}</span>
        <span>altezza = copertura · vuote = estati sottili</span>
        <span className="mis">{anni[anni.length - 1].anno}</span>
      </div>
    </div>
  );
}
