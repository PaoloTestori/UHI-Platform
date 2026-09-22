"""
figura_quadrati.py — che cos'e' la somma dei quadrati, e cosa fanno gli altri
coefficienti mentre se ne prova uno.

(a)  i quadrati, disegnati davvero: per otto celle vere di Milano il quadrato
     ha per lato l'avanzo. La somma dei quadrati e' la somma delle AREE.
(b)  al variare della dose provata per lambda_p, gli altri coefficienti NON
     stanno fermi: si riaggiustano tutti, ogni volta.
(c)  la larghezza del fondo della parabola E' l'errore standard.

Nessuna rete. Scrive analisi/quadrati_e_dosi.png.
"""
from __future__ import annotations
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import statsmodels.api as sm

from modello import carica, trend, QUANTO, FORMA, GRADO_TREND

BLU, ARANCIO, GRIGIO = "#2a78d6", "#eb6834", "#8d8b85"
VIOLA, VERDE = "#8b5fbf", "#0f9d76"
INK, INK2, SUP = "#0b0b0b", "#52514e", "#fcfcfb"


def it(x, n=2, segno=False):
    """Numero all'italiana: punto per le migliaia, virgola per i decimali."""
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
cols = nt + g
full = sm.OLS(y, sm.add_constant(Z[cols])).fit()
n, k = len(p), len(cols) + 1
SSE = (full.resid ** 2).sum()
sigma2 = SSE / (n - k)
b = full.params["lambda_p"]
p = p.assign(prev=full.fittedvalues, av=full.resid)

fig = plt.figure(figsize=(14.2, 10.4), facecolor=SUP)
gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.04], hspace=.34, wspace=.24)
fig.suptitle("La somma dei quadrati, e cosa fanno gli altri coefficienti",
             fontsize=15.5, color=INK, y=.972)

# ═══════════════════════════════════ (a) i quadrati, disegnati per davvero
a = fig.add_subplot(gs[0, :])
pulisci(a)
# celle scelte per |avanzo| crescente: i quadrati piccoli stanno al centro,
# cosi' il testo ci sta sopra e sotto senza coprire niente
mira = [-1.90, -1.30, -0.80, -0.30, 0.35, 0.90, 1.50, 2.10]
usati, righe = set(), []
for m in mira:
    cand = p[~p.index.isin(usati)]
    j = (cand.av - m).abs().idxmin()
    usati.add(j)
    righe.append(j)
q = p.loc[righe]
av = q.av.values
passo = 2.95
xs = np.arange(len(av)) * passo

a.axhline(0, color=INK2, lw=1.8, zorder=3)
for x0, e in zip(xs, av):
    col = ARANCIO if e > 0 else BLU
    lato = abs(e)
    a.add_patch(Rectangle((x0, min(0, e)), lato, lato, facecolor=col,
                          alpha=.16, edgecolor=col, lw=1.1, zorder=2))
    a.plot([x0, x0], [0, e], color=col, lw=2.2, zorder=4)
    a.plot([x0], [e], "o", color=col, ms=8, mec=SUP, mew=1.5, zorder=5)
    a.plot([x0], [0], "_", color=INK2, ms=14, mew=2.2, zorder=5)
    testo = f"avanzo {it(e, 2, True)}\narea {it(e * e, 2)}"
    if lato >= .75:
        a.annotate(testo, (x0 + lato / 2, min(0, e) + lato / 2), ha="center",
                   va="center", fontsize=8.4, color=col, linespacing=1.4,
                   zorder=6)
    else:
        su = e > 0
        a.annotate(testo, (x0 + lato / 2, e + (.30 if su else -.30)),
                   ha="center", va="bottom" if su else "top",
                   fontsize=8.4, color=col, linespacing=1.4, zorder=6)

a.set_xlim(-1.6, xs[-1] + abs(av[-1]) + 1.6)
a.set_ylim(-2.6, 2.6)
a.set_aspect("equal", adjustable="datalim")
a.set_xticks([])
a.spines["bottom"].set_visible(False)
a.set_ylabel("avanzo:  osservato − previsto  (°C)", fontsize=9.5, color=INK2)
a.set_title("(a) che cos'è la «somma dei quadrati»: sono quadrati veri, e si "
            "sommano le loro AREE\n"
            "la riga nera è quello che il modello prevede · il pallino è "
            "quello che il satellite ha misurato · otto celle vere di Milano",
            fontsize=10.8, color=INK, loc="left", pad=8)
a.text(.5, .975,
       "perché al QUADRATO e non in valore assoluto?   ①  così un +2 e un −2 "
       "non si cancellano   ②  un errore doppio conta QUATTRO volte: il "
       "metodo odia gli sbagli grossi",
       transform=a.transAxes, ha="center", va="top", fontsize=9, color=INK2)
a.text(.53, .035,
       f"queste 8 aree fanno {it((av ** 2).sum())} °C²  ·  "
       f"tutte e {it(n, 0)} insieme fanno {it(SSE, 1)} °C²  ←  è IL NUMERO "
       f"della tabella  ·  {it(SSE, 1)} / {it(n, 0)} = {it(SSE / n)} °C² "
       f"(area media)  ·  √{it(SSE / n)} = {it(np.sqrt(SSE / n))} °C  ←  "
       f"l'avanzo tipico",
       transform=a.transAxes, ha="center", va="bottom", fontsize=8.9,
       color=INK,
       bbox=dict(boxstyle="round,pad=0.5", facecolor="#f7f6f3",
                 edgecolor="#d8d7d2", lw=.9))

# ═══════════════════════ (b) cosa fanno gli altri mentre se ne prova uno
bb = fig.add_subplot(gs[1, 0])
pulisci(bb, "both")
altri = [c for c in cols if c != "lambda_p"]
A = sm.add_constant(Z[altri])
guarda = [("svf", "SVF", ARANCIO, 0), ("ndvi", "NDVI", BLU, 0),
          ("h_media", "altezza media", VIOLA, 9),
          ("frac_strada", "strade", VERDE, 0),
          ("frac_acqua", "acqua", GRIGIO, -10)]
dosi = np.round(np.arange(0.0, 0.705, 0.025), 4)
tracce = {c: [] for c, _, _, _ in guarda}
for c0 in dosi:
    r = sm.OLS(y - c0 * Z["lambda_p"].values, A).fit()
    for c, _, _, _ in guarda:
        tracce[c].append(r.params[c])
for c, eti, col, dy in guarda:
    v = np.array(tracce[c])
    bb.plot(dosi, v, color=col, lw=2.2)
    bb.plot([b], [full.params[c]], "o", color=col, ms=8, mec=SUP, mew=1.5,
            zorder=4)
    bb.annotate(f"{eti}  ({it(v[-1] - v[0], 2, True)})", (dosi[-1], v[-1]),
                xytext=(8, dy), textcoords="offset points", va="center",
                fontsize=8.6, color=col)
bb.axvline(b, color=INK2, lw=1.2, ls=(0, (4, 3)))
bb.annotate("la dose vera: +0,313\n(qui ogni coefficiente vale\nquello che "
            "sta nella tabella)", xy=(b, .62), xytext=(b - .025, .62),
            fontsize=8.6, color=INK2, va="center", ha="right",
            linespacing=1.4)
bb.axhline(0, color="#c8ccd0", lw=1)
bb.set_xlim(-0.03, 0.95)
bb.set_ylim(-1.14, .78)
bb.set_xlabel("dose provata per λp", fontsize=9.5, color=INK2)
bb.set_ylabel("valore che prende quel coefficiente", fontsize=9.5, color=INK2)
bb.set_title("(b) gli altri NON stanno fermi: si riaggiustano tutti\n"
             "fra parentesi, di quanto si sposta ciascuno lungo la corsa",
             fontsize=10.8, color=INK, loc="left", pad=8)
bb.text(.025, .30, "l'acqua quasi non si muove: non è\n«imparentata» con λp.\n"
        "Lo SVF si sposta di mezzo grado:\nè il più intrecciato.",
        transform=bb.transAxes, ha="left", va="top", fontsize=8.4,
        color=INK2, style="italic", linespacing=1.5)

# ═══════════════════════════ (c) la larghezza del fondo È l'errore standard
cc = fig.add_subplot(gs[1, 1])
pulisci(cc, "both")
dd = np.linspace(-.085, .085, 400)
for nome, eti, col, lato, ax_x in (("lambda_p", "λp", BLU, 1, .70),
                                   ("frac_acqua", "acqua", GRIGIO, -1, .30)):
    alt = [c for c in cols if c != nome]
    r2 = sm.OLS(Z[nome], sm.add_constant(Z[alt])).fit().rsquared
    S = (n - 1) * (1 - r2)       # quanta informazione resta su quel predittore
    se = np.sqrt(sigma2 / S)
    cc.plot(dd, dd ** 2 * S, color=col, lw=2.4)
    cc.plot([-se, se], [sigma2, sigma2], "o", color=col, ms=8, mec=SUP,
            mew=1.5, zorder=4)
    cc.annotate(f"{eti}:  VIF {it(1 / (1 - r2))}\nerrore standard "
                f"{it(se, 4)} °C\n↓", (lato * se, sigma2),
                xytext=(ax_x, .97), textcoords=cc.transAxes,
                fontsize=9.2, color=col, linespacing=1.5, ha="center",
                va="top",
                arrowprops=dict(arrowstyle="-", color=col, lw=.9, alpha=.45,
                                connectionstyle="arc3,rad=0"))
cc.axhline(sigma2, color=INK2, lw=1.1, ls=(0, (4, 3)))
cc.annotate(f"a +1 errore standard la somma dei quadrati sale "
            f"sempre di {it(sigma2)} °C²", (0, sigma2), xytext=(0, 7),
            textcoords="offset points", fontsize=8.5, color=INK2, ha="center")
cc.set_ylim(0, 15)
cc.set_xlim(-.088, .088)
cc.set_xlabel("di quanto si sbaglia la dose  (°C per dev. standard)",
              fontsize=9.5, color=INK2)
cc.set_ylabel("quanto peggiora la somma dei quadrati", fontsize=9.5, color=INK2)
cc.set_title("(c) la LARGHEZZA del fondo è l'errore standard\n"
             "fondo largo = tante dosi vanno quasi uguale = più incertezza",
             fontsize=10.8, color=INK, loc="left", pad=8)

fig.text(.5, .012, "la parabola è esatta: somma dei quadrati = minimo + "
         "(scarto della dose)² × (n−1)(1−R²ⱼ) — e (1−R²ⱼ) è l'inverso del "
         "VIF, quindi più un predittore è ridondante, più largo è il suo fondo "
         "e più incerto il suo coefficiente",
         ha="center", fontsize=8.5, style="italic", color=INK2)
fig.subplots_adjust(left=.068, right=.90, top=.885, bottom=.078)
fig.savefig("/home/claude/analisi/quadrati_e_dosi.png", dpi=140, facecolor=SUP)
print(f"ok · SSE {SSE:,.1f} · sigma2 {sigma2:.4f} · 8 quadrati "
      f"{(av ** 2).sum():.2f}")
