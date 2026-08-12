"""
landcover.py — maschere urbano/rurale + filtro altimetrico.

build_masks(lst, geom) restituisce due maschere booleane allineate alla griglia
della LST:
  - urban : WorldCover costruito (classe 50) DENTRO il comune
  - rural : WorldCover vegetato (classi 10/30/40) NELL'anello, con quota compatibile

Il filtro altimetrico (DEM Copernicus, sempre attivo) scarta i pixel rurali la cui
quota differisce dalla media urbana oltre `cfg.elev_tolerance_m`. Senza, una città
di valle userebbe come riferimento una campagna in quota — più fredda per geografia,
non per assenza di isola di calore — gonfiando la SUHII.
"""
from __future__ import annotations

import numpy as np
import xarray as xr
import rioxarray  # noqa: F401  (registra l'accessore .rio)
import odc.stac
from rasterio.enums import Resampling
from rasterio.features import geometry_mask

from config import UHIConfig, DEFAULT
from geometry import CityGeometry
import data_access


# --------------------------------------------------------------------------- #
# caricamento asset (WorldCover, DEM) allineati alla griglia LST
# --------------------------------------------------------------------------- #
from pathlib import Path

CACHE_ASSET = Path("cache/worldcover")


def _use_cache(items, band, cache_dir: Path = CACHE_ASSET):
    """Sostituisce l'href firmato col file locale, dove c'e'.

    I tasselli WorldCover/DEM non cambiano mai: riscaricarli a ogni run e'
    inutile, lento e — su connessione instabile — il punto di rottura piu'
    probabile (un tassello da 100 MB in una sola connessione). Il nome file
    e' il basename dell'href senza query string, come nello script di
    download. Gli item vengono clonati: non tocco quelli del chiamante.
    """
    fuori = []
    for it in items:
        it = it.clone()
        a = it.assets.get(band)
        if a is not None:
            f = cache_dir / a.href.split("/")[-1].split("?")[0]
            if f.exists():
                # pystac risolve un href senza schema contro il self link
                # dell'item (l'API STAC), trasformando /Users/... in
                # https://planetarycomputer.../Users/... . Stacco l'item
                # dalla sua radice: senza self href, l'asset resta com'e'.
                it.set_self_href(None)
                it.set_root(None)
                a.href = str(f.resolve())
        fuori.append(it)
    return fuori


def _load_matched(items, band, like, epsg, resampling) -> xr.DataArray:
    """Carica un asset e lo allinea pixel-a-pixel alla griglia di `like`."""
    ds = odc.stac.load(_use_cache(items, band), bands=[band], crs=epsg,
                       resolution=like.rio.resolution()[0], chunks={})
    da = ds[band]
    if "time" in da.dims:            # WorldCover/DEM: un'unica epoca, collasso il tempo
        da = da.max(dim="time")
    da = da.rio.write_crs(epsg)
    da = da.rio.write_transform(da.rio.transform(recalc=True))  # esplicita: niente warning
    return da.rio.reproject_match(like, resampling=resampling)


def _poly_mask(gdf_utm, like: xr.DataArray) -> xr.DataArray:
    """Maschera booleana 'dentro il poligono' sulla griglia di `like`."""
    mask = geometry_mask(
        list(gdf_utm.geometry),
        out_shape=(like.rio.height, like.rio.width),
        transform=like.rio.transform(),
        invert=True,                 # True = dentro
    )
    return xr.DataArray(mask, coords=like.coords, dims=like.dims)


# --------------------------------------------------------------------------- #
# maschere urbano/rurale
# --------------------------------------------------------------------------- #
def build_masks(
    lst: xr.DataArray,
    geom: CityGeometry,
    cfg: UHIConfig = DEFAULT,
) -> tuple[xr.DataArray, xr.DataArray]:
    """Costruisce (urban, rural) allineate alla LST, con filtro altimetrico."""
    lst = lst.rio.write_crs(geom.epsg_utm)
    lst = lst.rio.write_transform(lst.rio.transform(recalc=True))  # griglia esplicita

    # 1. WorldCover -> griglia LST (nearest: categorico)
    wc_items = data_access.search_worldcover(geom, cfg)
    wc = _load_matched(wc_items, "map", lst, geom.epsg_utm, Resampling.nearest)

    # 2. dentro il comune / dentro l'anello
    in_comune = _poly_mask(geom.city_utm, lst)
    in_anello = _poly_mask(geom.ring_utm, lst)

    # 3. maschere di base
    urban = (wc == cfg.built_class) & in_comune
    rural = wc.isin(cfg.rural_classes) & in_anello

    # 4. filtro altimetrico (DEM Copernicus, bilinear: continuo)
    dem_items = data_access.search_dem(geom, cfg)
    dem = _load_matched(dem_items, "data", lst, geom.epsg_utm, Resampling.bilinear)

    quota_urbana = float(dem.where(urban).mean())
    entro_quota = np.abs(dem - quota_urbana) <= cfg.elev_tolerance_m

    # --- diagnostica del filtro: quanto lavoro fa davvero? -----------------
    rurali_prima = int(rural.sum())
    rural = rural & entro_quota
    rurali_dopo = int(rural.sum())
    scartati = rurali_prima - rurali_dopo
    quota_std_anello = float(dem.where(in_anello).std())   # dispersione quote nell'anello

    # --- flag 'montano': l'anello è orograficamente dominato? --------------
    # Due segnali indipendenti, in OR — più robusti di ciascuno da solo:
    #   1) il filtro scarta quasi tutto (%tolti alto): non esiste campagna a
    #      quota compatibile. L'Aquila: 87% scartati.
    #   2) le quote nell'anello sono molto disperse (std alta): l'anello è
    #      montuoso in partenza. L'Aquila: 408 m.
    # Spesso coincidono, ma l'OR cattura anche i casi in cui solo uno scatta.
    # Sui dati reali: Bergamo (24% tolti, std 156) NON scatta → SUHII valida;
    #                 L'Aquila (87% tolti, std 408) scatta su entrambi → flag.
    # Soglie in config, con default difendibili se assenti.
    pct_scartati = 100.0 * scartati / max(rurali_prima, 1)
    soglia_std = getattr(cfg, "mountain_elev_std_m", 250.0)
    soglia_drop = getattr(cfg, "mountain_drop_pct", 70.0)
    montano = (quota_std_anello > soglia_std) or (pct_scartati > soglia_drop)

    urban.name, rural.name = "urban_mask", "rural_mask"
    for m in (urban, rural):
        m.attrs.update(
            epsg=geom.epsg_utm,
            urban_elev_m=round(quota_urbana, 1),
            rural_before_filter=rurali_prima,
            rural_after_filter=rurali_dopo,
            rural_dropped=scartati,
            rural_dropped_pct=round(pct_scartati, 1),
            ring_elev_std_m=round(quota_std_anello, 1),
            mountain=bool(montano),
        )
    return urban, rural


if __name__ == "__main__":
    from geometry import resolve_city
    from data_access import search_landsat
    from lst import lst_composite

    # Milano = caso sano; le altre tre = i casi enormi delle mappe.
    citta = ["Milano, Italy", "Modena, Italy", "Bergamo, Italy", "L'Aquila, Italy"]
    print(f"{'città':16} {'q.urb':>6} {'std':>6} {'rur.prima':>9} "
          f"{'rur.dopo':>8} {'scartati':>8} {'%tolti':>6}  SUHII")
    print("-" * 78)
    for nome in citta:
        try:
            geom = resolve_city(nome, DEFAULT)
            lst = lst_composite(search_landsat(geom, DEFAULT), geom, DEFAULT).compute()
            u, r = build_masks(lst, geom, DEFAULT)
            a = r.attrs
            pct = 100 * a["rural_dropped"] / max(a["rural_before_filter"], 1)
            suhii = float(lst.where(u).mean()) - float(lst.where(r).mean())
            print(f"{nome.split(',')[0]:16} {a['urban_elev_m']:6.0f} "
                  f"{a['ring_elev_std_m']:6.0f} {a['rural_before_filter']:9d} "
                  f"{a['rural_after_filter']:8d} {a['rural_dropped']:8d} "
                  f"{pct:5.0f}% {suhii:+6.1f}")
        except Exception as e:
            print(f"{nome.split(',')[0]:16} FALLITA: {e}")

    print("\nLettura:")
    print("  %tolti alto (>50%) = il filtro sta già scartando la montagna: il")
    print("     numero SUHII è più difeso di quanto la mappa faccia temere.")
    print("  std alto (>~250 m) = anello orograficamente dominato: candidata al")
    print("     flag 'montano' (la SUHII lì non è ben definita).")
