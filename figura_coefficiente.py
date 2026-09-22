"""
figura_coefficiente.py — da dove esce +0,313, il coefficiente di lambda_p.

(a)  il coefficiente e' UNO solo: e' la pendenza di una retta. Cambia il
     posto della cella sulla retta, non la retta.
(b)  come lo sceglie il metodo: la parabola della somma dei quadrati.
(c)  la pendenza grezza (+0,687) contro (c') quella depurata (+0,313):
     stessa cella, stessa LST, due domande diverse.

Legge analisi/coefficiente.npz. Scrive analisi/coefficiente_lambda.png.
"""
from __future__ import annotations
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BLU, ARANCIO, GRIGIO = "#2a78d6", "#eb6834", "#8d8b85"
INK, INK2, SUP, TENUE = "#0b0b0b", "#52514e", "#fcfcfb", "#e6e4df"


def it(x, n=2, segno=False):
    t = f"{x:+.{n}f}" if segno else f"{x:.{n}f}"
    return t.replace(".", ",")


def pulisci(ax, griglia=None):
    ax.set_facecolor(SUP)
    for l in ("top", "right"):
        ax.spines[l].set_visible(False)
    for l in ("left", "bottom"):
        ax.spines[l].set_color("#d8d7d2")
    ax.tick_params(labelsize=8.5, colors=INK2, length=3)
    ax.set_axisbelow(True)
    if griglia:
        ax.grid(axis=griglia, color="#eceae5", lw=.8)


d = np.load("/home/claude/analisi/coefficiente.npz")
b, mu, sd = float(d["b"]), float(d["mu"]), float(d["sd"])
z, lam, lst = d["z"], d["lam"], d["lst"]
rx, ry, semplice = d["rx"], d["ry"], float(d["semplice"])
cand, sse = d["cand"], d["sse"]

fig = plt.figure(figsize=(13.6, 9.6), facecolor=SUP)
gs = fig.add_gridspec(2, 2, hspace=.46, wspace=.26)
fig.suptitle("Da dove esce +0,313 — il coefficiente di λp, passo per passo",
             fontsize=15.5, color=INK, y=.975)

# ───────────────────────────── (a) il coefficiente e' la pendenza della retta
a = fig.add_subplot(gs[0, 0])
pulisci(a, "both")
zz = np.linspace(-2.2, 4.8, 200)
a.plot(zz, b * zz, color=BLU, lw=2.4, zorder=3)
a.axhline(0, color="#c8ccd0", lw=1)
a.axvline(0, color="#c8ccd0", lw=1)

# istogramma di dove stanno davvero le celle
h, bordi = np.histogram(z, bins=70, range=(-2.2, 4.8))
base, altezza = -0.70, .34 * h / h.max()
a.bar(bordi[:-1], altezza, width=np.diff(bordi), bottom=base,
      align="edge", color=TENUE, edgecolor="none", zorder=1)
a.text(4.6, base + .04, "dove stanno\nle 8.294 celle", ha="right", va="bottom",
       fontsize=8.2, color=INK2, style="italic", linespacing=1.3)

esempi = [(-1.868, "la cella meno costruita", 12, 12, "left"),
          (-0.086, "la cella mediana", 6, 14, "left"),
          (1.728, "il 95° percentile", 8, -12, "left"),
          (4.606, "la cella più costruita", -10, -12, "right")]
for zv, eti, dx, dy, all_ in esempi:
    a.plot([zv], [b * zv], "o", color=BLU, ms=9, mec=SUP, mew=1.6, zorder=4)
    a.annotate(f"{eti}\nλp {it(mu + zv * sd, 2)} · z {it(zv, 2, True)}\n"
               f"→ {it(b * zv, 2, True)} °C",
               (zv, b * zv), xytext=(dx, dy), textcoords="offset points",
               ha=all_, va="bottom" if dy > 0 else "top",
               fontsize=8.2, color=INK2, linespacing=1.35)

a.annotate(f"pendenza = {it(b, 3, True)} °C\nper ogni z in più\n"
           f"— è IL COEFFICIENTE,\nuguale per tutte le celle",
           xy=(2.6, b * 2.6), xytext=(-2.05, 1.16), fontsize=9.2, color=BLU,
           ha="left", va="top", linespacing=1.45,
           arrowprops=dict(arrowstyle="->", color=BLU, lw=1.2,
                           connectionstyle="arc3,rad=-0.22"))
a.set_xlim(-2.3, 4.9)
a.set_ylim(base - .06, 1.66)
a.set_xlabel("z(λp)  =  (λp − 0,2816) / 0,1504", fontsize=9.5, color=INK2)
a.set_ylabel("contributo di λp alla LST della cella  (°C)",
             fontsize=9.5, color=INK2)
a.set_title("(a) il coefficiente è UNO, i contributi sono 8.294\n"
            "cambia il posto sulla retta, non la retta",
            fontsize=10.8, color=INK, loc="left", pad=8)

# ─────────────────────────────────── (b) la parabola dei minimi quadrati
bb = fig.add_subplot(gs[0, 1])
pulisci(bb, "both")
bb.plot(cand, sse, "-", color=INK2, lw=1.8, zorder=2)
bb.plot(cand[::2], sse[::2], "o", color=INK2, ms=3.2, zorder=2)
i_min = int(np.argmin(sse))
bb.plot([b], [sse.min()], "o", color=BLU, ms=11, mec=SUP, mew=1.8, zorder=4)
bb.axvline(b, color=BLU, lw=1.2, ls=(0, (4, 3)), zorder=1)
bb.annotate(f"il minimo: {it(b, 3, True)}\n← è questo il coefficiente",
            xy=(b, sse.min()), xytext=(b + .09, sse.min() + 105),
            fontsize=9.4, color=BLU, ha="left", linespacing=1.4,
            arrowprops=dict(arrowstyle="->", color=BLU, lw=1.2))
for c0, testo in ((0.0, "dose 0:\nλp «spento»"), (0.687, "dose +0,687:\nla "
                  "pendenza\ngrezza")):
    k = int(np.argmin(abs(cand - c0)))
    bb.plot([cand[k]], [sse[k]], "o", color=ARANCIO, ms=7, mec=SUP, mew=1.4,
            zorder=4)
    bb.annotate(testo, (cand[k], sse[k]),
                xytext=(0 if c0 == 0 else -12, 16),
                textcoords="offset points",
                ha="center" if c0 == 0 else "right", fontsize=8.3,
                color=ARANCIO, linespacing=1.3)
bb.set_xlabel("dose provata per λp  (°C per deviazione standard)",
              fontsize=9.5, color=INK2)
bb.set_ylabel("somma dei quadrati degli avanzi", fontsize=9.5, color=INK2)
bb.set_title("(b) come il metodo la sceglie\nprova tutte le dosi, tiene "
             "quella che sbaglia di meno",
             fontsize=10.8, color=INK, loc="left", pad=8)
bb.text(.255, .975, "con ogni dose provata gli altri 17\ncoefficienti "
        "vengono ri-ottimizzati:\nè il meglio possibile DATA quella dose",
        transform=bb.transAxes, ha="left", va="top", fontsize=8.2,
        color=INK2, style="italic", linespacing=1.4)

# ──────────────────────── (c) e (c') la pendenza grezza e quella depurata
for k, (X, Y, pend, tit, sub, xl, yl) in enumerate((
        (z, lst - lst.mean(), semplice,
         "(c) la domanda ingenua",
         "«le celle più costruite sono più calde?»",
         "z(λp)", "LST − media  (°C)"),
        (rx, ry, b,
         "(c′) la domanda del modello",
         "«…A PARITÀ di verde, asfalto, NDVI, SVF, altezze e posizione?»",
         "λp depurato dagli altri 17 predittori",
         "LST depurata dagli altri 17  (°C)"))):
    ax = fig.add_subplot(gs[1, k])
    pulisci(ax, "both")
    ax.scatter(X, Y, s=4, color=GRIGIO, alpha=.09, lw=0, zorder=1)
    xr = np.linspace(X.min(), X.max(), 50)
    col = ARANCIO if k == 0 else BLU
    ax.plot(xr, pend * xr, color=col, lw=2.6, zorder=3)
    ax.axhline(0, color="#c8ccd0", lw=1)
    ax.axvline(0, color="#c8ccd0", lw=1)
    ax.set_xlim(-2.4, 4.9 if k == 0 else 2.6)
    ax.set_ylim(-7.5, 7.5)
    ax.set_xlabel(xl, fontsize=9.5, color=INK2)
    ax.set_ylabel(yl, fontsize=9.5, color=INK2)
    ax.set_title(f"{tit}\n{sub}", fontsize=10.8, color=INK, loc="left", pad=8)
    ax.text(.03, .95, f"pendenza  {it(pend, 3, True)} °C", transform=ax.transAxes,
            ha="left", va="top", fontsize=12.5, color=col, weight="bold")
    if k == 1:
        ax.text(.03, .855,
                "di λp resta solo il 23% —\nil 77% lo spiegano gli altri.\n"
                "È su quel 23% che\nsi misura +0,313.",
                transform=ax.transAxes, ha="left", va="top", fontsize=8.6,
                color=INK2, linespacing=1.45)
    else:
        ax.text(.03, .855,
                "più del doppio: qui λp si prende\nanche il merito del verde "
                "che manca\ndove c'è cemento.",
                transform=ax.transAxes, ha="left", va="top", fontsize=8.6,
                color=INK2, linespacing=1.45)

fig.text(.5, .013, "Frisch–Waugh–Lovell: la pendenza in (c′) coincide con il "
         "coefficiente del modello completo fino alla quattordicesima cifra "
         "decimale — non è un'analogia, è lo stesso numero.",
         ha="center", fontsize=8.6, style="italic", color=INK2)
fig.subplots_adjust(left=.078, right=.982, top=.885, bottom=.088)
fig.savefig("/home/claude/analisi/coefficiente_lambda.png", dpi=140,
            facecolor=SUP)
print(f"ok · semplice {semplice:.4f} · depurato {b:.4f}")
