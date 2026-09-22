"""
modello_esteso.py — si puo' allargare il modello a TUTTA Milano?

LA DOMANDA. La mappa dello strato Forma ha dei buchi, e i buchi sono i
parchi. Nascono da una scelta di modello_esteso.py: il modello gira sulle
celle URBANE CON EDIFICI, perche' le metriche di forma del costruito non
esistono dove il costruito non c'e'. 8.294 celle su 30.854 disponibili.

COSA MANCA DAVVERO, misurato e non supposto:

  - SVF, NDVI e copertura del suolo ci sono nel 100% dei buchi. Non manca
    niente: semplicemente non erano disegnati.
  - lambda_p e' NaN in 17.866 buchi, ma li' non e' ignota: e' ZERO. E' una
    frazione di superficie coperta da edifici, e di edifici non ce ne sono.
  - le SEI metriche di forma degli edifici (h media, h sd, elongazione,
    convessita', muri condivisi, rapporto facciate) sono davvero indefinite
    in 19.965 buchi: non esiste "l'altezza media di zero edifici".

L'INTERRUTTORE. La soluzione classica per un dato mancante PER COSTRUZIONE
— non per caso — e' la variabile indicatrice: si aggiunge `senza_edifici`
(1 dove non ci sono edifici), si mettono le sei metriche al loro valore
MEDIO li' dentro, e il modello impara da solo di quanto quelle celle stanno
sopra o sotto. Le sei metriche restano identificate SOLO dalle celle che ne
hanno una, che e' esattamente quel che vogliamo: nessun numero inventato,
nessuna cella buttata via.

PRIMA PERO' UNA TRAPPOLA, trovata cercando il dominio giusto.
`landcover_100m.csv.gz` e `svf_100m.csv.gz` hanno 30.854 righe, ma il
comune di Milano e' 181,8 km2, cioe' 18.185 celle da 100 m. Le altre
12.669 stanno FUORI dal confine, dove il DBT non ha nessun tematismo: la
pipeline ha scritto lo stesso una riga, con frac_altro = 1, lambda_p = 0 e
SVF = 1. Non sono campagna aperta, sono ASSENZA DI DATO travestita da
campagna aperta — nel 96% di quelle righe. Vanno tolte da qualunque
dominio, e la mappa non deve disegnarle.

QUATTRO DOMINI A CONFRONTO, per decidere con i numeri in mano:

  A  urbane con edifici        8.294   com'e' adesso
  B  tutte le urbane          10.096   + interruttore
  D  tutto il COMUNE          18.185   + interruttore — parchi compresi
  C  tutto il file DBT        30.854   + interruttore — con le 12.669 finte,
                                       tenuto solo per far vedere il danno

Quello che conta non e' l'R2 (sale per forza allargando il dominio): e' se
i COEFFICIENTI DI FORMA reggono. Se reggono, B1 non dipende dal dominio e
la mappa puo' mostrare tutta Milano. Se cambiano, i due domini rispondono a
due domande diverse e vanno tenuti separati.

USO
    python modello_esteso.py

Legge gli stessi file di modello.py. Non tocca modello.py ne' i suoi
risultati. Nessuna rete.
"""
from __future__ import annotations
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

from modello import QUANTO, FORMA, carica, trend, GRADO_TREND, BLOCCO_M

ANALISI = Path("analisi")
DENTRO = Path("storico")

# le sei che spariscono davvero senza edifici: svf NO, e' misurato comunque
SOLO_EDIFICI = ["h_media", "h_sd", "elongazione", "convessita",
                "quota_muri_condivisi", "rapporto_facciate"]
COPERTURA = ["frac_verde", "frac_agricolo", "frac_acqua", "frac_strada"]


def dentro_comune(d: pd.DataFrame) -> pd.Series:
    """Quali celle stanno davvero dentro il confine comunale.

    Fuori, il DBT non ha tematismi e la pipeline ha comunque scritto una
    riga di zeri: frac_altro = 1, lambda_p = 0, SVF = 1. Un modello che le
    legge le scambia per campagna piatta e aperta, e il risultato si
    stravolge (vedere il dominio C). Il confine e' quello vero, dal
    geojson gia' usato dalla mappa.
    """
    import geopandas as gpd
    meta = json.loads((DENTRO / "griglia.json").read_text())
    tr = meta["transform"]
    for p in (DENTRO / "web" / "comune.geojson",
              Path("uhi-frontend/public/data/storico/comune.geojson"),
              Path("/mnt/user-data/uploads/UHI Platform/uhi-frontend/"
                   "public/data/storico/comune.geojson")):
        if p.exists():
            g = gpd.read_file(p).to_crs(f"EPSG:{meta['epsg']}")
            break
    else:
        raise SystemExit("manca comune.geojson: lancia maschera_zona.py")
    com = g[g.tipo.str.contains("comune", case=False)].geometry.union_all()
    x = tr[2] + tr[0] * (d.colonna + 0.5)
    y = tr[5] + tr[4] * (d.riga + 0.5)
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(x, y),
                           crs=f"EPSG:{meta['epsg']}")
    return pd.Series(pts.within(com).values, index=d.index)


def prepara(d: pd.DataFrame, dominio: str) -> pd.DataFrame:
    """Il campione di un dominio, con l'interruttore dove serve."""
    u = d.copy()
    if dominio != "C":
        u = u[u["_comune"]]
    for c in COPERTURA:
        u[c] = u[c].fillna(0.0)          # fuori dai temi = zero, non ignoto
    u["lambda_p"] = u["lambda_p"].fillna(0.0)   # nessun edificio = zero, non ignoto

    if dominio == "A":
        u = u[u.urbano]
        u = u.dropna(subset=QUANTO + FORMA + ["lst"])
        u["senza_edifici"] = 0.0
    else:
        if dominio == "B":
            u = u[u.urbano]
        u = u.dropna(subset=["lst", "svf", "ndvi"] + COPERTURA)
        u["senza_edifici"] = u[SOLO_EDIFICI].isna().any(axis=1).astype(float)
    return u.reset_index(drop=True)


def standardizza(u: pd.DataFrame, con_interruttore: bool) -> tuple[pd.DataFrame, list]:
    """z-score. Le sei metriche di forma si standardizzano SOLO sulle celle
    che le hanno, e valgono 0 (= la media) dove non ci sono edifici: cosi'
    il loro coefficiente resta identificato dalle celle con edifici, e
    l'interruttore si prende tutto il resto della differenza."""
    Z = pd.DataFrame(index=u.index)
    ovunque = [c for c in QUANTO + FORMA if c not in SOLO_EDIFICI]
    for c in ovunque:
        Z[c] = (u[c] - u[c].mean()) / u[c].std()
    ha = u.senza_edifici == 0
    for c in SOLO_EDIFICI:
        mu, sd = u.loc[ha, c].mean(), u.loc[ha, c].std()
        Z[c] = ((u[c] - mu) / sd).fillna(0.0)
    cols = list(QUANTO) + list(FORMA)
    if con_interruttore and u.senza_edifici.any():
        Z["senza_edifici"] = u.senza_edifici
        cols = cols + ["senza_edifici"]
    return Z, cols


def blocchi_di(u: pd.DataFrame, lato: int) -> np.ndarray:
    return ((u.riga // lato).astype(str) + "_" + (u.colonna // lato).astype(str)).values


def gira(d, dominio, eti, lato):
    u = prepara(d, dominio)
    nomi_trend = trend(u, GRADO_TREND)
    Z, cols = standardizza(u, con_interruttore=(dominio != "A"))
    Z[nomi_trend] = u[nomi_trend]
    y, bl = u.lst.values, blocchi_di(u, lato)
    forma_cols = [c for c in cols if c in FORMA or c == "senza_edifici"]
    quanto_cols = [c for c in cols if c in QUANTO]

    def fit(colonne, robusto=False):
        m = sm.OLS(y, sm.add_constant(Z[colonne]))
        if not robusto:
            return m.fit()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return m.fit(cov_type="cluster", cov_kwds={"groups": bl})

    m0 = fit(nomi_trend)
    m1 = fit(nomi_trend + quanto_cols)
    m2 = fit(nomi_trend + quanto_cols + forma_cols)
    rob = fit(nomi_trend + quanto_cols + forma_cols, robusto=True)
    dr = m2.rsquared - m1.rsquared
    quota = dr / max(1 - m1.rsquared, 1e-9)
    print(f"\n  {eti}")
    print(f"    celle {len(u):>7,} · senza edifici {int(u.senza_edifici.sum()):>6,}"
          f" · blocchi {pd.unique(bl).size:>4}")
    print(f"    R2  posizione {m0.rsquared:.4f}  +quanto {m1.rsquared:.4f}"
          f"  +forma {m2.rsquared:.4f}   deltaR2 forma {dr:+.4f} ({quota:.1%})")
    return dict(eti=eti, u=u, m2=m2, rob=rob, dr=dr, quota=quota,
                r2=m2.rsquared, n=len(u), cols=cols)


def main() -> None:
    d = carica()
    d["_comune"] = dentro_comune(d)
    print(f"\n  celle dentro il confine comunale: {int(d._comune.sum()):,} "
          f"su {len(d):,}")
    tr = json.loads((DENTRO / "griglia.json").read_text())["transform"]
    lato = int(round(BLOCCO_M / tr[0]))

    print("\n" + "=" * 78)
    print("1. COSA MANCA NEI BUCHI")
    print("=" * 78 + "\n")
    tot = d.dropna(subset=["lst", "svf", "ndvi", "frac_verde"])
    att = prepara(d, "A")
    chiavi = set(map(tuple, att[["riga", "colonna"]].values))
    buchi = tot[[tuple(x) not in chiavi
                 for x in tot[["riga", "colonna"]].values]]
    print(f"  celle disponibili (LST + SVF + NDVI + copertura): {len(tot):,}")
    print(f"  celle nel modello attuale:                        {len(att):,}")
    print(f"  BUCHI:                                            {len(buchi):,}")
    print(f"\n  {'predittore':<24}{'presente nei buchi':>20}")
    for c in ["svf", "ndvi", "frac_verde", "frac_strada", "lambda_p"] + SOLO_EDIFICI:
        q = 1 - buchi[c].isna().mean() if c != "lambda_p" else 1.0
        nota = "  (zero, non ignota)" if c == "lambda_p" else ""
        print(f"  {c:<24}{q:>19.0%}{nota}")
    print(f"\n  i buchi sono verdi: NDVI mediano {buchi.ndvi.median():.3f} "
          f"contro {att.ndvi.median():.3f} nel modello ·"
          f" LST {buchi.lst.median():.1f} contro {att.lst.median():.1f} °C")

    print("\n" + "=" * 78)
    print("2. QUATTRO DOMINI")
    print("=" * 78)
    R = [gira(d, "A", "A · urbane con edifici (com'e' adesso)", lato),
         gira(d, "B", "B · tutte le urbane del comune, con interruttore", lato),
         gira(d, "D", "D · TUTTO IL COMUNE, con interruttore (parchi compresi)", lato),
         gira(d, "C", "C · tutto il file DBT — con le 12.669 celle finte", lato)]

    print("\n" + "=" * 78)
    print("3. I COEFFICIENTI DI FORMA REGGONO?")
    print("=" * 78 + "\n")
    print("  °C per deviazione standard · fra parentesi il t a blocchi\n")
    print(f"  {'predittore':<24}" + "".join(f"{r['eti'][:1]:>20}" for r in R))
    print("  " + "-" * 84)
    for c in FORMA + ["senza_edifici"] + QUANTO:
        riga = f"  {c:<24}"
        for r in R:
            if c in r["m2"].params.index:
                b = r["m2"].params[c]
                t = b / r["rob"].bse[c]
                riga += f"{b:>+12.3f} ({t:>+5.1f})"
            else:
                riga += f"{'—':>20}"
        print(riga)

    print("\n" + "=" * 78)
    print("4. VERDETTO")
    print("=" * 78 + "\n")
    for r, altro in [(x, R[0]) for x in R[1:]]:
        sc = max(abs(r["m2"].params[k] - altro["m2"].params[k]) for k in FORMA)
        sv = r["m2"].params["svf"] - altro["m2"].params["svf"]
        print(f"  {r['eti'][:1]} contro A: scarto massimo sui 7 coefficienti di "
              f"forma {sc:.3f} °C/sd")
        print(f"      svf {altro['m2'].params['svf']:+.3f} -> "
              f"{r['m2'].params['svf']:+.3f} ({sv:+.3f}) · "
              f"deltaR2 forma {altro['dr']:+.4f} -> {r['dr']:+.4f}")

    # ── 5. il file per la mappa ─────────────────────────────────────────
    # Il dominio scelto per lo strato Forma e' B: tutte le celle urbane del
    # comune. I coefficienti di forma si muovono al massimo di 0,03 °C/sd
    # rispetto ad A, quindi la mappa mostra lo stesso modello di B1 con
    # 1.813 celle in piu' — quelle urbane senza edifici, i buchi a puntini
    # dentro la citta'. I parchi restano fuori: li' il dominio D cambia la
    # domanda (lambda_p perde significato, il verde cambia segno) e non e'
    # piu' il modello del ramo B1.
    print("\n" + "=" * 78)
    print("5. IL FILE PER LA MAPPA")
    print("=" * 78 + "\n")
    b = R[1]
    u = b["u"].copy()
    u["previsto"] = b["m2"].fittedvalues
    u["residuo"] = b["m2"].resid
    u["blocco"] = blocchi_di(u, lato)
    u.to_csv(ANALISI / "modello_celle_esteso.csv.gz", index=False,
             compression="gzip")
    (ANALISI / "modello_esteso.json").write_text(json.dumps({
        "dominio": "B · tutte le celle urbane dentro il confine comunale",
        "celle": int(b["n"]),
        "senza_edifici": int(u.senza_edifici.sum()),
        "blocchi": int(pd.unique(blocchi_di(u, lato)).size),
        "termini": int(len(b["cols"]) + 5 + 1),
        "r2": round(float(b["r2"]), 4),
        "delta_r2_forma": round(float(b["dr"]), 4),
        "quota_spiegata_forma": round(float(b["quota"]), 4),
        "avanzo_sd": round(float(u.residuo.std()), 3),
        "avanzo_tipico": round(float(u.residuo.abs().median()), 3),
        "confronto_b1": {
            "dominio": "A · sole celle con edifici (il dominio del ramo B1)",
            "celle": int(R[0]["n"]),
            "r2": round(float(R[0]["r2"]), 4),
            "delta_r2_forma": round(float(R[0]["dr"]), 4),
            "quota_spiegata_forma": round(float(R[0]["quota"]), 4),
            "svf": round(float(R[0]["m2"].params["svf"]), 3),
        },
        "svf": round(float(b["m2"].params["svf"]), 3),
        "coefficienti": {c: round(float(b["m2"].params[c]), 4)
                         for c in b["cols"]},
    }, indent=2, ensure_ascii=False))
    print(f"  analisi/modello_celle_esteso.csv.gz · {len(u):,} celle con "
          f"previsto e residuo")
    print(f"  analisi/modello_esteso.json · i numeri del pannello")
    print(f"\n  R2 {b['r2']:.4f} · deltaR2 forma {b['dr']:+.4f} "
          f"({b['quota']:.1%}) · avanzo sd {u.residuo.std():.3f} °C")
    print("\n  modello.py NON e' toccato: il ramo B1 resta sul dominio A.")


if __name__ == "__main__":
    main()
