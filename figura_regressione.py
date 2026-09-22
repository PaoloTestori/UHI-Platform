"""
figura_regressione.py — regressione contro algebra: non sono la stessa cosa.

(a)  quando la relazione e' ESATTA (x = 10 - y) la regressione ritrova
     esattamente l'algebra: pendenza -1, intercetta 10, avanzi nulli.
(b)  appena c'e' dispersione non e' piu' un riarrangiamento: e' la retta che
     sbaglia meno, e resta un avanzo.
(c)  la prova del nove: l'algebra e' simmetrica, la regressione no. Regredire
     x su y e y su x da' due rette diverse.

Nessuna rete, nessun dato del progetto: sono numeri finti fatti apposta.
Scrive analisi/regressione_contro_algebra.png.
"""
from __future__ import annotations
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import statsmodels.api as sm

BLU, ARANCIO, GRIGIO = "#2a78d6", "#eb6834", "#8d8b85"
INK, INK2, SUP = "#0b0b0b", "#52514e", "#fcfcfb"


def it(x, n=2, segno=False):
    t = f"{x:+,.{n}f}" if segno else f"{x:,.{n}f}"
    return t.replace(",", "@").replace(".", ",").replace("@", ".")


def pulisci(ax):
    ax.set_facecolor(SUP)
    for l in ("top", "right"):
        ax.spines[l].set_visible(False)
    for l in ("left", "bottom"):
        ax.spines[l].set_color("#d8d7d2")
    ax.tick_params(labelsize=8.5, colors=INK2, length=3)
    ax.set_axisbelow(True)
    ax.grid(color="#eceae5", lw=.8)


rng = np.random.default_rng(7)
n = 120
y = rng.uniform(0.4, 9.6, n)
x_esatto = 10 - y
x_rumore = 10 - y + rng.normal(0, 1.5, n)

fig = plt.figure(figsize=(14.6, 5.6), facecolor=SUP)
gs = fig.add_gridspec(1, 3, wspace=.26)
fig.suptitle("«Regredire x su y» non è riscrivere x = z − y", fontsize=15.5,
             color=INK, y=.975)

LIM = (-0.4, 10.4)

# ══════════════════════════════════════ (a) la relazione esatta
a = fig.add_subplot(gs[0, 0])
pulisci(a)
f = sm.OLS(x_esatto, sm.add_constant(y)).fit()
a.scatter(y, x_esatto, s=18, color=GRIGIO, alpha=.55, lw=0)
xr = np.linspace(*LIM, 50)
a.plot(xr, f.params[0] + f.params[1] * xr, color=BLU, lw=2.4, zorder=1)
a.set_xlim(*LIM)
a.set_ylim(*LIM)
a.set_aspect("equal")
a.set_xlabel("y", fontsize=10, color=INK2)
a.set_ylabel("x", fontsize=10, color=INK2)
a.set_title("(a) se la relazione È esatta:  x = 10 − y\n"
            "la regressione ritrova l'algebra, e basta",
            fontsize=10.8, color=INK, loc="left", pad=8)
a.text(.96, .96, f"intercetta  {it(f.params[0], 3)}\n"
       f"pendenza   {it(f.params[1], 3, True)}\n"
       f"R² = {it(f.rsquared, 3)}\n"
       f"avanzo massimo  4·10⁻¹⁵",
       transform=a.transAxes, ha="right", va="top", fontsize=9.2, color=BLU,
       linespacing=1.6)
a.text(.04, .04, "qui la tua intuizione è giusta al 100%:\n"
       "non c'è niente da stimare, solo da spostare\ni termini.",
       transform=a.transAxes, ha="left", va="bottom", fontsize=8.6,
       color=INK2, linespacing=1.5)

# ══════════════════════════════════════ (b) con dispersione
b = fig.add_subplot(gs[0, 1])
pulisci(b)
f2 = sm.OLS(x_rumore, sm.add_constant(y)).fit()
prev = f2.params[0] + f2.params[1] * y
for yy, xx, pp in zip(y, x_rumore, prev):
    b.plot([yy, yy], [pp, xx], color=ARANCIO, lw=.9, alpha=.55, zorder=1)
b.scatter(y, x_rumore, s=18, color=GRIGIO, alpha=.7, lw=0, zorder=2)
b.plot(xr, f2.params[0] + f2.params[1] * xr, color=BLU, lw=2.4, zorder=3)
b.set_xlim(*LIM)
b.set_ylim(-1.2, 12.4)
b.set_xlabel("y", fontsize=10, color=INK2)
b.set_ylabel("x", fontsize=10, color=INK2)
b.set_title("(b) nel mondo vero la relazione è approssimata\n"
            "la retta non è data: è CERCATA, e resta un avanzo",
            fontsize=10.8, color=INK, loc="left", pad=8)
b.text(.96, .96, f"intercetta  {it(f2.params[0], 3)}\n"
       f"pendenza   {it(f2.params[1], 3, True)}\n"
       f"R² = {it(f2.rsquared, 3)}\n"
       f"avanzo tipico  {it(f2.resid.std(), 2)}",
       transform=b.transAxes, ha="right", va="top", fontsize=9.2, color=BLU,
       linespacing=1.6)
b.annotate("i segmenti arancioni sono gli avanzi:\n"
           "la retta è quella che rende minima\nla somma dei loro quadrati",
           xy=(y[3], (x_rumore[3] + prev[3]) / 2), xytext=(.30, .045),
           textcoords=b.transAxes, fontsize=8.6, color=ARANCIO, ha="left",
           va="bottom", linespacing=1.5,
           arrowprops=dict(arrowstyle="->", color=ARANCIO, lw=1,
                           connectionstyle="arc3,rad=-0.2"))

# ══════════════════════════════════════ (c) l'asimmetria
c = fig.add_subplot(gs[0, 2])
pulisci(c)
g2 = sm.OLS(y, sm.add_constant(x_rumore)).fit()
c.scatter(y, x_rumore, s=18, color=GRIGIO, alpha=.7, lw=0, zorder=2)
c.plot(xr, f2.params[0] + f2.params[1] * xr, color=BLU, lw=2.4, zorder=3,
       label=f"x su y   pendenza {it(f2.params[1], 2, True)}")
c.plot(xr, (xr - g2.params[0]) / g2.params[1], color=ARANCIO, lw=2.4, zorder=3,
       label=f"y su x   pendenza {it(1 / g2.params[1], 2, True)}")
c.set_xlim(*LIM)
c.set_ylim(-1.2, 12.4)
c.set_xlabel("y", fontsize=10, color=INK2)
c.set_ylabel("x", fontsize=10, color=INK2)
c.set_title("(c) la prova del nove: non è simmetrica\n"
            "stessi punti, due rette diverse",
            fontsize=10.8, color=INK, loc="left", pad=8)
c.legend(fontsize=9, frameon=False, loc="upper right", labelcolor=INK2)
c.text(.04, .045,
       "«x = z − y» e «y = z − x» sono la stessa frase.\n"
       "«x su y» e «y su x» no: la prima minimizza\n"
       "le distanze verticali, la seconda quelle\n"
       "orizzontali. Coincidono solo se R² = 1.",
       transform=c.transAxes, ha="left", va="bottom", fontsize=8.6,
       color=INK2, linespacing=1.5,
       bbox=dict(boxstyle="round,pad=0.4", facecolor=SUP, alpha=.88,
                 edgecolor="#e2e0db", lw=.8))

fig.text(.5, .015, "numeri finti, fatti apposta · il prodotto delle due "
         "pendenze di (c) vale esattamente R²: "
         f"{it(f2.params[1], 3, True)} × {it(g2.params[1], 3, True)} = "
         f"{it(f2.params[1] * g2.params[1], 3)}",
         ha="center", fontsize=8.6, style="italic", color=INK2)
fig.subplots_adjust(left=.055, right=.985, top=.815, bottom=.135)
fig.savefig("/home/claude/analisi/regressione_contro_algebra.png", dpi=140,
            facecolor=SUP)
print(f"ok · esatta: pendenza {f.params[1]:.6f} R2 {f.rsquared:.6f} · "
      f"con rumore: {f2.params[1]:.4f} R2 {f2.rsquared:.4f} · "
      f"y su x riletta: {1 / g2.params[1]:.4f}")
