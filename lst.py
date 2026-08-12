"""
lst.py — dal fascio di scene al composito di temperatura superficiale (LST).

lst_composite(search, geom) carica la banda termica delle scene trovate da
data_access, la converte in gradi Celsius (scala USGS C2L2), maschera nuvole e
ombre via QA_PIXEL, e ne fa la mediana temporale estiva sulla griglia UTM della
città. Restituisce un DataArray xarray (pigro/dask) con la LST in °C.

Qui avviene il calcolo pesante (download dei pixel + mediana): per questo la
ricerca è stata tenuta separata in data_access, così le città a dati radi si
scartano prima di arrivare fin qui.
"""
from __future__ import annotations
import os

# --- lettura COG efficiente da blob storage + retry sui download transitori ---
# GDAL_DISABLE_READDIR_ON_OPEN: niente elenco cartella a ogni apertura (grosso
#   risparmio per scena su Azure blob); MULTIPLEX/VSI_CACHE: meno round-trip HTTP.
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif,.TIF,.tiff")
os.environ.setdefault("GDAL_HTTP_MULTIPLEX", "YES")
os.environ.setdefault("VSI_CACHE", "TRUE")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "2")

import odc.stac
import xarray as xr

from config import UHIConfig, DEFAULT
from geometry import CityGeometry
from data_access import LandsatSearch


def lst_stack(
    search: LandsatSearch,
    geom: CityGeometry,
    cfg: UHIConfig = DEFAULT,
) -> xr.DataArray:
    """Cubo LST (°C) scena per scena, prima della riduzione temporale.

    Stesse maschere QA e stessa griglia del composito: la diagnostica per scena
    deve misurare lo stesso prodotto, non una sua reimplementazione.
    L'asse 'time' è il giorno solare (odc groupby), non l'ora di acquisizione.
    """
    if not search.items:
        raise ValueError("Nessuna scena Landsat: impossibile costruire la LST.")
    if search.sparse:
        # non blocco, ma segnalo: il composito sarà rumoroso
        print(f"[attenzione] solo {search.n_scenes} scene (< {cfg.min_scenes}): "
              f"composito LST potenzialmente rumoroso.")

    # carico banda termica + QA sulla griglia della città.
    # groupby='solar_day' mosaica i tasselli WRS-2 dello stesso giorno (una città
    # può cadere su più tasselli, come Milano su 4).
    ds = odc.stac.load(
        search.items,
        bands=[cfg.thermal_band, cfg.qa_band],
        bbox=search.bbox,               # comune + anello (lon/lat)
        crs=geom.epsg_utm,              # proiezione della città (calcolata)
        resolution=cfg.resolution,      # 30 m
        groupby="solar_day",
        chunks={"x": 2048, "y": 2048},  # chunk spaziali: dask scarica in parallelo
        fail_on_error=False,            # una scena difettosa -> NaN, non aborto totale
    )

    dn = ds[cfg.thermal_band]
    qa = ds[cfg.qa_band].astype("uint16")

    # maschera QA: dilated cloud / cirrus / cloud / cloud shadow
    bad = (qa & cfg.qa_bad_bits) != 0
    dn = dn.where(~bad)
    # fill (DN=0): non è nei bad_bits, lo tolgo qui col nodata della banda
    dn = dn.where(dn > 0)

    # DN -> Kelvin -> °C (scala/offset USGS Collection 2 Level-2)
    celsius = dn * cfg.st_scale + cfg.st_offset - 273.15

    celsius.name = "lst_celsius"
    return celsius


def lst_composite(
        search: LandsatSearch,
        geom: CityGeometry,
        cfg: UHIConfig = DEFAULT,
) -> xr.DataArray:
    """Composito mediano estivo di LST (°C) su comune+anello, griglia UTM città."""
    # composito estivo: mediana nel tempo (robusta a residui di nuvola)
    lst = lst_stack(search, geom, cfg).median(dim="time", skipna=True)
    lst.name = "lst_celsius"
    lst.attrs.update(
        units="°C",
        long_name="Land Surface Temperature (summer median)",
        epsg=geom.epsg_utm,
        n_scenes=search.n_scenes,
        years=f"{cfg.start_year}-{cfg.end_year}",
    )
    return lst


if __name__ == "__main__":
    from geometry import resolve_city
    from data_access import search_landsat

    geom = resolve_city("Milano, Italy", DEFAULT)
    search = search_landsat(geom, DEFAULT)
    lst = lst_composite(search, geom, DEFAULT).compute()   # forzo il calcolo

    finite = lst.notnull().sum().item()
    print(f"LST composito: {lst.shape}  EPSG:{lst.attrs['epsg']}  "
          f"({search.n_scenes} scene)")
    print(f"  pixel validi : {finite}")
    print(f"  min/med/max  : {float(lst.min()):.1f} / "
          f"{float(lst.median()):.1f} / {float(lst.max()):.1f} °C")
