// milano.jsx — entry point della piattaforma verticale su Milano.
// Va messo ACCANTO a main.jsx (stessa cartella di api.js e dei componenti).
//
// STRUTTURA. Sopra: la mappa a tutto schermo con tre strati. Sotto la piega:
// il racconto DELLO STRATO ATTIVO, e solo quello — la temperatura porta i
// quarant'anni in un grafico, l'aria porta le sue notti. L'isola di calore
// non ha un racconto temporale (e' una mediana pluriennale, un numero solo):
// sotto non c'e' niente, e infatti l'invito a scorrere non compare.
//
// Percio' `strato` vive QUI e non dentro la mappa: e' l'unico stato che due
// parti della pagina devono condividere.
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

// Questi import rispecchiano quelli di main.jsx.
import "leaflet/dist/leaflet.css";
import "./styles.css";
// DOPO styles.css: eredita variabili e tipografia, sovrascrive solo il layout.
import "./milano.css";

import MappaMilano from "./MappaMilano.jsx";
import GraficoStorico from "./GraficoStorico.jsx";
import AirView from "./AirView.jsx";
import { getCity, getAir, getStorico } from "./api.js";

const SLUG = "milano";

// Il numero grande dello strato Aria (divario notturno urbano-rurale).
// E' una proprieta' della CITTA', non della singola stazione: media delle
// urbane meno media delle rurali. Cliccare una stazione non lo cambia.
// Le chiavi del JSON dell'aria non sono note con certezza: si provano i nomi
// plausibili e, se nessuno c'e', il pannello mostra "—" invece di rompersi.
function estraiGap(a) {
  if (!a) return null;
  const num = (v) => (typeof v === "number" && isFinite(v) ? v : null);
  // gap_notturno e' la chiave vera di air.py. La sottrazione delle medie e'
  // un ripiego che dava 3.0 invece di 3.1: e' la differenza di due valori
  // gia' arrotondati, non il divario calcolato giorno per giorno.
  const gap = num(a.gap_notturno)
    ?? (num(a.urb_min_mean) != null && num(a.rur_min_mean) != null
        ? a.urb_min_mean - a.rur_min_mean : null);
  if (gap == null) return null;
  // `regimi` confronta tutte le notti con le serene e calme sullo STORICO
  // pluriennale: sull'estate in corso il regime lascerebbe poche decine di
  // notti e mostreremmo rumore (A4d regge perche' ha 611 notti, 82 ideali).
  return {
    gap, err: num(a.gap_err), stazioni: a.stazioni || [],
    regimi: a.regimi || null,
  };
}

// Pillola flottante: compare solo quando la mappa e' uscita di vista, cosi'
// non si sovrappone alla mappa stessa mentre la stai guardando.
function TornaSu() {
  const [visibile, setVisibile] = useState(false);
  useEffect(() => {
    const su = () => setVisibile(window.scrollY > window.innerHeight * 0.6);
    su();
    window.addEventListener("scroll", su, { passive: true });
    return () => window.removeEventListener("scroll", su);
  }, []);
  if (!visibile) return null;
  return (
    <button className="torna"
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>
      ↑ Torna alla mappa
    </button>
  );
}

function Milano() {
  const [city, setCity] = useState(null);
  const [storico, setStorico] = useState(null);
  const [air, setAir] = useState(null);
  const [errore, setErrore] = useState(null);
  const [strato, setStrato] = useState("suhii");

  useEffect(() => {
    getCity(SLUG).then(setCity).catch((e) => setErrore(String(e)));
    getStorico().then(setStorico).catch((e) => setErrore(String(e)));
    getAir(SLUG).then(setAir).catch(() => setAir(null));   // l'aria e' opzionale
  }, []);

  return (
    <>
      {city && storico ? (
        <MappaMilano city={city} storico={storico} aria={estraiGap(air)}
                     strato={strato} setStrato={setStrato} />
      ) : (
        <div className="schermo schermo-carico">
          {errore ? `Dati non disponibili (${errore})` : "Carico la mappa…"}
        </div>
      )}

      {/* il racconto: solo quello dello strato attivo */}
      {((strato === "lst" && storico) || (strato === "aria" && air)) && (
        <div className="milano">
          {strato === "lst" && <GraficoStorico storico={storico} />}
          {strato === "aria" && <AirView air={air} />}
          <TornaSu />
        </div>
      )}
    </>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Milano />
  </StrictMode>
);
