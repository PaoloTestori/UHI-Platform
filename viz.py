"""
viz.py — la mappa interattiva dell'isola di calore.

anomaly_map(result, geom, out_html) prende un SUHIIResult e genera una mappa
folium autonoma (.html) con:
  - overlay RGBA dell'anomalia (NaN trasparenti), su base OpenStreetMap
  - slider di opacità
  - legenda divergente (branca)
  - popup al clic che legge LST e anomalia da una griglia "congelata" nell'HTML

Riproietta a EPSG:4326 perché Leaflet ragiona in gradi (l'opposto della griglia
UTM su cui si calcola). Riusa le tecniche messe a punto sul progetto Milano.

L'interattivita e' incapsulata in un MacroElement (il modo idiomatico di folium):
il suo script gira DOPO la creazione della mappa e ne referenzia il nome via
{{ this._parent.get_name() }}, evitando i problemi di ordine/scope che azzerano
l'inizializzazione di Leaflet.
"""
from __future__ import annotations
import json

import branca.colormap as bcm
from branca.element import MacroElement
from jinja2 import Template
import folium

from config import UHIConfig, DEFAULT
from geometry import CityGeometry
from suhii import SUHIIResult
from overlay import prepare_overlay

_MESI = {1: "gen", 2: "feb", 3: "mar", 4: "apr", 5: "mag", 6: "giu",
         7: "lug", 8: "ago", 9: "set", 10: "ott", 11: "nov", 12: "dic"}


class _UHIControls(MacroElement):
    """Slider di opacita' + popup al clic, agganciati alla mappa in modo sicuro."""
    _template = Template("""
        {% macro html(this, kwargs) %}
        <div style="position:fixed;top:10px;left:60px;z-index:9999;background:white;
                    padding:6px 10px;border-radius:6px;
                    box-shadow:0 1px 4px rgba(0,0,0,.3);font:13px sans-serif;">
          <b>{{ this.title }}</b><br>
          <span style="color:#666;font-size:11px;">{{ this.subtitle }}</span><br>
          Opacit&agrave; <input type="range" min="0" max="100" value="75"
                                oninput="uhiSetOpacity(this.value)">
        </div>
        {% endmacro %}
        {% macro script(this, kwargs) %}
        var UHI_GRID = {{ this.grid_json }};
        function uhiSetOpacity(v){
          document.querySelectorAll('img.leaflet-image-layer')
                  .forEach(function(im){ im.style.opacity = v/100; });
        }
        function uhiCell(lat, lon){
          var b = UHI_GRID.bounds, s=b[0], w=b[1], n=b[2], e=b[3];
          if (lat<s || lat>n || lon<w || lon>e) return null;
          var nr = UHI_GRID.anom.length, nc = UHI_GRID.anom[0].length;
          var r = Math.min(Math.max(Math.floor((n-lat)/(n-s)*nr),0),nr-1);
          var c = Math.min(Math.max(Math.floor((lon-w)/(e-w)*nc),0),nc-1);
          return {a: UHI_GRID.anom[r][c], l: UHI_GRID.lst[r][c]};
        }
        {{ this._parent.get_name() }}.on('click', function(ev){
          var d = uhiCell(ev.latlng.lat, ev.latlng.lng);
          if (!d || d.a === null) return;
          L.popup().setLatLng(ev.latlng)
           .setContent('LST '+d.l+'&deg;C<br>anomalia '+(d.a>0?'+':'')+d.a+'&deg;C')
           .openOn({{ this._parent.get_name() }});
        });
        {% endmacro %}
    """)

    def __init__(self, title: str, subtitle: str, grid: dict):
        super().__init__()
        self.title = title
        self.subtitle = subtitle
        self.grid_json = json.dumps(grid)


def anomaly_map(
    result: SUHIIResult,
    geom: CityGeometry,
    out_html: str,
    vlim: float = 15.0,           # scala colore simmetrica +/-vlim gradi
    cmap_name: str = "RdBu_r",
    popup_step: int = 3,          # sottocampionamento griglia popup
    tiles: str = "OpenStreetMap",
    cfg: UHIConfig = DEFAULT,
) -> folium.Map:
    # --- preparazione dati condivisa (ritaglio, riproiezione, RGBA, griglia) --
    ov = prepare_overlay(result, geom, cfg, vlim=vlim,
                         cmap_name=cmap_name, popup_step=popup_step)

    m = folium.Map(location=ov.center, zoom_start=11, tiles=tiles, control_scale=True)
    folium.raster_layers.ImageOverlay(
        image=ov.rgba, bounds=ov.bounds, opacity=0.75, name="Anomalia SUHII",
    ).add_to(m)
    m.fit_bounds(ov.bounds)

    # --- legenda -----------------------------------------------------------
    legend = bcm.LinearColormap(ov.legend_colors, vmin=-vlim, vmax=vlim,
                                caption="Anomalia LST rispetto alla media rurale (gradi C)")
    legend.add_to(m)

    # --- titolo/sottotitolo + controlli ------------------------------------
    titolo = (f"{geom.name} &mdash; SUHII {result.suhii:+.1f}&deg;C "
              f"(urbana {result.t_urban:.1f} / rurale {result.t_rural:.1f})")
    mesi = f"{_MESI[min(cfg.summer_months)]}&ndash;{_MESI[max(cfg.summer_months)]}"
    sottotitolo = (f"estati {cfg.start_year}&ndash;{cfg.end_year} ({mesi}) &middot; "
                   f"LST superficie ~ore 10 locali &middot; mediana pluriennale")
    m.add_child(_UHIControls(titolo, sottotitolo, ov.grid))

    m.save(out_html)
    return m


if __name__ == "__main__":
    from geometry import resolve_city
    from data_access import search_landsat
    from lst import lst_composite
    from landcover import build_masks
    from suhii import compute_suhii

    # anteprima veloce a 100 m (per la mappa finale, usa DEFAULT a 30 m)
    cfg = DEFAULT.at_resolution(100)

    geom = resolve_city("Roma, Italy", cfg)
    lst = lst_composite(search_landsat(geom, cfg), geom, cfg).compute()
    urban, rural = build_masks(lst, geom, cfg)
    res = compute_suhii(lst, urban, rural, cfg)

    out = "citta_uhi.html"
    anomaly_map(res, geom, out, cfg=cfg)
    print(f"SUHII {res.suhii:+.2f} gradi -> mappa salvata in {out}")
