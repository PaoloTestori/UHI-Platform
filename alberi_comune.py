"""
alberi_comune.py — gli alberi del Comune, puliti e abbinati a quelli del DBT.

C1, secondo passo. Il DBT sa DOVE sono gli alberi (365.944 punti), ma non
quanto sono grandi. Il Comune sa quanto sono grandi i SUOI alberi (251.165,
con altezza e diametro della chioma), ma non conosce quelli privati. Qui si
mettono insieme i due elenchi, e ne esce quello che serve al modello della
superficie: un albero per riga, con posizione, altezza e chioma.

IL DATO DEL COMUNE (dataset ds2484, CC BY, riferimento 31 marzo 2025)

  - Le coordinate sono in gradi (EPSG:4326): si portano in UTM 32N, come
    tutto il resto del progetto.
  - Altezza e chioma sono METRI, non classi. Ma sono arrotondati al metro, e
    i valori tondi (5, 10, 12, 15, 18) escono piu' spesso degli altri: sono
    stime a vista, non misure strumentali.
  - Un albero su quattro ha esattamente tronco 8 cm, chioma 2 m, altezza
    5 m. E' la misura d'impianto, mai aggiornata: quasi nessun albero
    piantato prima del 2008 ce l'ha, la maggior parte di quelli piantati dal
    2019 si'. Si tiene e si marca: per un albero piantato dieci anni fa e'
    una sottostima.
  - Pochi valori impossibili (un'altezza di 2.610 m, una chioma di 100 m) e
    qualche zero: diventano vuoti, poi misura tipica.

L'ABBINAMENTO: VICINI RECIPROCI ENTRO 5 m

  Un albero del Comune e un punto del DBT sono lo stesso albero se ciascuno
  e' il piu' vicino dell'altro e distano meno di SOGLIA_M. «Reciproci»
  perche' in un viale con un albero ogni 6 m un punto un po' spostato puo'
  essere il piu' vicino di due alberi: cosi' ognuno ne prende al massimo uno.
  5 m perche' li' la curva si appiattisce (entro 3 m si abbina il 46% degli
  alberi del Comune, entro 5 m il 50%): oltre si comincerebbero ad abbinare
  alberi diversi.

L'UNIONE, per il modello della superficie

  - tutti gli alberi del Comune, con la loro misura;
  - i punti del DBT senza abbinamento (quasi tutti alberi privati: cortili,
    giardini), con la MISURA TIPICA: la mediana degli alberi del Comune che
    il DBT vede, senza quelli con la misura d'impianto. E' la scelta piu'
    debole del file, ed e' un parametro: la sensibilita' si misura dopo,
    sullo SVF, con il primo e il terzo quartile.

USO
    python alberi_comune.py

Legge alberi_milano/ds2484_alberi_20250331.csv e l'ALBERO del DBT.
Scrive analisi/alberi_unione.csv.gz (per pandas) e analisi/alberi_unione.gpkg
(gli stessi alberi come punti, per QGIS). Serve geopandas e scipy. Nessuna
rete.

IN QGIS, per vedere le chiome della grandezza giusta: simbolo a cerchio,
dimensione presa dal campo chioma_m, unita' «metri alla scala». Il cerchio di
un marcatore QGIS e' largo quanto la sua dimensione, cioe' il diametro.
"""
from __future__ import annotations
import time
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from scipy.spatial import cKDTree

COMUNE = Path("alberi_milano/ds2484_alberi_20250331.csv")
DBT = Path("DBT_2020/DBT 2020 - SHAPE/ALBERO.shp")
FUORI = Path("analisi/alberi_unione.csv.gz")
FUORI_GPKG = Path("analisi/alberi_unione.gpkg")
EPSG = 32632
SOGLIA_M = 5.0
IMPIANTO = {"diam_tronc": 8, "diam_chiom": 2, "h_m": 5}      # cm, m, m
# oltre questi valori e' un errore di battitura, non un albero
MASSIMO = {"diam_tronc": 300, "diam_chiom": 30, "h_m": 45}


def leggi_comune() -> gpd.GeoDataFrame:
    c = pd.read_csv(COMUNE, sep=";", dtype=str)
    for k in ("diam_tronc", "diam_chiom", "h_m", "LONG_X_4326", "LAT_Y_4326"):
        c[k] = pd.to_numeric(c[k], errors="coerce")
    c["anno"] = pd.to_datetime(c.data_ini.str[:10], errors="coerce").dt.year
    c["impianto"] = np.logical_and.reduce([c[k] == v for k, v in IMPIANTO.items()])
    print(f"  alberi                       {len(c):>8,}")
    for k, mx in MASSIMO.items():
        cattivi = (c[k] > mx) | (c[k] <= 0)
        print(f"  {k:<12} fuori scala o zero {int(cattivi.sum()):>6,}  -> vuoti")
        c.loc[cattivi, k] = np.nan
    print(f"  con la misura d'impianto     {int(c.impianto.sum()):>8,}  "
          f"({c.impianto.mean():.0%})")
    per_epoca = c.groupby(pd.cut(c.anno, [0, 2007, 2018, 2100],
                                 labels=["fino al 2007", "2008-2018", "dal 2019"]),
                          observed=True).impianto.mean()
    print("    quota per anno d'impianto: "
          + " · ".join(f"{k} {v:.0%}" for k, v in per_epoca.items()))
    ok = ~c.impianto
    print(f"  altezza (senza impianto)     mediana {c.h_m[ok].median():.0f} m · "
          f"p90 {c.h_m[ok].quantile(.9):.0f} m")
    print(f"  chioma  (senza impianto)     mediana {c.diam_chiom[ok].median():.0f} m · "
          f"p90 {c.diam_chiom[ok].quantile(.9):.0f} m")
    return gpd.GeoDataFrame(
        c, geometry=gpd.points_from_xy(c.LONG_X_4326, c.LAT_Y_4326),
        crs=4326).to_crs(EPSG)


def leggi_dbt() -> gpd.GeoDataFrame:
    a = gpd.read_file(DBT)
    a["geometry"] = shapely.force_2d(a.geometry.values)
    print(f"  punti ALBERO del DBT         {len(a):>8,}")
    return a[["geometry"]].to_crs(EPSG)


def abbina(P: np.ndarray, Q: np.ndarray):
    """Per ogni albero del Comune: il punto DBT piu' vicino, la distanza, e se
    i due sono vicini reciproci."""
    d, i = cKDTree(Q).query(P)
    _, j = cKDTree(P).query(Q)
    reciproci = j[i] == np.arange(len(P))
    return d, i, reciproci


def main() -> None:
    t0 = time.time()
    print("\n1. GLI ALBERI DEL COMUNE\n")
    g = leggi_comune()
    print("\n\n2. L'ABBINAMENTO CON IL DBT\n")
    a = leggi_dbt()
    P = np.c_[g.geometry.x, g.geometry.y]
    Q = np.c_[a.geometry.x, a.geometry.y]
    d, i, reciproci = abbina(P, Q)
    print(f"\n  distanza dal punto DBT piu' vicino: mediana {np.median(d):.1f} m · "
          f"p90 {np.quantile(d, .9):.1f} m\n")
    for s in (1, 2, 3, 5, 8):
        n = int((reciproci & (d <= s)).sum())
        segno = "   <- soglia" if s == SOGLIA_M else ""
        print(f"  vicini reciproci entro {s} m  {n:>8,}  = {n / len(P):.0%} del "
              f"Comune, {n / len(Q):.0%} del DBT{segno}")
    g["abbinato"] = reciproci & (d <= SOGLIA_M)
    per_epoca = g.groupby(pd.cut(g.anno, [0, 2000, 2015, 2100],
                                 labels=["fino al 2000", "2001-2015", "dal 2016"]),
                          observed=True).abbinato.mean()
    print("\n  abbinati, per anno d'impianto: "
          + " · ".join(f"{k} {v:.0%}" for k, v in per_epoca.items()))
    print("  (quelli piantati dopo il rilievo del DBT non possono esserci)")

    usati = np.zeros(len(Q), bool)
    usati[i[g.abbinato.to_numpy()]] = True
    solo_dbt = a[~usati].copy()
    vicino, _ = cKDTree(P).query(np.c_[solo_dbt.geometry.x, solo_dbt.geometry.y])
    print(f"\n  punti DBT senza albero del Comune: {len(solo_dbt):,} "
          f"({len(solo_dbt) / len(a):.0%})")
    print(f"    con un albero del Comune entro 10 m: {(vicino <= 10).mean():.0%}"
          "   <- possibili doppioni; gli altri sono alberi privati")

    print("\n\n3. LA MISURA TIPICA, per gli alberi che il Comune non conosce\n")
    base = g[g.abbinato & ~g.impianto]
    h_tip, c_tip = base.h_m.median(), base.diam_chiom.median()
    print(f"  alberi del Comune che il DBT vede, senza misura d'impianto: {len(base):,}")
    print(f"  altezza  p25 {base.h_m.quantile(.25):.0f} · mediana {h_tip:.0f} · "
          f"p75 {base.h_m.quantile(.75):.0f} m")
    print(f"  chioma   p25 {base.diam_chiom.quantile(.25):.0f} · mediana {c_tip:.0f} · "
          f"p75 {base.diam_chiom.quantile(.75):.0f} m")

    print("\n\n4. L'UNIONE\n")
    com = pd.DataFrame({
        "x": g.geometry.x, "y": g.geometry.y,
        "h_m": g.h_m, "chioma_m": g.diam_chiom,
        "fonte": "comune", "anno": g.anno, "abbinato": g.abbinato,
        "misura": np.where(g.impianto, "impianto", "stimata")})
    vuote = com.h_m.isna() | com.chioma_m.isna()
    com.loc[vuote, "misura"] = "tipica"
    com["h_m"] = com.h_m.fillna(h_tip)
    com["chioma_m"] = com.chioma_m.fillna(c_tip)
    dbt = pd.DataFrame({
        "x": solo_dbt.geometry.x, "y": solo_dbt.geometry.y,
        "h_m": h_tip, "chioma_m": c_tip, "fonte": "dbt", "anno": np.nan,
        "abbinato": False, "misura": "tipica"})
    u = pd.concat([com, dbt], ignore_index=True)
    print(u.groupby(["fonte", "misura"]).size().rename("alberi").to_string())
    print(f"\n  totale {len(u):,} alberi")

    FUORI.parent.mkdir(exist_ok=True)
    u = u.round({"x": 2, "y": 2, "h_m": 1, "chioma_m": 1})
    u.to_csv(FUORI, index=False, compression="gzip")
    print(f"\n\n5. SCRITTO\n\n  {FUORI} · {len(u):,} righe   (per pandas)")

    # La stessa tabella come punti, per QGIS. x e y diventano la geometria.
    # Il file pesa il doppio del necessario perche' contiene l'indice
    # spaziale: e' quello che fa disegnare a QGIS mezzo milione di punti
    # senza aspettare. Si cancella prima di riscriverlo, cosi' un vecchio
    # file non si porta dietro layer di un'altra versione.
    if FUORI_GPKG.exists():
        FUORI_GPKG.unlink()
    gpd.GeoDataFrame(u.drop(columns=["x", "y"]).astype({"anno": "Int16"}),
                     geometry=gpd.points_from_xy(u.x, u.y), crs=EPSG
                     ).to_file(FUORI_GPKG, driver="GPKG", layer="alberi")
    print(f"  {FUORI_GPKG} · gli stessi alberi come punti   (per QGIS)")
    print(f"\n  [{time.time() - t0:.0f} s]")


if __name__ == "__main__":
    main()
