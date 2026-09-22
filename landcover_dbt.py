"""
landcover_dbt.py — di cosa è fatto il suolo, dal rilievo del Comune.

E' il blocco che mancava. Il ramo B1 ha misurato la FORMA del costruito
(lambda_p, altezza, SVF); `ndvi.py` misura lo STATO della vegetazione da
satellite; qui si misura la NATURA della superficie come l'ha rilevata il
Comune: verde, acqua, asfalto, coltivo.

PERCHE' SERVE, e non e' un doppione dell'NDVI. Le due cose rispondono a
domande diverse e in un caso si contraddicono apposta:

    un parco a fine luglio con l'erba bruciata
      NDVI  ~0.25  -> "terra nuda"     (giusto per la FISICA: si comporta cosi')
      DBT   verde  -> "parco"          (giusto per l'URBANISTICA: lo e', e si
                                        puo' intervenire)

Tenerle entrambe e' meglio di sceglierne una, e il loro DISACCORDO e' esso
stesso un prodotto: le celle dove il DBT dice verde e l'NDVI dice secco sono
il verde che non sta funzionando.

E soprattutto: con il land cover dentro, la domanda del ramo B1 diventa molto
piu' affilata. Senza, la tesi e' "dove c'e' piu' costruito fa piu' caldo",
che sanno tutti. Con, diventa:

    a parita' di QUANTO suolo e' verde, asfaltato ed edificato,
    la FORMA del costruito aggiunge ancora potere esplicativo?

COME. Sono le stesse grandezze ESTENSIVE di morfologia.py, ma calcolate
rasterizzando invece che con un overlay vettoriale: 89.000 poligoni di verde
urbano non si uniscono in tempo utile, mentre una maschera di pixel a 5 m si
costruisce in otto secondi. Il prezzo e' la discretizzazione, e viene MISURATO
confrontando l'area a terra con la somma dei poligoni.

UNA COSA CHE NON E' UNA PARTIZIONE. I temi del DBT possono sovrapporsi: un
viale alberato e' area di circolazione E area verde; un ponte e' strada
sopra un alveo. Quindi le frazioni NON sommano a 1 e non vanno trattate come
una classificazione: sono predittori separati, ognuno con la sua frazione.
Lo script misura la sovrapposizione invece di assumerla nulla.

USO
    python landcover_dbt.py "percorso/alla/cartella SHAPE"

Serve geopandas. Legge storico/griglia.json. Nessuna rete.
"""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

FATTORE = 20          # 20 px per lato di cella = 5 m: la frazione ha
                      # risoluzione dello 0.25%, e 100/20 e' esatto
DENTRO = Path("storico")
FUORI = Path("analisi")
EPSG = 32632

# I temi, e da quali file vengono. Un tema puo' pescare da piu' shapefile:
# il verde urbano, il bosco e le formazioni particolari sono tutti "verde".
TEMI: dict[str, list[str]] = {
    "verde":    ["AR_VRD_AR_VRD_SUP", "BOSCO_BOSCO_SUP_SR", "FOR_PC_FOR_PC_SUP"],
    "agricolo": ["CL_AGR_CL_AGR_SUP"],
    "acqua":    ["SP_ACQ", "INVASO", "ALVEO_A_ALVEO_A_SU_SR"],
    "strada":   ["AC_VEI_AC_VEI_SUP_SR", "AC_PED", "AC_CIC"],
}

# Codici decodificati dalle etichette della vestizione (DBT_MILANO_VESTITO.qgz).
# Non sono indovinati: sono le stringhe che il Comune stesso mette in legenda.
CL_AGR_SENSO = {"02": "frutteti", "04": "uliveti", "05": "prati",
                "07": "seminativi", "08": "orti", "09": "vivai"}


def carica(cartella: Path, nome: str) -> gpd.GeoDataFrame | None:
    p = cartella / f"{nome}.shp"
    if not p.exists():
        print(f"    {nome:<26} ASSENTE — tema incompleto, va dichiarato")
        return None
    g = gpd.read_file(p)
    # 3D Polygon come tutto il DBT: la Z non serve e fa inciampare le
    # operazioni geometriche
    g["geometry"] = shapely.force_2d(g.geometry.values)
    g = g.to_crs(EPSG)
    invalide = int((~g.geometry.is_valid).sum())
    if invalide:
        # buffer(0) e' il modo classico di richiudere un poligono che si
        # auto-interseca: senza, l'overlay salta o restituisce aree negative
        g["geometry"] = g.geometry.buffer(0)
    print(f"    {nome:<26} {len(g):>7} poligoni · "
          f"{g.geometry.area.sum() / 1e6:>7.2f} km2"
          + (f" · {invalide} riparate" if invalide else ""))
    return g[["geometry"]]


def finestra(meta: dict, bounds, fattore: int):
    """Griglia fine allineata a quella da 100 m, sul solo pezzo che serve.

    L'allineamento non e' pedanteria: PASSO_FINE deve dividere esattamente la
    cella, altrimenti l'aggregazione mescola pezzi di celle vicine e il land
    cover finisce mezzo passo fuori posto rispetto alla LST.
    """
    from rasterio.transform import Affine
    tr = meta["transform"]
    ny, nx = meta["forma"]
    ox, oy, passo = tr[2], tr[5], tr[0]
    minx, miny, maxx, maxy = bounds
    j0 = max(int((minx - ox) // passo), 0)
    j1 = min(int((maxx - ox) // passo) + 1, nx - 1)
    i0 = max(int((oy - maxy) // passo), 0)
    i1 = min(int((oy - miny) // passo) + 1, ny - 1)
    ni, nj = i1 - i0 + 1, j1 - j0 + 1
    res = passo / fattore
    t = Affine(res, 0, ox + j0 * passo, 0, -res, oy - i0 * passo)
    return (i0, j0, ni, nj), t, (ni * fattore, nj * fattore)


def maschera(g: gpd.GeoDataFrame, forma, trasf, etichetta: str) -> np.ndarray:
    """Il tema come maschera di pixel accesi/spenti.

    Due motivi, uno pratico e uno di robustezza.
    PRATICO: unire 89.000 poligoni di verde urbano con union_all per poi
    tagliarli sulle celle non finisce (provato: oltre dieci minuti). La
    rasterizzazione fa lo stesso lavoro in otto secondi.
    ROBUSTEZZA: se dentro un tema due poligoni si sovrapponessero, sommando
    le aree la stessa aiuola verrebbe contata due volte; un pixel invece e'
    acceso una volta sola per costruzione.
    Lo scarto stampato qui sotto misura entrambe le cose insieme: e' la
    somma dei poligoni meno l'area a terra. Sul DBT di Milano viene
    praticamente zero (verde -0.01 km2, strada +0.14 su 34), cioe' i livelli
    sono topologicamente puliti e la discretizzazione a 5 m non morde.
    """
    from rasterio.features import rasterize
    t = time.time()
    m = rasterize(((geom, 1) for geom in g.geometry.values),
                  out_shape=forma, transform=trasf, fill=0,
                  dtype="uint8", all_touched=False)
    a_px = int(m.sum()) * (trasf.a ** 2) / 1e6
    a_pl = g.geometry.area.sum() / 1e6
    print(f"    {etichetta:<12} {a_px:>7.2f} km2 a terra · "
          f"{a_pl:>7.2f} km2 sommando i poligoni · scarto "
          f"{a_pl - a_px:+.2f} · [{time.time() - t:.1f}s]")
    return m


def per_cella(m: np.ndarray, fattore: int) -> np.ndarray:
    """Frazione di ogni cella da 100 m coperta dal tema."""
    ni, nj = m.shape[0] // fattore, m.shape[1] // fattore
    return (m[:ni * fattore, :nj * fattore]
            .reshape(ni, fattore, nj, fattore).mean(axis=(1, 3)))


def main(cartella: str) -> None:
    dati = Path(cartella)
    if not dati.is_dir():
        raise SystemExit(f"non trovo la cartella {dati}")
    gr = DENTRO / "griglia.json"
    if not gr.exists():
        raise SystemExit(f"manca {gr}: lancia dalla cartella del progetto.")
    meta = json.loads(gr.read_text())

    print("\n1. I TEMI E I LORO FILE\n")
    strati: dict[str, gpd.GeoDataFrame] = {}
    for tema, nomi in TEMI.items():
        print(f"  {tema}:")
        pezzi = [g for n in nomi if (g := carica(dati, n)) is not None]
        if pezzi:
            strati[tema] = pd.concat(pezzi, ignore_index=True)

    # il tipo di coltura si decodifica: 'orti' e 'seminativi' non si
    # comportano allo stesso modo, e la legenda del Comune lo dice
    tipi_agr = dati / "CL_AGR.dbf"
    if tipi_agr.exists():
        t = gpd.read_file(tipi_agr)
        vc = t.CL_AGR_TY.astype("string").value_counts()
        print("\n  tipi di coltura (etichette dalla vestizione del Comune):")
        for k, n in vc.items():
            print(f"    {k:<6} {CL_AGR_SENSO.get(str(k), '?'):<14} {n:>6}")

    tutte = pd.concat([g for g in strati.values()], ignore_index=True)
    ancora, trasf, forma = finestra(meta, tutte.total_bounds, FATTORE)
    i0, j0, ni, nj = ancora
    print(f"\n\n2. RASTERIZZAZIONE a {meta['transform'][0] / FATTORE:.0f} m "
          f"({forma[0]} x {forma[1]} px, {FATTORE} per lato di cella)\n")

    maschere = {tema: maschera(g, forma, trasf, tema)
                for tema, g in strati.items()}
    frazioni = {f"frac_{t}": per_cella(m, FATTORE).ravel()
                for t, m in maschere.items()}

    ii, jj = np.meshgrid(np.arange(ni) + i0, np.arange(nj) + j0, indexing="ij")
    d = pd.DataFrame({"riga": ii.ravel(), "colonna": jj.ravel(), **frazioni})

    # sovrapposizione FRA temi, misurata sui pixel: quanti pixel sono accesi
    # da piu' di un tema. E' l'unico modo di saperlo senza assumerlo.
    somma_px = np.zeros(forma, dtype="uint8")
    for m_ in maschere.values():
        somma_px += m_
    doppi = int((somma_px > 1).sum())
    accesi = int((somma_px > 0).sum())
    print(f"\n  pixel coperti da almeno un tema : {accesi:,}")
    print(f"  pixel coperti da DUE o piu' temi: {doppi:,} "
          f"({doppi / max(accesi, 1):.1%})")
    coppie = {}
    nomi_t = list(maschere)
    for a_ in range(len(nomi_t)):
        for b_ in range(a_ + 1, len(nomi_t)):
            n = int((maschere[nomi_t[a_]] & maschere[nomi_t[b_]]).sum())
            if n:
                coppie[f"{nomi_t[a_]} ∩ {nomi_t[b_]}"] = n
    for k, n in sorted(coppie.items(), key=lambda x: -x[1]):
        print(f"    {k:<24} {n * (trasf.a ** 2) / 1e6:>7.2f} km2")
    del somma_px, maschere

    # --- 3. la sovrapposizione, misurata invece che assunta ---------------
    print("\n\n3. I TEMI SI SOVRAPPONGONO? (non e' una partizione)\n")
    m = FUORI / "morfologia_100m.csv.gz"
    if m.exists():
        mm = pd.read_csv(m).drop(columns=["x", "y"], errors="ignore")
        d = d.merge(mm[["riga", "colonna", "lambda_p"]], on=["riga", "colonna"],
                    how="left")
        d["lambda_p"] = d.lambda_p.fillna(0.0)
    else:
        d["lambda_p"] = np.nan
        print("  (manca morfologia_100m.csv.gz: niente lambda_p nel totale)")

    # I nomi delle colonne-tema si prendono da TEMI, non da un prefisso.
    # Chiamare "frac_totale" la somma e poi selezionare per prefisso la
    # rimetteva dentro la somma: il totale si contava due volte. E' l'errore
    # silenzioso classico di chi seleziona colonne per come si chiamano
    # invece che per cosa sono.
    colonne = [f"frac_{t}" for t in TEMI if f"frac_{t}" in d.columns]
    d["coperto"] = d[colonne].sum(axis=1) + d.lambda_p.fillna(0)
    # quello che il DBT NON classifica: cortili privati, parcheggi, scali,
    # piazzali industriali, terra nuda. Non e' un residuo da ignorare — su
    # una cella urbana e' un terzo della superficie, ed e' quasi tutta
    # impermeabile. Va nel modello come predittore, non buttata.
    d["frac_altro"] = (1.0 - d.coperto).clip(lower=0.0)

    print(f"  {'tema':<18} {'p50':>8} {'p95':>8} {'max':>8}  celle > 0")
    for c in colonne + ["lambda_p"]:
        v = d[c]
        print(f"  {c:<18} {v.median():>8.3f} {v.quantile(.95):>8.3f} "
              f"{v.max():>8.3f} {(v > 0).sum():>10,}")
    v = d.coperto
    print(f"\n  {'somma di tutto':<18} {v.median():>8.3f} {v.quantile(.95):>8.3f} "
          f"{v.max():>8.3f}")
    sfora = (v > 1.05).mean()
    print(f"  celle con somma > 1.05: {sfora:.1%}  (sovrapposizione fra temi)")

    piene = d[d.coperto > .05]
    print(f"\n  medie sulle {len(piene):,} celle non vuote:")
    for c in colonne + ["lambda_p", "frac_altro"]:
        print(f"    {c:<18} {piene[c].mean():>8.3f}")
    print("\n  'frac_altro' e' cio' che il DBT non classifica in questi temi:")
    print("  cortili, parcheggi, scali, piazzali. Su una cella urbana e' una")
    print("  fetta grossa e quasi tutta impermeabile — entra nel modello come")
    print("  predittore a se', non si butta via.")

    # --- 4. scrittura ------------------------------------------------------
    tr = meta["transform"]
    d["x"] = tr[2] + tr[0] * (d.colonna + .5)
    d["y"] = tr[5] + tr[4] * (d.riga + .5)
    FUORI.mkdir(exist_ok=True)
    fuori = FUORI / "landcover_100m.csv.gz"
    d.drop(columns=["lambda_p", "coperto"]).round(4).to_csv(fuori, index=False,
                                                 compression="gzip")
    print(f"\n\n4. SCRITTO\n\n  {fuori} · {len(d):,} celle   (per pandas)")
    x0 = tr[2] + tr[0] * d.colonna.values
    y0 = tr[5] + tr[4] * d.riga.values
    gp = FUORI / "landcover_100m.gpkg"
    gpd.GeoDataFrame(d.drop(columns=["lambda_p", "coperto"]).reset_index(drop=True),
                     geometry=shapely.box(x0, y0 - tr[0], x0 + tr[0], y0),
                     crs=EPSG).to_file(gp, driver="GPKG", layer="celle")
    print(f"  {gp} · le stesse celle come quadrati   (per QGIS)")
    print("\n  si unisce a morfologia, SVF, NDVI e risposta su (riga, colonna).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Frazioni di copertura del suolo dal DBT, per cella.")
    ap.add_argument("cartella", help="la cartella SHAPE del DBT")
    a = ap.parse_args()
    main(a.cartella)
