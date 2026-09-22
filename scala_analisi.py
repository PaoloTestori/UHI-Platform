"""
scala_analisi.py — a che scala lavora la morfologia, e quanti gradi di
liberta' ci sono davvero.

PERCHE' RIFARE LA MISURA. Il primo tentativo (griglia_analisi.py) ha dato
"correlazione 0.14 a 10 km, tre osservazioni indipendenti". Numero corretto,
domanda sbagliata: sul campo GREZZO la correlazione a otto chilometri e' alta
perche' due celle cosi' distanti sono spesso entrambe in citta' o entrambe in
campagna. Stavo misurando "Milano e' calda", che e' UN fenomeno alla scala di
venti chilometri, non la struttura fine su cui agisce il tessuto.

E il campionamento di coppie a caso non copriva i lag corti: su 1044 km2 la
probabilita' che due celle estratte a caso cadano a 200 m e' minuscola —
proprio la scala che interessa era quella vuota. Qui si lavora per
SPOSTAMENTI sul raster: per ogni lag si trasla il campo e si correla con se
stesso, esattamente e senza campionamento.

COSA MISURA
  1. Il campo grezzo, per riferimento.
  2. Il campo DETRENDIZZATO: tolta la media locale su blocchi di alcuni km,
     resta la deviazione locale — cio' che la morfologia puo' spiegare. Il
     gradiente centro-periferia non e' morfologia, e' geografia.
  3. L'anisotropia: correlazione lungo nord-sud contro est-ovest. A9 ha
     trovato un'asimmetria N-S nell'anello (alta pianura asciutta contro
     bassa pianura irrigua): se ricompare qui, il modello deve tenerne conto.

Nessuna rete: gira su storico/.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
import pandas as pd

FUORI = Path("storico")
ERA_DA, ERA_A = 2013, 2026
MIN_ANNI = 8
BLOCCHI_KM = (2, 3, 5)            # sensibilita' alla scala di detrend
LAG_M = [100, 200, 300, 500, 800, 1200, 2000, 3000, 5000, 8000, 12000]


def carica() -> tuple[np.ndarray, np.ndarray, dict]:
    meta = json.loads((FUORI / "griglia.json").read_text())
    rie = (pd.read_csv(FUORI / "riepilogo.csv")
             .drop_duplicates(subset="anno").sort_values("anno"))
    anni = [int(a) for a in rie.anno
            if ERA_DA <= a <= ERA_A and (FUORI / f"{a}.npz").exists()
            and rie.loc[rie.anno == a, "verdetto"].iloc[0] == "annuale"]
    strati = []
    for a in anni:
        z = np.load(FUORI / f"{a}.npz")
        g = z["corretta"].astype("float32").copy()
        g[z["conteggio"] < 3] = np.nan
        strati.append(g)
    st = np.stack(strati)
    with np.errstate(invalid="ignore"):
        lst = np.nanmedian(st, axis=0)
    n_anni = np.isfinite(st).sum(axis=0)

    msk = np.load(FUORI / "maschere.npz")
    zona = msk["zona"] if "zona" in msk else (msk["urbano"] | msk["rurale"])
    valido = zona & np.isfinite(lst) & (n_anni >= MIN_ANNI)
    campo = np.where(valido, lst, np.nan)
    return campo, valido, meta


def detrend_a_blocchi(campo: np.ndarray, lato: int) -> np.ndarray:
    """Toglie la media locale su blocchi di `lato` celle.

    E' un passa-alto grezzo ma trasparente: qualunque struttura piu' larga
    del blocco sparisce, quel che resta e' la deviazione locale. Preferito a
    un modello radiale perche' non assume che il gradiente sia concentrico —
    e sappiamo da A9 che non lo e' (asimmetria nord-sud dell'anello).
    """
    ny, nx = campo.shape
    py, px = -(-ny // lato) * lato - ny, -(-nx // lato) * lato - nx
    esteso = np.pad(campo, ((0, py), (0, px)), constant_values=np.nan)
    b = esteso.reshape(esteso.shape[0] // lato, lato,
                       esteso.shape[1] // lato, lato)
    with np.errstate(invalid="ignore"):
        medie = np.nanmean(b, axis=(1, 3))
    grande = np.repeat(np.repeat(medie, lato, axis=0), lato, axis=1)
    return (esteso - grande)[:ny, :nx]


def correlogramma(campo: np.ndarray, passo_m: float, lag_m: list[int],
                  direzioni=((1, 0), (0, 1), (1, 1), (1, -1))) -> dict:
    """Correlazione del campo con se stesso traslato, per ogni lag.

    Niente campionamento: si usano TUTTE le coppie a quella distanza, quindi
    i lag corti sono i meglio stimati invece che i peggio stimati.
    """
    out = {}
    for lag in lag_m:
        celle = max(1, int(round(lag / passo_m)))
        rho, pesi = [], []
        for dy, dx in direzioni:
            sy, sx = dy * celle, dx * celle
            a = campo[max(0, sy):campo.shape[0] + min(0, sy),
                      max(0, sx):campo.shape[1] + min(0, sx)]
            b = campo[max(0, -sy):campo.shape[0] + min(0, -sy),
                      max(0, -sx):campo.shape[1] + min(0, -sx)]
            m = np.isfinite(a) & np.isfinite(b)
            if m.sum() < 500:
                continue
            x, y = a[m], b[m]
            r = np.corrcoef(x, y)[0, 1]
            rho.append(r)
            pesi.append(m.sum())
        if rho:
            out[lag] = (float(np.average(rho, weights=pesi)), int(sum(pesi)))
    return out


def lunghezza(corr: dict, soglia: float = 0.2) -> float | None:
    """Primo lag in cui la correlazione scende sotto soglia (interpolato)."""
    lag = sorted(corr)
    for i in range(1, len(lag)):
        r0, r1 = corr[lag[i - 1]][0], corr[lag[i]][0]
        if r0 >= soglia > r1:
            f = (r0 - soglia) / (r0 - r1)
            return lag[i - 1] + f * (lag[i] - lag[i - 1])
    return None


# ------------------------------------------------------------------ corpo
campo, valido, meta = carica()
passo = meta["risoluzione_m"]
n_celle = int(valido.sum())
area_km2 = n_celle * (passo / 1000) ** 2
print(f"celle valide {n_celle} · area {area_km2:.0f} km2 · passo {passo} m\n")

print("1. CAMPO GREZZO — quanto pesa il gradiente di grande scala\n")
grezzo = correlogramma(campo, passo, LAG_M)
print(f"  {'lag (m)':>8} {'rho':>7} {'coppie':>10}")
for lag, (r, n) in sorted(grezzo.items()):
    print(f"  {lag:>8} {r:>7.2f} {n:>10}")
lg = lunghezza(grezzo)
print(f"  scende sotto 0.2 a {'%.0f m' % lg if lg else '> 12 km'}")
print("  (e' la citta' intera: un fenomeno solo, largo quanto l'area)\n")

print("\n2. CAMPO DETRENDIZZATO — la parte che la morfologia puo' spiegare\n")
for km in BLOCCHI_KM:
    lato = int(round(km * 1000 / passo))
    res = detrend_a_blocchi(campo, lato)
    corr = correlogramma(res, passo, LAG_M)
    lr = lunghezza(corr)
    coda = " ".join(f"{lag / 1000:g}km:{corr[lag][0]:+.2f}"
                    for lag in sorted(corr) if lag <= 3000)
    print(f"  blocchi da {km} km · {coda}")
    if lr:
        chiazza = np.pi * (lr / 1000) ** 2
        print(f"     correlazione sotto 0.2 a ~{lr:.0f} m · chiazza "
              f"{chiazza:.2f} km2 · unita' indipendenti ~{area_km2 / chiazza:.0f}")
    else:
        print("     resta sopra 0.2 in tutto l'intervallo: blocco troppo grande")

print("\n  Il numero di unita' indipendenti e' il denominatore onesto dei")
print("  gradi di liberta': con quello si calcolano gli errori standard")
print("  (blocchi spaziali della stessa taglia), non con le 100.000 celle.")

print("\n\n3. ANISOTROPIA — il campo e' uguale in tutte le direzioni?\n")
lato = int(round(3000 / passo))
res = detrend_a_blocchi(campo, lato)
ns = correlogramma(res, passo, LAG_M, direzioni=((1, 0),))
eo = correlogramma(res, passo, LAG_M, direzioni=((0, 1),))
print(f"  {'lag (m)':>8} {'nord-sud':>10} {'est-ovest':>11}")
for lag in sorted(set(ns) & set(eo)):
    print(f"  {lag:>8} {ns[lag][0]:>10.2f} {eo[lag][0]:>11.2f}")
print("\n  Se il nord-sud resta correlato piu' a lungo, ricompare l'asimmetria")
print("  dell'anello trovata in A9 (alta pianura asciutta contro bassa")
print("  pianura irrigua): allora il modello ha bisogno di un termine che la")
print("  assorba, o la morfologia si prendera' il merito del suolo.")
