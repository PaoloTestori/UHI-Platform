"""
suhii.py — il calcolo finale della Surface Urban Heat Island Intensity.

compute_suhii(lst, urban, rural) chiude la catena scientifica:
  - SUHII   = media(LST urbano) − media(LST rurale)   [il numero]
  - anomaly = LST − media(LST rurale)                 [il raster da mappare]

Il lavoro pesante è già stato fatto (composito in lst.py, maschere in
landcover.py): qui si formalizza il confronto e si impacchetta il risultato.
"""
from __future__ import annotations
from dataclasses import dataclass

import xarray as xr

from config import UHIConfig, DEFAULT


@dataclass
class SUHIIResult:
    suhii: float             # °C, intensità dell'isola di calore superficiale
    t_urban: float           # °C, LST media urbana
    t_rural: float           # °C, LST media rurale (riferimento)
    n_urban: int             # pixel urbani
    n_rural: int             # pixel rurali (dopo filtro altimetrico)
    anomaly: xr.DataArray    # LST − media rurale, sulla griglia della città
    lst: xr.DataArray        # composito LST grezzo (per riferimento/mappa)

    def save_anomaly(self, path: str) -> None:
        """Scrive il raster di anomalia come GeoTIFF (per la mappa)."""
        self.anomaly.rio.to_raster(path)


def compute_suhii(
    lst: xr.DataArray,
    urban: xr.DataArray,
    rural: xr.DataArray,
    cfg: UHIConfig = DEFAULT,
) -> SUHIIResult:
    """Calcola SUHII, medie urbane/rurali e raster di anomalia."""
    t_urban = float(lst.where(urban).mean())   # .where + mean ignora i NaN
    t_rural = float(lst.where(rural).mean())

    anomaly = lst - t_rural                     # città positiva, campagna ~0
    anomaly.name = "suhii_anomaly"
    anomaly.attrs.update(
        units="°C",
        long_name="SUHII anomaly (LST − rural mean)",
        t_rural=round(t_rural, 2),
    )

    return SUHIIResult(
        suhii=t_urban - t_rural,
        t_urban=t_urban,
        t_rural=t_rural,
        n_urban=int(urban.sum()),
        n_rural=int(rural.sum()),
        anomaly=anomaly,
        lst=lst,
    )


if __name__ == "__main__":
    from geometry import resolve_city
    from data_access import search_landsat
    from lst import lst_composite
    from landcover import build_masks

    geom = resolve_city("Milano, Italy", DEFAULT)
    lst = lst_composite(search_landsat(geom, DEFAULT), geom, DEFAULT).compute()
    urban, rural = build_masks(lst, geom, DEFAULT)
    res = compute_suhii(lst, urban, rural, DEFAULT)

    print(f"SUHII    : {res.suhii:+.2f} °C")
    print(f"  urbana : {res.t_urban:.2f} °C  ({res.n_urban} px)")
    print(f"  rurale : {res.t_rural:.2f} °C  ({res.n_rural} px)")
