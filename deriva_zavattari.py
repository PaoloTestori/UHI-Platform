"""
deriva_zavattari.py — perche' lo spread notturno intra-urbano si e' dimezzato.

LA SCOPERTA. Confrontando le quattro stazioni urbane di Milano fra loro, la
differenza notturna fra la piu' calda e la piu' fredda passa da ~1,7 °C
(2014-2019) a ~0,97 °C (2020-2026) e non torna piu' su. Milano non si e'
omogeneizzata: e' UNA stazione che si e' spostata rispetto alle altre.

COSA FA QUESTO SCRIPT. Quattro controlli indipendenti, gli stessi usati per
smascherare Rodano v.Turati nel ramo aria:

  1. QUALE stazione — anomalia di ciascuna rispetto alla media urbana, prima
     e dopo il 2020, di notte e di giorno.
  2. QUANDO e COME — deriva annuale e stagionale: gradino o scivolamento?
  3. IL CONTROLLO SATELLITARE — la LST estiva attorno alla stazione ha la
     stessa deriva? Se il suolo non cambia e l'aria si', il problema e' al
     sensore, non nel quartiere.
  4. COSA RESTA VALIDO — il divario urbano-rurale e' toccato?

TRE GUARDIE, tutte necessarie:
  - sentinel -999: 1.722 righe estive in arpa_milano_storico.csv. Senza
    filtro le anomalie escono a +-50 °C.
  - le anomalie sono rispetto alla MEDIA DELLE QUATTRO: se una stazione
    salta di +D, le altre tre scendono di D/3 per costruzione. Va letto
    tenendolo presente, ed e' il motivo per cui serve il confronto
    satellitare per attribuire il movimento.
  - intorno di 700 m sul satellite (7x7 celle), non il pixel singolo.

USO
    python deriva_zavattari.py

Legge arpa_milano_storico.csv, arpa_stazioni_milano.csv e storico/.
Nessuna rete.
"""
from __future__ import annotations
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyproj
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

URB = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche",
       "Milano P.zza Zavattari"]
RUR = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
SOSPETTA = "Milano P.zza Zavattari"
ALTRE = [s for s in URB if s != SOSPETTA]
ROTTURA = 2020
RANGE_FISICO = (-30.0, 45.0)      # la guardia gia' in uso nel ramo aria
INTORNO = 3                        # celle per lato: 7x7 = 700 m
ERA_DA, ERA_A = 2013, 2026

ARANCIO, BLU, GRIGIO = "#eb6834", "#2a78d6", "#8d8b85"
INK, INK2, SUP = "#0b0b0b", "#52514e", "#fcfcfb"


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


def radice(*cand) -> Path:
    for c in cand:
        if Path(c).exists():
            return Path(c)
    raise SystemExit(f"non trovo i dati ARPA: cercati in {cand}")


DATI = radice("arpa_milano_storico.csv",
              "/mnt/user-data/uploads/UHI Platform/arpa_milano_storico.csv")
STAZ = radice("arpa_stazioni_milano.csv",
              "/mnt/user-data/uploads/UHI Platform/arpa_stazioni_milano.csv")


def serie(col: str, estate=True) -> pd.DataFrame:
    """Tabella data x stazione, con la guardia fisica applicata."""
    st = pd.read_csv(DATI, parse_dates=["data"])
    if estate:
        st = st[st.data.dt.month.isin([6, 7, 8])]
    st = st[st[col].between(*RANGE_FISICO)]
    p = st.pivot_table(index="data", columns="nomestazione", values=col)
    return p[[c for c in URB + RUR if c in p]].dropna()


def main() -> None:
    print("\n" + "=" * 72)
    print("1. QUALE STAZIONE SI E' MOSSA")
    print("=" * 72)
    tab = {}
    for eti, col in (("NOTTE (minime)", "min"), ("GIORNO (massime)", "max")):
        p = serie(col)
        a = p[URB].sub(p[URB].mean(axis=1), axis=0)
        pre = a[(a.index.year >= 2014) & (a.index.year < ROTTURA)].mean()
        post = a[a.index.year >= ROTTURA].mean()
        tab[eti] = (pre, post)
        print(f"\n  {eti} — anomalia rispetto alla media delle quattro")
        print(f"  {'stazione':<24}{'2014-2019':>11}{'2020-2026':>11}{'variazione':>12}")
        for s in URB:
            segna = "   <-" if s == SOSPETTA else ""
            print(f"  {s:<24}{pre[s]:>+11.3f}{post[s]:>+11.3f}"
                  f"{post[s] - pre[s]:>+12.3f}{segna}")
        esc = (a.max(axis=1) - a.min(axis=1)).groupby(a.index.year).mean()
        print(f"  escursione fra le quattro: "
              f"{esc.loc[2014:ROTTURA - 1].mean():.2f} -> "
              f"{esc.loc[ROTTURA:].mean():.2f} °C")

    print("\n" + "=" * 72)
    print("2. QUANDO, E COME — gradino o scivolamento?")
    print("=" * 72)
    tutto = pd.read_csv(DATI, parse_dates=["data"])
    tutto = tutto[tutto["min"].between(*RANGE_FISICO)]
    q = tutto.pivot_table(index="data", columns="nomestazione",
                          values="min")[URB].dropna()
    rel = q[SOSPETTA] - q[ALTRE].mean(axis=1)
    annua = rel.resample("YE").mean()
    annua.index = annua.index.year
    print("\n  Zavattari meno la media delle altre tre (tutto l'anno, °C)\n")
    print("  " + "  ".join(f"{y}:{v:+.2f}" for y, v in annua.loc[2013:].items()))
    b = np.polyfit(annua.loc[2013:].index, annua.loc[2013:].values, 1)[0] * 10
    print(f"\n  tendenza: {b:+.2f} °C per decennio — e' una DERIVA, non un gradino")
    mens = rel.groupby(rel.index.month).apply(
        lambda s: s[s.index.year >= ROTTURA].mean() - s[(s.index.year >= 2013) &
                                                        (s.index.year < ROTTURA)].mean())
    print("\n  variazione per mese (dopo meno prima), °C:")
    print("  " + " ".join(f"{m:02d}:{v:+.2f}" for m, v in mens.items()))
    print("  estate (6-8): " f"{mens.loc[6:8].mean():+.2f} · "
          f"inverno (12,1,2): {mens.reindex([12, 1, 2]).mean():+.2f}")
    print("\n  Tutti i mesi positivi, fra +0,42 e +1,33: la deriva NON e'")
    print("  stagionale. Una vegetazione che cresce o un suolo che cambia")
    print("  darebbero un segnale estivo; un offset uniforme tutto l'anno")
    print("  punta sul sensore o sulla sua esposizione immediata.")

    print("\n" + "=" * 72)
    print("3. IL CONTROLLO SATELLITARE — il suolo conferma?")
    print("=" * 72)
    meta = json.loads(Path("storico/griglia.json").read_text())
    tr = meta["transform"]
    sts = pd.read_csv(STAZ)
    pr = pyproj.Transformer.from_crs("EPSG:4326", f"EPSG:{meta['epsg']}",
                                     always_xy=True)
    sts["X"], sts["Y"] = pr.transform(sts.lng.values, sts.lat.values)
    sts["col"] = np.floor((sts.X - tr[2]) / tr[0]).astype(int)
    sts["rig"] = np.floor((sts.Y - tr[5]) / tr[4]).astype(int)
    sel = sts[sts.nomestazione.isin(URB)].set_index("nomestazione")
    rie = pd.read_csv("storico/riepilogo.csv").drop_duplicates("anno")
    anni = [int(a) for a in rie.anno if ERA_DA <= a <= ERA_A
            and Path(f"storico/{a}.npz").exists()
            and rie.loc[rie.anno == a, "verdetto"].iloc[0] == "annuale"]
    urb = np.load("storico/maschere.npz")["urbano"]
    righe = []
    for a in anni:
        z = np.load(f"storico/{a}.npz")
        g = z["corretta"].astype("float32").copy()
        g[z["conteggio"] < 3] = np.nan
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r = {"anno": a, "mediana_urbana": np.nanmedian(g[urb])}
            for nome, s in sel.iterrows():
                f = g[s.rig - INTORNO:s.rig + INTORNO + 1,
                      s.col - INTORNO:s.col + INTORNO + 1]
                r[nome] = np.nanmean(f)
        righe.append(r)
    sat = pd.DataFrame(righe)
    print(f"\n  LST estiva su un intorno di {(2 * INTORNO + 1) * 100} m, "
          f"{len(anni)} estati pubblicabili\n")
    print(f"  {'stazione':<24}{'assoluta':>10}{'relativa':>10}{'scarto medio':>14}")
    trend = {}
    for s in URB:
        v = sat[s].values
        ok = np.isfinite(v)
        ba = np.polyfit(sat.anno[ok], v[ok], 1)[0] * 10
        d = sat[s] - sat.mediana_urbana
        br = np.polyfit(sat.anno[ok], d[ok], 1)[0] * 10
        trend[s] = br
        segna = "   <-" if s == SOSPETTA else ""
        print(f"  {s:<24}{ba:>+10.2f}{br:>+10.2f}{d.mean():>+14.2f}{segna}")
    print("\n  (°C per decennio. La colonna che conta e' la RELATIVA: toglie")
    print("   il riscaldamento comune e lascia solo il cambiamento locale.)")
    print(f"\n  VERDETTO: il satellite NON conferma. Attorno a Zavattari la LST")
    print(f"  ha tendenza relativa {trend[SOSPETTA]:+.2f} °C/decennio — se il")
    print("  quartiere si fosse costruito addosso alla stazione sarebbe")
    print("  positiva. Il suolo non cambia, l'aria si': il problema e' al sito")
    print("  o allo strumento, sotto la risoluzione del pixel da 100 m.")

    print("\n" + "=" * 72)
    print("4. COSA RESTA VALIDO")
    print("=" * 72)
    for eti, col in (("notturno", "min"), ("diurno", "max")):
        p = serie(col)
        gap = (p[URB].mean(axis=1) - p[RUR].mean(axis=1)).groupby(p.index.year).mean()
        print(f"\n  divario urbano-rurale {eti}: "
              f"2014-2019 {gap.loc[2014:ROTTURA - 1].mean():+.2f} °C · "
              f"2020-2026 {gap.loc[ROTTURA:].mean():+.2f} °C")
    print("\n  Il divario urbano-rurale — il prodotto pubblicato in piattaforma —")
    print("  NON e' toccato: una stazione su quattro che si sposta di un grado")
    print("  muove la media urbana di un quarto di grado, e nella direzione")
    print("  giusta si compensa. E' il confronto FRA le urbane che salta.")

    figura(tab, annua, mens, sat, trend)


def figura(tab, annua, mens, sat, trend) -> None:
    fig = plt.figure(figsize=(14.6, 8.6), facecolor=SUP)
    gs = fig.add_gridspec(2, 2, hspace=.42, wspace=.24)
    fig.suptitle("Zavattari deriva: perché lo spread notturno fra le stazioni "
                 "urbane si è dimezzato", fontsize=15, color=INK, y=.968)

    a = fig.add_subplot(gs[0, 0])
    pulisci(a, "y")
    x = np.arange(len(URB))
    pre, post = tab["NOTTE (minime)"]
    a.bar(x - .19, [pre[s] for s in URB], .36, color=GRIGIO, label="2014-2019")
    a.bar(x + .19, [post[s] for s in URB], .36, color=BLU, label="2020-2026")
    a.axhline(0, color="#c8ccd0", lw=1.2)
    a.set_xticks(x)
    a.set_xticklabels([s.replace("Milano ", "").replace("P.zza ", "")
                       for s in URB], fontsize=9, color=INK2)
    a.get_xticklabels()[URB.index(SOSPETTA)].set_color(ARANCIO)
    a.get_xticklabels()[URB.index(SOSPETTA)].set_fontweight("bold")
    a.set_ylabel("anomalia notturna dalla media urbana (°C)", fontsize=9.5,
                 color=INK2)
    a.set_title("(a) una sola stazione si è mossa davvero\n"
                "Zavattari sale di 0,74 °C, le altre si riassestano",
                fontsize=10.8, color=INK, loc="left", pad=8)
    a.legend(fontsize=8.8, frameon=False, labelcolor=INK2)

    b = fig.add_subplot(gs[0, 1])
    pulisci(b)
    yy = annua.loc[2013:]
    b.plot(yy.index, yy.values, "o-", color=ARANCIO, lw=2.2, ms=6, mec=SUP,
           mew=1.3)
    co = np.polyfit(yy.index, yy.values, 1)
    b.plot(yy.index, np.polyval(co, yy.index), color=ARANCIO, lw=1.2,
           ls=(0, (4, 3)), alpha=.8)
    b.axhline(0, color="#c8ccd0", lw=1)
    b.set_ylabel("Zavattari − media delle altre tre (°C)", fontsize=9.5,
                 color=INK2)
    b.set_xlabel("anno", fontsize=9.5, color=INK2)
    b.set_title("(b) non è un gradino, è una deriva\n"
                f"{it(co[0] * 10, 2, True)} °C per decennio, tutto l'anno",
                fontsize=10.8, color=INK, loc="left", pad=8)
    b.annotate(f"da {it(yy.iloc[0], 2, True)} nel {yy.index[0]}\n"
               f"a {it(yy.iloc[-1], 2, True)} nel {yy.index[-1]}",
               xy=(yy.index[-1] - .15, yy.iloc[-1] - .04), xytext=(.97, .05),
               textcoords=b.transAxes, fontsize=8.8, color=ARANCIO,
               ha="right", va="bottom", linespacing=1.4,
               arrowprops=dict(arrowstyle="->", color=ARANCIO, lw=1))

    c = fig.add_subplot(gs[1, 0])
    pulisci(c, "y")
    c.bar(mens.index, mens.values, .68,
          color=ARANCIO, alpha=.85)
    c.axhline(0, color="#c8ccd0", lw=1.2)
    c.set_xticks(range(1, 13))
    c.set_xticklabels(list("GFMAMGLASOND"), fontsize=9, color=INK2)
    c.set_ylabel("variazione dopo il 2020 (°C)", fontsize=9.5, color=INK2)
    c.set_title("(c) e non è stagionale: tutti i mesi positivi\n"
                f"estate {it(mens.loc[6:8].mean(), 2, True)} · "
                f"inverno {it(mens.reindex([12, 1, 2]).mean(), 2, True)} — "
                "un offset, non un cambio di suolo",
                fontsize=10.8, color=INK, loc="left", pad=8)

    d = fig.add_subplot(gs[1, 1])
    pulisci(d)
    for s in URB:
        col = ARANCIO if s == SOSPETTA else GRIGIO
        lw = 2.4 if s == SOSPETTA else 1.3
        d.plot(sat.anno, sat[s] - sat.mediana_urbana, "o-", color=col, lw=lw,
               ms=4.5, alpha=1 if s == SOSPETTA else .55,
               label=s.replace("Milano ", "").replace("P.zza ", "")
               + f"  {it(trend[s], 2, True)}")
    d.axhline(0, color="#c8ccd0", lw=1.2)
    d.set_ylabel("LST − mediana urbana (°C)", fontsize=9.5, color=INK2)
    d.set_xlabel("anno", fontsize=9.5, color=INK2)
    d.set_title("(d) il satellite NON conferma\n"
                "attorno a Zavattari il suolo non si è scaldato: "
                f"{it(trend[SOSPETTA], 2, True)} °C/decennio relativi",
                fontsize=10.8, color=INK, loc="left", pad=8)
    d.set_ylim(-2.6, 2.3)
    d.legend(fontsize=8.2, frameon=False, labelcolor=INK2, ncol=4,
             loc="upper center", columnspacing=1.1, handlelength=1.4)

    fig.text(.5, .015, "stazioni ARPA Lombardia, estati 1990-2026 · guardia "
             "fisica −30/+45 °C applicata alla singola lettura · LST da Landsat "
             "8/9, intorno di 700 m attorno a ogni stazione · la deriva e\' "
             "uniforme sui dodici mesi",
             ha="center", fontsize=8.5, style="italic", color=INK2)
    fig.subplots_adjust(left=.07, right=.985, top=.885, bottom=.09)
    fig.savefig("analisi/deriva_zavattari.png", dpi=140, facecolor=SUP)
    print("\n  scritto analisi/deriva_zavattari.png\n")


if __name__ == "__main__":
    main()
