import { useEffect, useState } from "react";
import CityMap from "./CityMap.jsx";
import { getCatalog, getCity, getAir } from "./api.js";
import AirView from "./AirView.jsx";

const MESI = ["", "gen", "feb", "mar", "apr", "mag", "giu",
              "lug", "ago", "set", "ott", "nov", "dic"];

export default function App() {
  // --- STATO ---------------------------------------------------------------
  // useState crea una "variabile reattiva": quando cambia, React ridisegna.
  const [catalogo, setCatalogo] = useState([]);   // lista città (dal catalogo.json)
  const [slug, setSlug] = useState(null);          // città scelta
  const [city, setCity] = useState(null);          // bundle della città (json completo)
  const [query, setQuery] = useState("");          // testo digitato nella ricerca
  const [errore, setErrore] = useState(null);
  const [attivo, setAttivo] = useState(0);   // indice del suggerimento evidenziato
  const [modo, setModo] = useState("superficie");   // "superficie" | "aria"
  const [air, setAir] = useState(null);

  // --- CARICAMENTO CATALOGO (una volta sola, all'avvio) --------------------
  // useEffect esegue codice "dopo" il disegno. Con [] come dipendenze,
  // gira una volta sola: è il posto giusto per caricare dati iniziali.
  useEffect(() => {
    getCatalog()
    .then((c) =>
    {
        setCatalogo(c);
        if (c.length) setSlug(c[0].slug);   // apre sulla prima città
      })
      .catch(() => setErrore("API non raggiungibile. È avviata?"));
  }, []);

  // --- CARICAMENTO CITTÀ (ogni volta che cambia lo slug) -------------------
  useEffect(() => {
    if (!slug) return;
    setCity(null); // svuota: mostra "caricamento" mentre arriva il nuovo bundle
    getCity(slug)
      .then(setCity)
      .catch(() => setErrore(`Dati mancanti per ${slug}.`));
  }, [slug]);

  // opzionale: getAir dà null (404) se la città non ha stazioni
  useEffect(() => {
    if (!slug) return;
    setModo("superficie");   // cambiando città si riparte dalla mappa
    setAir(null);
    getAir(slug).then(setAir).catch(() => setAir(null));
  }, [slug]);

  const visibili = catalogo.filter((c) =>
    c.name.toLowerCase().includes(query.toLowerCase())
  );

  // navigazione da tastiera fra i suggerimenti (solo mentre si scrive)
  function onKey(e) {
    if (!query) return;                       // a box vuoto, nessuna navigazione
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setAttivo((a) => Math.min(a + 1, visibili.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setAttivo((a) => Math.max(a - 1, 0));
    } else if (e.key === "Enter") {
      const c = visibili[attivo];
      if (c) { setSlug(c.slug); setQuery(""); }   // scegli e torna alla lista piena
    } else if (e.key === "Escape") {
      setQuery("");
    }
  }

  return (
    <div className="app">
      <aside className="panel">
        <header className="brand">
          <h1>Isole di calore</h1>
        </header>

        <input
          className="search"
          placeholder="Cerca una città"
          value={query}
          onChange={(e) => { setQuery(e.target.value); setAttivo(0); }}
          onKeyDown={onKey}
        />

        <ul className="cities">
          {visibili.map((c, i) => (
            <li key={c.slug}>
              <button
                className={
                  c.slug === slug ? "city active"
                  : (query && i === attivo) ? "city attivo"
                  : "city"
                }
                onClick={() => { setSlug(c.slug); setQuery(""); }}
                onMouseEnter={() => setAttivo(i)}
              >
                <span className="city-name">
                  {c.name.split(",")[0]}
                  {c.has_air && (
                    <span className="badge badge-aria" title="prodotto Aria presente per questa città">
                      Aria
                    </span>  
                  )}
                  {c.sparse && (
                    <span className="badge" title={`Solo ${c.n_scenes} scene utili`}>
                      dati radi
                    </span>
                  )}
                  {c.mountain && (
                    <span className="badge badge-mont"
                          title="Contesto montano: la SUHII qui non è ben definita">
                      montana
                    </span>
                  )}
                </span>
                <span className="city-suhii">{c.suhii > 0 ? "+" : ""}{c.suhii}°</span>
              </button>
            </li>
          ))}
          {visibili.length === 0 && <li className="empty">Nessuna città trovata.</li>}
        </ul>

        {errore && <p className="error">{errore}</p>}

        {city && (
          <section className="readout">
                        {modo === "aria" && air ? (
              /* ---- pannello ARIA (specchio della superficie) ---- */
              <>
                <div className="big">
                  <span className="value">{air.gap_notturno > 0 ? "+" : ""}{air.gap_notturno}</span>
                  <span className="unit">°C</span>
                  {air.gap_err != null && <span className="err">± {air.gap_err}</span>}
                </div>
                <p className="label">Isola di calore dell'aria</p>
                <dl className="stats">
                  <div><dt>Minima urbana</dt><dd>{air.urb_min_mean}°C</dd></div>
                  <div><dt>Minima rurale</dt><dd>{air.rur_min_mean}°C</dd></div>
                  <div><dt>Stazioni</dt><dd>{air.n_urban_attive} urb · {air.n_rural_attive} rur</dd></div>
                  <div><dt>Notti tropicali</dt><dd>{air.notti_anno}</dd></div>
                  <div className="rank-box">
                    <dt>Classifica estiva</dt>
                    <dd>
                      <span className="rank-num">{air.rank}ª</span> più calda dal {air.storico[0]?.anno}
                      <span className="rank-note">dato parziale (giu–lug)</span>
                    </dd>
                  </div>                </dl>
                <p className="window">
                  {MESI[air.month]} {air.year} · differenza notturna · dati ARPA
                </p>
              </>
            ) : (
              /* ---- pannello SUPERFICIE ---- */
              <>
                <div className="big">
                  <span className="value">{city.suhii > 0 ? "+" : ""}{city.suhii}</span>
                  <span className="unit">°C</span>
                </div>
                <p className="label">Isola di calore superficiale</p>
                <dl className="stats">
                  <div><dt>Urbana</dt><dd>{city.t_urban}°C</dd></div>
                  <div><dt>Rurale</dt><dd>{city.t_rural}°C</dd></div>
                  <div><dt>Scene</dt><dd>{city.n_scenes}</dd></div>
                  <div><dt>Risoluzione</dt><dd>{city.resolution} m</dd></div>
                </dl>
                <p className="window">
                  Estati {city.start_year}–{city.end_year} (
                  {MESI[Math.min(...city.months)]}–{MESI[Math.max(...city.months)]})
                  · mediana pluriennale · ~ore 10 locali
                </p>
                {city.sparse && (
                  <p className="warn">Solo {city.n_scenes} scene utili: risultato meno robusto.</p>
                )}
                {city.mountain && (
                  <p className="warn warn-mont">
                    Contesto montano: senza una campagna di riferimento a quota
                    compatibile
                    {city.rural_dropped_pct != null &&
                      ` (${city.rural_dropped_pct}% dei pixel rurali scartati)`}
                    , questo valore è poco definito e va letto con cautela.
                  </p>
                )}
              </>
            )}
            {air && (
              <div className="modi">
                <button className={modo === "superficie" ? "modo on" : "modo"}
                        onClick={() => setModo("superficie")}>Superficie</button>
                <button className={modo === "aria" ? "modo on" : "modo"}
                        onClick={() => setModo("aria")}>Aria</button>
              </div>
            )}


          </section>
        )}
        
      </aside>

      <main className="map-area">
        {modo === "aria" && air
          ? <AirView air={air} />
          : city ? <CityMap city={city} /> : <div className="loading">Caricamento…</div>}
      </main>
    </div>
  );
}
