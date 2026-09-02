"""
A5_ciclo_orario.py — il ciclo delle 24 ore, una curva per stazione urbana.
Non il ciclo di Oke generico, ma la verifica oraria di A4d: se le urbane si
differenziano per SENSIBILITA' alle condizioni, il ventaglio deve aprirsi
nelle notti serene e calme e restare chiuso nelle altre.

Convenzioni (come sul ramo Bologna):
  - ore in ORA SOLARE (UTC+1), come pubblica ARPA: non si converte, si dichiara
  - finestra 15:00 -> 14:00 del giorno dopo, cosi' la notte resta intera
  - la finestra e' etichettata col giorno del MATTINO (quello della minima)
"""
"""
A5b_ciclo_orario.py — il ciclo orario su serie lunga (2019-2025).
Verifica se la chiusura notturna del ventaglio regge fuori dalle 9 notti.
"""
import numpy as np
import pandas as pd
from pathlib import Path
from climate_context import fetch_era5

CARTELLA = Path("Arpa-Citta/milano/orari 2002 2026/")
ANNO_DA, ANNO_A = 2019, 2025
MESI = (6, 7, 8)
URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche",
          "Milano P.zza Zavattari"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
NOTTE, GIORNO = range(0, 6), range(11, 15)      # ore solari
LAT, LON = 45.40, 9.15

parti = []
for f in sorted(CARTELLA.glob("*.csv")):
    if f.stem not in URBANE + RURALI:
        continue
    df = pd.read_csv(f, encoding="utf-8-sig")
    df.columns = df.columns.str.strip()
    df["t"] = pd.to_datetime(df["Data-Ora"], format="%Y/%m/%d %H:%M")
    df = df[(df.t.dt.year >= ANNO_DA) & (df.t.dt.year <= ANNO_A)]
    df["temp"] = pd.to_numeric(df["Medio"], errors="coerce")
    df.loc[(df.temp < -30) | (df.temp > 45), "temp"] = np.nan
    df["staz"] = f.stem
    parti.append(df[["staz", "t", "temp"]])
if not parti:
    raise SystemExit(f"Nessun CSV in {CARTELLA.resolve()}")

d = pd.concat(parti, ignore_index=True).dropna(subset=["temp"])
piv = d.pivot_table(index="t", columns="staz", values="temp")[URBANE + RURALI]
# la finestra 15:00->14:00 tiene la notte intera; etichetta = giorno del mattino
piv = piv.assign(
    ora=piv.index.hour,
    notte=np.where(piv.index.hour >= 15,
                   piv.index.normalize() + pd.Timedelta(days=1),
                   piv.index.normalize()),
)
piv = piv[piv.notte.dt.month.isin(MESI)]
piv["pos"] = (piv.ora - 15) % 24
completo = piv.dropna(subset=URBANE + RURALI)
print(f"ore valide: {len(completo)} · notti: {completo.notte.nunique()}\n")

# --- meteo per notte ------------------------------------------------------
era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
i = era.index
gn = i.normalize().tz_localize(None)
gn = gn.where(i.hour < 4, gn + pd.Timedelta(days=1))
inn = (i.hour >= 19) | (i.hour < 4)
meteo = era[inn].groupby(gn[inn]).agg(nuvole=("cloud_cover", "mean"),
                                      vento=("wind_speed_10m", "mean"))
notti = pd.Index(sorted(completo.notte.unique()))
m = meteo.reindex(notti).dropna()
ideali = m[(m.nuvole <= m.nuvole.quantile(0.33)) &
           (m.vento <= m.vento.quantile(0.33))].index
altre = m.index.difference(ideali)
print(f"notti serene e calme: {len(ideali)} · altre: {len(altre)}\n")

# --- 1. ciclo medio, con il ventaglio ------------------------------------
for et, sel in (("SERENE E CALME", ideali), ("ALTRE", altre)):
    q = completo[completo.notte.isin(sel)]
    urb = q.groupby("pos")[URBANE].mean()
    rur = q.groupby("pos")[RURALI].mean().mean(axis=1)
    print(f"\n{et} ({len(sel)} notti)")
    print(f"{'ora':>5} " + "".join(f"{s.split('.')[-1][:8]:>10}" for s in URBANE)
          + f"{'rurale':>9} {'ventaglio':>11}")
    print("-" * 74)
    for p in range(24):
        g = [urb.loc[p, s] - rur.loc[p] for s in URBANE]
        print(f"{(p+15)%24:>4}h " + "".join(f"{x:>+10.2f}" for x in g)
              + f"{rur.loc[p]:>9.1f} {max(g)-min(g):>11.2f}")

# --- 2. test rigoroso: le coppie differiscono piu' di giorno o di notte? --
print("\n\nDIFFERENZE FRA COPPIE — notte (00-05h) vs giorno (11-14h), notti serene\n")
q = completo[completo.notte.isin(ideali)]
notte_med = q[q.ora.isin(NOTTE)].groupby("notte")[URBANE].mean()
giorno_med = q[q.ora.isin(GIORNO)].groupby("notte")[URBANE].mean()
print(f"{'coppia':<40} {'notte':>8} {'giorno':>8} {'|t| notte':>10} {'|t| giorno':>11}")
print("-" * 82)
for a, b in [(x, y) for i, x in enumerate(URBANE) for y in URBANE[i+1:]]:
    dn, dg = (notte_med[a] - notte_med[b]), (giorno_med[a] - giorno_med[b])
    tn = dn.mean() / (dn.std() / np.sqrt(len(dn)))
    tg = dg.mean() / (dg.std() / np.sqrt(len(dg)))
    print(f"{a[:18]+' - '+b[:18]:<40} {dn.mean():>+8.2f} {dg.mean():>+8.2f} "
          f"{abs(tn):>10.1f} {abs(tg):>11.1f}")
m = meteo.reindex(notti).dropna()
soglia_n, soglia_v = m.nuvole.quantile(0.33), m.vento.quantile(0.33)
ideali = m[(m.nuvole <= soglia_n) & (m.vento <= soglia_v)].index
altre = m.index.difference(ideali)
print(f"notti complete: {len(m)} · serene e calme: {len(ideali)} · altre: {len(altre)}\n")


def ciclo(sel):
    """Ciclo medio delle 24 ore per un insieme di notti."""
    q = piv[piv.notte.isin(sel)]
    urb = q.groupby("pos")[URBANE].mean()
    rur = q.groupby("pos")[RURALI].mean().mean(axis=1)
    return urb, rur


for etichetta, sel in (("NOTTI SERENE E CALME", ideali), ("ALTRE NOTTI", altre)):
    urb, rur = ciclo(sel)
    print(f"\n{etichetta}  ({len(sel)} notti) — divario di ogni urbana sulla rurale")
    print(f"{'ora':>5} " + "".join(f"{s.split('.')[-1][:8]:>10}" for s in URBANE)
          + f"{'rurale':>9} {'ventaglio':>11}")
    print("-" * 74)
    for p in range(24):
        ora = (p + 15) % 24
        gaps = [urb.loc[p, s] - rur.loc[p] for s in URBANE]
        print(f"{ora:>4}h " + "".join(f"{g:>+10.2f}" for g in gaps)
              + f"{rur.loc[p]:>9.1f} {max(gaps)-min(gaps):>11.2f}")