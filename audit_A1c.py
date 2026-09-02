"""
audit_A1c.py — Rodano sotto esame.
Test 1: serie delle differenze (Rodano - media altre rurali) -> deriva o gradino?
Test 2: trend delle MINIME vs delle MASSIME -> firma di sito o clima regionale?
"""
import numpy as np
import pandas as pd
from air import load_stations

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2003, 2025
COP_MIN = 0.80
SOSPETTA = "Rodano v.Turati"

st = load_stations("Milano")
rurali = set(st["rural"])

df = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
df["idsensore"] = df.idsensore.astype(str)
df = df[df.data.dt.month.isin(MESI)].copy()
df["anno"] = df.data.dt.year
df = df[(df.anno >= ANNO_DA) & (df.anno <= ANNO_A) & df.idsensore.isin(rurali)]

# medie estive per stazione/anno, solo estati ben coperte
g = (df.dropna(subset=["min"])
       .groupby(["idsensore", "nomestazione", "anno"])
       .agg(tmin=("min", "mean"), tmax=("max", "mean"), n=("min", "size"))
       .reset_index())
g = g[g.n >= 92 * COP_MIN]

# Magenta entra nel 2019: fuori, sporcherebbe il riferimento
g = g[g.nomestazione != "Magenta cascina Mainaga"]

# solo le estati presenti in TUTTE le stazioni (confronto equo)
conta = g.groupby("anno").nomestazione.nunique()
anni_ok = conta[conta == g.nomestazione.nunique()].index
g = g[g.anno.isin(anni_ok)]
print(f"estati comuni a tutte le rurali: {len(anni_ok)} "
      f"({anni_ok.min()}–{anni_ok.max()})\n")


def trend(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    slope = np.polyfit(x, y, 1)[0]
    r = np.corrcoef(x, y)[0, 1]
    t = r * np.sqrt((len(x) - 2) / (1 - r ** 2)) if abs(r) < 1 else np.inf
    return slope, t


# --- TEST 2: minime vs massime -------------------------------------------
print("TEST 2 — trend MINIME vs MASSIME (°C/decennio)\n")
print(f"{'stazione':<26} {'min':>8} {'max':>8}   {'min-max':>8}")
print("-" * 56)
for nome, q in g.groupby("nomestazione"):
    s_min, _ = trend(q.anno, q.tmin)
    s_max, _ = trend(q.anno, q.tmax)
    flag = "  <-- sospetta" if nome == SOSPETTA else ""
    print(f"{nome[:26]:<26} {s_min*10:>+8.2f} {s_max*10:>+8.2f}   "
          f"{(s_min-s_max)*10:>+8.2f}{flag}")

# --- TEST 1: serie delle differenze --------------------------------------
piv = g.pivot(index="anno", columns="nomestazione", values="tmin")
altre = [c for c in piv.columns if c != SOSPETTA]
diff = piv[SOSPETTA] - piv[altre].mean(axis=1)

s, t = trend(diff.index, diff.values)
print(f"\n\nTEST 1 — {SOSPETTA} meno la media delle altre rurali")
print(f"deriva: {s*10:+.2f} °C/decennio (t={t:+.2f})\n")
print(f"{'anno':<6} {'differenza':>11}   {'scarto dalla media':>20}")
print("-" * 44)
m = diff.mean()
for anno, v in diff.items():
    barra = "#" * int(abs(v - m) * 20)
    print(f"{anno:<6} {v:>+11.2f}   {v-m:>+8.2f} {barra}")