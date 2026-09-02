"""
A4d_incertezza.py — i guadagni nelle notti favorevoli reggono all'errore?
Due livelli: guadagno per stazione, e differenza di guadagno fra stazioni
(quest'ultima è il test vero: appaiata sulle stesse notti, molto più potente).
"""
import numpy as np
import pandas as pd
from climate_context import fetch_era5

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2019, 2025
URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche",
          "Milano P.zza Zavattari"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
LAT, LON = 45.40, 9.15
NOTTE_UTC = (19, 4)

st = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
st = st[st.data.dt.month.isin(MESI)]
st = st[(st.data.dt.year >= ANNO_DA) & (st.data.dt.year <= ANNO_A)]
piv = (st.dropna(subset=["min"])
         .pivot_table(index="data", columns="nomestazione", values="min")
         [URBANE + RURALI].dropna())
gap = piv[URBANE].sub(piv[RURALI].mean(axis=1), axis=0)

era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
idx = era.index
gn = idx.normalize().tz_localize(None)
gn = gn.where(idx.hour < NOTTE_UTC[1], gn + pd.Timedelta(days=1))
inn = (idx.hour >= NOTTE_UTC[0]) | (idx.hour < NOTTE_UTC[1])
meteo = era[inn].groupby(gn[inn]).agg(nuvole=("cloud_cover", "mean"),
                                      vento=("wind_speed_10m", "mean"))
g = gap.join(meteo).dropna()

msk = (g.nuvole <= g.nuvole.quantile(0.33)) & (g.vento <= g.vento.quantile(0.33))
ID, RE = g[msk], g[~msk]          # insiemi DISGIUNTI
print(f"notti ideali {len(ID)} · resto {len(RE)}\n")


def diff_medie(a, b):
    """Differenza fra due medie indipendenti, con errore standard."""
    d = a.mean() - b.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return d, se


# --- 1. guadagno per stazione --------------------------------------------
print("GUADAGNO NELLE NOTTI FAVOREVOLI (ideali meno resto)\n")
print(f"{'stazione':<26} {'guadagno':>10} {'err.std':>9} {'|t|':>7}")
print("-" * 56)
for s in URBANE:
    d, se = diff_medie(ID[s], RE[s])
    print(f"{s[:26]:<26} {d:>+10.2f} {se:>9.2f} {abs(d/se):>7.1f}")

# --- 2. il test vero: la DIFFERENZA fra stazioni cambia? -----------------
# appaiata sulla stessa notte: la variabilita' comune (meteo, stagione) sparisce
print("\n\nLA DIFFERENZA FRA STAZIONI SI AMPLIA NELLE NOTTI FAVOREVOLI?\n")
print(f"{'coppia':<40} {'resto':>7} {'ideali':>8} {'Δ':>7} {'err':>6} {'|t|':>6}")
print("-" * 78)
for i, a in enumerate(URBANE):
    for b in URBANE[i + 1:]:
        dif = g[a] - g[b]
        d_id, d_re = dif[msk], dif[~msk]
        delta, se = diff_medie(d_id, d_re)
        print(f"{a[:18]+' - '+b[:18]:<40} {d_re.mean():>+7.2f} "
              f"{d_id.mean():>+8.2f} {delta:>+7.2f} {se:>6.2f} {abs(delta/se):>6.1f}")