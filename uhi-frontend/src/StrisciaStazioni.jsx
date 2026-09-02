import { useState } from "react";

// StrisciaStazioni.jsx — di cosa e' fatto il divario di citta'.
//
// Il divario e' la definizione canonica (media urbana meno media rurale) e va
// tenuta: rende Milano confrontabile con Bologna e con la letteratura. Ma da
// sola nasconde due cose che qui si vedono a colpo d'occhio: le urbane quasi
// sovrapposte (A4d — l'escursione si apre solo nel regime sereno e calmo) e
// le rurali disperse su gradi (A8b — ogni rurale ha la sua biografia, e la
// scelta del riferimento pesa piu' di ogni altra).
//
// Tacche quadrate, non pallini: il dato e' un raster, la cornice lo ammette.
const HOT = "#b03a2e";
const COLD = "#2c6fa8";
const vir = (v, nd = 1) => v.toFixed(nd).replace(".", ",");

export default function StrisciaStazioni({ stazioni, selezionata, onScegli }) {
  const [sopra, setSopra] = useState(null);
  const conValore = (stazioni || []).filter((s) => s.min_media != null);
  if (conValore.length < 3) return null;

  const valori = conValore.map((s) => s.min_media);
  const lo = Math.floor(Math.min(...valori) * 2) / 2 - 0.3;
  const hi = Math.ceil(Math.max(...valori) * 2) / 2 + 0.3;
  const x = (v) => ((v - lo) / (hi - lo)) * 100;

  const media = (classe) => {
    const v = conValore.filter((s) => s.classe === classe).map((s) => s.min_media);
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
  };
  const mu = media("urbana");
  const mr = media("rurale");
  const attiva = conValore.find((s) => (s.id || s.nome) === (sopra || selezionata));

  return (
    <div className="striscia">
      {/* altezza riservata sempre, anche vuota: senza, la comparsa
          dell'etichetta farebbe saltare il pannello a ogni passaggio */}
      <div className="striscia-eti">
        {attiva && (
          <span style={{ left: `${x(attiva.min_media)}%` }}>
            {attiva.nome} <b className="mis">{vir(attiva.min_media)}°</b>
            {attiva.scarto != null && (
              <span className="mis"> ({attiva.scarto > 0 ? "+" : ""}{vir(attiva.scarto)})</span>
            )}
          </span>
        )}
      </div>

      <div className="striscia-asse">
        {mr != null && (
          <span className="striscia-media" style={{ left: `${x(mr)}%`, background: COLD }} />
        )}
        {mu != null && (
          <span className="striscia-media" style={{ left: `${x(mu)}%`, background: HOT }} />
        )}
        {conValore.map((s) => (
          <button
            key={s.id || s.nome}
            className={`striscia-punto${selezionata === (s.id || s.nome) ? " scelto" : ""}`}
            style={{ left: `${x(s.min_media)}%`,
                     background: s.classe === "urbana" ? HOT : COLD }}
            aria-label={s.nome}
            onMouseEnter={() => setSopra(s.id || s.nome)}
            onMouseLeave={() => setSopra(null)}
            onClick={() => onScegli && onScegli(s)}
          />
        ))}
      </div>

      <div className="striscia-piede">
        <span className="mis">{vir(lo)}°</span>
        <span>minima media notturna, per stazione</span>
        <span className="mis">{vir(hi)}°</span>
      </div>
    </div>
  );
}
