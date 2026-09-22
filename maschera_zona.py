"""
maschera_zona.py — aggiunge a storico/maschere.npz la maschera della ZONA
(comune + anello), per ritagliare gli overlay come la mappa SUHII.

PERCHE' NON BASTANO LE MASCHERE CHE CI SONO. In maschere.npz ci sono `urbano`
e `rurale`, che sono maschere di CLASSE: il rurale esclude il costruito, i
corpi d'acqua e i pixel fuori dal filtro altimetrico. Usare `urbano | rurale`
come ritaglio darebbe un groviera — tutta la conurbazione brianzola
diventerebbe buco. Serve la GEOMETRIA di comune + anello, la stessa che viz.py
usa per la mappa SUHII.

PERCHE' IL RETTANGOLO NON VA BENE. Non e' una scelta: e' il bounding box che
odc.stac.load usa per scaricare. Tutte le statistiche dichiarate (mediane,
SUHII, copertura, verdetto) sono calcolate su comune+anello, quindi mostrare
gli angoli significa far leggere come risultato dei pixel che non entrano in
nessun numero.

Costo: una chiamata di geocodifica per risolvere la citta'. Niente raster.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
from rasterio.features import geometry_mask
from rasterio.transform import Affine

from config import DEFAULT
from geometry import resolve_city

CITTA = "Milano, Italy"
FUORI = Path("storico")

meta = json.loads((FUORI / "griglia.json").read_text())
forma = tuple(meta["forma"])
tr = Affine(*meta["transform"])
cfg = DEFAULT.at_resolution(meta["risoluzione_m"])
geom = resolve_city(CITTA, cfg)

# stessa tecnica di viz.py: comune + anello, invert=True -> True dentro
zona = geometry_mask(list(geom.city_utm.geometry) + list(geom.ring_utm.geometry),
                     out_shape=forma, transform=tr, invert=True)

vecchie = dict(np.load(FUORI / "maschere.npz"))
dentro = int(zona.sum())
print(f"griglia {forma} · zona {dentro} pixel ({dentro / zona.size:.0%} del "
      f"rettangolo)")
for k, v in vecchie.items():
    fuori = int((v & ~zona).sum())
    print(f"  {k}: {int(v.sum())} pixel · fuori zona {fuori}")

vecchie["zona"] = zona
np.savez_compressed(FUORI / "maschere.npz", **vecchie)
print(f"\nscritto {FUORI}/maschere.npz con la chiave 'zona'")

# --------------------------------------------------------------- confini
# Il confine comunale in gradi, per disegnarlo sulla mappa. Insieme
# all'anello, che non e' decorazione: e' l'area su cui si calcola la baseline
# rurale, quindi mostrarlo spiega da solo cos'e' il "rurale" del numero.
# Semplificato di mezzo pixel della griglia: il vertice in piu' non si vede
# a schermo e il file pesa la meta'.
WEB = FUORI / "web"
WEB.mkdir(parents=True, exist_ok=True)
tolleranza = meta["risoluzione_m"] / 2

def in_gradi(gdf, tipo):
    g = gdf.to_crs(4326)
    unito = g.union_all() if hasattr(g, "union_all") else g.unary_union
    return {"type": "Feature", "properties": {"tipo": tipo},
            "geometry": json.loads(
                gpd.GeoSeries([unito], crs=4326)
                   .simplify(tolleranza / 111000).to_json())["features"][0]["geometry"]}

import geopandas as gpd
confini = {"type": "FeatureCollection", "features": [
    in_gradi(geom.ring_utm, "anello"),
    in_gradi(geom.city_utm, "comune"),
]}
(WEB / "comune.geojson").write_text(json.dumps(confini))
peso = (WEB / "comune.geojson").stat().st_size
print(f"scritto {WEB}/comune.geojson ({peso / 1024:.0f} KB)")
print("\nora rilancia export_storico.py: gli overlay usciranno ritagliati")
