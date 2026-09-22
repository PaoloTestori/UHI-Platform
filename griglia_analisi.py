"""
griglia_analisi.py — la variabile RISPOSTA del ramo morfologia, e quanto
davvero pesa.

PERCHE' SI PARTE DA QUI E NON DAL DBT. La morfologia serve a spiegare
qualcosa: quel qualcosa deve esistere, essere pulito e avere un supporto
spaziale dichiarato prima di toccare gli edifici. Ed e' l'unico pezzo a costo
zero — le griglie annuali a 100 m sono gia' su disco.

COSA PRODUCE
  analisi/griglia_100m.csv.gz   una riga per cella: coordinate UTM, LST
                                mediana dell'era omogenea, anni contribuenti,
                                classe (urbano/rurale), distanza dal centro.
  E' lo scheletro su cui si innesteranno SVF, H/W, densita' e NDVI: ogni
  variabile nuova diventa una colonna, il join e' sull'indice di cella.

SCELTE
1. RISPOSTA = mediana pluriennale dell'ERA OMOGENEA (2013-2026). Non la serie
   intera: prima del 2013 l'orario di passaggio deriva e i sensori cambiano,
   e per un modello trasversale (spazio, non tempo) quella variabilita' e'
   solo rumore. Nell'era L8/L9 l'orario e' costante e la tendenza residua e'
   compatibile con zero.
2. GRIGLIA NATIVA, NIENTE TESSELLATION per il modello principale. La
   tessellation morfologica (Voronoi sugli edifici) da' celle piu' piccole
   del pixel termico: mediare la LST dentro quelle celle inventa dettaglio
   che il dato non ha. Le metriche si calcolano PER EDIFICIO con momepy e poi
   si aggregano alla cella da 100 m, che e' il supporto vero della risposta.
3. SI DICHIARA LA LUNGHEZZA DI CORRELAZIONE. Diciottomila celle non sono
   diciottomila osservazioni indipendenti: due pixel a 100 m sono quasi la
   stessa cosa. Lo script stima la distanza oltre cui la correlazione si
   spegne e ne ricava un numero di "chiazze" indipendenti — e' quello il
   denominatore onesto dei gradi di liberta'.

Nessuna rete: gira su storico/.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
import pandas as pd

FUORI = Path("storico")
USCITA = Path("analisi")
ERA_DA, ERA_A = 2013, 2026        # orario costante, sensori concordi
MIN_ANNI = 8                      # celle viste in almeno 8 estati su 14
SEME = 0
COPPIE = 400_000                  # coppie campionate per il variogramma


def carica_anni() -> tuple[list[int], np.ndarray, np.ndarray]:
    """Impila le griglie corrette dell'era omogenea, solo anni pubblicabili."""
    rie = (pd.read_csv(FUORI / "riepilogo.csv")
             .drop_duplicates(subset="anno").sort_values("anno"))
    anni = [int(a) for a in rie.anno
            if ERA_DA <= a <= ERA_A and (FUORI / f"{a}.npz").exists()
            and rie.loc[rie.anno == a, "verdetto"].iloc[0] == "annuale"]
    strati = []
    for a in anni:
        z = np.load(FUORI / f"{a}.npz")
        g = z["corretta"].astype("float32").copy()
        g[z["conteggio"] < 3] = np.nan       # sotto soglia: non e' una mediana
        strati.append(g)
    st = np.stack(strati)
    return anni, np.nanmedian(st, axis=0), np.isfinite(st).sum(axis=0)


# ------------------------------------------------------------------ dati
meta = json.loads((FUORI / "griglia.json").read_text())
msk = np.load(FUORI / "maschere.npz")
urbano, rurale = msk["urbano"], msk["rurale"]
zona = msk["zona"] if "zona" in msk else (urbano | rurale)

anni, lst, n_anni = carica_anni()
print(f"era omogenea: {len(anni)} estati pubblicabili ({anni[0]}-{anni[-1]})")

tr = meta["transform"]
ny, nx = lst.shape
xs = tr[2] + tr[0] * (np.arange(nx) + 0.5)
ys = tr[5] + tr[4] * (np.arange(ny) + 0.5)
X, Y = np.meshgrid(xs, ys)

buono = zona & np.isfinite(lst) & (n_anni >= MIN_ANNI)
print(f"celle nella zona: {int(zona.sum())} · con LST e >= {MIN_ANNI} estati: "
      f"{int(buono.sum())} ({buono.sum() / zona.sum():.0%})")

jj, ii = np.meshgrid(np.arange(nx), np.arange(ny))
d = pd.DataFrame({
    "riga": ii[buono], "colonna": jj[buono],
    "x": X[buono], "y": Y[buono],
    "lst": np.round(lst[buono], 2),
    "anni": n_anni[buono],
    "urbano": urbano[buono], "rurale": rurale[buono],
})
# distanza dal centroide dell'urbano: il controllo minimo di ogni modello
# morfologico (senza, la morfologia si prende il merito della centralita')
cx, cy = d.loc[d.urbano, "x"].mean(), d.loc[d.urbano, "y"].mean()
d["dist_centro_m"] = np.round(np.hypot(d.x - cx, d.y - cy), 0)
d["classe"] = np.where(d.urbano, "urbano",
                       np.where(d.rurale, "rurale", "altro"))

USCITA.mkdir(exist_ok=True)
d.to_csv(USCITA / "griglia_100m.csv.gz", index=False, compression="gzip")
print(f"\nscritto {USCITA}/griglia_100m.csv.gz · {len(d)} celle · "
      f"{(USCITA / 'griglia_100m.csv.gz').stat().st_size / 1e6:.1f} MB")

print(f"\nLST mediana per classe:")
for cl, g in d.groupby("classe"):
    print(f"  {cl:<8} {len(g):>6} celle · mediana {g.lst.median():.1f} °C · "
          f"p10-p90 {g.lst.quantile(.1):.1f}-{g.lst.quantile(.9):.1f}")

# ============================================================ correlazione
# Quante osservazioni INDIPENDENTI ci sono davvero? Si campionano coppie di
# celle a caso, si misura la correlazione dei valori in funzione della
# distanza, e si legge dove si spegne. E' la versione essenziale di un
# variogramma: qui non serve stimarne i parametri, serve un ordine di
# grandezza per l'inferenza.
print("\n\nCORRELAZIONE SPAZIALE DELLA RISPOSTA\n")
rng = np.random.default_rng(SEME)
v = d.lst.values.astype("float64")
v = v - v.mean()
n = len(v)
a = rng.integers(0, n, COPPIE)
b = rng.integers(0, n, COPPIE)
dist = np.hypot(d.x.values[a] - d.x.values[b], d.y.values[a] - d.y.values[b])
prod = v[a] * v[b]
var = v.var()

bordi = np.array([0, 100, 200, 300, 500, 750, 1000, 1500, 2000, 3000,
                  5000, 8000, 12000])
print(f"  {'distanza (m)':<16} {'coppie':>8} {'correlazione':>13}")
r_soglia = None
for k in range(len(bordi) - 1):
    m = (dist >= bordi[k]) & (dist < bordi[k + 1])
    if m.sum() < 200:
        continue
    rho = prod[m].mean() / var
    print(f"  {bordi[k]:>5}-{bordi[k+1]:<10} {int(m.sum()):>8} {rho:>13.2f}")
    if r_soglia is None and rho < 0.2:
        r_soglia = (bordi[k] + bordi[k + 1]) / 2

if r_soglia:
    area_km2 = len(d) * (meta["risoluzione_m"] / 1000) ** 2
    chiazza = np.pi * (r_soglia / 1000) ** 2
    print(f"\n  la correlazione scende sotto 0.2 a ~{r_soglia:.0f} m")
    print(f"  area analizzata {area_km2:.0f} km2 · chiazza indipendente "
          f"~{chiazza:.1f} km2")
    print(f"  -> osservazioni indipendenti dell'ordine di "
          f"{area_km2 / chiazza:.0f}, NON di {len(d)}")
    print("\n  Conseguenza per il modello: gli errori standard vanno calcolati")
    print("  con metodi spazialmente robusti (blocchi, o un termine di lag")
    print("  spaziale). Con l'n ingenuo ogni coefficiente esce |t| a due")
    print("  cifre e non significa niente.")
else:
    print("\n  la correlazione non scende sotto 0.2 nell'intervallo esaminato:")
    print("  il campo e' dominato da un gradiente di grande scala (probabilmente")
    print("  la centralita' urbana). Va tolto PRIMA di attribuire alla")
    print("  morfologia locale cio' che e' geografia.")

print("\nprossimo passo: audit del DBT, poi metriche per edificio (momepy)")
print("aggregate a questa griglia — il join e' su (riga, colonna).")
