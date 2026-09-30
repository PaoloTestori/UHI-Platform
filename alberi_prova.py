"""
alberi_prova.py — C1, il primo passo: gli alberi del DBT dicono qualcosa
che l'NDVI non sa già?

E' la prova piu' economica di C1. Prima di mettere gli alberi dentro l'SVF
(giorni di calcolo), si guarda se contarli cella per cella aggiunge qualcosa
al modello del ramo B1. Si puo' vincere o perdere, come la prova della forma.

COSA C'E' NEL DBT (verificato sul Catalogo dei Dati Territoriali, strato 06)

  ALBERO   «albero isolato», un punto per albero. Il punto 3D si prende al
           PIEDE dell'albero: la Z e' la quota del terreno, non l'altezza.
           Tipo: 01 monumentale, 95 altro — a Milano sono tutti «altro».
           Niente altezza, niente chioma, niente specie.
  FIL_AL   «filare», ma il tipo dice 01 alberi / 02 siepi, e quasi tutte
           le linee sono SIEPI. I viali alberati non sono qui: sono fra i
           punti di ALBERO.

DUE GRUPPI DI ALBERI, perche' il satellite li vede in modo diverso.

  - NEL VERDE (giardini, parchi, boschi: il tema «verde» di landcover_dbt):
    le chiome riempiono il pixel Landsat da 30 m e l'NDVI le vede tutte.
  - FUORI DAL VERDE (viali, cortili, parcheggi): una chioma di 60-80 m2 in
    un pixel di 900 m2 di asfalto si diluisce, e l'NDVI la vede poco.

  Se gli alberi aggiungono qualcosa, ci si aspetta che lo aggiungano quelli
  fuori dal verde. Quelli nel verde sono il controllo: dovrebbero dare zero.

LA VARIANTE A DISCHI. Contare gli alberi tratta un alberello come un
platano. Per vedere se cambia qualcosa, ogni albero fuori dal verde diventa
un disco di raggio RAGGIO_CHIOMA, e i dischi si uniscono su una griglia fine
(due chiome che si toccano non contano doppio). Il raggio NON e' misurato:
e' un valore tipico, ed e' il motivo per cui questa e' una prova e non il
ramo. Le chiome vere (altezza e diametro, per gli alberi del Comune) sono
nel dataset aperto ds2484 del portale dati del Comune di Milano.

USO
    python alberi_prova.py "DBT_2020/DBT 2020 - SHAPE"

Legge analisi/modello_celle.csv.gz (le celle e i predittori di B1) e
storico/griglia.json. Usa stima() di modello.py e carica() di
landcover_dbt.py: stessa ricetta, stessi errori a blocchi, nessuna copia.
Serve geopandas, rasterio, statsmodels. Nessuna rete.
"""
from __future__ import annotations
import argparse
import json
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

from modello import stima, QUANTO, FORMA
from landcover_dbt import TEMI, carica, EPSG

ANALISI = Path("analisi")
DENTRO = Path("storico")
RAGGIO_CHIOMA = 5.0      # m: chioma «tipo» della variante a dischi, NON misurata
PASSO_FINE = 2.0         # m: griglia su cui si uniscono i dischi (50 px per cella)


def leggi_alberi(cartella: Path) -> gpd.GeoDataFrame:
    a = gpd.read_file(cartella / "ALBERO.shp")
    tipi = a.ALBERO_TY.astype("string").value_counts().to_dict()
    print(f"  ALBERO   {len(a):>8,} punti · tipi {tipi}  (01 monumentale, 95 altro)")
    a["geometry"] = shapely.force_2d(a.geometry.values)
    return a[["geometry"]].to_crs(EPSG)


def racconta_filari(cartella: Path) -> None:
    p = cartella / "FIL_AL.shp"
    if not p.exists():
        return
    with warnings.catch_warnings():
        # le linee del DBT sono «3D con misura»: qui la geometria non serve,
        # e l'avviso sul tipo M sarebbe solo rumore
        warnings.simplefilter("ignore")
        f = gpd.read_file(p, ignore_geometry=True)
    ty = f.FIL_AL_TY.astype("string").value_counts().to_dict()
    fn = f.FIL_AL_FUN.astype("string").value_counts().to_dict()
    print(f"  FIL_AL   {len(f):>8,} linee · tipo {ty}  (01 alberi, 02 siepi)")
    print(f"                    · funzione {fn}  (01 viale, 02 divisorio)")


def nel_verde(a: gpd.GeoDataFrame, cartella: Path) -> np.ndarray:
    """Vero se il piede dell'albero cade dentro il tema «verde» del DBT."""
    pezzi = [g for n in TEMI["verde"] if (g := carica(cartella, n)) is not None]
    verde = pd.concat(pezzi, ignore_index=True)
    j = gpd.sjoin(a, verde, how="left", predicate="within")
    # un albero sul bordo fra due poligoni compare due volte: se ne tiene una
    j = j[~j.index.duplicated(keep="first")]
    return j["index_right"].notna().reindex(a.index).to_numpy()


def chioma(punti: gpd.GeoDataFrame, celle: pd.DataFrame, tr) -> np.ndarray:
    """Frazione di ogni cella coperta dai dischi, uniti (niente doppi conti)."""
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    passo, ox, oy = tr[0], tr[2], tr[5]
    r0, r1 = int(celle.riga.min()), int(celle.riga.max()) + 1
    c0, c1 = int(celle.colonna.min()), int(celle.colonna.max()) + 1
    k = int(round(passo / PASSO_FINE))
    forma = ((r1 - r0) * k, (c1 - c0) * k)
    t = Affine(PASSO_FINE, 0, ox + c0 * passo, 0, -PASSO_FINE, oy - r0 * passo)
    m = rasterize(((p.buffer(RAGGIO_CHIOMA, 8), 1) for p in punti.geometry.values),
                  out_shape=forma, transform=t, fill=0, dtype="uint8")
    frac = m.reshape(r1 - r0, k, c1 - c0, k).mean(axis=(1, 3))
    return frac[celle.riga.to_numpy() - r0, celle.colonna.to_numpy() - c0]


def main(cartella: str) -> None:
    t0 = time.time()
    dati = Path(cartella)
    tr = json.loads((DENTRO / "griglia.json").read_text())["transform"]
    passo, ox, oy = tr[0], tr[2], tr[5]

    print("\n1. COSA C'E' NEL DBT\n")
    a = leggi_alberi(dati)
    racconta_filari(dati)
    print("\n  il tema «verde», per dividere gli alberi in due gruppi:")
    a["nel_verde"] = nel_verde(a, dati)
    nv = int(a.nel_verde.sum())
    print(f"\n  alberi nel verde    {nv:>8,}  ({nv / len(a):.0%})")
    print(f"  alberi fuori        {len(a) - nv:>8,}  ({1 - nv / len(a):.0%})"
          "   <- viali, cortili, parcheggi")

    print("\n\n2. GLI ALBERI SULLA GRIGLIA DI B1\n")
    d = pd.read_csv(ANALISI / "modello_celle.csv.gz")
    a["colonna"] = np.floor((a.geometry.x - ox) / passo).astype(int)
    a["riga"] = np.floor((oy - a.geometry.y) / passo).astype(int)
    n = (a.groupby(["riga", "colonna"]).nel_verde
          .agg(alberi_verde="sum", alberi_tot="size").reset_index())
    n["alberi_fuori"] = n.alberi_tot - n.alberi_verde
    d = d.merge(n.drop(columns="alberi_tot"), on=["riga", "colonna"], how="left")
    d[["alberi_verde", "alberi_fuori"]] = d[["alberi_verde", "alberi_fuori"]].fillna(0)
    d["chioma_fuori"] = chioma(a[~a.nel_verde], d, tr)
    print(f"  {len(d):,} celle del modello (1 cella = 1 ettaro)")
    for c in ("alberi_verde", "alberi_fuori", "chioma_fuori"):
        v = d[c]
        print(f"  {c:<14} mediana {v.median():>6.3f} · p90 {v.quantile(.9):>6.3f}"
              f" · r con ndvi {np.corrcoef(v, d.ndvi)[0, 1]:+.2f}")

    print("\n\n3. LA PROVA: a parita' di tutto il resto, NDVI compreso\n")
    trend = [c for c in d.columns if c.startswith("trend_")]
    base = QUANTO + FORMA

    def prova(extra: list[str], togli: tuple[str, ...] = ()):
        cols = [c for c in base if c not in togli] + extra
        Z = d[cols].apply(lambda s: (s - s.mean()) / s.std())
        Z[trend] = d[trend]
        return stima(d.lst.to_numpy(), Z, d.blocco.to_numpy())

    ing0, _ = prova([])
    scarto = float(np.abs(np.asarray(ing0.resid) - d.residuo.to_numpy()).max())
    print(f"  modello di B1 rifatto: R2 {ing0.rsquared:.4f} · residuo uguale a "
          f"quello salvato (scarto massimo {scarto:.1e})\n")
    print(f"  {'aggiunta':<34} {'R2':>7} {'delta':>8} {'°C/sd':>7} {'t bloc.':>8}")
    righe = [
        ("alberi nel verde (il controllo)", ["alberi_verde"], ()),
        ("alberi fuori dal verde", ["alberi_fuori"], ()),
        (f"chioma fuori, dischi {RAGGIO_CHIOMA:.0f} m", ["chioma_fuori"], ()),
    ]
    for nome, extra, togli in righe:
        ing, rob = prova(extra, togli)
        c = extra[-1]
        print(f"  {nome:<34} {ing.rsquared:>7.4f} {ing.rsquared - ing0.rsquared:>+8.4f}"
              f" {ing.params[c]:>+7.3f} {ing.params[c] / rob.bse[c]:>+8.1f}")

    sd = d.alberi_fuori.std()
    ing, _ = prova(["alberi_fuori"])
    print(f"\n  in unita' fisiche: {ing.params['alberi_fuori'] / sd * 10:+.2f} °C "
          "ogni 10 alberi per ettaro fuori dal verde")

    print("\n\n4. IL CONTROLLO AL CONTRARIO: e senza l'NDVI?\n")
    ing_n, _ = prova([], togli=("ndvi",))
    ing_c, rob_c = prova(["chioma_fuori"], togli=("ndvi",))
    print(f"  senza NDVI                        R2 {ing_n.rsquared:.4f}")
    print(f"  senza NDVI + chioma fuori         R2 {ing_c.rsquared:.4f} "
          f"({ing_c.rsquared - ing_n.rsquared:+.4f}) · "
          f"{ing_c.params['chioma_fuori']:+.3f} °C/sd, "
          f"t {ing_c.params['chioma_fuori'] / rob_c.bse['chioma_fuori']:+.1f}")
    print("\n  Se gli alberi da soli valgono molto di piu' che accanto all'NDVI,")
    print("  vuol dire che l'NDVI li contiene gia': il satellite vede le chiome")
    print("  dall'alto, come vede i tetti.")
    print(f"\n  [{time.time() - t0:.0f} s]")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Gli alberi del DBT aggiungono qualcosa all'NDVI? (C1, prova)")
    ap.add_argument("cartella", help="la cartella SHAPE del DBT")
    main(ap.parse_args().cartella)
