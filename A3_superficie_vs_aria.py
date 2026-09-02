"""
A3_superficie_vs_aria.py — la stazione più calda di notte è la più calda di giorno?

Costruzione parallela: entrambe le grandezze sono ANOMALIE rispetto al rurale.
  superficie : LST della cella meno la media rurale (dalla griglia del bundle)
  aria       : minima estiva della stazione meno la media delle rurali
"""
import json
import numpy as np
import pandas as pd

FINESTRA = 1          # +/-1 cella => 3x3 (~900 m di lato a 300 m/cella)
ANNI = (2021, 2025)   # per avvicinare la finestra satellitare (2021-2026)
MESI = (6, 7, 8)
RURALI_ARIA = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]

# --- superficie: griglia anomalia dal bundle ------------------------------
b = json.load(open("web_data/milano.json"))
g = b["grid"]
south, west, north, east = g["bounds"]
anom = np.array(g["anom"], dtype=float)      # None -> nan
nr, nc = anom.shape
print(f"griglia {nr}x{nc} celle · ~{(north-south)*111000/nr:.0f} m per cella")
print(f"SUHII di riferimento: {b['suhii']:+.2f} °C "
      f"(urbano {b['t_urban']:.1f} / rurale {b['t_rural']:.1f})\n")


def anomalia_lst(lat, lon):
    """Media dell'anomalia nella finestra attorno al punto. Stessa indicizzazione
    del popup in viz.py: riga 0 = nord, colonna 0 = ovest."""
    if not (south <= lat <= north and west <= lon <= east):
        return np.nan
    r = min(max(int((north - lat) / (north - south) * nr), 0), nr - 1)
    c = min(max(int((lon - west) / (east - west) * nc), 0), nc - 1)
    w = anom[max(r - FINESTRA, 0):r + FINESTRA + 1,
             max(c - FINESTRA, 0):c + FINESTRA + 1]
    return np.nan if np.all(np.isnan(w)) else float(np.nanmean(w))


# --- aria: minima estiva per stazione, meno la media rurale ---------------
gg = pd.read_csv("arpa_milano_giornaliero.csv")
coord = gg.groupby("nomestazione")[["lng", "lat"]].first()

st = pd.read_csv("arpa_milano_storicoold.csv", parse_dates=["data"])
st = st[st.data.dt.month.isin(MESI)]
st = st[(st.data.dt.year >= ANNI[0]) & (st.data.dt.year <= ANNI[1])]
st = st.dropna(subset=["min"])

per_staz = st.groupby("nomestazione")["min"].mean()
rif_rurale = per_staz[[s for s in RURALI_ARIA if s in per_staz.index]].mean()
print(f"riferimento rurale aria: {rif_rurale:.2f} °C "
      f"({ANNI[0]}-{ANNI[1]}, {len(RURALI_ARIA)} stazioni)\n")

# --- tabella --------------------------------------------------------------
righe = []
for nome, r in coord.iterrows():
    righe.append({
        "stazione": nome,
        "anom_lst": anomalia_lst(float(r.lat), float(r.lng)),
        "anom_aria": (per_staz[nome] - rif_rurale) if nome in per_staz.index else np.nan,
    })
d = pd.DataFrame(righe).sort_values("anom_aria", ascending=False)

print(f"{'stazione':<26} {'anom LST':>10} {'anom aria':>11}   rango")
print("-" * 62)
d["rk_lst"] = d.anom_lst.rank(ascending=False)
d["rk_aria"] = d.anom_aria.rank(ascending=False)
for x in d.itertuples():
    lst = "  fuori" if np.isnan(x.anom_lst) else f"{x.anom_lst:+8.1f}"
    aria = "    n/d" if np.isnan(x.anom_aria) else f"{x.anom_aria:+9.1f}"
    rk = ("" if np.isnan(x.anom_lst) or np.isnan(x.anom_aria)
          else f"  LST {int(x.rk_lst)}ª / aria {int(x.rk_aria)}ª")
    print(f"{x.stazione[:26]:<26} {lst:>10} {aria:>11} {rk}")

ok = d.dropna(subset=["anom_lst", "anom_aria"])
if len(ok) >= 3:
    rho = ok.anom_lst.rank().corr(ok.anom_aria.rank())
    print(f"\nconcordanza degli ordinamenti (Spearman su {len(ok)} punti): rho = {rho:+.2f}")
    print("Con pochi punti è un'illustrazione, non una statistica.")