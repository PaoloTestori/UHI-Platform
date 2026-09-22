"""
figura_ndvi.py — come si calcola l'NDVI, in tre pannelli.

(a)  LE DUE BANDE. Per cinque superfici note: quanta luce rossa e quanta
     luce infrarossa rimandano indietro, e che NDVI ne esce. Il punto che
     si vede a colpo d'occhio: asfalto e cemento chiaro rimandano indietro
     quantita' molto diverse di luce, e hanno lo STESSO NDVI. Il rapporto
     non misura quanto e' luminosa una superficie, misura lo SQUILIBRIO
     fra le due bande.
(b)  IL RAPPORTO NON SI MEDIA. Meta' chioma e meta' asfalto in una cella:
     mediare le riflettanze e poi fare il rapporto da' 0,63; fare il
     rapporto su ogni pixel e poi mediare da' 0,48. E' la ragione per cui
     ndvi.py calcola a 30 m e aggrega dopo.
(c)  SU MILANO. NDVI contro temperatura di superficie sulle 18.185 celle
     del comune, con quattro posti riconoscibili.

I numeri di (a) e (b) escono da `ndvi.ndvi_da_dn`, la stessa funzione della
pipeline: se un giorno cambia la formula, cambia anche la figura.
Scrive analisi/ndvi_spiegato.png. Nessuna rete.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ndvi import ndvi_da_dn, SR_SCALA, SR_OFFSET

BLU, ARANCIO, GRIGIO = "#2a78d6", "#eb6834", "#8d8b85"
VERDE, VIOLA = "#0f9d76", "#8b5fbf"
INK, INK2, SUP, TENUE = "#0b0b0b", "#52514e", "#fcfcfb", "#e6e4df"


def it(x, n=2, segno=False):
    t = f"{x:+,.{n}f}" if segno else f"{x:,.{n}f}"
    return t.replace(",", "@").replace(".", ",").replace("@", ".")


def pulisci(ax, griglia="both"):
    ax.set_facecolor(SUP)
    for l in ("top", "right"):
        ax.spines[l].set_visible(False)
    for l in ("left", "bottom"):
        ax.spines[l].set_color("#d8d7d2")
    ax.tick_params(labelsize=8.5, colors=INK2, length=3)
    ax.set_axisbelow(True)
    if griglia:
        ax.grid(axis=griglia, color="#eceae5", lw=.8)


def dn(r):
    """Da riflettanza a numero digitale: l'inverso di quello che fa la pipeline."""
    return (r - SR_OFFSET) / SR_SCALA


def ndvi(r, n):
    return float(ndvi_da_dn(np.array([dn(r)]), np.array([dn(n)]))[0])


SUPERFICI = [("acqua", 0.04, 0.02),
             ("asfalto", 0.10, 0.12),
             ("cemento\nchiaro", 0.25, 0.30),
             ("prato", 0.06, 0.28),
             ("chioma\nfitta", 0.03, 0.45)]

# lo scostamento dell'etichetta e' scelto a mano: quattro punti vicini
# lasciati all'automatismo si accavallano, e un'etichetta illeggibile e'
# peggio che non metterla.
POSTI = [("Duomo", 0.09, 43.0, (4, -16), "left"),
         ("Brera", 0.21, 44.4, (6, 8), "left"),
         ("Parco Sempione", 0.70, 35.8, (-8, -18), "right"),
         ("Parco Sud", 0.75, 36.8, (8, 10), "left")]


def main() -> None:
    fig = plt.figure(figsize=(15.2, 5.9), facecolor=SUP)
    gs = fig.add_gridspec(1, 3, wspace=.26, width_ratios=[1.25, .85, 1.1])
    fig.suptitle("Come si calcola l'NDVI", fontsize=16, color=INK, y=.975)

    # ── (a) le due bande
    a = fig.add_subplot(gs[0, 0])
    pulisci(a, griglia="y")
    x = np.arange(len(SUPERFICI))
    h = .36
    rossi = [r for _, r, _ in SUPERFICI]
    nir = [n for _, _, n in SUPERFICI]
    a.bar(x - h / 2, rossi, h * .92, color=ARANCIO, lw=0, label="rosso  (si vede)")
    a.bar(x + h / 2, nir, h * .92, color=VIOLA, lw=0,
          label="infrarosso vicino  (non si vede)")
    for i, (nome, r, n) in enumerate(SUPERFICI):
        v = ndvi(r, n)
        a.text(i, max(r, n) + .035, f"NDVI {it(v, 2, True)}", ha="center",
               fontsize=9.6, color=INK, weight="bold")
    a.set_xticks(x)
    a.set_xticklabels([s[0] for s in SUPERFICI], fontsize=9, color=INK2)
    a.set_ylim(0, .80)
    a.set_ylabel("quanta luce la superficie rimanda indietro",
                 fontsize=9.6, color=INK2)
    a.set_title("(a) l'NDVI non guarda QUANTA luce torna,\n"
                "guarda lo SQUILIBRIO fra le due bande",
                fontsize=11.2, color=INK, loc="left", pad=8)
    a.legend(fontsize=9, frameon=False, loc="upper right", labelcolor=INK2)
    for xx in (1, 2):
        a.annotate("", xy=(xx, .385), xytext=(1.5, .505),
                   arrowprops=dict(arrowstyle="->", color=GRIGIO, lw=1.1,
                                   connectionstyle="arc3,rad=0.18"))
    a.text(1.5, .60, "queste due rimandano indietro\nquantità molto diverse "
           "di luce —\ne hanno lo stesso NDVI",
           ha="center", va="center", fontsize=8.6, color=INK2, linespacing=1.5,
           bbox=dict(boxstyle="round,pad=0.35", facecolor=SUP, alpha=.95,
                     edgecolor="#e2e0db", lw=.8))

    # ── (b) il rapporto non si media
    b = fig.add_subplot(gs[0, 1])
    pulisci(b, griglia="y")
    r1, n1 = 0.03, 0.45          # chioma
    r2, n2 = 0.10, 0.12          # asfalto
    sbagliato = ndvi((r1 + r2) / 2, (n1 + n2) / 2)
    giusto = (ndvi(r1, n1) + ndvi(r2, n2)) / 2
    b.bar([0, 1], [sbagliato, giusto], .52,
          color=[GRIGIO, VERDE], lw=0)
    for i, v in enumerate((sbagliato, giusto)):
        b.text(i, v + .02, it(v, 3), ha="center", fontsize=11.5,
               color=[GRIGIO, VERDE][i], weight="bold")
    b.set_xticks([0, 1])
    b.set_xticklabels(["prima la media\ndelle due bande,\npoi il rapporto",
                       "prima il rapporto\nsu ogni pixel,\npoi la media"],
                      fontsize=8.8, color=INK2, linespacing=1.5)
    b.set_ylim(0, .86)
    b.set_ylabel("NDVI di una cella mezza chioma e mezza asfalto",
                 fontsize=9.2, color=INK2)
    b.set_title("(b) il rapporto non si media:\n"
                "l'ordine delle operazioni cambia il numero",
                fontsize=11.2, color=INK, loc="left", pad=8)
    b.annotate("", xy=(0, sbagliato), xytext=(1, giusto),
               arrowprops=dict(arrowstyle="<->", color=ARANCIO, lw=1.3,
                               connectionstyle="arc3,rad=-0.28"))
    b.text(.5, .955, f"differenza {it(abs(sbagliato - giusto), 3)}",
           transform=b.transAxes, ha="center", va="top", fontsize=10.5,
           color=ARANCIO, weight="bold")
    b.text(.5, .05, "per questo si calcola a 30 m\ne si aggrega a 100 m dopo",
           transform=b.transAxes, ha="center", va="bottom", fontsize=8.6,
           color=INK2, linespacing=1.5,
           bbox=dict(boxstyle="round,pad=0.35", facecolor=SUP, alpha=.92,
                     edgecolor="#e2e0db", lw=.8))

    # ── (c) su Milano
    c = fig.add_subplot(gs[0, 2])
    pulisci(c)
    from export_morfologia import dati
    d, _ = dati()
    rng = np.random.default_rng(5)
    s = d.sample(min(9000, len(d)), random_state=5)
    c.scatter(s.ndvi, s.lst, s=5, color=GRIGIO, alpha=.22, lw=0)
    q = (d.assign(f=pd.cut(d.ndvi, np.arange(0, 0.95, 0.05)))
           .groupby("f", observed=True)
           .agg(x=("ndvi", "median"), y=("lst", "median")).dropna())
    c.plot(q.x, q.y, color=BLU, lw=2.4, zorder=4)
    for nome, nd, lst, off, ha in POSTI:
        c.scatter([nd], [lst], s=90, color=ARANCIO, zorder=5,
                  edgecolor=SUP, lw=1.4)
        c.annotate(nome, (nd, lst), xytext=off, textcoords="offset points",
                   ha=ha, fontsize=9, color=ARANCIO, weight="bold", zorder=6)
    r = float(np.corrcoef(d.ndvi, d.lst)[0, 1])
    c.set_xlabel("NDVI", fontsize=10, color=INK2)
    c.set_ylabel("temperatura di superficie  (°C)", fontsize=10, color=INK2)
    c.set_title("(c) su Milano: 18.185 celle del comune\n"
                "la riga blu è la mediana per fascia di NDVI",
                fontsize=11.2, color=INK, loc="left", pad=8)
    c.text(.97, .95, f"correlazione {it(r, 3, True)}", transform=c.transAxes,
           ha="right", va="top", fontsize=10.5, color=BLU, weight="bold")
    c.set_ylim(30, 52)

    fig.text(.5, .015, "riflettanze di (a) e (b) da ndvi.py --autotest · "
             "Landsat C2L2, mediana delle estati 2013-2026 · "
             "la temperatura è la stessa dello strato Forma",
             ha="center", fontsize=8.6, style="italic", color=INK2)
    fig.subplots_adjust(left=.055, right=.985, top=.815, bottom=.145)
    fig.savefig("analisi/ndvi_spiegato.png", dpi=140, facecolor=SUP)
    print(f"ok · asfalto {ndvi(0.10, 0.12):.3f} · cemento {ndvi(0.25, 0.30):.3f} "
          f"· chioma {ndvi(0.03, 0.45):.3f}")
    print(f"   media sbagliata {sbagliato:.3f} contro giusta {giusto:.3f}")
    print(f"   correlazione NDVI-LST sul comune {r:+.3f}")


if __name__ == "__main__":
    main()
