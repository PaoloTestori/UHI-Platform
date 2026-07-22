"""
web_export.py — produce i dati che il frontend React consumerà.

Per ogni città scrive, in una cartella `web_data/`:
  - <slug>_overlay.png : l'immagine RGBA dell'anomalia (NaN trasparenti), che il
                         browser mette come ImageOverlay sui suoi bounds
  - <slug>.json        : il "pacchetto" con tutto il resto — bounds, centro,
                         metadati, finestra temporale, colori legenda, griglia popup
E un indice:
  - catalogo.json      : la lista delle città pronte (per ricerca e mappa)

È il ponte tra il backend Python e il frontend: qui la mappa smette di essere
HTML folium e diventa DATI, che React disegnerà a modo suo.
"""
from __future__ import annotations
import os
import json

import matplotlib.image as mpimg

from overlay import prepare_overlay
from pipeline import CityUHI, _slug


WEB_DIR = "web_data"


def export_city(city: CityUHI, out_dir: str = WEB_DIR,
                vlim: float = 15.0, cmap_name: str = "RdBu_r") -> dict:
    """Scrive PNG + JSON per una città. Ritorna la voce per il catalogo."""
    os.makedirs(out_dir, exist_ok=True)
    res, geom, cfg = city.result, city.geom, city.cfg
    slug = _slug(city.name)
    has_air = os.path.exists(os.path.join(out_dir, f"{slug}_air.json"))

    ov = prepare_overlay(res, geom, cfg, vlim=vlim, cmap_name=cmap_name)

    # immagine overlay (PNG con alpha: NaN trasparenti)
    png_name = f"{slug}_overlay.png"
    mpimg.imsave(os.path.join(out_dir, png_name), ov.rgba)

    # pacchetto dati completo per il frontend
    bundle = {
        "name": city.name,
        "slug": slug,
        "has_air": has_air,
        "suhii": round(res.suhii, 2),
        "t_urban": round(res.t_urban, 2),
        "t_rural": round(res.t_rural, 2),
        "n_scenes": city.n_scenes,
        "sparse": city.sparse,
        "mountain": city.mountain,                       # SUHII poco definita (orografia)
        "rural_dropped_pct": round(city.rural_dropped_pct, 1),
        "ring_basis": city.ring_basis,                   # "built" | "area"
        "resolution": city.resolution,
        "epsg": city.epsg,
        "area_km2": round(city.area_km2, 1),
        # finestra temporale (per l'etichetta nel frontend)
        "start_year": cfg.start_year,
        "end_year": cfg.end_year,
        "months": list(cfg.summer_months),
        # geometria per la mappa
        "bounds": ov.bounds,           # [[s,w],[n,e]]
        "center": ov.center,           # [lat, lon]
        # stile
        "vlim": ov.vlim,
        "cmap": ov.cmap_name,
        "legend_colors": ov.legend_colors,
        # risorse
        "overlay": png_name,
        "grid": ov.grid,               # per i popup al clic
    }
    with open(os.path.join(out_dir, f"{slug}.json"), "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False)

    # voce sintetica per l'indice (la lista città del frontend)
    return {
        "name": city.name, "slug": slug, "suhii": bundle["suhii"],
        "center": ov.center, "start_year": cfg.start_year, "end_year": cfg.end_year,
        # aggiunte additive: la lista può segnalare dati radi e città montane
        "sparse": city.sparse, "n_scenes": city.n_scenes,
        "mountain": city.mountain,
        "has_air": has_air,
    }


def write_catalog(entries: list[dict], out_dir: str = WEB_DIR) -> str:
    """Scrive l'indice del catalogo (lista città pronte) per il frontend."""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "catalogo.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)
    return path


if __name__ == "__main__":
    from config import DEFAULT
    from pipeline import run

    cfg = DEFAULT.at_resolution(100)          # anteprima veloce
    entries = []
    for citta in ["Milano, Italy", "Bologna, Italy"]:
        city = run(citta, cfg)
        entries.append(export_city(city))
    cat = write_catalog(entries)
    print(f"\nDati frontend in '{WEB_DIR}/': {len(entries)} città, indice -> {cat}")
