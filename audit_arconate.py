"""
audit_arconate.py — Arconate si e' asciugata?
Test incrociato su DUE strumenti indipendenti: NDVI (quanta vegetazione verde)
e LST (temperatura superficiale), su due finestre a dieci anni di distanza.

Firma attesa dell'asciugamento: NDVI in CALO + LST in AUMENTO, piu' marcati su
Arconate che sulle altre rurali. Il confronto con le altre tre e' cio' che rende
il risultato interpretabile: se si muovono tutte, e' clima regionale.
"""
import numpy as np
import pandas as pd
import odc.stac
from pyproj import Transformer

from config import DEFAULT as cfg
from data_access import _stac_client

STAZIONI = ["Arconate", "Lacchiarella v.Molise",
            "Rodano v.Turati", "San Colombano al Lambro"]
RAGGIO_M = 400                      # area sorgente attorno alla stazione
FINESTRE = {"2013-2016": (2013, 2016), "2022-2025": (2022, 2025)}
EPSG_UTM = 32632                    # Milano, fuso 32N

# riflettanza superficiale C2L2: scala e offset USGS (diversi dal termico)
SR_SCALE, SR_OFFSET = 0.0000275, -0.2

# --- coordinate stazioni dal file giornaliero (ha lng/lat) ----------------
gg = pd.read_csv("arpa_milano_giornaliero.csv")
coord = (gg.groupby("nomestazione")[["lng", "lat"]].first()
           .loc[[s for s in STAZIONI if s in set(gg.nomestazione)]])
print("stazioni trovate:", list(coord.index), "\n")

tr = Transformer.from_crs("EPSG:4326", f"EPSG:{EPSG_UTM}", always_xy=True)
client = _stac_client(cfg)

pad = 0.02      # ~2 km di margine attorno alle stazioni per la ricerca
bbox_tutte = [coord.lng.min() - pad, coord.lat.min() - pad,
              coord.lng.max() + pad, coord.lat.max() + pad]

risultati = {}
for etichetta, (a1, a2) in FINESTRE.items():
    search = client.search(
        collections=[cfg.landsat_collection],
        bbox=bbox_tutte,
        datetime=f"{a1}-01-01/{a2}-12-31",
        query={"eo:cloud_cover": {"lt": cfg.max_cloud},
               "platform": {"in": list(cfg.platforms)}},
    )
    items = [it for it in search.items() if it.datetime.month in cfg.summer_months]
    print(f"{etichetta}: {len(items)} scene estive")

    for nome, r in coord.iterrows():
        sx, sy = tr.transform(float(r.lng), float(r.lat))
        # finestra piccola attorno alla stazione: pochi pixel da scaricare
        d = 0.012
        bbox_st = [r.lng - d, r.lat - d, r.lng + d, r.lat + d]

        ds = odc.stac.load(
            items, bands=["red", "nir08", cfg.thermal_band, cfg.qa_band],
            bbox=bbox_st, crs=f"EPSG:{EPSG_UTM}", resolution=cfg.resolution,
            groupby="solar_day", chunks={}, fail_on_error=False,
        )
        qa = ds[cfg.qa_band].astype("uint16")
        buono = (qa & cfg.qa_bad_bits) == 0

        red = (ds["red"].where(buono & (ds["red"] > 0)) * SR_SCALE + SR_OFFSET)
        nir = (ds["nir08"].where(buono & (ds["nir08"] > 0)) * SR_SCALE + SR_OFFSET)
        ndvi = ((nir - red) / (nir + red)).median(dim="time", skipna=True)

        dn = ds[cfg.thermal_band].where(buono & (ds[cfg.thermal_band] > 0))
        lst = (dn * cfg.st_scale + cfg.st_offset - 273.15).median(dim="time", skipna=True)

        # cerchio di RAGGIO_M attorno alla stazione
        xx, yy = np.meshgrid(ndvi.x.values, ndvi.y.values)
        dentro = ((xx - sx) ** 2 + (yy - sy) ** 2) <= RAGGIO_M ** 2

        risultati[(nome, etichetta)] = (
            float(np.nanmean(np.where(dentro, ndvi.values, np.nan))),
            float(np.nanmean(np.where(dentro, lst.values, np.nan))),
        )

# --- confronto -------------------------------------------------------------
e1, e2 = list(FINESTRE)
print(f"\n\nNDVI e LST estivi nell'intorno di {RAGGIO_M} m\n")
print(f"{'stazione':<26} {'NDVI ' + e1:>12} {'NDVI ' + e2:>12} {'Δ':>8}"
      f" | {'LST ' + e1:>11} {'LST ' + e2:>11} {'Δ':>8}")
print("-" * 100)
for nome in coord.index:
    n1, l1 = risultati[(nome, e1)]
    n2, l2 = risultati[(nome, e2)]
    print(f"{nome[:26]:<26} {n1:>12.3f} {n2:>12.3f} {n2-n1:>+8.3f}"
          f" | {l1:>11.1f} {l2:>11.1f} {l2-l1:>+8.1f}")