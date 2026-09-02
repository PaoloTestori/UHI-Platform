"""
audit_A2a.py — la serie giornaliera del divario notturno (Milano).
Nessuna correlazione: solo costruzione e ispezione. t2m arriva dopo.

Sottoinsieme scelto dopo A1:
  urbane  Brera, Juvara, Marche      (copertura piena, stabili)
  rurali  Lacchiarella, San Colombano, Arconate   -- Rodano ESCLUSA (urbanizzata)
Finestra 2015-2025: composizione stabile, niente problemi di omogeneita'.
"""
import numpy as np
import pandas as pd

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2015, 2025

URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]

df = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
df = df[df.data.dt.month.isin(MESI)].copy()
df["anno"] = df.data.dt.year
df = df[(df.anno >= ANNO_DA) & (df.anno <= ANNO_A)]
df = df.dropna(subset=["min"])

# --- media di classe per notte, con il conteggio delle stazioni attive -----
def classe(nomi, etichetta):
    q = df[df.nomestazione.isin(nomi)]
    g = q.groupby("data")["min"].agg(["mean", "size"])
    return g.rename(columns={"mean": etichetta, "size": f"n_{etichetta}"})

d = classe(URBANE, "urb").join(classe(RURALI, "rur"), how="inner")
d["gap"] = d.urb - d.rur
d["anno"] = d.index.year

print(f"NOTTI TOTALI: {len(d)}  ({d.index.min().date()} → {d.index.max().date()})\n")

# --- 1. composizione: quante stazioni reggono ogni notte ------------------
print("COMPOSIZIONE (notti per numero di stazioni attive)")
comp = d.groupby(["n_urb", "n_rur"]).size().rename("notti")
print(comp.to_string(), "\n")
piene = d[(d.n_urb == len(URBANE)) & (d.n_rur == len(RURALI))]
print(f"notti con TUTTE le stazioni: {len(piene)}/{len(d)} "
      f"({len(piene)/len(d):.0%})\n")

# --- 2. copertura per anno -------------------------------------------------
print("PER ANNO")
print(f"{'anno':<6} {'notti':>6} {'gap medio':>10} {'dev.std':>8} "
      f"{'min':>7} {'max':>7}")
print("-" * 50)
for anno, q in d.groupby("anno"):
    print(f"{anno:<6} {len(q):>6} {q.gap.mean():>+10.2f} {q.gap.std():>8.2f} "
          f"{q.gap.min():>+7.1f} {q.gap.max():>+7.1f}")

# --- 3. distribuzione del divario -----------------------------------------
print(f"\nDISTRIBUZIONE DEL DIVARIO (tutte le {len(d)} notti)")
for p in (1, 5, 25, 50, 75, 95, 99):
    print(f"  {p:>2}° percentile : {np.percentile(d.gap, p):+.2f} °C")
print(f"  media          : {d.gap.mean():+.2f} °C")
print(f"  notti negative : {(d.gap < 0).sum()} "
      f"({(d.gap < 0).mean():.1%})")

# --- 4. le notti estreme: sono reali o sono errori? -----------------------
print("\n5 NOTTI CON DIVARIO PIU' ALTO")
print(d.nlargest(5, "gap")[["urb", "rur", "gap", "n_urb", "n_rur"]].round(1).to_string())
print("\n5 NOTTI CON DIVARIO PIU' BASSO")
print(d.nsmallest(5, "gap")[["urb", "rur", "gap", "n_urb", "n_rur"]].round(1).to_string())