import { useEffect, useState } from "react";
import { GeoJSON } from "react-leaflet";

// Confini.jsx — il confine comunale (e, se serve, l'anello) sopra l'overlay.
//
// DUE STRATI PER OGNI LINEA (tecnica dell'alone): un tratto sottile sopra un
// alone piu' spesso del colore opposto, cosi' la linea resta leggibile sia
// sull'overlay (inferno, RdBu) sia sulla base cartografica.
//
// DUE TEMI: sulla base chiara di OSM la linea e' scura con alone bianco;
// sulla base scura (pagina Milano, stile Janosov) e' bianca con alone scuro.
// Il default e' "chiaro" cosi' CityMap nella piattaforma a 111 citta' non
// cambia di una virgola.
const TEMI = {
  chiaro: {
    alone: { color: "#ffffff", weight: 4, opacity: 0.75, fill: false },
    comune: { color: "#14181d", weight: 1.8, opacity: 0.95, fill: false },
    anello: { color: "#14181d", weight: 1.1, opacity: 0.5,
              dashArray: "5 5", fill: false },
  },
  scuro: {
    alone: { color: "#14181d", weight: 4, opacity: 0.6, fill: false },
    comune: { color: "#ffffff", weight: 1.8, opacity: 0.95, fill: false },
    anello: { color: "#ffffff", weight: 1.1, opacity: 0.45,
              dashArray: "5 5", fill: false },
  },
};

export default function Confini({ url, anello = false, tema = "chiaro" }) {
  const [geo, setGeo] = useState(null);

  useEffect(() => {
    let vivo = true;
    fetch(url)
      .then((r) => (r.ok ? r.text() : Promise.reject(r.status)))
      // sullo statico un file assente torna index.html con 200: se non
      // comincia per "{" non e' GeoJSON e si rinuncia in silenzio, i confini
      // sono un ornamento e non devono rompere la mappa.
      .then((t) => (t.trimStart().startsWith("{") ? JSON.parse(t) : null))
      .then((d) => vivo && setGeo(d))
      .catch(() => vivo && setGeo(null));
    return () => { vivo = false; };
  }, [url]);

  if (!geo) return null;
  const stile = TEMI[tema] ?? TEMI.chiaro;
  const feature = geo.features.filter(
    (f) => anello || f.properties.tipo === "comune");
  if (!feature.length) return null;
  const dati = { type: "FeatureCollection", features: feature };
  const chiave = tema + feature.map((f) => f.properties.tipo).join("-");

  return (
    <>
      {/* interactive={false}: i confini non devono rubare i clic alla mappa,
          che servono a leggere il valore del pixel. */}
      <GeoJSON key={`alone-${chiave}`} data={dati} interactive={false}
               style={() => stile.alone} />
      <GeoJSON key={`tratto-${chiave}`} data={dati} interactive={false}
               style={(f) => stile[f.properties.tipo]} />
    </>
  );
}
