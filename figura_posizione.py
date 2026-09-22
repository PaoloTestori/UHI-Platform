"""
figura_posizione.py — i cinque coefficienti del blocco POSIZIONE.

(a)  quei cinque numeri, messi insieme, sono UNA SUPERFICIE liscia sopra
     Milano: qui e' mappata cella per cella, con le sue isolinee.
(b)  due tagli della superficie che passano per il centro: la pendenza al
     centro e' il coefficiente lineare, la piega e' quello quadratico.
(c)  non sono calcolati a parte: stimati da soli o dentro il modello completo
     vengono numeri diversi — segno compreso.

Nessuna rete. Scrive analisi/posizione_superficie.png.
"""
from __future__ import annotations
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
import statsmodels.api as sm

from modello import carica, trend, QUANTO, FORMA, GRADO_TREND

BLU, ARANCIO, GRIGIO = "#2a78d6", "#eb6834", "#8d8b85"
INK, INK2, SUP = "#0b0b0b", "#52514e", "#fcfcfb"
# divergente: freddo → neutro → caldo, con il grigio nel mezzo (lo zero
# e' la cella media, non un estremo)
DIV = LinearSegmentedColormap.from_list(
    "freddocaldo", ["#1a4f96", "#7aa9de", "#e9e7e2", "#f0a07a", "#c2451a"])


def it(x, n=2, segno=False):
    t = f"{x:+,.{n}f}" if segno else f"{x:,.{n}f}"
    return t.replace(",", "@").replace(".", ",").replace("@", ".")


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


# ────────────────────────────────────────────────────────────── il modello
d = carica()
u = d[d.urbano].copy()
for c in ("frac_verde", "frac_agricolo", "frac_acqua", "frac_strada"):
    u[c] = u[c].fillna(0.0)
p = u.dropna(subset=QUANTO + FORMA + ["lst"]).copy()
nt = trend(p, GRADO_TREND)
g = QUANTO + FORMA
mu, sd = p[g].mean(), p[g].std()
Z = (p[g] - mu) / sd
Z[nt] = p[nt]
y = p.lst.values
full = sm.OLS(y, sm.add_constant(Z[nt + g])).fit()
solo = sm.OLS(y, sm.add_constant(Z[nt])).fit()

cx, cy = full.params["trend_x1y0"], full.params["trend_x0y1"]
cxx, cxy, cyy = (full.params["trend_x2y0"], full.params["trend_x1y1"],
                 full.params["trend_x0y2"])


def superficie(X, Y):
    return cx * X + cy * Y + cxx * X ** 2 + cxy * X * Y + cyy * Y ** 2


p["pos"] = superficie(p.trend_x1y0.values, p.trend_x0y1.values)

fig = plt.figure(figsize=(15.4, 7.8), facecolor=SUP)
gs = fig.add_gridspec(1, 3, width_ratios=[1.22, 1.02, .92], wspace=.38)
fig.suptitle("Il blocco POSIZIONE: cinque numeri che insieme disegnano una "
             "superficie", fontsize=15.5, color=INK, y=.965)

# ═════════════════════════════════════════════ (a) la superficie, mappata
a = fig.add_subplot(gs[0, 0])
pulisci(a)
r0, r1 = int(p.riga.min()), int(p.riga.max())
c0, c1 = int(p.colonna.min()), int(p.colonna.max())
arr = np.full((r1 - r0 + 1, c1 - c0 + 1), np.nan)
arr[p.riga.astype(int) - r0, p.colonna.astype(int) - c0] = p.pos.values
xmin, xmax = p.trend_x1y0.min() - .05, p.trend_x1y0.max() + .05
ymin, ymax = p.trend_x0y1.min() - .05, p.trend_x0y1.max() + .05
norma = TwoSlopeNorm(vmin=p.pos.min(), vcenter=0.0, vmax=p.pos.max())
im = a.imshow(arr, extent=[xmin, xmax, ymin, ymax], origin="upper",
              cmap=DIV, norm=norma, interpolation="nearest")
GX, GY = np.meshgrid(np.linspace(xmin, xmax, 300),
                     np.linspace(ymin, ymax, 300))
cs = a.contour(GX, GY, superficie(GX, GY), levels=np.arange(-1.4, .9, .25),
               colors="#3f3e3b", linewidths=.7, alpha=.55)
a.clabel(cs, fmt=lambda v: it(v, 2, True), fontsize=7, inline=True)
a.plot([0], [0], "o", color=INK, ms=9, mec=SUP, mew=1.6, zorder=5)
a.annotate("x = 0, y = 0\nil baricentro\ndelle celle urbane", (0, 0),
           xytext=(9, -9), textcoords="offset points", fontsize=8.2,
           color=INK, va="top", linespacing=1.35)
a.set_xlabel("x — km dal centro (est positivo)", fontsize=9.5, color=INK2)
a.set_ylabel("y — km dal centro (nord positivo)", fontsize=9.5, color=INK2)
a.set_title("(a) i cinque termini, valutati su ogni cella\n"
            "è tutto quello che quei cinque numeri sanno fare",
            fontsize=10.8, color=INK, loc="left", pad=8)
cb = fig.colorbar(im, ax=a, fraction=.046, pad=.03)
cb.set_label("contributo della posizione (°C)", fontsize=9, color=INK2)
cb.ax.tick_params(labelsize=8, colors=INK2)
cb.outline.set_visible(False)
a.text(.02, .02, f"escursione {it(p.pos.min(), 2, True)} → "
       f"{it(p.pos.max(), 2, True)} °C", transform=a.transAxes, ha="left",
       va="bottom", fontsize=8.6, color=INK,
       bbox=dict(boxstyle="round,pad=0.4", facecolor=SUP, edgecolor="#d8d7d2",
                 lw=.8))

# ═══════════════════════════════════════════════ (b) due tagli al centro
bb = fig.add_subplot(gs[0, 1])
pulisci(bb, "both")
ty = np.linspace(ymin, ymax, 300)
tx = np.linspace(xmin, xmax, 300)
bb.plot(ty, superficie(0 * ty, ty), color=ARANCIO, lw=2.6,
        label="taglio sud → nord  (x = 0)")
bb.plot(tx, superficie(tx, 0 * tx), color=BLU, lw=2.6,
        label="taglio ovest → est  (y = 0)")
# la tangente al centro del taglio sud-nord: e' il coefficiente lineare
tt = np.linspace(-3.2, 3.2, 2)
bb.plot(tt, cy * tt, color=ARANCIO, lw=1.2, ls=(0, (4, 3)))
bb.annotate(f"la pendenza della tratteggiata\nè {it(cy, 5, True)} °C/km: "
            f"è il\ncoefficiente di y", (2.4, cy * 2.4),
            xytext=(1.1, -.30), fontsize=8.5, color=ARANCIO, ha="left",
            va="top", linespacing=1.4,
            arrowprops=dict(arrowstyle="->", color=ARANCIO, lw=1.1,
                            connectionstyle="arc3,rad=-0.25"))
bb.plot([0], [0], "o", color=INK, ms=8, mec=SUP, mew=1.5, zorder=5)
bb.axhline(0, color="#c8ccd0", lw=1)
bb.axvline(0, color="#c8ccd0", lw=1)
bb.set_xlabel("km dal centro", fontsize=9.5, color=INK2)
bb.set_ylabel("contributo della posizione (°C)", fontsize=9.5, color=INK2)
bb.set_title("(b) la stessa superficie, tagliata in due\n"
             "la pendenza al centro è il termine lineare",
             fontsize=10.8, color=INK, loc="left", pad=8)
bb.legend(fontsize=8.8, frameon=False, loc="upper left", labelcolor=INK2)
bb.annotate("sud → nord: 1,7 °C da un capo\nall'altro. È qui tutto il "
            "lavoro\ndel blocco posizione.",
            xy=(-7.6, superficie(0, -7.6)), xytext=(1.1, -.72), fontsize=8.5,
            color=ARANCIO, ha="left", va="top", linespacing=1.4,
            arrowprops=dict(arrowstyle="->", color=ARANCIO, lw=1,
                            connectionstyle="arc3,rad=0.22"))
bb.annotate("ovest → est: quasi piatta,\nappena 0,15 °C in diciotto km",
            xy=(4.2, superficie(4.2, 0)), xytext=(1.1, -1.12),
            fontsize=8.5, color=BLU, ha="left", va="top", linespacing=1.4,
            arrowprops=dict(arrowstyle="->", color=BLU, lw=1,
                            connectionstyle="arc3,rad=-0.28"))

# ═══════════════════════════ (c) da soli o dentro il modello: non e' lo stesso
cc = fig.add_subplot(gs[0, 2])
pulisci(cc, "x")
eti = {"trend_x1y0": "x\novest-est", "trend_x0y1": "y\nsud-nord",
       "trend_x2y0": "x²", "trend_x1y1": "x·y", "trend_x0y2": "y²"}
ordine = nt
yy = np.arange(len(ordine))[::-1]
h = .34
cc.barh(yy + h / 2 + .02, [solo.params[c] for c in ordine], height=h,
        color=GRIGIO, label="stimati DA SOLI (solo posizione)")
cc.barh(yy - h / 2 - .02, [full.params[c] for c in ordine], height=h,
        color=BLU, label="stimati DENTRO il modello completo")
cc.axvline(0, color="#c8ccd0", lw=1.2)
cc.set_yticks(yy)
cc.set_yticklabels([eti[c] for c in ordine], fontsize=9, color=INK2)
cc.set_xlabel("coefficiente  (°C per km, o per km²)", fontsize=9.5, color=INK2)
cc.set_title("(c) non sono calcolati a parte\nda soli danno numeri diversi",
             fontsize=10.8, color=INK, loc="left", pad=8)
ky = ordine.index("trend_x0y1")
cc.annotate("stimati DA SOLI", (solo.params["trend_x0y1"], yy[ky] + h / 2 + .02),
            xytext=(7, 0), textcoords="offset points", va="center",
            fontsize=8.6, color=GRIGIO)
cc.annotate("stimati DENTRO il\nmodello completo",
            (full.params["trend_x0y1"], yy[ky] - h / 2 - .02),
            xytext=(7, -2), textcoords="offset points", va="center",
            fontsize=8.6, color=BLU, linespacing=1.4)
k = ordine.index("trend_x1y0")
cc.annotate(f"da solo {it(solo.params['trend_x1y0'], 3, True)},\n"
            f"dentro {it(full.params['trend_x1y0'], 3, True)}:\n"
            f"cambia SEGNO", (.052, yy[k] + h / 2),
            xytext=(.068, yy[k] - .05), fontsize=8.6, color=INK, ha="left",
            va="center", linespacing=1.4,
            arrowprops=dict(arrowstyle="->", color=INK2, lw=1,
                            connectionstyle="arc3,rad=0.25"))
cc.set_xlim(-.040, .175)
cc.set_ylim(-.62, 4.62)

fig.text(.5, .018, "i cinque coefficienti escono dallo stesso identico calcolo "
         "che produce gli altri quattordici: una sola regressione ai minimi "
         "quadrati, diciannove numeri decisi insieme",
         ha="center", fontsize=8.6, style="italic", color=INK2)
fig.subplots_adjust(left=.055, right=.985, top=.845, bottom=.115)
fig.savefig("/home/claude/analisi/posizione_superficie.png", dpi=140,
            facecolor=SUP)
print(f"ok · superficie da {p.pos.min():+.3f} a {p.pos.max():+.3f} °C · "
      f"x1y0 solo {solo.params['trend_x1y0']:+.5f} vs completo "
      f"{full.params['trend_x1y0']:+.5f}")
