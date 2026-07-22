// api.js — un solo posto per parlare col backend.
// Centralizzare qui le chiamate significa che se l'indirizzo dell'API cambia
// (es. in produzione), si modifica una riga sola, non sparsa nei componenti.

// L'indirizzo dell'API: in sviluppo il server locale; in produzione lo si
// imposta via variabile d'ambiente Vite (VITE_API_URL) senza toccare il codice.
const BASE = import.meta.env.VITE_API_URL;

// URL di un'immagine overlay (usata direttamente come src, non fetch)
export const overlayUrl = (name) => `${BASE}data/${name}`;

// La lista delle città pronte
export async function getCatalog() {
  const r = await fetch(`${BASE}/api/catalog.json`);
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
// È OPZIONALE: esiste solo per le città con copertura di stazioni, quindi un
// 404 non è un errore ma una risposta legittima -> restituiamo null.
export async function getAir(slug) {
  const r = await fetch(`${BASE}/data/${slug}_air.json`);
  if (!r.ok) return null;
  try {
    return await r.json();
  } catch {
    return null;                          // host SPA che ha servito HTML, non JSON
  }
}
