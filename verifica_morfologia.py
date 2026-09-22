"""
verifica_morfologia.py — le metriche appena calcolate hanno senso?

Non e' il modello: e' il controllo che si fa PRIMA di credere a un modello.
Ricostruisce la risposta (LST mediana dell'era omogenea, come in
griglia_analisi.py), la unisce alle metriche di morfologia.py, e guarda tre
cose:

  1. le mappe: gli indicatori disegnano una citta' riconoscibile, o rumore?
  2. le relazioni grezze: il segno e' quello che la fisica si aspetta?
  3. il confondimento: l'effetto dell'altezza sopravvive a parita' di
     copertura costruita, o era solo la copertura travestita?

NIENTE p-value, e non e' una dimenticanza. Le celle da 100 m sono
spazialmente correlate: con n = 9.000 ogni coefficiente esce significativo e
non vuol dire niente. Qui si guardano SEGNI e FORME, e i test veri arrivano
dopo, con errori standard spazialmente robusti.

USO
    python verifica_morfologia.py

Legge storico/ e analisi/morfologia_100m.csv.gz. Nessuna rete.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize

DENTRO = Path("storico")
ANALISI = Path("analisi")
USCITA = ANALISI / "verifica_morfologia.png"
ERA_DA, ERA_A, MIN_ANNI = 2013, 2026, 8

# palette: rampa sequenziale a una tinta (blu) per le magnitudini, coppia
# divergente blu-rosso con grigio neutro al centro per l'anomalia termica,
# e tre tinte categoriche per le linee. Mai un arcobaleno su una magnitudine.
BLU = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95",
       "#0d366b"]
DIVERGENTE = ["#184f95", "#3987e5", "#9ec5f4", "#f0efec", "#f0a9a8",
              "#e34948", "#9e2b2a"]
SERIE = ["#2a78d6", "#eb6834", "#1baf7a"]
INCHIOSTRO, INCHIOSTRO2 = "#0b0b0b", "#52514e"
SUPERFICIE = "#fcfcfb"

cm_seq = LinearSegmentedColormap.from_list("blu", BLU)
cm_div = LinearSegmentedColormap.from_list("divergente", DIVERGENTE)


def risposta() -> tuple[pd.DataFrame, dict, np.ndarray]:
    """La LST mediana dell'era omogenea, cella per cella. Stessa ricetta di
    griglia_analisi.py: solo anni pubblicabili, solo pixel con >= 3 sguardi,
    solo celle viste in almeno 8 estati su 14."""
    meta = json.loads((DENTRO / "griglia.json").read_text())
    rie = (pd.read_csv(DENTRO / "riepilogo.csv")
             .drop_duplicates("anno").sort_values("anno"))
    anni = [int(a) for a in rie.anno
            if ERA_DA <= a <= ERA_A and (DENTRO / f"{a}.npz").exists()
            and rie.loc[rie.anno == a, "verdetto"].iloc[0] == "annuale"]
    strati = []
    for a in anni:
        z = np.load(DENTRO / f"{a}.npz")
        g = z["corretta"].astype("float32").copy()
        g[z["conteggio"] < 3] = np.nan
        strati.append(g)
    st = np.stack(strati)
    # "All-NaN slice encountered" e' atteso, non un problema: le celle mai
    # viste in nessuna estate danno mediana NaN, ed e' esattamente cio' che
    # devono dare — vengono poi escluse dalla maschera `buono`. Si zittisce
    # l'avviso invece di lasciarlo sporcare l'output ogni volta, cosi' quando
    # un avviso compare davvero si nota.
    import warnings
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
    d = pd.DataFrame({"riga": ii[buono], "colonna": jj[buono],
                      "lst": lst[buono], "x": X[buono], "y": Y[buono],
                      "urbano": urbano[buono]})
    cx, cy = d.loc[d.urbano, "x"].mean(), d.loc[d.urbano, "y"].mean()
    d["dist_centro_km"] = np.hypot(d.x - cx, d.y - cy) / 1000
    print(f"  risposta: {len(d):,} celle · {len(anni)} estati "
          f"({anni[0]}-{anni[-1]})")
    return d, meta, lst


def per_fasce(d: pd.DataFrame, x: str, n: int = 12) -> pd.DataFrame:
    """Mediana e quartili della LST dentro fasce di uguale numerosita' della
    variabile x. Una nuvola di 9.000 punti non si legge; dodici mediane si'."""
    q = pd.qcut(d[x], n, duplicates="drop")
    g = d.groupby(q, observed=True)
    return pd.DataFrame({
        "x": g[x].median(), "med": g.lst.median(),
        "q1": g.lst.quantile(.25), "q3": g.lst.quantile(.75), "n": g.size(),
    }).reset_index(drop=True)


def mappa(ax, d, colonna, cmap, titolo, etichetta, centrata=False):
    v = d[colonna].values
    if centrata:
        m = np.nanmedian(v)
        lim = np.nanpercentile(np.abs(v - m), 98)
        norm = Normalize(m - lim, m + lim)
    else:
        norm = Normalize(np.nanpercentile(v, 2), np.nanpercentile(v, 98))
    s = ax.scatter(d.x, d.y, c=v, s=.9, cmap=cmap, norm=norm, lw=0,
                   rasterized=True)
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    for lato in ax.spines.values():
        lato.set_visible(False)
    ax.set_title(titolo, fontsize=10.5, color=INCHIOSTRO, pad=8)
    cb = ax.figure.colorbar(s, ax=ax, shrink=.62, pad=.02)
    cb.set_label(etichetta, fontsize=8, color=INCHIOSTRO2)
    cb.ax.tick_params(labelsize=7, colors=INCHIOSTRO2)
    cb.outline.set_visible(False)


def linea(ax, t, colore, etichetta, mostra_banda=True):
    if mostra_banda:
        ax.fill_between(t.x, t.q1, t.q3, color=colore, alpha=.13, lw=0)
    ax.plot(t.x, t.med, color=colore, lw=2, solid_capstyle="round",
            label=etichetta)
    ax.plot(t.x.iloc[-1], t.med.iloc[-1], "o", color=colore, ms=5,
            markeredgecolor=SUPERFICIE, markeredgewidth=1.5, zorder=3)


def pulisci(ax):
    ax.set_facecolor(SUPERFICIE)
    for lato in ("top", "right"):
        ax.spines[lato].set_visible(False)
    for lato in ("left", "bottom"):
        ax.spines[lato].set_color("#d8d7d2")
    ax.tick_params(labelsize=8, colors=INCHIOSTRO2, length=3)
    ax.grid(axis="y", color="#eceae5", lw=.8)
    ax.set_axisbelow(True)


def main() -> None:
    print("\nVERIFICA DELLE METRICHE MORFOLOGICHE\n")
    r, meta, _ = risposta()
    m = pd.read_csv(ANALISI / "morfologia_100m.csv.gz")

    # x e y stanno in ENTRAMBE le tabelle: la risposta le calcola dalla
    # griglia, e morfologia.py le scrive nel CSV perche' serva a QGIS. Se si
    # uniscono cosi', pandas non sovrascrive niente — rinomina in x_x e x_y,
    # e `d.x` non esiste piu'. Sono le stesse identiche coordinate (stessa
    # cella, stessa griglia), quindi si buttano quelle della morfologia e si
    # tengono quelle della risposta. La chiave e' (riga, colonna): e' quella
    # che identifica la cella, non le coordinate.
    m = m.drop(columns=["x", "y"], errors="ignore")
    d = r.merge(m, on=["riga", "colonna"], how="inner")
    doppie = [c for c in d.columns if c.endswith(("_x", "_y"))]
    if doppie:
        raise SystemExit(f"colonne duplicate nel merge: {doppie} — "
                         f"vanno risolte prima di proseguire.")
    du = d[d.urbano].copy()
    print(f"  con morfologia: {len(d):,} celle · di cui urbane {len(du):,}")

    # ---------------------------------------------------- 1. le correlazioni
    print("\n1. RELAZIONI GREZZE (celle urbane)\n")
    print(f"  {'variabile':<24} {'r con LST':>10} {'r con distanza':>15}")
    var = ["lambda_p", "h_media", "h_max", "h_sd", "h_volumetrica",
           "rapporto_facciate", "elongazione", "convessita",
           "quota_muri_condivisi", "area_edificio_mediana"]
    for v in var:
        rr = du[[v, "lst"]].corr().iloc[0, 1]
        rc = du[[v, "dist_centro_km"]].corr().iloc[0, 1]
        print(f"  {v:<24} {rr:>10.3f} {rc:>15.3f}")
    print(f"  {'dist_centro_km':<24} "
          f"{du[['dist_centro_km', 'lst']].corr().iloc[0, 1]:>10.3f}")
    print("\n  attesi: copertura POSITIVA (piu' superficie costruita, piu'")
    print("  calore), altezza NEGATIVA sulla LST diurna (i canyon si")
    print("  ombreggiano). Sono i segni del disegno di B1.")

    # ------------------------------------------- 2. il controllo di confondimento
    print("\n\n2. L'ALTEZZA SOPRAVVIVE A PARITA' DI COPERTURA?\n")
    du["terzile_lp"] = pd.qcut(du.lambda_p, 3,
                               labels=["copertura bassa", "copertura media",
                                       "copertura alta"])
    print(f"  {'terzile':<18} {'lambda_p':>10} {'r(h_media, LST)':>17} "
          f"{'celle':>8}")
    for k, s in du.groupby("terzile_lp", observed=True):
        print(f"  {str(k):<18} {s.lambda_p.median():>10.2f} "
              f"{s[['h_media', 'lst']].corr().iloc[0, 1]:>17.3f} {len(s):>8}")
    print("\n  se il segno resta negativo in tutti e tre i terzili, l'altezza")
    print("  non stava facendo da controfigura alla copertura.")

    # ------------------------------------------------------------ 3. la figura
    fig = plt.figure(figsize=(13.5, 10.5), facecolor=SUPERFICIE)
    gs = fig.add_gridspec(2, 2, hspace=.28, wspace=.18)
    fig.suptitle("Le metriche morfologiche disegnano Milano, e nel verso "
                 "giusto", fontsize=14, color=INCHIOSTRO, y=.965)

    a = fig.add_subplot(gs[0, 0])
    mappa(a, d, "lambda_p", cm_seq,
          "(a) copertura costruita $\\lambda_p$",
          "frazione di cella coperta")
    b = fig.add_subplot(gs[0, 1])
    mappa(b, d, "lst", cm_div,
          "(b) LST estiva mediana 2013-2026",
          "°C (centrata sulla mediana)", centrata=True)

    c = fig.add_subplot(gs[1, 0])
    pulisci(c)
    t = per_fasce(du, "lambda_p")
    linea(c, t, SERIE[0], "mediana per fascia")
    c.set_xlabel("copertura costruita $\\lambda_p$", fontsize=9,
                 color=INCHIOSTRO2)
    c.set_ylabel("LST estiva mediana (°C)", fontsize=9, color=INCHIOSTRO2)
    c.set_title("(c) piu' superficie costruita, piu' caldo\n"
                "dodici fasce di uguale numerosita'; banda = quartili",
                fontsize=10.5, color=INCHIOSTRO, loc="left", pad=8)
    c.annotate(f"+{t.med.iloc[-1] - t.med.iloc[0]:.1f} °C fra la fascia\n"
               f"meno e la piu' costruita",
               xy=(t.x.iloc[0], t.med.iloc[0]), xytext=(10, 30),
               textcoords="offset points", fontsize=8.5, color=INCHIOSTRO2,
               ha="left")

    e = fig.add_subplot(gs[1, 1])
    pulisci(e)
    for colore, (k, s) in zip(SERIE, du.groupby("terzile_lp", observed=True)):
        linea(e, per_fasce(s, "h_media", 8), colore, str(k),
              mostra_banda=False)
    e.set_xlabel("altezza media degli edifici nella cella (m)", fontsize=9,
                 color=INCHIOSTRO2)
    e.set_ylabel("LST estiva mediana (°C)", fontsize=9, color=INCHIOSTRO2)
    e.set_title("(d) a parita' di copertura, piu' alto = piu' fresco\n"
                "tre terzili di $\\lambda_p$: le linee scendono tutte",
                fontsize=10.5, color=INCHIOSTRO, loc="left", pad=8)
    leg = e.legend(fontsize=8.5, frameon=False, loc="upper right",
                   labelcolor=INCHIOSTRO2)
    leg.set_title(None)

    fig.text(.5, .012,
             "controllo di plausibilita', non un modello: celle spazialmente "
             "correlate, nessun test di significativita'",
             ha="center", fontsize=8.5, style="italic", color=INCHIOSTRO2)
    ANALISI.mkdir(exist_ok=True)
    fig.savefig(USCITA, dpi=140, facecolor=SUPERFICIE)
    print(f"\n\n3. FIGURA\n\n  scritto {USCITA}")


if __name__ == "__main__":
    main()
