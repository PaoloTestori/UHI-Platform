"""
figura_equazione.py — l'anatomia dell'equazione, in tre pannelli.

(a) che cos'e' una DOSE: la standardizzazione, sul vero istogramma dell'NDVI
(b) perche' si standardizza: gli stessi coefficienti in unita' grezze e in
    unita' standardizzate, sulla stessa scala orizzontale
(c) la SOMMA su una cella vera: cascata dall'intercetta alla LST osservata

Legge analisi/equazione.npz (lo scrive equazione.py) e i dati delle celle.
Scrive analisi/equazione_anatomia.png.
"""
from __future__ import annotations
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from modello import carica, QUANTO, FORMA

# palette del progetto: blu = QUANTO, arancio = CHE FORMA, grigio = POSIZIONE
BLU, ARANCIO = "#2a78d6", "#eb6834"
GRIGIO = "#8d8b85"
INK, INK2, SUP = "#0b0b0b", "#52514e", "#fcfcfb"
TENUE = "#e6e4df"


def it(x, n=2, segno=False):
    """Numero all'italiana: virgola decimale."""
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


z = np.load("/home/claude/analisi/equazione.npz", allow_pickle=True)
nomi = list(z["nomi"])
coef = dict(zip(nomi, z["coef"]))
cella = dict(zip(nomi, z["cella"]))
grezzi = QUANTO + FORMA
mu = dict(zip(grezzi, z["mu"]))
sd = dict(zip(grezzi, z["sd"]))
nt = [n for n in nomi if n.startswith("trend_")]
const = float(z["const"])
lst_oss = float(z["cella_lst"])

ETI = {"lambda_p": "λp  edificato", "frac_verde": "verde",
       "frac_agricolo": "agricolo", "frac_acqua": "acqua",
       "frac_strada": "strade", "ndvi": "NDVI",
       "svf": "SVF", "h_media": "h media",
       "h_sd": "h dev.st.", "elongazione": "elongazione",
       "convessita": "convessità", "quota_muri_condivisi": "muri condivisi",
       "rapporto_facciate": "facciate/suolo"}
UNITA = {"lambda_p": "frazione", "frac_verde": "frazione",
         "frac_agricolo": "frazione", "frac_acqua": "frazione",
         "frac_strada": "frazione", "ndvi": "indice",
         "svf": "frazione", "h_media": "metro", "h_sd": "metro",
         "elongazione": "indice", "convessita": "indice",
         "quota_muri_condivisi": "frazione", "rapporto_facciate": "m²/m²"}

fig = plt.figure(figsize=(15.2, 9.6), facecolor=SUP)
gs = fig.add_gridspec(2, 3, height_ratios=[1, 1.12],
                      width_ratios=[1.15, .95, .95], hspace=.42, wspace=.34)
fig.suptitle("L'equazione del modello, smontata pezzo per pezzo",
             fontsize=15.5, color=INK, y=.975)

# ─────────────────────────────────────────────── (a) che cos'e' una dose
a = fig.add_subplot(gs[0, 0])
pulisci(a, "y")
d = carica()
u = d[d.urbano].dropna(subset=grezzi + ["lst"])
vals = u.ndvi.values
m0, s0 = mu["ndvi"], sd["ndvi"]

a.hist(vals, bins=60, color=TENUE, edgecolor="none")
a.axvspan(m0 - s0, m0 + s0, color=BLU, alpha=.10, lw=0)
a.axvline(m0, color=INK2, lw=1.4)
a.axvline(m0 + s0, color=BLU, lw=1.4, ls=(0, (4, 2.5)))

ymax = a.get_ylim()[1] * 1.34
a.set_ylim(0, ymax)
a.annotate("", xy=(m0 + s0, ymax * .455), xytext=(m0, ymax * .455),
           arrowprops=dict(arrowstyle="<->", color=BLU, lw=1.6))
a.text(m0 + s0 / 2, ymax * .485, f"1 deviazione standard\n= {it(s0, 3)} di NDVI",
       ha="center", va="bottom", fontsize=9.2, color=BLU, linespacing=1.35)
a.annotate(f"media {it(m0, 3)}", xy=(m0, ymax * .07), xytext=(-7, 0),
           textcoords="offset points", ha="right", va="bottom",
           fontsize=8.8, color=INK2, rotation=90)

a.set_xlabel("NDVI della cella  (numero puro, ~0 → ~0,8)",
             fontsize=9.5, color=INK2)
a.set_ylabel("numero di celle urbane", fontsize=9.5, color=INK2)
a.set_title("(a) che cos'è una «dose»\nnon è un peso fra 0 e 1: è °C per "
            "deviazione standard",
            fontsize=10.8, color=INK, loc="left", pad=8)
a.text(.975, .955,
       f"coef NDVI  =  {it(coef['ndvi'], 3, True)}\n"
       f"se l'NDVI di una cella sale di {it(s0, 3)},\n"
       f"la sua LST scende di {it(abs(coef['ndvi']), 3)} °C\n"
       f"— e tutto il resto sta fermo",
       transform=a.transAxes, ha="right", va="top", fontsize=9.2,
       color=INK, linespacing=1.5,
       bbox=dict(boxstyle="round,pad=0.5", facecolor="#f2f6fc",
                 edgecolor=BLU, lw=.9))

# ──────────────────────────── (b) le due scale: grezza contro standardizzata
ordine = QUANTO + FORMA
yy = np.arange(len(ordine))[::-1]
colore = [BLU if c in QUANTO else ARANCIO for c in ordine]

b1 = fig.add_subplot(gs[0, 1])
pulisci(b1, "x")
grez = [coef[c] / sd[c] for c in ordine]
b1.barh(yy, grez, color=colore, height=.62)
b1.axvline(0, color="#c8ccd0", lw=1.2)
b1.set_yticks(yy)
b1.set_yticklabels([ETI[c] for c in ordine], fontsize=8.6, color=INK2)
b1.set_xlim(-12.6, 4.4)
b1.set_xlabel("°C per UNA unità grezza", fontsize=9.5, color=INK2)
b1.set_title("(b) senza standardizzare\nle unità non sono confrontabili",
             fontsize=10.8, color=INK, loc="left", pad=8)
for c, yv in zip(ordine, yy):
    v = coef[c] / sd[c]
    if abs(v) < 0.35:
        b1.annotate(f"{it(v, 3, True)} °C per {UNITA[c]}", (0, yv), xytext=(7, 0),
                    textcoords="offset points", va="center", fontsize=7.5,
                    color=INK2)
b1.annotate("−7,99 °C per UNA\nfrazione d'acqua —\nma nessuna cella\n"
            "passa da 0 a 1",
            xy=(grez[ordine.index("frac_acqua")] + .15,
                yy[ordine.index("frac_acqua")]),
            xytext=(-12.2, 5.4), fontsize=8.2, color=INK2, ha="left",
            va="top", linespacing=1.4,
            arrowprops=dict(arrowstyle="->", color=INK2, lw=1,
                            connectionstyle="arc3,rad=0.28"))
b1.annotate("un metro di altezza e una\nfrazione di suolo non sono\n"
            "la stessa cosa: le barre qui\nnon si possono confrontare",
            xy=(-12.2, 2.2), fontsize=8.2, color=INK2, ha="left",
            va="top", linespacing=1.4, style="italic")

b2 = fig.add_subplot(gs[0, 2])
pulisci(b2, "x")
std = [coef[c] for c in ordine]
b2.barh(yy, std, color=colore, height=.62)
b2.axvline(0, color="#c8ccd0", lw=1.2)
b2.set_yticks(yy)
b2.set_yticklabels([])
b2.set_xlabel("°C per DEVIAZIONE STANDARD", fontsize=9.5, color=INK2)
b2.set_title("(b′) standardizzando\nora si possono mettere a confronto",
             fontsize=10.8, color=INK, loc="left", pad=8)
b2.plot([], [], "s", color=BLU, ms=8, label="QUANTO")
b2.plot([], [], "s", color=ARANCIO, ms=8, label="CHE FORMA")
b2.legend(fontsize=8.6, frameon=False, loc="lower left", labelcolor=INK2)

# ──────────────────────────────────── (c) la cascata su una cella vera
c = fig.add_subplot(gs[1, :])
pulisci(c, "y")

passi, valori, colori = ["intercetta"], [const], [GRIGIO]
passi.append("posizione\n(5 termini)")
valori.append(sum(coef[n] * cella[n] for n in nt))
colori.append(GRIGIO)
for n in QUANTO:
    passi.append(ETI[n])
    valori.append(coef[n] * (cella[n] - mu[n]) / sd[n])
    colori.append(BLU)
for n in FORMA:
    passi.append(ETI[n])
    valori.append(coef[n] * (cella[n] - mu[n]) / sd[n])
    colori.append(ARANCIO)
previsto = const + sum(valori[1:])
avanzo = lst_oss - previsto

cum = np.concatenate([[const], const + np.cumsum(valori[1:])])
base = np.concatenate([[0], cum[:-1]])

x = np.arange(len(passi) + 3)   # +previsto, +avanzo, +osservato
basso = min(cum.min(), previsto, lst_oss) - .42
alto = max(cum.max(), lst_oss) + .38

# colonna intercetta
c.bar(0, const - basso, bottom=basso, color=GRIGIO, width=.62)
# barre flottanti
for k in range(1, len(passi)):
    v = valori[k]
    c.bar(k, v if abs(v) > 1e-4 else 1e-4, bottom=base[k],
          color=colori[k], width=.62)
    if abs(v) >= .012:
        su = v > 0
        c.annotate(it(v, 2, True), (k, cum[k]), xytext=(0, 5 if su else -13),
                   textcoords="offset points", ha="center", fontsize=7.8,
                   color=INK2)
# totale previsto
kp = len(passi)
c.bar(kp, previsto - basso, bottom=basso, color="#3f3e3b", width=.62)
# avanzo
c.bar(kp + 1, avanzo, bottom=previsto, color="#c9c6bf", width=.62,
      hatch="////", edgecolor=SUP, lw=0)
c.annotate(it(avanzo, 2, True), (kp + 1, lst_oss), xytext=(0, 5),
           textcoords="offset points", ha="center", fontsize=7.8, color=INK2)
# osservato
c.bar(kp + 2, lst_oss - basso, bottom=basso, color=INK, width=.62)

for k, v, t in ((0, const, it(const)),
                (kp, previsto, it(previsto)),
                (kp + 2, lst_oss, it(lst_oss))):
    c.annotate(t, (k, v), xytext=(0, 6), textcoords="offset points",
               ha="center", fontsize=9.6, color=INK, weight="bold")

c.axhline(const, color=GRIGIO, lw=.9, ls=(0, (5, 4)), zorder=0)
c.set_ylim(basso, alto)
c.set_xticks(x)
c.set_xticklabels(passi + ["LST PREVISTA", "avanzo", "LST OSSERVATA"],
                  rotation=38, ha="right", fontsize=8.6, color=INK2,
                  linespacing=1.2)
for lab, k in zip(c.get_xticklabels(), range(len(x))):
    if k in (0, kp, kp + 2):
        lab.set_color(INK)
        lab.set_fontweight("bold")
c.set_ylabel("°C", fontsize=9.5, color=INK2)
c.set_title(f"(c) la somma, su una cella vera — riga {int(z['cella_riga'])}, "
            f"colonna {int(z['cella_colonna'])}: tessuto denso, poco verde, "
            f"poco cielo\n"
            f"ogni barra è  coefficiente × valore standardizzato.  "
            f"L'asse parte da {it(basso, 1)} °C, non da zero.",
            fontsize=10.8, color=INK, loc="left", pad=8)

i_ndvi, i_svf = passi.index(ETI["ndvi"]), passi.index(ETI["svf"])
c.annotate("NDVI basso × coefficiente negativo\n= contributo POSITIVO: scalda",
           xy=(i_ndvi - .32, cum[i_ndvi] - .12),
           xytext=(1.3, alto - .06), fontsize=8.8, color=BLU, ha="left",
           va="top", linespacing=1.4,
           arrowprops=dict(arrowstyle="->", color=BLU, lw=1.1,
                           connectionstyle="arc3,rad=-0.18"))
c.annotate("SVF basso × coefficiente positivo\n= contributo NEGATIVO: raffredda",
           xy=(i_svf + .32, cum[i_svf] + .28),
           xytext=(i_svf + 1.1, alto - .06), fontsize=8.8, color=ARANCIO,
           ha="left", va="top", linespacing=1.4,
           arrowprops=dict(arrowstyle="->", color=ARANCIO, lw=1.1,
                           connectionstyle="arc3,rad=0.18"))

fig.text(.5, .015,
         "modello di B1 · 8.294 celle urbane di Milano · LST estiva mediana "
         "2013-2026 · coefficienti stimati ai minimi quadrati, "
         "errori standard a blocchi da 1,25 km",
         ha="center", fontsize=8.5, style="italic", color=INK2)
fig.subplots_adjust(left=.072, right=.988, top=.895, bottom=.155)
fig.savefig("/home/claude/analisi/equazione_anatomia.png", dpi=140,
            facecolor=SUP)
print(f"ok · previsto {previsto:.3f} · osservato {lst_oss:.3f} · "
      f"avanzo {avanzo:+.3f}")
