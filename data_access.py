"""
data_access.py — accesso ai dati (ricerca), parametrizzato sulla città.

Due responsabilità, entrambe di sola RICERCA (niente calcolo pesante qui):
  - search_landsat  : trova le scene Landsat C2L2 su comune+anello, filtrate per
                      nuvole/piattaforma/estate; conta le scene (controllo dati radi)
  - search_worldcover: trova il mosaico WorldCover che copre l'area

Il composito mediano (mascheramento QA + mediana temporale) NON sta qui: è
rimandato a lst.py. Così, dopo la ricerca, si può sapere quante scene ci sono
prima di scaricare gigabyte — cruciale per le città a dati radi.
"""
from __future__ import annotations
from dataclasses import dataclass

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import planetary_computer
from pystac_client import Client
from pystac_client.stac_api_io import StacApiIO
import pystac

from config import UHIConfig, DEFAULT
from geometry import CityGeometry


# --------------------------------------------------------------------------- #
# client STAC indurito (retry su errori transitori di rete/API)
# --------------------------------------------------------------------------- #
def _stac_client(cfg: UHIConfig = DEFAULT) -> Client:
    retry = Retry(
        total=cfg.stac_retries,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET", "POST"]),
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))

    stac_io = StacApiIO(timeout=cfg.stac_timeout)
    stac_io.session = session  # sessione con retry

    return Client.open(
        cfg.stac_url,
        modifier=planetary_computer.sign_inplace,  # firma gli asset automaticamente
        stac_io=stac_io,
    )


def _search_bbox(geom: CityGeometry) -> list[float]:
    """bbox di ricerca = comune + anello (i bounds dell'anello lo contengono)."""
    minx, miny, maxx, maxy = geom.ring_utm.to_crs(4326).total_bounds
    return [float(minx), float(miny), float(maxx), float(maxy)]


# --------------------------------------------------------------------------- #
# Landsat
# --------------------------------------------------------------------------- #
@dataclass
class LandsatSearch:
    items: list[pystac.Item]     # scene estive, già filtrate e firmate
    n_scenes: int
    sparse: bool                 # True se n_scenes < cfg.min_scenes (dati radi)
    bbox: list[float]            # bbox di ricerca usata (comune+anello)


def search_landsat(geom: CityGeometry, cfg: UHIConfig = DEFAULT) -> LandsatSearch:
    """
    Cerca le scene Landsat 8/9 (C2L2) su comune+anello, sotto soglia nuvole,
    negli anni di config, poi filtra localmente ai mesi estivi.
    Ritorna l'elenco + il conteggio + il flag 'dati radi'.
    """
    client = _stac_client(cfg)
    bbox = _search_bbox(geom)

    search = client.search(
        collections=[cfg.landsat_collection],
        bbox=bbox,
        datetime=f"{cfg.start_year}-01-01/{cfg.end_year}-12-31",
        query={
            "eo:cloud_cover": {"lt": cfg.max_cloud},
            "platform": {"in": list(cfg.platforms)},
        },
    )
    items = list(search.items())

    # filtro estivo LOCALE: "estate su più anni" non si esprime bene come
    # intervallo datetime STAC; la ricerca restituisce solo metadati, è a costo
    # trascurabile scartare i mesi non estivi qui.
    summer = [it for it in items if it.datetime.month in cfg.summer_months]
    summer.sort(key=lambda it: it.datetime)

    n = len(summer)
    return LandsatSearch(items=summer, n_scenes=n, sparse=n < cfg.min_scenes, bbox=bbox)


# --------------------------------------------------------------------------- #
# WorldCover
# --------------------------------------------------------------------------- #
def search_worldcover(geom: CityGeometry, cfg: UHIConfig = DEFAULT) -> list[pystac.Item]:
    """
    Cerca i tasselli WorldCover che coprono comune+anello, per l'anno richiesto.
    Il mosaico + reproject_match sulla griglia LST avviene in landcover.py.
    """
    client = _stac_client(cfg)
    bbox = _search_bbox(geom)

    search = client.search(collections=[cfg.worldcover_collection], bbox=bbox)
    items = list(search.items())

    # WorldCover ha più mappe (2020 v100, 2021 v200): tengo l'anno richiesto
    year = int(cfg.worldcover_year)
    same_year = [it for it in items if it.datetime and it.datetime.year == year]
    return same_year or items  # fallback: se il filtro anno svuota, tieni tutto


# --------------------------------------------------------------------------- #
# DEM (Copernicus GLO-30) — per il filtro altimetrico in landcover.py
# --------------------------------------------------------------------------- #
def search_dem(geom: CityGeometry, cfg: UHIConfig = DEFAULT) -> list[pystac.Item]:
    """Cerca i tasselli del DEM Copernicus che coprono comune+anello."""
    client = _stac_client(cfg)
    bbox = _search_bbox(geom)
    search = client.search(collections=[cfg.dem_collection], bbox=bbox)
    return list(search.items())


if __name__ == "__main__":
    from geometry import resolve_city

    geom = resolve_city("Milano, Italy", DEFAULT)
    ls = search_landsat(geom, DEFAULT)
    wc = search_worldcover(geom, DEFAULT)

    print(f"Landsat: {ls.n_scenes} scene estive {DEFAULT.start_year}-{DEFAULT.end_year}"
          f"  dati radi={ls.sparse}")
    print(f"  bbox ricerca: {[round(v, 3) for v in ls.bbox]}")
    if ls.items:
        print(f"  prima: {ls.items[0].datetime.date()}  ultima: {ls.items[-1].datetime.date()}")
    print(f"WorldCover: {len(wc)} tasselli anno {DEFAULT.worldcover_year}")
