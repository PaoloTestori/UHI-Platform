"""
modello.py — la forma del costruito aggiunge qualcosa a QUANTO è costruito?

E' la domanda del ramo B1, ridotta a un test che si puo' vincere o perdere.

Senza controlli, la tesi "la morfologia spiega il calore" e' banale: dove c'e'
piu' costruito fa piu' caldo, lo sanno tutti. La versione che vale qualcosa e':

    a parita' di QUANTO suolo e' verde, asfaltato, edificato e coltivato,
    e a parita' di quanto quel verde e' vivo,
    la FORMA del costruito aggiunge ancora potere esplicativo?

Si risponde con due modelli annidati e la differenza di R2 fra i due.

QUATTRO SCELTE, tutte dichiarate.

1. IL TREND DI GRANDE SCALA E' SEMPRE DENTRO. La LST di Milano ha una
   correlazione spaziale che non scende sotto 0.2 nemmeno a 10 km: il campo e'
   dominato dalla centralita' urbana, che non e' morfologia, e' geografia.
   Un polinomio di grado 2 in (x, y) la assorbe (34% della varianza) e porta
   la lunghezza di correlazione del residuo a ~1.25 km. Senza, la morfologia
   si prenderebbe il merito della posizione.

2. ERRORI STANDARD A BLOCCHI DA 1.25 km. E' la lunghezza di correlazione del
   residuo: dentro un blocco le celle non sono osservazioni indipendenti.
   Con l'n ingenuo (9.000 celle) ogni coefficiente esce con |t| a due cifre e
   non significa niente. Lo script stampa i due errori AFFIANCATI, cosi' si
   vede di quanto ci si sarebbe illusi.

3. UNA CATEGORIA DI COPERTURA VA TOLTA. Le frazioni verde + agricolo + acqua
   + strada + edificato + altro fanno quasi 1 per costruzione: messe tutte
   insieme sono quasi collineari e i coefficienti impazziscono. Si toglie
   `frac_altro` (cortili, parcheggi, scali, piazzali) e diventa il
   RIFERIMENTO: ogni coefficiente si legge "rispetto a superficie non
   classificata".

4. SOLO CELLE URBANE CON EDIFICI. Le metriche di forma non esistono dove non
   ci sono edifici, e la domanda riguarda la forma del costruito. Il dominio
   e' quello, e va detto invece di essere nascosto da un fillna(0).

USO
    python modello.py

Legge analisi/{risposta,morfologia,svf,ndvi,landcover}_100m.csv.gz.
Serve statsmodels. Nessuna rete.
"""
from __future__ import annotations
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ANALISI = Path("analisi")
DENTRO = Path("storico")
GRADO_TREND = 2
BLOCCO_M = 1250          # lunghezza di correlazione del residuo

QUANTO = ["lambda_p", "frac_verde", "frac_agricolo", "frac_acqua",
          "frac_strada", "ndvi"]
FORMA = ["svf", "h_media", "h_sd", "elongazione", "convessita",
         "quota_muri_condivisi", "rapporto_facciate"]


def carica() -> pd.DataFrame:
    def leggi(nome):
        p = ANALISI / f"{nome}_100m.csv.gz"
        if not p.exists():
            raise SystemExit(f"manca {p}")
        d = pd.read_csv(p)
        return d.drop(columns=["x", "y"], errors="ignore")

    # La risposta la costruisce risposta.py, che e' l'unico posto dove sta
    # scritta la ricetta (era omogenea, soglie, maschere). Se il file non
    # c'e' ancora lo fabbrica al volo invece di piantarsi.
    from risposta import costruisci
    d = costruisci()
    for nome in ("morfologia", "svf", "ndvi", "landcover"):
        d = d.merge(leggi(nome), on=["riga", "colonna"], how="left")
    doppie = [c for c in d.columns if c.endswith(("_x", "_y"))]
    if doppie:
        raise SystemExit(f"colonne duplicate nel merge: {doppie}")
    return d


def trend(d: pd.DataFrame, grado: int) -> list[str]:
    """Polinomio in (x, y), in chilometri e centrato: assorbe la centralita'."""
    xs = (d.x - d.x.mean()) / 1000
    ys = (d.y - d.y.mean()) / 1000
    nomi = []
    for i in range(1, grado + 1):
        for j in range(i + 1):
            nome = f"trend_x{i - j}y{j}"
            d[nome] = (xs ** (i - j)) * (ys ** j)
            nomi.append(nome)
    return nomi


def vif(X: pd.DataFrame) -> pd.Series:
    """Quanto ogni predittore e' prevedibile dagli altri. Sopra 10 si dice
    che il coefficiente non e' piu' interpretabile da solo."""
    out = {}
    for c in X.columns:
        altri = X.drop(columns=[c])
        r2 = sm.OLS(X[c], sm.add_constant(altri)).fit().rsquared
        out[c] = 1 / max(1 - r2, 1e-12)
    return pd.Series(out).sort_values(ascending=False)


def stima(y, X, blocchi):
    """OLS con due matrici di covarianza: quella ingenua e quella a blocchi."""
    Xc = sm.add_constant(X)
    m = sm.OLS(y, Xc)
    ingenuo = m.fit()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        robusto = m.fit(cov_type="cluster", cov_kwds={"groups": blocchi})
    return ingenuo, robusto


def main() -> None:
    print("\n1. IL DATO\n")
    d = carica()
    print(f"  celle con risposta: {len(d):,}")
    colonne = QUANTO + FORMA
    u = d[d.urbano].copy()
    for c in ("frac_verde", "frac_agricolo", "frac_acqua", "frac_strada"):
        if c in u:
            u[c] = u[c].fillna(0.0)     # fuori dai temi = zero, non ignoto
    pieno = u.dropna(subset=colonne + ["lst"])
    print(f"  di cui urbane: {int(d.urbano.sum()):,}")
    print(f"  urbane con TUTTI i predittori: {len(pieno):,}")
    print(f"  (le escluse sono celle urbane senza edifici: la forma del")
    print(f"   costruito li' non e' definita, e non si finge che valga zero)")

    nomi_trend = trend(pieno, GRADO_TREND)
    tr = json.loads((DENTRO / "griglia.json").read_text())["transform"]
    lato = int(round(BLOCCO_M / tr[0]))
    pieno["blocco"] = ((pieno.riga // lato).astype(str) + "_"
                       + (pieno.colonna // lato).astype(str))
    nb = pieno.blocco.nunique()
    print(f"\n  blocchi spaziali da {BLOCCO_M} m ({lato}x{lato} celle): {nb}")
    print(f"  osservazioni per blocco: mediana "
          f"{pieno.groupby('blocco').size().median():.0f}")

    # standardizzazione: i coefficienti diventano °C per deviazione standard,
    # confrontabili fra loro anche se le unita' sono diverse
    Z = pieno[colonne].apply(lambda s: (s - s.mean()) / s.std())
    Z[nomi_trend] = pieno[nomi_trend]
    y = pieno.lst.values
    bl = pieno.blocco.values

    print("\n\n2. COLLINEARITA' (VIF)\n")
    v = vif(Z[colonne])
    for k, x in v.items():
        segno = "  <- sopra 10" if x > 10 else ""
        print(f"  {k:<24} {x:>7.1f}{segno}")

    print("\n\n3. I MODELLI ANNIDATI\n")
    blocchi_mod = {
        "M0  solo posizione": nomi_trend,
        "M1  + QUANTO":       nomi_trend + QUANTO,
        "M2  + FORMA":        nomi_trend + QUANTO + FORMA,
    }
    risultati = {}
    print(f"  {'modello':<22} {'R2':>7} {'R2 agg.':>9} {'delta R2':>10}")
    prec = None
    for nome, cols in blocchi_mod.items():
        ing, rob = stima(y, Z[cols], bl)
        risultati[nome] = (ing, rob, cols)
        dr = "" if prec is None else f"{ing.rsquared - prec:+10.4f}"
        print(f"  {nome:<22} {ing.rsquared:>7.4f} {ing.rsquared_adj:>9.4f} {dr}")
        prec = ing.rsquared

    ing1 = risultati["M1  + QUANTO"][0]
    ing2 = risultati["M2  + FORMA"][0]
    guadagno = ing2.rsquared - ing1.rsquared
    print(f"\n  LA DOMANDA: la forma aggiunge {guadagno:.4f} di R2 sopra il")
    print(f"  quanto — cioe' spiega un {guadagno / max(1 - ing1.rsquared, 1e-9):.1%}")
    print(f"  di quello che al 'quanto' restava da spiegare.")
    F = ing2.compare_f_test(ing1)
    print(f"\n  test F sui {len(FORMA)} termini di forma: F = {F[0]:.1f}")
    print("  (con l'n ingenuo: sopravvalutato, vedere gli errori a blocchi)")

    print("\n\n4. I COEFFICIENTI DEL MODELLO COMPLETO\n")
    ing, rob, cols = risultati["M2  + FORMA"]
    print("  °C per deviazione standard del predittore\n")
    print(f"  {'predittore':<24} {'coef':>8} {'SE ing.':>9} {'SE bloc.':>9} "
          f"{'t bloc.':>8} {'gonfio':>7}")
    for c in QUANTO + FORMA:
        b = ing.params[c]
        se_i, se_b = ing.bse[c], rob.bse[c]
        print(f"  {c:<24} {b:>+8.3f} {se_i:>9.3f} {se_b:>9.3f} "
              f"{b / se_b:>8.1f} {se_b / se_i:>6.1f}x")
    print("\n  'gonfio' = di quanto l'errore ingenuo sottostimava l'incertezza.")
    print("  E' il prezzo della correlazione spaziale, pagato invece che")
    print("  ignorato.")

    print("\n\n5. IL SEGNO DELLO SVF\n")
    b = ing.params["svf"]
    t = b / rob.bse["svf"]
    grezza = pieno[["svf", "lst"]].corr().iloc[0, 1]
    print(f"  correlazione grezza SVF-LST          {grezza:+.3f}")
    print(f"  coefficiente nel modello completo    {b:+.3f} °C/sd  "
          f"(t a blocchi {t:+.1f})")
    print("\n  B1 prevede POSITIVO sulla LST diurna: piu' cielo aperto, piu'")
    print("  radiazione sul suolo. Se il segno regge dopo aver tolto verde,")
    print("  asfalto, costruito e posizione, e' un'affermazione sulla forma.")

    pieno["residuo"] = ing.resid
    pieno.to_csv(ANALISI / "modello_celle.csv.gz", index=False,
                 compression="gzip")
    print(f"\n\n6. SCRITTO\n\n  {ANALISI}/modello_celle.csv.gz · "
          f"{len(pieno):,} celle con residuo, per la diagnostica.")


if __name__ == "__main__":
    main()
