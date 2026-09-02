"""
A2b_confondente.py — il legame caldo/divario sopravvive a parità di sinottica?

Le ondate di calore arrivano con anticicloni: cielo sereno e vento debole
massimizzano l'UHI di per sé. Qui si stratifica per vento e nuvole e si guarda
se il gradiente col caldo resta DENTRO ogni strato.
Include anche il test t2m del giorno precedente (ipotesi accumulo).
"""
import numpy as np
import pandas as pd
from climate_context import fetch_era5

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2015, 2025
URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
LAT, LON = 45.40, 9.15
NOTTE_UTC = (19, 4)

# --- divario per notte -----------------------------------------------------
df = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
df = df[df.data.dt.month.isin(MESI)].copy()
df["anno"] = df.data.dt.year
df = df[(df.anno >= ANNO_DA) & (df.anno <= ANNO_A)].dropna(subset=["min"])

def classe(nomi, et):
    g = df[df.nomestazione.isin(nomi)].groupby("data")["min"].agg(["mean", "size"])
    return g.rename(columns={"mean": et, "size": f"n_{et}"})

d = classe(URBANE, "urb").join(classe(RURALI, "rur"), how="inner")
d = d[(d.n_urb == 3) & (d.n_rur == 3)]
d["gap"] = d.urb - d.rur

# --- ERA5: aggregati sulla NOTTE (19-04 UTC = 21-06 locali) ---------------
era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
idx = era.index
g_notte = idx.normalize().tz_localize(None)
g_notte = g_notte.where(idx.hour < NOTTE_UTC[1], g_notte + pd.Timedelta(days=1))
in_notte = (idx.hour >= NOTTE_UTC[0]) | (idx.hour < NOTTE_UTC[1])

notte = era[in_notte].groupby(g_notte[in_notte]).agg(
    t2m_notte=("temperature_2m", "mean"),
    vento=("wind_speed_10m", "mean"),
    nuvole=("cloud_cover", "mean"),
)

# t2m diurna del giorno PRECEDENTE: e' quella che ha caricato il tessuto
# (la minima di D nasce dalla notte D-1 -> D)
giorno = era.groupby(idx.normalize().tz_localize(None))["temperature_2m"].mean()
notte["t2m_prec"] = giorno.reindex(notte.index - pd.Timedelta(days=1)).values
notte["t2m_giorno"] = giorno.reindex(notte.index).values

d = d.join(notte).dropna(subset=["t2m_notte", "vento", "nuvole", "t2m_prec"])
print(f"notti utilizzabili: {len(d)}\n")


def spearman(x, y):
    rx, ry = pd.Series(x).rank().values, pd.Series(y).rank().values
    rho = np.corrcoef(rx, ry)[0, 1]
    n = len(x)
    t = rho * np.sqrt((n - 2) / (1 - rho ** 2)) if abs(rho) < 1 else np.inf
    return rho, t


# --- 1. quale definizione di "caldo" predice meglio? ----------------------
print("QUALE t2m PREDICE IL DIVARIO\n")
print(f"{'variabile':<22} {'rho':>7} {'t':>8}")
print("-" * 40)
for v in ("t2m_notte", "t2m_giorno", "t2m_prec"):
    rho, t = spearman(d[v], d.gap)
    print(f"{v:<22} {rho:>+7.2f} {t:>+8.1f}")

# --- 2. i confondenti sono davvero legati al caldo? ------------------------
print("\n\nI CONFONDENTI (verifica che il problema esista)\n")
print(f"{'relazione':<28} {'rho':>7}")
print("-" * 38)
for v in ("vento", "nuvole"):
    print(f"{'gap ~ ' + v:<28} {spearman(d[v], d.gap)[0]:>+7.2f}")
    print(f"{'t2m_prec ~ ' + v:<28} {spearman(d[v], d[v.replace(v,'t2m_prec')])[0] if False else spearman(d.t2m_prec, d[v])[0]:>+7.2f}")

# --- 3. STRATIFICAZIONE: il gradiente resta dentro ogni strato? -----------
d["str_vento"] = pd.qcut(d.vento, 3, labels=["calmo", "medio", "ventoso"])
d["str_nuv"] = pd.qcut(d.nuvole, 3, labels=["sereno", "misto", "coperto"])
d["str_caldo"] = pd.qcut(d.t2m_prec, 3, labels=["fresco", "medio", "caldo"])

for strato, etichetta in (("str_vento", "VENTO"), ("str_nuv", "NUVOLOSITÀ")):
    print(f"\n\nDIVARIO MEDIO per {etichetta} × CALDO (t2m giorno prec.)")
    tab = d.pivot_table(index=strato, columns="str_caldo", values="gap",
                        aggfunc="mean", observed=True).round(2)
    cnt = d.pivot_table(index=strato, columns="str_caldo", values="gap",
                        aggfunc="size", observed=True)
    print(tab.to_string())
    print(f"\n  (notti per cella)")
    print(cnt.to_string())
    # rho dentro ogni strato
    print(f"\n  rho(gap, t2m_prec) DENTRO ogni strato:")
    for s, q in d.groupby(strato, observed=True):
        rho, t = spearman(q.t2m_prec, q.gap)
        print(f"    {str(s):<10} n={len(q):>4}  rho={rho:+.2f}  t={t:+.1f}")