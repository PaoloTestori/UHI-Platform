"""
figura_sintesi_b1.py — la figura del ramo B1, in un colpo solo.

Racconta l'arco del risultato in quattro pannelli, tutti sulla stessa
grandezza: quanti gradi vale un'unita' di Sky View Factor.

(a)  la correlazione grezza ha il segno SBAGLIATO: piu' cielo, meno caldo.
(b)  dentro i terzili di lambda_p il segno si raddrizza in tutti e tre —
     paradosso di Simpson, e la spia che manca un controllo.
(c)  depurato da tutti gli altri predittori (Frisch-Waugh) il segno e'
     positivo e netto: e' il coefficiente del modello completo.
(d)  e non si muove: otto specificazioni diverse, stesso risultato.

Nessuna rete. Scrive analisi/sintesi_b1.png.
"""
from __future__ import annotations
import json
import warnings

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import statsmodels.api as sm

from modello import carica, trend, QUANTO, FORMA, GRADO_TREND, BLOCCO_M

BLU, ARANCIO, GRIGIO = "#2a78d6", "#eb6834", "#8d8b85"
VERDE = "#0f9d76"
INK, INK2, SUP = "#0b0b0b", "#52514e", "#fcfcfb"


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


# ────────────────────────────────────────────────────────────── il dato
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
tr = json.load(open("storico/griglia.json"))["transform"]


def blocchi(metri):
    la = int(round(metri / tr[0]))
    return ((p.riga // la).astype(str) + "_" + (p.colonna // la).astype(str)).values


bl = blocchi(BLOCCO_M)


def stima(colonne, gruppi=bl, ZZ=None, yy=None):
    ZZ = Z if ZZ is None else ZZ
    yy = y if yy is None else yy
    m = sm.OLS(yy, sm.add_constant(ZZ[colonne]))
    i = m.fit()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = m.fit(cov_type="cluster", cov_kwds={"groups": gruppi})
    return i, r


pieno, rob = stima(cols)
SD_SVF = sd["svf"]                       # per passare da °C/sigma a °C per unita'

fig = plt.figure(figsize=(14.2, 10.2), facecolor=SUP)
gs = fig.add_gridspec(2, 2, hspace=.40, wspace=.24)
fig.suptitle("B1 — la forma del costruito spiega il calore, ma solo dopo aver "
             "tolto tutto il resto", fontsize=15.5, color=INK, y=.968)
fig.text(.5, .932, "Sky View Factor contro temperatura di superficie · "
         "8.294 celle urbane da 100 m · Milano, estati 2013-2026",
         ha="center", fontsize=10, color=INK2)

LIMX, LIMY = (.15, 1.02), (-6.2, 6.2)
ETIY = "LST − media di Milano  (°C)"

# ═════════════════════════════════════ (a) la correlazione grezza: sbagliata
a = fig.add_subplot(gs[0, 0])
pulisci(a, "both")
yc = y - y.mean()
a.scatter(p.svf, yc, s=4, color=GRIGIO, alpha=.10, lw=0)
pend_a = np.polyfit(p.svf, yc, 1)
xr = np.linspace(*LIMX, 50)
a.plot(xr, np.polyval(pend_a, xr), color=ARANCIO, lw=2.8)
a.axhline(0, color="#c8ccd0", lw=1)
a.set_xlim(*LIMX)
a.set_ylim(*LIMY)
a.set_xlabel("Sky View Factor della cella", fontsize=9.5, color=INK2)
a.set_ylabel(ETIY, fontsize=9.5, color=INK2)
a.set_title("(a) la correlazione grezza — e ha il segno SBAGLIATO",
            fontsize=11, color=INK, loc="left", pad=8)
a.text(.03, .96, f"{it(pend_a[0], 2, True)} °C per unità di SVF\n"
       f"r = {it(np.corrcoef(p.svf, y)[0, 1], 3, True)}",
       transform=a.transAxes, ha="left", va="top", fontsize=11.5,
       color=ARANCIO, weight="bold", linespacing=1.5)
a.text(.03, .80, "«dove si vede più cielo fa più fresco»:\n"
       "lo SVF sta misurando la campagna,\nnon la geometria del canyon.",
       transform=a.transAxes, ha="left", va="top", fontsize=8.8,
       color=INK2, linespacing=1.5)

# ══════════════════════════════════ (b) dentro i terzili il segno si raddrizza
b = fig.add_subplot(gs[0, 1])
pulisci(b, "both")
p["terz"] = pd.qcut(p.lambda_p, 3, labels=["bassa", "media", "alta"])
colori = {"bassa": VERDE, "media": BLU, "alta": ARANCIO}
righe = []
for t, gg in p.groupby("terz", observed=True):
    col = colori[t]
    b.scatter(gg.svf, gg.lst - y.mean(), s=4, color=col, alpha=.10, lw=0)
    pe = np.polyfit(gg.svf, gg.lst - y.mean(), 1)
    xr2 = np.linspace(gg.svf.quantile(.01), gg.svf.quantile(.99), 50)
    b.plot(xr2, np.polyval(pe, xr2), color=col, lw=2.8)
    righe.append((t, gg.lambda_p.median(), pe[0],
                  np.corrcoef(gg.svf, gg.lst)[0, 1], len(gg)))
b.axhline(0, color="#c8ccd0", lw=1)
b.set_xlim(*LIMX)
b.set_ylim(*LIMY)
b.set_xlabel("Sky View Factor della cella", fontsize=9.5, color=INK2)
b.set_ylabel(ETIY, fontsize=9.5, color=INK2)
b.set_title("(b) dentro i terzili di suolo costruito, il segno si raddrizza",
            fontsize=11, color=INK, loc="left", pad=8)
testo = "\n".join(
    f"λp {t:<6} mediana {it(lam, 2)}   {it(pe, 2, True)} °C/SVF"
    for t, lam, pe, _, _ in righe)
b.text(.03, .96, "tutti e tre POSITIVI", transform=b.transAxes, ha="left",
       va="top", fontsize=11.5, color=INK, weight="bold")
for k, (t, lam, pe, _, n) in enumerate(righe):
    b.text(.03, .885 - k * .062,
           f"λp {t:<6} mediana {it(lam, 2)}    {it(pe, 2, True)} °C per SVF",
           transform=b.transAxes, ha="left", va="top", fontsize=9,
           color=colori[t])
b.text(.03, .30, "è il paradosso di Simpson: il segno grezzo\n"
       "e quello a parità di copertura sono opposti.\n"
       "La spia che il confronto grezzo mescolava\ncittà e campagna.",
       transform=b.transAxes, ha="left", va="top", fontsize=8.8,
       color=INK2, linespacing=1.5)

# ═══════════════════════ (c) depurato da tutto il resto: Frisch-Waugh
c = fig.add_subplot(gs[1, 0])
pulisci(c, "both")
altri = [k for k in cols if k != "svf"]
A = sm.add_constant(Z[altri])
rx = sm.OLS(Z["svf"], A).fit()
ry = sm.OLS(y, A).fit().resid
b_svf = pieno.params["svf"]
se_b = rob.bse["svf"]
c.scatter(rx.resid * SD_SVF, ry, s=4, color=GRIGIO, alpha=.10, lw=0)
xr3 = np.linspace(-.22, .22, 50)
c.plot(xr3, (b_svf / SD_SVF) * xr3, color=BLU, lw=2.8)
c.axhline(0, color="#c8ccd0", lw=1)
c.axvline(0, color="#c8ccd0", lw=1)
c.set_xlim(-.235, .235)
c.set_ylim(*LIMY)
c.set_xlabel("SVF depurato dagli altri 17 predittori  (unità di SVF)",
             fontsize=9.5, color=INK2)
c.set_ylabel("LST depurata dagli altri 17  (°C)", fontsize=9.5, color=INK2)
c.set_title("(c) a parità di copertura, verde, NDVI, altezze e posizione",
            fontsize=11, color=INK, loc="left", pad=8)
c.text(.03, .96, f"{it(b_svf / SD_SVF, 2, True)} °C per unità di SVF\n"
       f"({it(b_svf, 3, True)} °C per deviazione standard)",
       transform=c.transAxes, ha="left", va="top", fontsize=11.5,
       color=BLU, weight="bold", linespacing=1.5)
c.text(.03, .80, f"t a blocchi da 1,25 km = {it(b_svf / se_b, 1, True)}\n"
       f"dello SVF resta il {1 - rx.rsquared:.0%}: è su quello\n"
       f"che la pendenza è misurata.",
       transform=c.transAxes, ha="left", va="top", fontsize=8.8,
       color=INK2, linespacing=1.5)
c.text(.97, .05, "il segno previsto dalla fisica:\npiù cielo aperto = più "
       "radiazione\nsul suolo, di giorno",
       transform=c.transAxes, ha="right", va="bottom", fontsize=8.8,
       color=BLU, linespacing=1.5)

# ══════════════════════════════════════════ (d) e non si muove
dd = fig.add_subplot(gs[1, 1])
pulisci(dd, "x")
spec = []
spec.append(("modello completo", b_svf, se_b, True))
TOLTI = ["frac_verde", "h_sd", "convessita"]
rid = [k for k in cols if k not in TOLTI]
i_r, r_r = stima(rid)
spec.append(("ridotto (tolti i 3 nulli)", i_r.params["svf"], r_r.bse["svf"], False))
for grado in (1, 3):
    pp = p.copy()
    n2 = trend(pp, grado)
    ZZ = (pp[g] - pp[g].mean()) / pp[g].std()
    ZZ[n2] = pp[n2]
    i2, r2 = stima(n2 + g, ZZ=ZZ)
    spec.append((f"trend di grado {grado}", i2.params["svf"], r2.bse["svf"], False))
for bm in (500, 1000, 2000, 3000):
    _, rr = stima(cols, gruppi=blocchi(bm))
    spec.append((f"blocchi da {it(bm, 0)} m", b_svf, rr.bse["svf"], False))

yy = np.arange(len(spec))[::-1]
for k, (nome, bb, se, forte) in enumerate(spec):
    col = BLU if forte else INK2
    lw = 3.0 if forte else 2.0
    dd.plot([bb - 1.96 * se, bb + 1.96 * se], [yy[k]] * 2, color=col, lw=lw,
            solid_capstyle="round", alpha=1 if forte else .75)
    dd.plot([bb], [yy[k]], "o", color=col, ms=9 if forte else 7, mec=SUP,
            mew=1.5, zorder=3)
    dd.annotate(f"{it(bb, 3, True)}   t {it(bb / se, 1, True)}",
                (bb + 1.96 * se, yy[k]), xytext=(9, 0),
                textcoords="offset points", va="center", fontsize=8.6,
                color=col)
dd.axvline(0, color="#c8ccd0", lw=1.4)
dd.set_yticks(yy)
dd.set_yticklabels([s[0] for s in spec], fontsize=9, color=INK2)
dd.get_yticklabels()[0].set_color(INK)
dd.get_yticklabels()[0].set_fontweight("bold")
dd.set_xlim(-.05, .78)
dd.set_ylim(-1.05, len(spec) - .35)
dd.set_xlabel("coefficiente dello SVF  (°C per deviazione standard)",
              fontsize=9.5, color=INK2)
dd.set_title("(d) e non si muove — otto specificazioni",
             fontsize=11, color=INK, loc="left", pad=8)
dd.text(.985, .015, "barra = intervallo al 95% con errori a blocchi",
        transform=dd.transAxes, ha="right", va="bottom", fontsize=8.4,
        color=INK2, style="italic")

fig.text(.5, .012, "SVF calcolato per ray casting a 2 m sul DBT 2020 del Comune "
         "di Milano (autotest su canyon noti: errore massimo 0,009) · LST = "
         "mediana estiva Landsat 8/9 dell'era omogenea · "
         "errori standard raggruppati su blocchi da 1,25 km",
         ha="center", fontsize=8.5, style="italic", color=INK2)
fig.subplots_adjust(left=.068, right=.90, top=.895, bottom=.075)
fig.savefig("/home/claude/analisi/sintesi_b1.png", dpi=140, facecolor=SUP)

print(f"ok · grezzo {pend_a[0]:+.3f} °C/SVF · depurato "
      f"{b_svf / SD_SVF:+.3f} °C/SVF ({b_svf:+.3f} °C/sd, t {b_svf / se_b:+.1f})")
for t, lam, pe, r, n in righe:
    print(f"   terzile {t:<6} {pe:+.3f} °C/SVF  r {r:+.3f}  n {n:,}")
