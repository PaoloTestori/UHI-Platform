"""
A4b_zavattari.py — la variabilità in eccesso di Zavattari è guasto o morfologia?
Casuale => problema di stazione. Strutturata sul meteo => risposta del sito.
"""
import numpy as np
import pandas as pd
from climate_context import fetch_era5

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2015, 2025
URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche",
          "Milano P.zza Zavattari"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
SOSPETTA = "Milano P.zza Zavattari"
LAT, LON = 45.40, 9.15
NOTTE_UTC = (19, 4)

st = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
st = st[st.data.dt.month.isin(MESI)]
st = st[(st.data.dt.year >= ANNO_DA) & (st.data.dt.year <= ANNO_A)]
piv = (st.dropna(subset=["min"])
         .pivot_table(index="data", columns="nomestazione", values="min")
         [URBANE + RURALI].dropna())

gap = piv[URBANE].sub(piv[RURALI].mean(axis=1), axis=0)
altre = [u for u in URBANE if u != SOSPETTA]
# scarto di Zavattari dalle altre tre urbane: il clima comune si cancella
d = (gap[SOSPETTA] - gap[altre].mean(axis=1)).rename("scarto")
print(f"notti: {len(d)}   scarto medio: {d.mean():+.2f} °C   "
      f"dev.std: {d.std():.2f}\n")

# --- 1. deriva o gradino? -------------------------------------------------
print("SCARTO PER ANNO (deriva graduale o salto secco?)\n")
print(f"{'anno':<6} {'notti':>6} {'scarto':>8} {'dev.std':>9}")
print("-" * 34)
for anno, q in d.groupby(d.index.year):
    print(f"{anno:<6} {len(q):>6} {q.mean():>+8.2f} {q.std():>9.2f}")

# --- 2. code anomale -------------------------------------------------------
print("\n\nDISTRIBUZIONE DELLO SCARTO")
for p in (1, 5, 25, 50, 75, 95, 99):
    print(f"  {p:>2}° percentile : {np.percentile(d, p):+.2f}")
fuori = d[np.abs(d - d.mean()) > 3 * d.std()]
print(f"  oltre 3 sigma  : {len(fuori)} notti ({len(fuori)/len(d):.1%})")

# --- 3. la variabilità è spiegata dal meteo? ------------------------------
era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
idx = era.index
gn = idx.normalize().tz_localize(None)
gn = gn.where(idx.hour < NOTTE_UTC[1], gn + pd.Timedelta(days=1))
inn = (idx.hour >= NOTTE_UTC[0]) | (idx.hour < NOTTE_UTC[1])
meteo = era[inn].groupby(gn[inn]).agg(nuvole=("cloud_cover", "mean"),
                                      vento=("wind_speed_10m", "mean"))
m = pd.concat([d, meteo], axis=1).dropna()

def spearman(x, y):
    rx, ry = pd.Series(x).rank().values, pd.Series(y).rank().values
    rho = np.corrcoef(rx, ry)[0, 1]
    t = rho * np.sqrt((len(x) - 2) / (1 - rho ** 2)) if abs(rho) < 1 else np.inf
    return rho, t

print("\n\nLO SCARTO DIPENDE DALLE CONDIZIONI?\n")
for v in ("nuvole", "vento"):
    rho, t = spearman(m[v], m.scarto)
    print(f"  scarto ~ {v:<8} rho={rho:+.2f}  |t|={abs(t):.1f}")

print("\nscarto medio per terzile:")
for v in ("nuvole", "vento"):
    q = pd.qcut(m[v], 3, labels=["basso", "medio", "alto"])
    tab = m.groupby(q, observed=True).scarto.agg(["mean", "std", "size"]).round(2)
    print(f"\n  {v}:")
    print(tab.to_string())

# --- 4. la variabilità in eccesso resta a parità di condizioni? ----------
print("\n\nDEV.STD DELLE COPPIE, TUTTE LE NOTTI vs NOTTI IDEALI\n")
ideali = m[(m.nuvole <= m.nuvole.quantile(0.33)) &
           (m.vento <= m.vento.quantile(0.33))].index
print(f"{'coppia':<44} {'tutte':>8} {'ideali':>8}")
print("-" * 62)
for i, a in enumerate(URBANE):
    for b in URBANE[i + 1:]:
        dd = gap[a] - gap[b]
        print(f"{a[:20]+' - '+b[:20]:<44} {dd.std():>8.2f} "
              f"{dd.loc[dd.index.intersection(ideali)].std():>8.2f}")