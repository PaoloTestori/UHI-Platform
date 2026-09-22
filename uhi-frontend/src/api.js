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
// ---------------------------------------------------------------------------
// DA AGGIUNGERE IN FONDO A api.js (sostituisce la versione precedente)
//
// Il ramo storico vive in data/storico/: un manifest, una serie e tre PNG per
// anno (corretta, grezza, copertura). Stessa logica del resto del file — la
// piattaforma e' statica, quindi sono file precalcolati e non chiamate vive.
//
// Sullo statico un file assente NON da' 404: il dev server di Vite (e molti
// host con fallback SPA) risponde 200 servendo index.html. Il JSON.parse
// fallisce allora con "Unexpected token '<'", che non dice niente a chi legge.
// Qui il caso si riconosce e si spiega — la stessa cautela che getAir applica
// gia' al file dell'aria.
// ---------------------------------------------------------------------------

// URL di un overlay annuale. `modo` e' "corretta" | "grezza" | "copertura".
export const storicoUrl = (anno, modo) =>
  `${BASE}data/storico/${anno}_${modo}.png`;

// Confine comunale + anello, in gradi. Scritto da maschera_zona.py.
export const confiniUrl = () => `${BASE}data/storico/comune.geojson`;

// Le stazioni ARPA del ramo aria (posizione e classe), per lo strato "Aria".
export async function getStazioni() {
  return leggiJson(`${BASE}data/storico/stazioni.json`, "stazioni aria");
}

// Griglia dei valori di un anno, per la lettura al clic. Si scarica al primo
// clic su quell'anno e poi resta in stato, come il profilo orario dell'aria.
export async function getValori(anno) {
  return leggiJson(`${BASE}data/storico/${anno}_valori.json`,
                   `valori ${anno}`);
}

async function leggiJson(url, cosa) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${cosa} non trovato (HTTP ${r.status})`);
  const testo = await r.text();
  if (testo.trimStart().startsWith("<")) {
    throw new Error(
      `${cosa} assente: il server ha risposto con una pagina HTML. ` +
      `Copia i file di storico/web/ in public/data/storico/.`
    );
  }
  return JSON.parse(testo);
}

// Manifest e serie insieme: servono sempre entrambi e sono due file piccoli,
// quindi una richiesta parallela sola invece di due useEffect in cascata.
export async function getStorico() {
  const [manifest, serie] = await Promise.all([
    leggiJson(`${BASE}data/storico/manifest.json`, "manifest storico"),
    leggiJson(`${BASE}data/storico/serie.json`, "serie storica"),
  ]);
  return { manifest, serie };
}
// ---------------------------------------------------------------------------
// Lo strato MORFOLOGIA: il modello della forma urbana sulla LST diurna.
//
// Sei viste, un manifest e una griglia di valori — la stessa struttura del
// ramo storico, con una differenza: le sei griglie stanno in UN file solo,
// perche' il popup le mostra tutte insieme e scaricarle separate vorrebbe
// dire sei richieste per un clic. Scritto da export_morfologia.py.
// ---------------------------------------------------------------------------

// URL di una vista. `vista` e' l'id del manifest: osservata | prevista |
// avanzo | svf | lambda_p | ndvi.
export const morfologiaUrl = (vista) =>
  `${BASE}data/storico/morf_${vista}.png`;

// Manifest: riquadro, scale di colore per vista, numeri del modello.
export async function getMorfologia() {
  return leggiJson(`${BASE}data/storico/morfologia.json`, "manifest morfologia");
}

// Le sei griglie per la lettura al clic. Si scarica al primo clic e resta in
// stato, come <anno>_valori.json per lo storico.
export async function getMorfologiaValori() {
  return leggiJson(`${BASE}data/storico/morfologia_valori.json`,
                   "valori morfologia");
}
