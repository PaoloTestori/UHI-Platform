"""
audit_A1b.py — le rurali si sono urbanizzate?
Controllo INTERNO: un artefatto di sito e' locale, quindi una stazione
urbanizzata deve scaldarsi piu' in fretta delle sue pari. Nessun dato esterno.
"""
import numpy as np
import pandas as pd
from air import load_stations

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2003, 2025
COP_MIN = 0.80

st = load_stations("Milano")
classe = {s: "urbana" for s in st["urban"]}
classe.update({s: "rurale" for s in st["rural"]})

df = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
df["idsensore"] = df.idsensore.astype(str)
df = df[df.data.dt.month.isin(MESI)].copy()
df["anno"] = df.data.dt.year
df = df[(df.anno >= ANNO_DA) & (df.anno <= ANNO_A)]

nomi = df.groupby("idsensore").nomestazione.first()

g = (df.dropna(subset=["min"])
       .groupby(["idsensore", "anno"])
       .agg(tmin=("min", "mean"), n=("min", "size"))
       .reset_index())
g = g[g.n >= 92 * COP_MIN]


def trend(x, y):
    """Pendenza, correlazione e t di Student, senza scipy.
    |t| > ~2.1 con una ventina di punti equivale a p < 0.05."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    slope = np.polyfit(x, y, 1)[0]
    r = np.corrcoef(x, y)[0, 1]
    n = len(x)
    t = r * np.sqrt((n - 2) / (1 - r ** 2)) if abs(r) < 1 else np.inf
    return slope, r, t


print(f"TREND DELLE MINIME ESTIVE PER STAZIONE ({ANNO_DA}–{ANNO_A})\n")
print(f"{'stazione':<26} {'classe':<8} {'estati':>7} {'°C/decennio':>12} "
      f"{'r':>7} {'t':>7}")
print("-" * 72)
for sid, q in sorted(g.groupby("idsensore"), key=lambda x: classe.get(x[0], "")):
    if len(q) < 10:
        continue
    slope, r, t = trend(q.anno, q.tmin)
    print(f"{str(nomi.get(sid, sid))[:26]:<26} {classe.get(sid,'—'):<8} "
          f"{len(q):>7} {slope*10:>+12.2f} {r:>7.2f} {t:>+7.2f}")