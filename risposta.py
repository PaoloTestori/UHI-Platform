"""
risposta.py — la variabile RISPOSTA, in un posto solo.

E' la LST estiva mediana dell'era omogenea, cella per cella: quello che tutti
i modelli del ramo B1 cercano di spiegare.

PERCHE' UN FILE A SE'. La ricetta era finita, copiata identica, dentro
verifica_morfologia.py, verifica_svf.py e in uno script usa-e-getta. Tre
copie della stessa cosa sono tre posti dove cambiare la definizione, e due
occasioni per dimenticarsene. Peggio: la ricetta NON e' una formalita', e'
una sequenza di scelte metodologiche che vanno dichiarate una volta e valere
per tutti.

LA RICETTA, e il perche' di ogni pezzo.

1. SOLO L'ERA OMOGENEA 2013-2026. Prima del 2013 l'orario di passaggio dei
   satelliti deriva e i sensori cambiano. Per un modello TRASVERSALE — che
   confronta posti, non anni — quella variabilita' e' solo rumore.

2. SOLO GLI ANNI 'annuale'. Il verdetto sta in riepilogo.csv ed e' basato sul
   conteggio per pixel, non sul numero di scene: un anno "da 5 scene" puo'
   essere cinque mezze scene (la lezione di A9).

3. SOLO I PIXEL CON >= 3 SGUARDI in quell'anno. Sotto quella soglia la
   mediana annuale non e' una mediana, e' un caso.

4. LA GRIGLIA CORRETTA, non la grezza. La correzione oraria e' additiva e
   uniforme sui pixel: non altera le differenze fra celle, ma allinea gli
   anni fra loro.

5. SOLO CELLE VISTE IN ALMENO 8 ESTATI SU 14. Una cella vista due volte ha
   una mediana che dipende da quali due.

6. SOLO DENTRO `zona` (urbano + rurale). Fuori non c'e' maschera e non c'e'
   confronto.

USO
    python risposta.py                 # scrive analisi/risposta_100m.csv.gz
    from risposta import costruisci    # dagli altri script

Legge storico/. Nessuna rete.
"""
from __future__ import annotations
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

DENTRO = Path("storico")
FUORI = Path("analisi")
USCITA = FUORI / "risposta_100m.csv.gz"
ERA_DA, ERA_A = 2013, 2026
MIN_SGUARDI = 3          # per pixel, dentro un anno
MIN_ANNI = 8             # estati in cui la cella e' stata vista


def costruisci(riscrivi: bool = False, zitto: bool = False) -> pd.DataFrame:
    """La risposta come tabella. Se il file c'e' gia' lo rilegge."""
    if USCITA.exists() and not riscrivi:
        return pd.read_csv(USCITA)

    def dillo(*a):
        if not zitto:
            print(*a)

    gr = DENTRO / "griglia.json"
    if not gr.exists():
        raise SystemExit(f"manca {gr}: lancia dalla cartella del progetto.")
    meta = json.loads(gr.read_text())
    rie = (pd.read_csv(DENTRO / "riepilogo.csv")
             .drop_duplicates("anno").sort_values("anno"))
    anni = [int(a) for a in rie.anno
            if ERA_DA <= a <= ERA_A and (DENTRO / f"{a}.npz").exists()
            and rie.loc[rie.anno == a, "verdetto"].iloc[0] == "annuale"]
    if not anni:
        raise SystemExit("nessun anno pubblicabile nell'era omogenea.")

    strati = []
    for a in anni:
        z = np.load(DENTRO / f"{a}.npz")
        g = z["corretta"].astype("float32").copy()
        g[z["conteggio"] < MIN_SGUARDI] = np.nan
        strati.append(g)
    st = np.stack(strati)
    with warnings.catch_warnings():
        # "All-NaN slice": atteso sulle celle mai viste, e' cio' che devono
        # dare. Si zittisce qui cosi' un avviso vero si nota.
        warnings.simplefilter("ignore", RuntimeWarning)
        lst = np.nanmedian(st, axis=0)
    n_anni = np.isfinite(st).sum(axis=0)

    msk = np.load(DENTRO / "maschere.npz")
    urbano = msk["urbano"]
    zona = msk["zona"] if "zona" in msk else (urbano | msk["rurale"])
    buono = zona & np.isfinite(lst) & (n_anni >= MIN_ANNI)

    tr = meta["transform"]
    ny, nx = lst.shape
    jj, ii = np.meshgrid(np.arange(nx), np.arange(ny))
    xs = tr[2] + tr[0] * (np.arange(nx) + .5)
    ys = tr[5] + tr[4] * (np.arange(ny) + .5)
    X, Y = np.meshgrid(xs, ys)
    d = pd.DataFrame({
        "riga": ii[buono], "colonna": jj[buono],
        "lst": np.round(lst[buono], 3),
        "x": X[buono], "y": Y[buono],
        "anni": n_anni[buono], "urbano": urbano[buono],
    })

    dillo(f"  {len(anni)} estati pubblicabili ({anni[0]}-{anni[-1]})")
    dillo(f"  celle nella zona: {int(zona.sum()):,} · con LST e >= "
          f"{MIN_ANNI} estati: {len(d):,} ({len(d) / zona.sum():.0%})")
    dillo(f"  di cui urbane: {int(d.urbano.sum()):,}")
    dillo(f"  LST mediana: urbane {d.loc[d.urbano, 'lst'].median():.2f} °C · "
          f"resto {d.loc[~d.urbano, 'lst'].median():.2f} °C")

    FUORI.mkdir(exist_ok=True)
    d.to_csv(USCITA, index=False, compression="gzip")
    dillo(f"  scritto {USCITA}")
    return d


if __name__ == "__main__":
    print("\nLA RISPOSTA — LST estiva mediana dell'era omogenea\n")
    costruisci(riscrivi=True)
