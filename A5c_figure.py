"""
A5c_figure.py — le figure di A5b. Riusa il caricamento di A5b_ciclo_orario.py.
Ore in ora solare (UTC+1), finestra 15:00 -> 14:00.
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from climate_context import fetch_era5

CARTELLA = Path("Arpa-Citta/milano/orari 2002 2026/")
ANNO_DA, ANNO_A = 2019, 2025
MESI = (6, 7, 8)
URBANE = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche",
          "Milano P.zza Zavattari"]
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
NOTTE, GIORNO = range(0, 6), range(11, 15)
LAT, LON = 45.40, 9.15

# palette della piattaforma
HOT, COLD, MIST, LINE = "#b03a2e", "#2c6fa8", "#8b95a3", "#dcd8d1"
COLORI = {"Milano v.Brera": "#8c2318", "Milano v.Juvara": "#b03a2e",
          "Milano v.Marche": "#c9803a", "Milano P.zza Zavattari": "#2c6fa8"}
ETICH = {s: s.replace("Milano ", "").replace("v.", "").replace("P.zza ", "")
         for s in URBANE}

plt.rcParams.update({"font.size": 9, "axes.edgecolor": LINE,
                     "axes.labelcolor": "#14181d", "figure.facecolor": "white"})

# --- caricamento (identico ad A5b) ---------------------------------------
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

d = pd.concat(parti, ignore_index=True).dropna(subset=["temp"])
piv = d.pivot_table(index="t", columns="staz", values="temp")[URBANE + RURALI]
piv = piv.assign(ora=piv.index.hour,
                 notte=np.where(piv.index.hour >= 15,
                                piv.index.normalize() + pd.Timedelta(days=1),
                                piv.index.normalize()))
piv = piv[piv.notte.dt.month.isin(MESI)]
piv["pos"] = (piv.ora - 15) % 24
comp = piv.dropna(subset=URBANE + RURALI)

era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
i = era.index
gn = i.normalize().tz_localize(None)
gn = gn.where(i.hour < 4, gn + pd.Timedelta(days=1))
inn = (i.hour >= 19) | (i.hour < 4)
meteo = era[inn].groupby(gn[inn]).agg(nuvole=("cloud_cover", "mean"),
                                      vento=("wind_speed_10m", "mean"))
m = meteo.reindex(pd.Index(sorted(comp.notte.unique()))).dropna()
ideali = m[(m.nuvole <= m.nuvole.quantile(0.33)) &
           (m.vento <= m.vento.quantile(0.33))].index
altre = m.index.difference(ideali)


def anomalie(sel):
    q = comp[comp.notte.isin(sel)]
    urb = q.groupby("pos")[URBANE].mean()
    rur = q.groupby("pos")[RURALI].mean().mean(axis=1)
    return urb.sub(rur, axis=0), rur


an_id, rur_id = anomalie(ideali)
an_al, _ = anomalie(altre)
ore = [(p + 15) % 24 for p in range(24)]
tick = [0, 3, 6, 9, 12, 15, 18, 21]
tick_lab = [f"{(t+15)%24}" for t in tick]

# =========================================================================
# FIG 1 — il ciclo delle 24 ore: le curve si incrociano
# =========================================================================
fig, ax = plt.subplots(figsize=(8, 4.2))
ax.axhspan(-2.2, 0, color=COLD, alpha=0.05)
ax.axhline(0, color=MIST, lw=0.8)
# fascia notturna
ax.axvspan(6, 15, color=MIST, alpha=0.08, zorder=0)
for s in URBANE:
    ax.plot(range(24), an_id[s], color=COLORI[s], lw=2, label=ETICH[s])
ax.set_xticks(tick); ax.set_xticklabels(tick_lab)
ax.set_xlabel("ora solare (UTC+1)")
ax.set_ylabel("differenza dalla campagna (°C)")
ax.set_title("Milano — ciclo orario nelle notti serene e calme\n"
             f"estati {ANNO_DA}–{ANNO_A}, {len(ideali)} notti",
             loc="left", fontsize=10)
ax.text(10.5, -1.9, "notte", color=MIST, ha="center", fontsize=8)
ax.legend(frameon=False, ncol=4, loc="upper center", fontsize=8)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig("fig1_ciclo_orario.png", dpi=200)

# =========================================================================
# FIG 2 — l'inversione: chi è caldo di notte è freddo di giorno
# =========================================================================
notte_v = an_id.loc[[(h - 15) % 24 for h in NOTTE]].mean()
giorno_v = an_id.loc[[(h - 15) % 24 for h in GIORNO]].mean()

fig, ax = plt.subplots(figsize=(5.2, 4.6))
for s in URBANE:
    ax.plot([0, 1], [giorno_v[s], notte_v[s]], color=COLORI[s], lw=2,
            marker="o", ms=6)
    ax.text(-0.06, giorno_v[s], ETICH[s], ha="right", va="center",
            color=COLORI[s], fontsize=8.5)
    ax.text(1.06, notte_v[s], f"{notte_v[s]:+.2f}", ha="left", va="center",
            color=COLORI[s], fontsize=8.5)
ax.axhline(0, color=MIST, lw=0.8, ls=":")
ax.set_xlim(-0.55, 1.35); ax.set_xticks([0, 1])
ax.set_xticklabels(["giorno\n11–14h", "notte\n00–05h"])
ax.set_ylabel("differenza dalla campagna (°C)")
ax.set_title("L'ordine si inverte\nfra giorno e notte", loc="left", fontsize=10)
ax.spines[["top", "right", "bottom"]].set_visible(False)
fig.tight_layout(); fig.savefig("fig2_inversione.png", dpi=200)

# =========================================================================
# FIG 3 — il cielo sereno triplica la differenziazione notturna
# =========================================================================
v_id = an_id.max(axis=1) - an_id.min(axis=1)
v_al = an_al.max(axis=1) - an_al.min(axis=1)

fig, ax = plt.subplots(figsize=(8, 3.4))
ax.axvspan(6, 15, color=MIST, alpha=0.08, zorder=0)
ax.plot(range(24), v_id, color=HOT, lw=2, label=f"serene e calme ({len(ideali)})")
ax.plot(range(24), v_al, color=COLD, lw=2, ls="--",
        label=f"altre notti ({len(altre)})")
ax.fill_between(range(24), v_al, v_id, where=(v_id > v_al),
                color=HOT, alpha=0.12)
ax.set_xticks(tick); ax.set_xticklabels(tick_lab)
ax.set_xlabel("ora solare (UTC+1)")
ax.set_ylabel("distanza fra la più calda\ne la più fredda (°C)")
ax.set_title("Quanto le quattro stazioni urbane differiscono fra loro",
             loc="left", fontsize=10)
ax.legend(frameon=False, fontsize=8)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig("fig3_ventaglio.png", dpi=200)

print("salvate: fig1_ciclo_orario.png · fig2_inversione.png · fig3_ventaglio.png")