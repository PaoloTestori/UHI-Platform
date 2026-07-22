import { useEffect, useState } from "react";
import { MapContainer, TileLayer, ImageOverlay, useMap, useMapEvents, Popup } from "react-leaflet";
import { overlayUrl } from "./api.js";

// --- lettura della griglia "congelata": da lat/lon a cella -----------------
function cellAt(grid, lat, lon) {
  const [s, w, n, e] = grid.bounds;
  if (lat < s || lat > n || lon < w || lon > e) return null;
  const nr = grid.anom.length;
  const nc = grid.anom[0].length;
  let r = Math.floor(((n - lat) / (n - s)) * nr); // nord in alto
  let c = Math.floor(((lon - w) / (e - w)) * nc);
  r = Math.min(Math.max(r, 0), nr - 1);
  c = Math.min(Math.max(c, 0), nc - 1);
  const anom = grid.anom[r][c];
  if (anom === null) return null;                  // fuori AOI o nuvoloso
  return { anom, lst: grid.lst[r][c] };
}

// Ascolta i clic sulla mappa e RIPORTA IL VALORE VERSO L'ALTO (onSelect).
// Non tiene lui lo stato: così anche la legenda, che vive fuori dalla mappa,
// può sapere su quale valore hai cliccato. Si chiama "lifting state up".
function ClickReadout({ grid, onSelect }) {
  useMapEvents({
    click(ev) {      
      const d = cellAt(grid, ev.latlng.lat, ev.latlng.lng);
      onSelect(d ? { ...d, latlng: ev.latlng } : null);
    },
  });
  return null;
}

// Quando cambi città, la mappa deve inquadrare i nuovi bounds.
function FitBounds({ bounds }) {
  const map = useMap();
  useEffect(() => {
    map.fitBounds(bounds);
  }, [map, bounds]);
  return null;
}

// --- legenda con cursore sul valore cliccato ------------------------------
// Traduce l'anomalia in una posizione percentuale lungo la barra:
// 0 al centro, ±vlim ai bordi, valori fuori scala restano attaccati ai bordi.
function Legend({ colors, vlim, value }) {
  const gradient = `linear-gradient(to right, ${colors.join(",")})`;
  const pct = value == null
    ? null
    : Math.max(0, Math.min(100, ((value + vlim) / (2 * vlim)) * 100));

  return (
    <div className="legend">
      <div className="legend-bar" style={{ background: gradient }}>
        {pct !== null && (
          <span className="legend-cursor" style={{ left: `${pct}%` }} />
        )}
      </div>
      <div className="legend-ticks">
        <span>−{vlim}°</span><span>0</span><span>+{vlim}°</span>
      </div>
      <p className="legend-cap">
        {value == null
          ? "Anomalia rispetto alla media rurale"
          : <>Punto scelto: <b>{value > 0 ? "+" : ""}{value}°C</b> rispetto alla campagna</>}
      </p>
    </div>
  );
}

export default function CityMap({ city }) {
  const [opacity, setOpacity] = useState(0.75);
  const [visibile, setVisibile] = useState(true);
  // il valore cliccato vive QUI, non dentro la mappa: lo usano sia il popup
  // sia la legenda. Un solo stato, due lettori.
  const [selected, setSelected] = useState(null);

  // cambiando città, il punto scelto non ha più senso: lo azzeriamo.
  useEffect(() => { setSelected(null); }, [city.slug]);

  return (
    <div className="map-wrap">
      <MapContainer
        key={city.slug}          // ricrea la mappa al cambio città
        center={city.center}
        zoom={11}
        scrollWheelZoom
        className="map"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {visibile && (
          <ImageOverlay
            url={overlayUrl(city.overlay)}   // il PNG con i NaN trasparenti
            bounds={city.bounds}            // [[sud, ovest], [nord, est]]
            opacity={opacity}
          />
        )}

        <FitBounds bounds={city.bounds} />
        <ClickReadout grid={city.grid} onSelect={setSelected} />

        {selected && (
          <Popup position={selected.latlng}>
            <div className="popup">
              <strong>{selected.anom > 0 ? "+" : ""}{selected.anom}°C</strong> rispetto alla campagna
              <br />
              <span className="popup-lst">superficie {selected.lst}°C</span>
            </div>
          </Popup>
        )}
      </MapContainer>

      {city.sparse && (
        <div className="banner">
          Solo {city.n_scenes} scene utili: la mediana è meno robusta del solito.
        </div>
      )}

      <div className="controls">
        <label>
          Opacità
          <input
            type="range" min="0" max="100" value={opacity * 100}
            onChange={(e) => setOpacity(e.target.value / 100)}
          />
        </label>

        <button className="toggle" onClick={() => setVisibile(!visibile)}>
          {visibile ? "Nascondi overlay" : "Mostra overlay"}
        </button>

        <Legend colors={city.legend_colors} vlim={city.vlim} value={selected?.anom} />
      </div>
    </div>
  );
}
