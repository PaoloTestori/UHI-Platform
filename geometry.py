"""
geometry.py — dal nome di una città alla sua geometria.

resolve_city("Roma, Italy") restituisce tutto ciò che serve alla pipeline:
  - il poligono del comune (AOI), in EPSG:4326 e in UTM
  - il CRS UTM corretto per quella città (calcolato, non hardcoded)
  - l'anello rurale (buffer - città), scalato sulla dimensione della città
  - la bounding box (per le query STAC)

Nessun riferimento a Milano: la città è un parametro.
"""
from __future__ import annotations
import math
from dataclasses import dataclass

import geopandas as gpd
import osmnx as ox

from config import UHIConfig, DEFAULT


def utm_epsg(lon: float, lat: float) -> int:
    """Codice EPSG della zona UTM che contiene (lon, lat)."""
    zona = int((lon + 180) / 6) + 1
    return (32600 if lat >= 0 else 32700) + zona


def _ring_buffer_m(raggio_eff_m: float, cfg: UHIConfig) -> float:
    """Ampiezza dell'anello rurale, scalata su un raggio equivalente (in metri),
    con i consueti tetto/pavimento. Il raggio può venire dall'area comunale
    (vecchio comportamento) o dall'impronta edificata (Passo 2)."""
    return max(cfg.ring_min_m, min(cfg.ring_max_m, cfg.ring_factor * raggio_eff_m))


def _built_radius_m(city_utm, epsg: int, cfg: UHIConfig) -> float | None:
    """Raggio equivalente dell'AREA EDIFICATA nel comune, in metri.

    Perché non l'area comunale: i confini amministrativi non c'entrano con
    l'impronta urbana. L'Aquila ha un comune enorme (anello gigante), Bergamo
    minuscolo (anello che poi sbatte in montagna). Il costruito riflette quanto
    è grande la CITTÀ, che è ciò su cui l'anello dovrebbe scalare.

    Fa una ricerca STAC WorldCover autonoma sulla sola bbox del comune: non
    riusa search_worldcover (che lavora su comune+anello e vuole una
    CityGeometry completa, non ancora disponibile a questo punto del flusso).

    Ritorna None se non stimabile (rete assente, nessun tile): il chiamante
    ricade sull'area comunale, così il refactoring non rompe nulla.
    """
    try:
        import planetary_computer
        import pystac_client
        import odc.stac
        import rioxarray  # noqa: F401  registra l'accessore .rio (clip, reproject, resolution)

        bbox4326 = tuple(city_utm.to_crs(4326).total_bounds)  # (minx,miny,maxx,maxy)
        cat = pystac_client.Client.open(
            "https://planetarycomputer.microsoft.com/api/stac/v1",
            modifier=planetary_computer.sign_inplace,
        )
        items = list(cat.search(collections=["esa-worldcover"],
                                bbox=bbox4326).items())
        if not items:
            return None

        ds = odc.stac.load(items, bands=["map"], bbox=bbox4326,
                           crs=f"EPSG:{epsg}", resolution=100, chunks={})
        wc = ds["map"]
        if "time" in wc.dims:                    # più epoche: la più recente
            wc = wc.isel(time=-1)
        wc = wc.rio.write_crs(epsg).rio.clip(city_utm.geometry, drop=True)

        px = float(abs(wc.rio.resolution()[0]))
        n_built = int((wc == cfg.built_class).sum())
        area_built_m2 = n_built * px * px
        if area_built_m2 <= 0:
            return None
        return math.sqrt(area_built_m2 / math.pi)
    except Exception as e:
        print(f"  [built_radius] {type(e).__name__}: {e}")
        return None


@dataclass
class CityGeometry:
    name: str
    epsg_utm: int
    bbox: list[float]                 # [ovest, sud, est, nord] in EPSG:4326
    city_4326: gpd.GeoDataFrame       # comune, gradi
    city_utm: gpd.GeoDataFrame        # comune, metri
    ring_utm: gpd.GeoDataFrame        # anello rurale, metri
    area_km2: float
    ring_buffer_m: float
    built_radius_m: float | None      # raggio dell'impronta edificata (None se non stimato)
    ring_basis: str                   # "built" o "area": su cosa è scalato l'anello


def _geocode_comune(name: str) -> gpd.GeoDataFrame:
    """Geocodifica al livello COMUNALE.

    Problema: `geocode_to_gdf("Modena, Italy")` con una stringa libera lascia
    scegliere a Nominatim, che davanti a un nome che è sia comune sia provincia
    prende l'entità di rango più alto — la PROVINCIA. Così Modena tornava a
    2687 km² (la provincia) invece di ~183 (il comune), gonfiando l'anello.

    Soluzione: query STRUTTURATA {"city": ...}, che vincola la ricerca a
    un'entità di tipo città/comune. Se anche così l'area risulta troppo grande
    per un comune (rete di sicurezza), si annota — è un caso da guardare a mano.
    """
    citta = name.split(",")[0].strip()

    # query strutturata: forza il livello città, non la provincia
    try:
        gdf = ox.geocoder.geocode_to_gdf({"city": citta, "country": "Italy"})
    except Exception:
        gdf = ox.geocoder.geocode_to_gdf(name)   # fallback alla stringa libera

    if gdf.empty:
        raise ValueError(f"Città non trovata: {name!r}")

    # rete di sicurezza: un comune italiano oltre ~600 km² è quasi sempre
    # un errore di livello (provincia presa per comune). Roma (1285) è la vera
    # eccezione, quindi la soglia è alta e serve solo da spia, non da blocco.
    area_km2 = float(gdf.to_crs(gdf.estimate_utm_crs()).geometry.area.iloc[0]) / 1e6
    if area_km2 > 600 and citta.lower() != "roma":
        print(f"  [geocode] '{citta}': area {area_km2:.0f} km² sospetta "
              f"(provincia?). Verifica il poligono.")
    return gdf


def resolve_city(name: str, cfg: UHIConfig = DEFAULT) -> CityGeometry:
    """Geocodifica la città e deriva AOI, proiezione, anello e bbox."""
    # 1. AOI dal geocoder OSM, vincolato al livello comunale
    city_4326 = _geocode_comune(name)

    # 2. CRS UTM dal centroide (in 4326, solo per scegliere il fuso)
    c = city_4326.geometry.iloc[0].centroid
    epsg = utm_epsg(c.x, c.y)

    # 3. riproietto in metri e calcolo l'anello scalato
    city_utm = city_4326.to_crs(epsg)
    area_km2 = float(city_utm.geometry.area.iloc[0]) / 1e6

    # raggio dell'anello: prima si prova sull'impronta EDIFICATA (Passo 2);
    # se non stimabile, si ricade sul raggio dell'area comunale (comportamento
    # storico), così nessuna città smette di funzionare.
    raggio_built = _built_radius_m(city_utm, epsg, cfg)
    raggio_area = math.sqrt(area_km2 * 1e6 / math.pi)
    raggio_eff = raggio_built if raggio_built is not None else raggio_area
    buf = _ring_buffer_m(raggio_eff, cfg)

    city_geom = city_utm.geometry.union_all()
    ring_geom = city_geom.buffer(buf).difference(city_geom)
    ring_utm = gpd.GeoDataFrame(geometry=[ring_geom], crs=epsg)

    # 4. bbox in 4326 per le query STAC
    minx, miny, maxx, maxy = city_4326.total_bounds
    bbox = [float(minx), float(miny), float(maxx), float(maxy)]

    return CityGeometry(
        name=name, epsg_utm=epsg, bbox=bbox,
        city_4326=city_4326, city_utm=city_utm, ring_utm=ring_utm,
        area_km2=area_km2, ring_buffer_m=buf,
        built_radius_m=raggio_built,
        ring_basis="built" if raggio_built is not None else "area",
    )


if __name__ == "__main__":
    # prova rapida: confronta anello da COSTRUITO vs da AREA sulle città-problema.
    # La colonna 'da area' è quanto sarebbe stato l'anello col vecchio metodo.
    prova = ["Milano, Italy", "Roma, Italy", "Modena, Italy",
             "Bergamo, Italy", "L'Aquila, Italy"]
    print(f"{'città':16} {'area km2':>8} {'r.built':>8} {'r.area':>7} "
          f"{'anello':>7} {'base':>6}")
    print("-" * 62)
    for nome in prova:
        g = resolve_city(nome)
        r_built = f"{g.built_radius_m/1000:6.1f}" if g.built_radius_m else "   n/d"
        r_area = math.sqrt(g.area_km2 * 1e6 / math.pi) / 1000
        print(f"{g.name.split(',')[0]:16} {g.area_km2:8.0f} {r_built} "
              f"{r_area:6.1f}k {g.ring_buffer_m/1000:6.1f}k {g.ring_basis:>6}")
