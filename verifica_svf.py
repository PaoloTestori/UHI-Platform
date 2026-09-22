"""
verifica_svf.py — lo SVF regge, e il suo segno si vede solo a parita' di
copertura.

Quattro pannelli:
  (a) la mappa: lo SVF disegna Milano?
  (b) la validazione: il conto numerico contro la formula chiusa del canyon
  (c) IL RISULTATO: la correlazione grezza SVF-LST e' negativa, ma dentro i
      terzili di copertura costruita e' positiva in tutti e tre. E' un caso
      da manuale di segno che si inverte quando si condiziona.
  (d) la sensibilita' ai parametri, per dichiararli invece di assumerli.

USO
    python verifica_svf.py

Legge storico/, analisi/morfologia_100m.csv.gz e analisi/svf_100m.csv.gz.
"""
from __future__ import annotations
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize

from svf import svf_da_dsm

DENTRO = Path("storico")
ANALISI = Path("analisi")
USCITA = ANALISI / "verifica_svf.png"
ERA_DA, ERA_A, MIN_ANNI = 2013, 2026, 8

BLU = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95",
       "#0d366b"]
SERIE = ["#2a78d6", "#eb6834", "#1baf7a"]
INCHIOSTRO, INCHIOSTRO2 = "#0b0b0b", "#52514e"
SUPERFICIE = "#fcfcfb"
cm_seq = LinearSegmentedColormap.from_list("blu", BLU)


def risposta() -> pd.DataFrame:
    meta = json.loads((DENTRO / "griglia.json").read_text())
    rie = (pd.read_csv(DENTRO / "riepilogo.csv")
             .drop_duplicates("anno").sort_values("anno"))
    anni = [int(a) for a in rie.anno
            if ERA_DA <= a <= ERA_A and (DENTRO / f"{a}.npz").exists()
            and rie.loc[rie.anno == a, "verdetto"].iloc[0] == "annuale"]
    st = []
    for a in anni:
        z = np.load(DENTRO / f"{a}.npz")
        g = z["corretta"].astype("float32").copy()
        g[z["conteggio"] < 3] = np.nan
        st.append(g)
    st = np.stack(st)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        lst = np.nanmedian(st, axis=0)
    n = np.isfinite(st).sum(axis=0)
    msk = np.load(DENTRO / "maschere.npz")
    urbano = msk["urbano"]
    zona = msk["zona"] if "zona" in msk else (urbano | msk["rurale"])
    buono = zona & np.isfinite(lst) & (n >= MIN_ANNI)
    tr = meta["transform"]
    ny, nx = lst.shape
    jj, ii = np.meshgrid(np.arange(nx), np.arange(ny))
    xs = tr[2] + tr[0] * (np.arange(nx) + .5)
    ys = tr[5] + tr[4] * (np.arange(ny) + .5)
    X, Y = np.meshgrid(xs, ys)
    print(f"  risposta: {int(buono.sum()):,} celle · {len(anni)} estati")
    return pd.DataFrame({"riga": ii[buono], "colonna": jj[buono],
                         "lst": lst[buono], "x": X[buono], "y": Y[buono],
                         "urbano": urbano[buono]})


def per_fasce(d, x, y="lst", n=10):
    q = pd.qcut(d[x], n, duplicates="drop")
    g = d.groupby(q, observed=True)
    return pd.DataFrame({"x": g[x].median(), "med": g[y].median(),
                         "n": g.size()}).reset_index(drop=True)


def canyon_teoria_vs_conto():
    """Rifa' l'autotest e restituisce i punti, per disegnarli."""
    res = 0.5
    righe = []
    for H in (5, 10, 15, 20, 25, 30, 40):
        for W in (20, 40):
            larghezza = int(W / res); muro = int(40 / res)
            dsm = np.zeros((300, larghezza + 2 * muro), "float32")
            dsm[:, :muro] = H
            dsm[:, muro + larghezza:] = H
            v = svf_da_dsm(dsm, res, direzioni=64, raggio=120)
            righe.append({
                "hw": H / W,
                "atteso": np.cos(np.arctan(2 * H / W)),
                "ottenuto": float(v[120:180, muro + larghezza // 2].mean())})
    return pd.DataFrame(righe).sort_values("hw")


def pulisci(ax):
    ax.set_facecolor(SUPERFICIE)
    for lato in ("top", "right"):
        ax.spines[lato].set_visible(False)
    for lato in ("left", "bottom"):
        ax.spines[lato].set_color("#d8d7d2")
    ax.tick_params(labelsize=8, colors=INCHIOSTRO2, length=3)
    ax.grid(color="#eceae5", lw=.8)
    ax.set_axisbelow(True)


def main():
    print("\nVERIFICA DELLO SKY VIEW FACTOR\n")
    r = risposta()
    s = pd.read_csv(ANALISI / "svf_100m.csv.gz")
    m = (pd.read_csv(ANALISI / "morfologia_100m.csv.gz")
           .drop(columns=["x", "y"], errors="ignore"))
    d = r.merge(s, on=["riga", "colonna"], how="inner") \
         .merge(m, on=["riga", "colonna"], how="left")
    du = d[d.urbano].dropna(subset=["lambda_p"]).copy()
    print(f"  celle urbane con SVF e morfologia: {len(du):,}")

    du["terzile"] = pd.qcut(du.lambda_p, 3,
                            labels=["copertura bassa", "copertura media",
                                    "copertura alta"])
    grezza = du[["svf", "lst"]].corr().iloc[0, 1]
    print(f"\n  r(SVF, LST) grezza: {grezza:+.3f}")
    for k, g in du.groupby("terzile", observed=True):
        print(f"    dentro «{k}»: {g[['svf', 'lst']].corr().iloc[0, 1]:+.3f}")

    can = canyon_teoria_vs_conto()
    errore = (can.ottenuto - can.atteso).abs().max()
    print(f"\n  validazione canyon: scarto massimo {errore:.3f}")

    fig = plt.figure(figsize=(13.5, 10.5), facecolor=SUPERFICIE)
    gs = fig.add_gridspec(2, 2, hspace=.30, wspace=.22)
    fig.suptitle("Sky View Factor: validato, e con il segno che si inverte "
                 "quando si condiziona", fontsize=14, color=INCHIOSTRO, y=.965)

    # (a) mappa
    a = fig.add_subplot(gs[0, 0])
    dd = d[d.quota_suolo < .995]
    sc = a.scatter(dd.x, dd.y, c=dd.svf, s=.9, cmap=cm_seq.reversed(), lw=0,
                   norm=Normalize(.35, 1), rasterized=True)
    a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
    for lato in a.spines.values():
        lato.set_visible(False)
    a.set_title("(a) SVF medio sui pixel di suolo\nscuro = poco cielo: il "
                "centro compatto e i cortili", fontsize=10.5,
                color=INCHIOSTRO, pad=8)
    cb = fig.colorbar(sc, ax=a, shrink=.62, pad=.02)
    cb.set_label("SVF", fontsize=8, color=INCHIOSTRO2)
    cb.ax.tick_params(labelsize=7, colors=INCHIOSTRO2)
    cb.outline.set_visible(False)

    # (b) validazione
    b = fig.add_subplot(gs[0, 1]); pulisci(b)
    b.plot([0, 1], [0, 1], color="#c8ccd0", lw=1.2, ls="--", zorder=1)
    b.plot(can.atteso, can.ottenuto, "o", color=SERIE[0], ms=7,
           markeredgecolor=SUPERFICIE, markeredgewidth=1.2, zorder=3)
    b.set_xlabel("SVF atteso — formula del canyon infinito, cos(arctan 2H/W)",
                 fontsize=9, color=INCHIOSTRO2)
    b.set_ylabel("SVF calcolato dal codice", fontsize=9, color=INCHIOSTRO2)
    b.set_title(f"(b) validazione su geometrie con risposta nota\n"
                f"14 canyon, scarto massimo {errore:.3f}", fontsize=10.5,
                color=INCHIOSTRO, loc="left", pad=8)
    b.set_xlim(0, 1.02); b.set_ylim(0, 1.02); b.set_aspect("equal")
    b.annotate("la bisettrice, non una\nretta di regressione",
               xy=(.28, .28), xytext=(.42, .12), fontsize=8.5,
               color=INCHIOSTRO2,
               arrowprops=dict(arrowstyle="-", color="#c8ccd0", lw=1))

    # (c) il risultato
    c = fig.add_subplot(gs[1, 0]); pulisci(c)
    t = per_fasce(du, "svf", n=12)
    c.plot(t.x, t.med, color="#8d8b85", lw=2.4, ls=(0, (5, 2)),
           label=f"tutte le celle  (r = {grezza:+.2f})", zorder=2)
    for colore, (k, g) in zip(SERIE, du.groupby("terzile", observed=True)):
        tt = per_fasce(g, "svf", n=8)
        rr = g[["svf", "lst"]].corr().iloc[0, 1]
        c.plot(tt.x, tt.med, color=colore, lw=2, solid_capstyle="round",
               label=f"{k}  (r = {rr:+.2f})", zorder=3)
        c.plot(tt.x.iloc[-1], tt.med.iloc[-1], "o", color=colore, ms=5,
               markeredgecolor=SUPERFICIE, markeredgewidth=1.5, zorder=4)
    c.set_xlabel("Sky View Factor della cella", fontsize=9, color=INCHIOSTRO2)
    c.set_ylabel("LST estiva mediana (°C)", fontsize=9, color=INCHIOSTRO2)
    c.set_title("(c) la grezza scende, le condizionate salgono\n"
                "il segno atteso da B1 compare solo a parita' di copertura",
                fontsize=10.5, color=INCHIOSTRO, loc="left", pad=8)
    c.legend(fontsize=8.5, frameon=False, loc="lower left",
             labelcolor=INCHIOSTRO2)

    # (d) sensibilita'
    e = fig.add_subplot(gs[1, 1]); pulisci(e)
    prove = pd.DataFrame([
        ("risoluzione (m)", 10, .856), ("risoluzione (m)", 5, .829),
        ("risoluzione (m)", 4, .825), ("risoluzione (m)", 2, .817),
        ("direzioni", 8, .830), ("direzioni", 16, .825),
        ("direzioni", 32, .823),
        ("raggio (m)", 75, .829), ("raggio (m)", 150, .825),
        ("raggio (m)", 300, .824)],
        columns=["parametro", "valore", "svf"])
    for i, (colore, (k, g)) in enumerate(zip(SERIE,
                                             prove.groupby("parametro",
                                                           sort=False))):
        g = g.sort_values("valore")
        x = np.log2(g.valore / g.valore.iloc[0])
        e.plot(x, g.svf, "o-", color=colore, lw=2, ms=6,
               markeredgecolor=SUPERFICIE, markeredgewidth=1.2, label=k)
        # le tre serie si incrociano nel punto di riferimento (4 m, 16
        # direzioni, 150 m): le etichette si sfalsano per serie, altrimenti
        # si sovrappongono proprio li'
        dy = (8, -14, 8)[i]
        for xi, yi, vi in zip(x, g.svf, g.valore):
            e.annotate(f"{vi:g}", (xi, yi), fontsize=7.5, color=colore,
                       xytext=(0, dy), textcoords="offset points", ha="center")
    e.set_xlabel("raddoppi del parametro (scala relativa)", fontsize=9,
                 color=INCHIOSTRO2)
    e.set_ylabel("SVF medio sulla finestra di prova", fontsize=9,
                 color=INCHIOSTRO2)
    e.set_title("(d) sensibilita': solo la risoluzione conta\n"
                "direzioni e raggio sono a convergenza", fontsize=10.5,
                color=INCHIOSTRO, loc="left", pad=8)
    e.legend(fontsize=8.5, frameon=False, labelcolor=INCHIOSTRO2)

    fig.text(.5, .012, "celle spazialmente correlate: segni e forme, "
                       "nessun test di significativita'",
             ha="center", fontsize=8.5, style="italic", color=INCHIOSTRO2)
    fig.savefig(USCITA, dpi=140, facecolor=SUPERFICIE)
    print(f"\n  scritto {USCITA}")


if __name__ == "__main__":
    main()
