"""
config.py — parametri centralizzati della pipeline UHI.

Un solo posto per tutte le costanti. Nessun riferimento a una città specifica:
la città entra come parametro a runtime (vedi geometry.resolve_city).
I default riproducono le scelte fatte per Milano, così il comportamento è
identico a prima quando applicato a Milano.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class UHIConfig:
    # --- finestra temporale -------------------------------------------------
    start_year: int = 2021
    end_year: int = 2026
    summer_months: tuple[int, ...] = (6, 7, 8)     # emisfero nord
    max_cloud: int = 20                            # % copertura nuvole per scena

    # --- Landsat Collection 2 Level-2 ---------------------------------------
    stac_url: str = "https://planetarycomputer.microsoft.com/api/stac/v1"
    landsat_collection: str = "landsat-c2-l2"
    platforms: tuple[str, ...] = ("landsat-8", "landsat-9")
    thermal_band: str = "lwir11"                   # alias di ST_B10
    qa_band: str = "qa_pixel"
    st_scale: float = 0.00341802                   # DN -> Kelvin (USGS C2L2)
    st_offset: float = 149.0
    # bit "cattivi" di QA_PIXEL: dilated cloud, cirrus, cloud, cloud shadow
    qa_bad_bits: int = (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4)
    resolution: int = 30                           # metri

    # --- WorldCover (copertura del suolo) -----------------------------------
    worldcover_collection: str = "esa-worldcover"
    worldcover_year: str = "2021"
    built_class: int = 50                          # costruito
    rural_classes: tuple[int, ...] = (10, 30, 40)  # alberi, prati, colture

    # --- anello rurale (scalato sulla dimensione della città) ---------------
    ring_factor: float = 1.7        # buffer = factor * raggio_equivalente
    ring_min_m: float = 5000.0
    ring_max_m: float = 20000.0

    # --- normalizzazione altimetrica (confondente quota) --------------------
    # scarta i pixel rurali che differiscono dalla quota media urbana
    # più di questa soglia (m): evita SUHII gonfiata in città di montagna/valle
    elev_tolerance_m: float = 150.0
    dem_collection: str = "cop-dem-glo-30"         # Copernicus DEM 30 m
    mountain_elev_std_m: float = 250.0   # std quote nell'anello oltre cui è montano
    mountain_drop_pct: float = 70.0

    # --- robustezza ---------------------------------------------------------
    min_scenes: int = 4             # sotto questo n. di scene: avvisa (dati radi)

    # --- rete (client STAC indurito) ----------------------------------------
    stac_timeout: int = 120
    stac_retries: int = 5

    def at_resolution(self, meters: int) -> "UHIConfig":
        """Copia della config a un'altra risoluzione (es. 100 m per anteprime veloci)."""
        from dataclasses import replace
        return replace(self, resolution=meters)


# istanza di default riutilizzabile
DEFAULT = UHIConfig()
