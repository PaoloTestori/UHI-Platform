"""
pipeline.py — l'orchestratore: da un nome di città al risultato completo.

run("Roma, Italy") concatena i moduli nell'ordine giusto e restituisce un
oggetto CityUHI con numeri, raster e geometria. Aggiunge quattro cose rispetto
al chiamare i cinque moduli a mano:
  1. punto d'ingresso unico
  2. avanzamento stadio per stadio (il calcolo e' lento)
  3. errori che dicono QUALE stadio e' fallito (per il precalcolo non presidiato)
  4. un risultato unico e pulito (per precalcolo e API)

save() scrive raster + metadati (+ mappa), il mattone del precalcolo.
"""
from __future__ import annotations
import os
import json
import time
from dataclasses import dataclass

from config import UHIConfig, DEFAULT
from geometry import resolve_city, CityGeometry
from data_access import search_landsat
from lst import lst_composite
from landcover import build_masks
from suhii import compute_suhii, SUHIIResult


# --------------------------------------------------------------------------- #
# risultato impacchettato
# --------------------------------------------------------------------------- #
@dataclass
class CityUHI:
    name: str
    suhii: float
    t_urban: float
    t_rural: float
    n_scenes: int
    sparse: bool
    resolution: int
    epsg: int
    area_km2: float
    seconds: float
    # --- robustezza geografica (Passo 2/3): come sparse, ma per l'orografia ---
    mountain: bool           # anello orograficamente dominato: SUHII poco definita
    rural_dropped_pct: float # % pixel rurali scartati dal filtro altimetrico
    ring_basis: str          # "built" o "area": su cosa è scalato l'anello
    result: SUHIIResult      # anomaly + lst + conteggi (raster pesanti)
    geom: CityGeometry       # per la mappa
    cfg: UHIConfig

    def to_dict(self) -> dict:
        """Metadati leggeri e serializzabili (per catalogo/API), senza raster."""
        return {
            "name": self.name,
            "suhii": round(self.suhii, 2),
            "t_urban": round(self.t_urban, 2),
            "t_rural": round(self.t_rural, 2),
            "n_scenes": self.n_scenes,
            "sparse": self.sparse,
            "resolution": self.resolution,
            "epsg": self.epsg,
            "area_km2": round(self.area_km2, 1),
            "seconds": round(self.seconds, 1),
            "mountain": self.mountain,
            "rural_dropped_pct": round(self.rural_dropped_pct, 1),
            "ring_basis": self.ring_basis,
        }


# --------------------------------------------------------------------------- #
# orchestratore
# --------------------------------------------------------------------------- #
def _timed(name: str, city: str, verbose: bool, fn):
    """Esegue uno stadio: lo cronometra e, se fallisce, ne riporta il nome."""
    t = time.perf_counter()
    try:
        out = fn()
    except Exception as e:
        raise RuntimeError(f"[{city}] stadio '{name}' fallito: {e}") from e
    if verbose:
        print(f"  {name:12s} {time.perf_counter() - t:5.1f}s")
    return out


def run(city: str, cfg: UHIConfig = DEFAULT, verbose: bool = True) -> CityUHI:
    """Calcola la SUHII di una città concatenando tutti i moduli."""
    t0 = time.perf_counter()
    if verbose:
        print(f"UHI: {city}  (risoluzione {cfg.resolution} m)")

    geom = _timed("geometria", city, verbose, lambda: resolve_city(city, cfg))
    search = _timed("ricerca", city, verbose, lambda: search_landsat(geom, cfg))
    if search.sparse and verbose:
        print(f"  [attenzione] solo {search.n_scenes} scene: dati radi, risultato meno robusto")

    lst = _timed("LST", city, verbose,
                 lambda: lst_composite(search, geom, cfg).compute())
    masks = _timed("maschere", city, verbose, lambda: build_masks(lst, geom, cfg))
    res = _timed("SUHII", city, verbose, lambda: compute_suhii(lst, *masks, cfg))

    # attributi di robustezza geografica: prodotti da build_masks, letti dalla
    # maschera rurale; ring_basis viene invece da resolve_city (sta su geom).
    rural_attrs = masks[1].attrs
    mountain = bool(rural_attrs.get("mountain", False))
    dropped_pct = float(rural_attrs.get("rural_dropped_pct", 0.0))
    ring_basis = getattr(geom, "ring_basis", "area")

    secs = time.perf_counter() - t0
    if verbose:
        mtag = "  [MONTANA: SUHII poco definita]" if mountain else ""
        print(f"  -> SUHII {res.suhii:+.2f} °C  in {secs:.1f}s{mtag}")

    return CityUHI(
        name=city, suhii=res.suhii, t_urban=res.t_urban, t_rural=res.t_rural,
        n_scenes=search.n_scenes, sparse=search.sparse,
        resolution=cfg.resolution, epsg=geom.epsg_utm, area_km2=geom.area_km2,
        seconds=secs,
        mountain=mountain, rural_dropped_pct=dropped_pct, ring_basis=ring_basis,
        result=res, geom=geom, cfg=cfg,
    )


def _slug(name: str) -> str:
    """Nome file pulito dalla città: 'Reggio Emilia, Italy' -> 'reggio_emilia'."""
    return name.split(",")[0].strip().lower().replace(" ", "_")


def save(city_uhi: CityUHI, out_dir: str, make_map: bool = True) -> dict:
    """Scrive raster di anomalia (.tif), metadati (.json) e mappa (.html)."""
    os.makedirs(out_dir, exist_ok=True)
    slug = _slug(city_uhi.name)
    paths = {}

    tif = os.path.join(out_dir, f"{slug}_anomaly.tif")
    city_uhi.result.save_anomaly(tif)
    paths["tif"] = tif

    meta = os.path.join(out_dir, f"{slug}.json")
    with open(meta, "w", encoding="utf-8") as f:
        json.dump(city_uhi.to_dict(), f, indent=2, ensure_ascii=False)
    paths["json"] = meta

    if make_map:
        from viz import anomaly_map
        html = os.path.join(out_dir, f"{slug}.html")
        anomaly_map(city_uhi.result, city_uhi.geom, html, cfg=city_uhi.cfg)
        paths["html"] = html

    return paths


if __name__ == "__main__":
    cfg = DEFAULT.at_resolution(100)          # anteprima veloce
    city = run("Milano, Italy", cfg)
    paths = save(city, out_dir="output")
    print("salvato:", paths)
