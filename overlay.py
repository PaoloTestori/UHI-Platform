"""
overlay.py — preparazione dei dati della mappa (la parte "dato", non "vista").

prepare_overlay(result, geom) fa tutto ciò che serve per disegnare l'anomalia,
SENZA scegliere COME disegnarla:
  - ritaglia all'AOI (comune + anello)
  - riproietta a EPSG:4326 (gradi, per Leaflet) con NaN trasparenti
  - costruisce l'immagine RGBA, i bounds, il centro
  - costruisce la griglia "congelata" per i popup e i colori della legenda

Questo modulo è il cuore condiviso: sia la mappa folium (viz.py) sia l'export
per il frontend (web_export.py) partono da qui. È la separazione dato/vista:
il dato si prepara una volta sola, la vista lo consuma come vuole.
"""
from __future__ import annotations
from dataclasses import dataclass

import numpy as np
import matplotlib
from rasterio.features import geometry_mask

from config import UHIConfig, DEFAULT
from geometry import CityGeometry
from suhii import SUHIIResult


@dataclass
class Overlay:
    rgba: np.ndarray          # MxNx4, NaN -> trasparente
    bounds: list              # [[sud, ovest], [nord, est]] (formato Leaflet)
    center: list              # [lat, lon]
    grid: dict                # popup: {bounds:[s,w,n,e], anom:[[...]], lst:[[...]]}
    vlim: float               # scala colore simmetrica ±vlim
    cmap_name: str
    legend_colors: list       # stop di colore (hex) per la legenda


def prepare_overlay(
    result: SUHIIResult,
    geom: CityGeometry,
    cfg: UHIConfig = DEFAULT,
    vlim: float = 15.0,
    cmap_name: str = "RdBu_r",
    popup_step: int = 3,
) -> Overlay:
    # ritaglio all'AOI (comune + anello): fuori diventa trasparente
    lst_utm = result.lst.rio.write_crs(geom.epsg_utm)
    aoi_geoms = list(geom.city_utm.geometry) + list(geom.ring_utm.geometry)
    inside = geometry_mask(
        aoi_geoms,
        out_shape=(lst_utm.rio.height, lst_utm.rio.width),
        transform=lst_utm.rio.transform(),
        invert=True,
    )
    lst_utm = lst_utm.where(inside)

    # riproiezione a gradi (Leaflet), NaN trasparenti fuori dal quadrilatero UTM
    lst_4326 = (lst_utm
                .rio.write_nodata(np.nan)
                .rio.reproject("EPSG:4326", nodata=np.nan))
    anom_4326 = lst_4326 - result.t_rural

    west, south, east, north = anom_4326.rio.bounds()
    bounds = [[south, west], [north, east]]
    center = [(south + north) / 2, (west + east) / 2]

    # immagine RGBA
    a = anom_4326.values
    l = lst_4326.values
    cmap = matplotlib.colormaps[cmap_name]
    norm = matplotlib.colors.Normalize(vmin=-vlim, vmax=vlim)
    rgba = cmap(norm(a))
    rgba[np.isnan(a)] = [0, 0, 0, 0]

    # griglia 'congelata' per il popup (sottocampionata)
    sub_a = a[::popup_step, ::popup_step]
    sub_l = l[::popup_step, ::popup_step]
    grid = {
        "bounds": [south, west, north, east],
        "anom": np.where(np.isnan(sub_a), None, np.round(sub_a, 1)).tolist(),
        "lst": np.where(np.isnan(sub_l), None, np.round(sub_l, 1)).tolist(),
    }

    legend_colors = [matplotlib.colors.rgb2hex(cmap(i / 8)) for i in range(9)]

    return Overlay(rgba=rgba, bounds=bounds, center=center, grid=grid,
                   vlim=vlim, cmap_name=cmap_name, legend_colors=legend_colors)
