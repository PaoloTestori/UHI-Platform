"""
modello_alberi.py — gli alberi nella geometria aggiungono qualcosa al modello
di B1?

C1, quarto passo: la prova. svf_alberi.py ha calcolato, cella per cella, lo
SVF con gli alberi e l'ombra all'ora dello scatto. Qui si mettono nel
modello di B1 (modello.py: stessa risposta, stesso dominio, stesso trend,
stessi errori a blocchi) e si guarda se spiegano qualcosa che il modello non
sapeva gia'.

LE PREVISIONI, scritte il 29 settembre prima di far girare svf_alberi.py sui
dati e prima di questo script:

  1. lo SVF con gli alberi, al posto di quello di B1: segno positivo, |t| a
     blocchi > 3, e un R2 che cambia meno di +-0,005;
  2. l'ombra, aggiunta al modello di B1: segno negativo, |t| > 2, e un R2
     che sale meno di 0,01;
  3. la regola: «gli alberi nella geometria servono per la LST di giorno» se
     la 1 o la 2 portano almeno +0,005 di R2 con |t| >= 3. Altrimenti
     restano per la notte e per le persone.

LE VARIANTI, tutte sulle STESSE celle (quelle dove resta del suolo visto
dall'alto: se una cella e' tutta tetti e chiome, lo SVF del suolo non esiste).

  A  B1 com'e'
  B  SVF degli edifici, ma solo sul suolo visto dall'alto
     -> separa l'effetto di togliere gli osservatori sotto le chiome...
  C  SVF con gli alberi
     -> ...dall'effetto delle chiome come ostacoli
  D  B1 + ombra
  E  SVF con gli alberi + ombra
  F  B1 + frazione di chioma

USO
    python modello_alberi.py

Legge i file di B1 (tramite carica() di modello.py) e
analisi/svf_alberi_100m.csv.gz. Serve statsmodels. Nessuna rete.
"""
from __future__ import annotations
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from modello import carica, trend, stima, vif, QUANTO, FORMA, GRADO_TREND, BLOCCO_M

ANALISI = Path("analisi")
DENTRO = Path("storico")
SOGLIA_R2 = 0.005
SOGLIA_T = 3.0


def dominio_b1() -> pd.DataFrame:
    """Le celle e le colonne di B1, costruite come in modello.py."""
    d = carica()
    u = d[d.urbano].copy()
    for c in ("frac_verde", "frac_agricolo", "frac_acqua", "frac_strada"):
        u[c] = u[c].fillna(0.0)
    pieno = u.dropna(subset=QUANTO + FORMA + ["lst"]).copy()
    trend(pieno, GRADO_TREND)
    tr = json.loads((DENTRO / "griglia.json").read_text())["transform"]
    lato = int(round(BLOCCO_M / tr[0]))
    pieno["blocco"] = ((pieno.riga // lato).astype(str) + "_"
                       + (pieno.colonna // lato).astype(str))
    return pieno


def adatta(d: pd.DataFrame, colonne: list[str]):
    nomi_trend = [c for c in d.columns if c.startswith("trend_")]
    Z = d[colonne].apply(lambda s: (s - s.mean()) / s.std())
    Z[nomi_trend] = d[nomi_trend]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return stima(d.lst.to_numpy(), Z, d.blocco.to_numpy())


def main() -> None:
    print("\n1. IL MODELLO DI B1, RIFATTO\n")
    b1 = dominio_b1()
    ing, rob = adatta(b1, QUANTO + FORMA)
    print(f"  {len(b1):,} celle · R2 {ing.rsquared:.4f} · SVF "
          f"{ing.params['svf']:+.3f} °C/sd (t {ing.params['svf'] / rob.bse['svf']:+.1f})")
    print("  (sintesi_svf_modello.md riporta R2 0,5097 e SVF +0,400)")

    a = pd.read_csv(ANALISI / "svf_alberi_100m.csv.gz").drop(columns=["x", "y"])
    d = b1.merge(a, on=["riga", "colonna"], how="left",
                 suffixes=("", "_alberi"))
    scarto = float((d.svf_edifici - d.svf).abs().max())
    print(f"\n  lo SVF degli edifici di svf_alberi.py contro quello di B1: "
          f"scarto massimo {scarto:.4f}")
    d = d.dropna(subset=["svf_alberi", "ombra"])
    print(f"  celle con del suolo visto dall'alto: {len(d):,} su {len(b1):,}")
    print(f"\n  in queste celle, mediane: frac_chioma {d.frac_chioma.median():.3f}"
          f" · SVF {d.svf.median():.3f} -> con gli alberi "
          f"{d.svf_alberi.median():.3f} · ombra {d.ombra.median():.3f}")
    print("  correlazioni: "
          f"svf_alberi-ndvi {d[['svf_alberi', 'ndvi']].corr().iloc[0, 1]:+.2f} · "
          f"ombra-svf {d[['ombra', 'svf']].corr().iloc[0, 1]:+.2f} · "
          f"ombra-lst {d[['ombra', 'lst']].corr().iloc[0, 1]:+.2f}")

    print("\n\n2. LE VARIANTI, sulle stesse celle\n")
    base = QUANTO + FORMA
    senza_svf = [c for c in base if c != "svf"]
    varianti = {
        "A  B1 com'e'":                    (base, None),
        "B  SVF edifici, suolo visto":     (senza_svf + ["svf_edifici_vista"], "svf_edifici_vista"),
        "C  SVF con gli alberi":           (senza_svf + ["svf_alberi"], "svf_alberi"),
        "D  B1 + ombra":                   (base + ["ombra"], "ombra"),
        "E  SVF con alberi + ombra":       (senza_svf + ["svf_alberi", "ombra"], "ombra"),
        "F  B1 + frazione di chioma":      (base + ["frac_chioma"], "frac_chioma"),
    }
    print(f"  {'variante':<34} {'R2':>7} {'delta':>8}   {'la variabile nuova':<20}"
          f" {'°C/sd':>7} {'t':>6}   {'ndvi':>6}")
    r2_a, esiti = None, {}
    for nome, (cols, nuova) in varianti.items():
        ing, rob = adatta(d, cols)
        r2_a = ing.rsquared if r2_a is None else r2_a
        riga = f"  {nome:<34} {ing.rsquared:>7.4f} {ing.rsquared - r2_a:>+8.4f}"
        if nuova:
            b, t = ing.params[nuova], ing.params[nuova] / rob.bse[nuova]
            esiti[nome[0]] = (ing.rsquared - r2_a, b, t)
            riga += f"   {nuova:<20} {b:>+7.3f} {t:>+6.1f}"
        else:
            b, t = ing.params["svf"], ing.params["svf"] / rob.bse["svf"]
            riga += f"   {'svf':<20} {b:>+7.3f} {t:>+6.1f}"
        riga += f"   {ing.params['ndvi']:>+6.3f}"
        print(riga)
        if nome.startswith("E"):
            v = vif(d[cols].apply(lambda s: (s - s.mean()) / s.std()))
            vif_e = v.head(3)

    print("\n  VIF piu' alti nella variante E: "
          + " · ".join(f"{k} {x:.1f}" for k, x in vif_e.items()))

    print("\n\n3. IL VERDETTO, con la regola scritta prima\n")
    for k, nome in (("C", "SVF con gli alberi al posto di B1"),
                    ("D", "ombra aggiunta a B1")):
        dr, b, t = esiti[k]
        passa = dr >= SOGLIA_R2 and abs(t) >= SOGLIA_T
        print(f"  {nome:<36} delta R2 {dr:+.4f} · t {t:+.1f} -> "
              f"{'SUPERA la soglia' if passa else 'sotto la soglia'}")
    servono = any(esiti[k][0] >= SOGLIA_R2 and abs(esiti[k][2]) >= SOGLIA_T
                  for k in ("C", "D"))
    print("\n  " + ("Gli alberi nella geometria SERVONO per la LST di giorno."
                    if servono else
                    "Per la LST di giorno gli alberi nella geometria NON servono:\n"
                    "  restano per la notte (D1) e per le persone (P5)."))


if __name__ == "__main__":
    main()
