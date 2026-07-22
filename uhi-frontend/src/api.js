// api.js — un solo posto per leggere i dati della piattaforma.
// Centralizzare qui le chiamate significa che se cambia il modo di servire i
// dati, si modifica una riga sola invece di inseguirla nei componenti.
//
// La piattaforma è STATICA: non c'è un'API viva: i dati sono file precalcolati
// dentro uhi-frontend/public/data/, che Vite pubblica alla radice del sito.
// BASE_URL vale "/" in produzione (o il sottopercorso, se un giorno pubblichi
// sotto /uhi/). Finisce già con "/", quindi nei percorsi NON si rimette lo
// slash iniziale prima di "data" (altrimenti "//data" verrebbe letto come host).
const BASE = import.meta.env.BASE_URL;

// URL di un'immagine overlay (usata direttamente come src, non fetch)
export const overlayUrl = (name) => `${BASE}data/${name}`;

// La lista delle città pronte (indice scritto da web_export.py)
export async function getCatalog() {
  const r = await fetch(`${BASE}data/catalogo.json`);
  if (!r.ok) throw new Error("catalogo non disponibile");
  return r.json();
}

// Il pacchetto completo di una città
export async function getCity(slug) {
  const r = await fetch(`${BASE}data/${slug}.json`);
  if (!r.ok) throw new Error(`città ${slug} non trovata`);
  return r.json();
}

// Il prodotto "aria" (isola di calore notturna da stazioni a terra).
// È OPZIONALE: esiste solo per le città con copertura di stazioni. Sullo statico
// il file assente dà 404 -> nessuna aria -> null. In più alcuni host con
// fallback SPA rispondono 200 servendo index.html: se non è JSON valido, null.
export async function getAir(slug) {
  const r = await fetch(`${BASE}data/${slug}_air.json`);
  if (!r.ok) return null;                 // file assente = città senza aria
  try {
    return await r.json();
  } catch {
    return null;                          // host SPA che ha servito HTML, non JSON
  }
}