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
from qc import maschera_pixel

# La banda termica della Collection 2 ha nomi diversi sui sensori:
#   lwir11  su Landsat 8/9 (OLI-TIRS)      lwir  su Landsat 4/5/7 (TM/ETM+)
# Scala/offset della ST e bit di QA_PIXEL sono invece gli stessi su tutta la
# Collection 2, quindi conversione e mascheratura restano identiche.
BANDA_TERMICA_ALT = "lwir"

# Opacita' atmosferica del Level-2, presente solo su L4/5/7. Quando vale fill
# (-9999) la correzione atmosferica NON e' stata eseguita e la Surface
# Temperature che ne esce e' priva di significato: e' il meccanismo per cui
# sei scene L5 avevano mediane fra -52 e -19 °C in piena estate.
BANDA_OPACITA = "atmos_opacity"
OPACITA_FILL = -9990          # valori <= fill: correzione non eseguita

# Bit 5 di QA_PIXEL = neve. Non e' fra i qa_bad_bits di config (30 = bit
# 1,2,3,4), ma d'estate in pianura la neve non esiste: quando CFMask la
# dichiara sta scambiando una nuvola (10-08-1984: 58% dell'AOI "neve").
# Metti False se un giorno la pipeline dovesse girare su compositi invernali
# o su citta' d'alta quota.
MASCHERA_NEVE_ESTIVA = True
BIT_NEVE = 5


def _banda_termica(item, cfg: UHIConfig) -> str:
    """Nome della banda termica per QUESTA scena.
    Si VERIFICA sugli asset dell'item invece di dedurlo dalla piattaforma:
    se domani cambia la nomenclatura, qui non si rompe niente."""
    if cfg.thermal_band in item.assets:
        return cfg.thermal_band
    if BANDA_TERMICA_ALT in item.assets:
        return BANDA_TERMICA_ALT
    raise ValueError(
        f"{item.id}: nessuna banda termica fra '{cfg.thermal_band}' e "
        f"'{BANDA_TERMICA_ALT}'. Asset disponibili: {sorted(item.assets)}")


def _carica_gruppo(items, banda, search, geom, cfg) -> xr.DataArray:
    """Carica e maschera UN gruppo di scene che condividono il nome-banda."""
    # l'opacita' si chiede solo se TUTTE le scene del gruppo ce l'hanno
    # (e' un asset di L4/5/7: su L8/9 non esiste e non serve)
    extra = ([BANDA_OPACITA]
             if all(BANDA_OPACITA in it.assets for it in items) else [])
    ds = odc.stac.load(
        items,
        bands=[banda, cfg.qa_band] + extra,
        bbox=search.bbox,               # comune + anello (lon/lat)
        crs=geom.epsg_utm,              # proiezione della città (calcolata)
        resolution=cfg.resolution,
        groupby="solar_day",
        chunks={"x": 2048, "y": 2048},
        fail_on_error=False,            # una scena difettosa -> NaN, non aborto
    )
    dn = ds[banda]
    qa = ds[cfg.qa_band].astype("uint16")

    # maschera QA: dilated cloud / cirrus / cloud / cloud shadow
    bad = (qa & cfg.qa_bad_bits) != 0
    if MASCHERA_NEVE_ESTIVA:
        bad = bad | (((qa >> BIT_NEVE) & 1) != 0)
    dn = dn.where(~bad)

    # correzione atmosferica non eseguita -> la ST non ha significato
    if extra:
        op = ds[BANDA_OPACITA]
        dn = dn.where(op.notnull() & (op > OPACITA_FILL))
    # fill (DN=0): non è nei bad_bits, lo tolgo qui col nodata della banda.
    # Copre anche le strisce SLC-off di Landsat 7 dopo il 2003.
    dn = dn.where(dn > 0)

    # DN -> Kelvin -> °C (scala/offset USGS Collection 2 Level-2)
    celsius = dn * cfg.st_scale + cfg.st_offset - 273.15
    # guardia di plausibilita' fisica: quando la mascheratura QA fallisce
    # (accade su alcune scene TM) qui arrivano cime di nubi a -25 °C. Vanno
    # tolte PRIMA di qualunque mediana — stessa regola dei sentinel ARPA.
    celsius = maschera_pixel(celsius)
    celsius.name = "lst_celsius"
    return celsius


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

    # Le scene si caricano a GRUPPI per nome-banda: una sola odc.stac.load su
    # item misti fallirebbe (chiedere 'lwir11' su una scena L5 non trova
    # l'asset). I gruppi finiscono sulla stessa identica griglia perché crs,
    # resolution e bbox sono espliciti, quindi si concatenano senza rischi.
    # groupby='solar_day' mosaica i tasselli WRS-2 dello stesso giorno (una città
    # può cadere su più tasselli, come Milano su 4).
    gruppi: dict[str, list] = {}
    for it in search.items:
        gruppi.setdefault(_banda_termica(it, cfg), []).append(it)

    pezzi = [_carica_gruppo(items, banda, search, geom, cfg)
             for banda, items in gruppi.items()]

    if len(pezzi) == 1:
        return pezzi[0]
    # Nota: il mosaico per solar_day avviene DENTRO ogni gruppo. Nei rari
    # giorni in cui due sensori diversi acquisiscono la stessa scena, restano
    # due istanti separati sull'asse time invece di essere mosaicati: per una
    # mediana temporale è ininfluente.
    celsius = xr.concat(pezzi, dim="time").sortby("time")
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
        platforms=",".join(sorted({str(it.properties.get("platform", "?"))
                                   for it in search.items})),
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
