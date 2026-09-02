"""
A8_lapse_rate.py — il gradiente -1.25 °C/100 m è un lapse rate o altro?
Test: un vero effetto di quota è invariante alle condizioni; un effetto di
stratificazione notturna sparisce col vento.
"""
import numpy as np
import pandas as pd
from climate_context import fetch_era5

MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 2019, 2025
LAT, LON = 45.40, 9.15

st = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
st = st[st.data.dt.month.isin(MESI)]
st = st[(st.data.dt.year >= ANNO_DA) & (st.data.dt.year <= ANNO_A)].dropna(subset=["min"])

# quote dal file giornaliero (ha la colonna quota)
gg = pd.read_csv("arpa_milano_giornaliero.csv")
quote = gg.groupby("nomestazione")["quota"].first()
coord = gg.groupby("nomestazione")[["lng", "lat"]].first()
print("STAZIONI E QUOTE\n")
for s in sorted(quote.index):
    print(f"  {s[:30]:<30} {quote[s]:>6.0f} m")

# solo le rurali: il gradiente si stima sulla campagna, non sulla città
RURALI = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate",
          "Magenta cascina Mainaga", "Rodano v.Turati"]
rur = [s for s in RURALI if s in quote.index]
q = quote[rur]
print(f"\nrurali usate: {len(rur)} · quote {q.min():.0f}-{q.max():.0f} m "
      f"(escursione {q.max()-q.min():.0f} m)\n")

piv = (st[st.nomestazione.isin(rur)]
       .pivot_table(index="data", columns="nomestazione", values="min").dropna())
print(f"notti con tutte le rurali: {len(piv)}\n")

# --- meteo per notte ------------------------------------------------------
era = fetch_era5(LAT, LON, f"{ANNO_DA}-05-25", f"{ANNO_A}-09-05")
i = era.index
gn = i.normalize().tz_localize(None)
gn = gn.where(i.hour < 4, gn + pd.Timedelta(days=1))
inn = (i.hour >= 19) | (i.hour < 4)
meteo = era[inn].groupby(gn[inn]).agg(nuvole=("cloud_cover", "mean"),
                                      vento=("wind_speed_10m", "mean"))
d = piv.join(meteo).dropna()


def gradiente(sub):
    """Pendenza della regressione minima ~ quota, in °C/100 m, per ogni notte."""
    x = q[rur].values.astype(float)
    pend = [np.polyfit(x, riga[rur].values.astype(float), 1)[0] * 100
            for _, riga in sub.iterrows()]
    p = np.array(pend)
    return p.mean(), p.std() / np.sqrt(len(p)), p


# --- 1. il valore complessivo --------------------------------------------
g_tot, se_tot, tutte = gradiente(d)
print(f"GRADIENTE MEDIO: {g_tot:+.2f} ± {se_tot:.2f} °C/100 m")
print(f"  (standard ICAO: -0.65 · adiabatico secco: -0.98)")
print(f"  notti con gradiente positivo: {(tutte > 0).mean():.0%}\n")

# --- 2. IL TEST: dipende dalle condizioni? -------------------------------
print("GRADIENTE PER TERZILE DI VENTO E NUVOLOSITÀ\n")
for v in ("vento", "nuvole"):
    d["_t"] = pd.qcut(d[v], 3, labels=["basso", "medio", "alto"])
    print(f"  {v}:")
    print(f"  {'terzile':<9} {'n':>5} {'gradiente':>11} {'err':>7}")
    for lab, sub in d.groupby("_t", observed=True):
        gm, se, _ = gradiente(sub)
        print(f"  {str(lab):<9} {len(sub):>5} {gm:>+11.2f} {se:>7.2f}")
    print()

# --- 3. il controllo che smonta l'ipotesi altimetrica --------------------
# se e' quota, il gradiente non cambia; se e' stratificazione, sparisce col vento
calme = d[d.vento <= d.vento.quantile(0.33)]
ventose = d[d.vento >= d.vento.quantile(0.67)]
gc, sec, _ = gradiente(calme)
gv, sev, _ = gradiente(ventose)
delta = gc - gv
se_d = np.sqrt(sec**2 + sev**2)
print(f"CONFRONTO CALME vs VENTOSE")
print(f"  notti calme  : {gc:+.2f} ± {sec:.2f}")
print(f"  notti ventose: {gv:+.2f} ± {sev:.2f}")
print(f"  differenza   : {delta:+.2f} ± {se_d:.2f}  (|t| = {abs(delta/se_d):.1f})")

# --- 4. la quota spiega davvero, o è un proxy? ---------------------------
print("\n\nCORRELAZIONE FRA QUOTA E POSIZIONE GEOGRAFICA (rurali)")
for asse, nome in ((coord.loc[rur, "lat"], "latitudine"),
                   (coord.loc[rur, "lng"], "longitudine")):
    r = np.corrcoef(q[rur].values.astype(float), asse.values.astype(float))[0, 1]
    print(f"  quota ~ {nome:<12} r = {r:+.2f}")
print("  (r alto => la quota è un proxy della posizione, non una causa)")