"""
A2_correlazione.py — il divario notturno cresce con il caldo?
Contrasto col ramo satellitare, dove SUHII vs t2m dava rho ~= 0.

Regola: la misura del caldo dev'essere INDIPENDENTE dal divario. Usiamo t2m
ERA5 sul punto rurale (lo stesso del ramo satellitare), non la minima rurale:
correlare una differenza con un suo termine genera rho spurio.
"""
import numpy as np
import pandas as pd
from climate_context import fetch_era5

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2015, 2025
URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]

LAT, LON = 45.40, 9.15          # punto nell'anello rurale, come nel ramo satellitare
NOTTE_UTC = (19, 4)             # 21:00-06:00 locali d'estate = 19-04 UTC

# --- 1. divario per notte (solo notti a composizione piena) ---------------
df = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
df = df[df.data.dt.month.isin(MESI)].copy()
df["anno"] = df.data.dt.year
df = df[(df.anno >= ANNO_DA) & (df.anno <= ANNO_A)].dropna(subset=["min"])

def classe(nomi, et):
    g = df[df.nomestazione.isin(nomi)].groupby("data")["min"].agg(["mean", "size"])
    return g.rename(columns={"mean": et, "size": f"n_{et}"})

d = classe(URBANE, "urb").join(classe(RURALI, "rur"), how="inner")
d = d[(d.n_urb == len(URBANE)) & (d.n_rur == len(RURALI))]   # composizione piena
d["gap"] = d.urb - d.rur

# --- 2. t2m ERA5: due definizioni del "quanto era calda quella notte" -----
era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
t = era["temperature_2m"]

# notturna: la notte etichettata col giorno in cui FINISCE (come le minime).
# Le ore >= 19 UTC appartengono alla notte del giorno DOPO.
idx = t.index
giorno_notte = idx.normalize().tz_localize(None)
giorno_notte = giorno_notte.where(idx.hour < NOTTE_UTC[1],
                                  giorno_notte + pd.Timedelta(days=1))
in_notte = (idx.hour >= NOTTE_UTC[0]) | (idx.hour < NOTTE_UTC[1])
t2m_notte = (t[in_notte].groupby(giorno_notte[in_notte]).mean()
             .rename("t2m_notte"))

# giornaliera: la definizione usata sul ramo satellitare
t2m_giorno = t.groupby(idx.normalize().tz_localize(None)).mean().rename("t2m_giorno")

d = d.join(t2m_notte).join(t2m_giorno).dropna(subset=["t2m_notte", "t2m_giorno"])
print(f"notti con divario e t2m: {len(d)}\n")


# --- 3. Spearman senza scipy ----------------------------------------------
def spearman(x, y):
    """rho di Spearman = Pearson sui ranghi. t di Student per la significativita'."""
    rx = pd.Series(x).rank().values
    ry = pd.Series(y).rank().values
    rho = np.corrcoef(rx, ry)[0, 1]
    n = len(x)
    t = rho * np.sqrt((n - 2) / (1 - rho ** 2)) if abs(rho) < 1 else np.inf
    return rho, t


print("CORRELAZIONE DI SPEARMAN\n")
print(f"{'relazione':<28} {'rho':>7} {'t':>8}")
print("-" * 46)
for var in ("t2m_notte", "t2m_giorno"):
    for y in ("gap", "urb", "rur"):
        rho, tt = spearman(d[var], d[y])
        print(f"{y:>4} ~ {var:<21} {rho:>+7.2f} {tt:>+8.1f}")

# --- 4. medie per terzile: la lettura fisica ------------------------------
print("\n\nDIVARIO PER TERZILE DI TEMPERATURA NOTTURNA (t2m)")
q = pd.qcut(d.t2m_notte, 3, labels=["notti fresche", "medie", "notti calde"])
print(d.groupby(q, observed=True)[["t2m_notte", "urb", "rur", "gap"]]
       .agg(["mean", "count"]).round(2).to_string())

# --- 5. versione a soglia: la frase comunicabile --------------------------
soglia = d.t2m_notte.quantile(0.90)
calde = d[d.t2m_notte >= soglia]
resto = d[d.t2m_notte < soglia]
print(f"\n\nNOTTI DA ONDATA DI CALORE (t2m notturna >= 90° percentile = {soglia:.1f} °C)")
print(f"  {len(calde)} notti calde : divario medio {calde.gap.mean():+.2f} °C")
print(f"  {len(resto)} altre notti : divario medio {resto.gap.mean():+.2f} °C")
print(f"  differenza          : {calde.gap.mean() - resto.gap.mean():+.2f} °C")