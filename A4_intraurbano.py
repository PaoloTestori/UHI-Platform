"""
A4_intraurbano.py — le quattro urbane si differenziano fra loro?
Non basta la classifica: serve sapere se gli scarti superano il rumore.
"""
import numpy as np
import pandas as pd
from climate_context import fetch_era5

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2015, 2025
URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche",
          "Milano P.zza Zavattari"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
LAT, LON = 45.40, 9.15
NOTTE_UTC = (19, 4)

st = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
st = st[st.data.dt.month.isin(MESI)]
st = st[(st.data.dt.year >= ANNO_DA) & (st.data.dt.year <= ANNO_A)]
st = st.dropna(subset=["min"])

# matrice notti x stazioni: solo le notti in cui TUTTE trasmettono
piv = st.pivot_table(index="data", columns="nomestazione", values="min")
piv = piv[URBANE + RURALI].dropna()
print(f"notti con tutte le stazioni: {len(piv)}\n")

rur = piv[RURALI].mean(axis=1)
gap = piv[URBANE].sub(rur, axis=0)          # divario di ciascuna urbana

# --- 1. classifica, con l'incertezza accanto ------------------------------
print("DIVARIO MEDIO PER STAZIONE URBANA\n")
print(f"{'stazione':<26} {'divario':>9} {'dev.std':>9} {'err.std':>9}")
print("-" * 58)
for s in URBANE:
    m, sd = gap[s].mean(), gap[s].std()
    print(f"{s[:26]:<26} {m:>+9.2f} {sd:>9.2f} {sd/np.sqrt(len(gap)):>9.3f}")
print(f"\nescursione fra la prima e l'ultima: "
      f"{gap.mean().max() - gap.mean().min():.2f} °C")

# --- 2. il confronto che conta: scarto fra stazioni vs rumore notturno ----
print("\n\nDIFFERENZE FRA COPPIE (la stessa notte)\n")
print(f"{'coppia':<40} {'media':>8} {'dev.std':>9} {'|t|':>7}")
print("-" * 68)
for i, a in enumerate(URBANE):
    for b in URBANE[i + 1:]:
        d = gap[a] - gap[b]
        t = d.mean() / (d.std() / np.sqrt(len(d)))
        print(f"{a[:18]+' - '+b[:18]:<40} {d.mean():>+8.2f} "
              f"{d.std():>9.2f} {abs(t):>7.1f}")

# --- 3. la differenziazione emerge nelle notti favorevoli? ---------------
era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
idx = era.index
gn = idx.normalize().tz_localize(None)
gn = gn.where(idx.hour < NOTTE_UTC[1], gn + pd.Timedelta(days=1))
inn = (idx.hour >= NOTTE_UTC[0]) | (idx.hour < NOTTE_UTC[1])
meteo = era[inn].groupby(gn[inn]).agg(nuvole=("cloud_cover", "mean"),
                                      vento=("wind_speed_10m", "mean"))
g = gap.join(meteo).dropna()

# notti "ideali": cielo sereno E vento debole (terzili bassi)
ideali = g[(g.nuvole <= g.nuvole.quantile(0.33)) &
           (g.vento <= g.vento.quantile(0.33))]
print(f"\n\nNOTTI SERENE E CALME: {len(ideali)} su {len(g)}\n")
print(f"{'stazione':<26} {'tutte':>9} {'ideali':>9} {'differenza':>11}")
print("-" * 58)
for s in URBANE:
    print(f"{s[:26]:<26} {g[s].mean():>+9.2f} {ideali[s].mean():>+9.2f} "
          f"{ideali[s].mean()-g[s].mean():>+11.2f}")
print(f"\nescursione fra stazioni — tutte le notti: "
      f"{g[URBANE].mean().max()-g[URBANE].mean().min():.2f} °C")
print(f"escursione fra stazioni — notti ideali : "
      f"{ideali[URBANE].mean().max()-ideali[URBANE].mean().min():.2f} °C")