"""
equazione.py — scrive per esteso l'equazione del modello di B1.

Serve a una cosa sola: rendere VISIBILE la formula. Il modello non e' una
scatola nera, e' una somma di 19 termini con i numeri scritti sopra. Qui si
stampano tutti — intercetta, coefficienti, medie e deviazioni standard usate
per standardizzare — e poi si ricostruisce a mano la temperatura di una cella
vera, per dimostrare che la somma torna.

USO
    python equazione.py
"""
from __future__ import annotations
import json
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm

from modello import carica, trend, QUANTO, FORMA, GRADO_TREND, BLOCCO_M

# ---------------------------------------------------------------- il modello
d = carica()
u = d[d.urbano].copy()
for c in ("frac_verde", "frac_agricolo", "frac_acqua", "frac_strada"):
    u[c] = u[c].fillna(0.0)
p = u.dropna(subset=QUANTO + FORMA + ["lst"]).copy()
nt = trend(p, GRADO_TREND)

grezzi = QUANTO + FORMA
mu = p[grezzi].mean()
sd = p[grezzi].std()
Z = (p[grezzi] - mu) / sd
Z[nt] = p[nt]

tr = json.load(open("storico/griglia.json"))["transform"]
lato = int(round(BLOCCO_M / tr[0]))
p["blocco"] = (p.riga // lato).astype(str) + "_" + (p.colonna // lato).astype(str)

X = sm.add_constant(Z[nt + grezzi])
m = sm.OLS(p.lst.values, X)
ing = m.fit()
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    rob = m.fit(cov_type="cluster", cov_kwds={"groups": p.blocco.values})

# ------------------------------------------------------- 1. i pezzi, per esteso
print("\n" + "=" * 72)
print("1. L'INTERCETTA — la temperatura della cella media")
print("=" * 72)
print(f"\n  const = {ing.params['const']:+.3f} °C")
print(f"  LST media osservata sulle {len(p):,} celle = {p.lst.mean():.3f} °C")
print("  (coincidono per costruzione: i predittori sono centrati sullo zero)")

print("\n" + "=" * 72)
print("2. IL BLOCCO POSIZIONE — coefficienti NON standardizzati")
print("=" * 72)
print("\n  x e y sono in km dal centro della nuvola di celle.\n")
print(f"  {'termine':<14} {'coefficiente':>14}   significato")
senso = {
    "trend_x1y0": "pendenza ovest-est",
    "trend_x0y1": "pendenza sud-nord",
    "trend_x2y0": "curvatura lungo x",
    "trend_x1y1": "torsione (sella)",
    "trend_x0y2": "curvatura lungo y",
}
for c in nt:
    print(f"  {c:<14} {ing.params[c]:>+14.5f}   {senso[c]}")
print(f"\n  centro della nuvola: x0 = {p.x.mean():.1f} m · y0 = {p.y.mean():.1f} m")

print("\n" + "=" * 72)
print("3. I BLOCCHI QUANTO e CHE FORMA — le dosi, e come si standardizza")
print("=" * 72)
print(f"\n  {'predittore':<22} {'media':>10} {'dev.st.':>10} {'coef':>9} "
      f"{'°C per +1':>11}")
print(f"  {'':<22} {'(mu)':>10} {'(sd)':>10} {'(°C/sd)':>9} "
      f"{'unita grezza':>11}")
print("  " + "-" * 66)
for blocco, nome in ((QUANTO, "QUANTO"), (FORMA, "CHE FORMA")):
    print(f"\n  [{nome}]")
    for c in blocco:
        per_unita = ing.params[c] / sd[c]
        print(f"  {c:<22} {mu[c]:>10.4f} {sd[c]:>10.4f} "
              f"{ing.params[c]:>+9.3f} {per_unita:>+11.3f}")

# ----------------------------------------------- 2. la ricostruzione a mano
print("\n" + "=" * 72)
print("4. LA SOMMA, SU UNA CELLA VERA")
print("=" * 72)

# una cella densa e centrale, cosi' i termini si vedono
cand = p[(p.lambda_p > 0.45) & (p.svf < 0.55) & (p.frac_verde < 0.05)]
riga = cand.sort_values("lst", ascending=False).iloc[len(cand) // 2]

print(f"\n  cella riga {int(riga.riga)}, colonna {int(riga.colonna)} — "
      f"x = {riga.x:.0f} m, y = {riga.y:.0f} m")
print(f"  LST osservata: {riga.lst:.3f} °C\n")

print(f"  {'termine':<24} {'valore grezzo':>14} {'standardizzato':>15} "
      f"{'x coef':>9} {'= °C':>9}")
print("  " + "-" * 74)
tot = ing.params["const"]
print(f"  {'intercetta':<24} {'':>14} {'':>15} {'':>9} "
      f"{ing.params['const']:>+9.3f}")
for c in nt:
    v = riga[c]
    contrib = ing.params[c] * v
    tot += contrib
    print(f"  {c:<24} {v:>14.4f} {'(gia in km)':>15} "
          f"{ing.params[c]:>+9.5f} {contrib:>+9.3f}")
for blocco, nome in ((QUANTO, "QUANTO"), (FORMA, "CHE FORMA")):
    print(f"  [{nome}]")
    for c in blocco:
        v = riga[c]
        z = (v - mu[c]) / sd[c]
        contrib = ing.params[c] * z
        tot += contrib
        print(f"  {c:<24} {v:>14.4f} {z:>+15.3f} "
              f"{ing.params[c]:>+9.3f} {contrib:>+9.3f}")
print("  " + "-" * 74)
print(f"  {'SOMMA = LST prevista':<24} {'':>14} {'':>15} {'':>9} {tot:>+9.3f}")
print(f"  {'LST osservata':<24} {'':>14} {'':>15} {'':>9} {riga.lst:>+9.3f}")
print(f"  {'AVANZO (residuo)':<24} {'':>14} {'':>15} {'':>9} "
      f"{riga.lst - tot:>+9.3f}")

# ------------------------------------------------------------- 3. verifica
print("\n" + "=" * 72)
print("5. VERIFICA — la somma a mano coincide con statsmodels?")
print("=" * 72)
a_mano = (ing.params["const"]
          + (Z[nt + grezzi] * ing.params[nt + grezzi]).sum(axis=1).values)
diff = np.abs(a_mano - ing.fittedvalues)
print(f"\n  celle controllate: {len(diff):,}")
print(f"  scarto massimo fra somma a mano e previsione: {diff.max():.2e} °C")
print(f"  ({'OK' if diff.max() < 1e-9 else 'PROBLEMA'})")

resid = p.lst.values - a_mano
print(f"\n  avanzo medio: {resid.mean():+.2e} °C  (deve essere zero)")
print(f"  avanzo tipico: {resid.std():.3f} °C")
print(f"  deviazione standard della LST: {p.lst.std():.3f} °C")
print(f"  R2 = 1 - (avanzo/totale)^2 = "
      f"{1 - resid.var() / p.lst.values.var():.4f}")

# ------------------------------------------------- 4. dati per la figura
np.savez("/home/claude/analisi/equazione.npz",
         nomi=np.array(nt + grezzi), coef=ing.params[nt + grezzi].values,
         se_ing=ing.bse[nt + grezzi].values, se_bloc=rob.bse[nt + grezzi].values,
         const=ing.params["const"],
         mu=mu.reindex(grezzi).values, sd=sd.reindex(grezzi).values,
         cella=np.array([riga[c] for c in nt + grezzi]),
         cella_lst=riga.lst, cella_riga=riga.riga, cella_colonna=riga.colonna,
         lst_media=p.lst.mean(), lst_sd=p.lst.std(), n=len(p))
print("\n  scritto analisi/equazione.npz per la figura\n")
