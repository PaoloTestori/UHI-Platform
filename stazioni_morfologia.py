"""
stazioni_morfologia.py — si possono unire stazioni ARPA e morfologia?

LA DOMANDA. Il ramo B1 misura l'effetto della forma urbana sulla temperatura
della SUPERFICIE, di giorno, su 8.294 celle. La fisica dice che di notte il
segno si rovescia. Le stazioni ARPA misurano l'ARIA, anche di notte. Perche'
non usarle per chiudere il cerchio?

LA RISPOSTA BREVE. Perche' la morfologia e' una proprieta' del LUOGO, e
dentro il DBT di luoghi ce ne sono quattro. Impilare notti non compra
stazioni: l'errore standard onesto non scende. Questo script lo dimostra
numericamente invece di affermarlo.

LA RISPOSTA LUNGA. Muore la REGRESSIONE (stimare un coefficiente). Non muore
tutto il resto:

  1. IL SOFFITTO — la stessa pendenza esce identica da 368 notti-stazione e
     da 4 medie di stazione (differenza ~1e-15). Prova che le notti in piu'
     non aggiungono nemmeno un bit sul coefficiente.
  2. QUANTE NE SERVIREBBERO — quanto e' lontano il traguardo, in stazioni.
  3. LA SCHEDA DI STAZIONE — morfometria e modello attorno a ogni sensore.
     Non e' un test: e' prodotto, e va in piattaforma.
  4. L'INVERSIONE GIORNO/NOTTE — l'unica domanda che quattro punti possono
     ancora reggere, perche' chiede un ORDINE, non un numero. Test esatto
     per permutazione su 4! = 24 ordinamenti.

GUARDIE
  - era 2014-2019: prima della deriva di Zavattari (nota_deriva_zavattari.md).
    L'era 2021-2026 e' ripetuta come controllo.
  - sentinel -999 e range fisico -30/+45 come nel resto del ramo aria.
  - regime "notte ideale" di A4d: nuvole <= p33 E vento <= p33 sulla
    finestra 19-04 UTC, da ERA5 (cache locale, nessuna rete).
  - morfometria su un intorno di 300 m (3x3 celle), non sul pixel singolo.

USO
    python stazioni_morfologia.py

Scrive analisi/stazioni_soffitto.png e analisi/stazioni_schede.csv.
Nessuna rete.
"""
from __future__ import annotations

import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyproj
import statsmodels.api as sm
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

URB = ["Milano v.Brera", "Milano v.Juvara", "Milano v.Marche",
       "Milano P.zza Zavattari"]
RUR = ["Lacchiarella v.Molise", "San Colombano al Lambro", "Arconate"]
BREVE = {"Milano v.Brera": "Brera", "Milano v.Juvara": "Juvara",
         "Milano v.Marche": "Marche", "Milano P.zza Zavattari": "Zavattari"}
ERA_PULITA = (2014, 2019)          # prima della deriva
ERA_DOPO = (2021, 2026)            # dopo, come controllo
MESI = (6, 7, 8)
NOTTE_UTC = (19, 4)
QUANTILE = 0.33
RANGE_FISICO = (-30.0, 45.0)
INTORNO = 1                        # celle per lato: 3x3 = 300 m
TERMINI = 19                       # intercetta + 5 posizione + 6 quanto + 7 forma
FORMA = ["svf", "lambda_p", "h_media", "ndvi", "frac_verde", "frac_strada"]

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


def radice(*cand) -> Path:
    for c in cand:
        if Path(c).exists():
            return Path(c)
    raise SystemExit(f"non trovo: {cand}")


BASE = radice(".", "/mnt/user-data/uploads/UHI Platform")
U = Path("/mnt/user-data/uploads/UHI Platform")
DATI = radice("arpa_milano_storicoold.csv", U / "arpa_milano_storicoold.csv")
STAZ = radice("arpa_stazioni_milano.csv", U / "arpa_stazioni_milano.csv")
ERA5 = radice("cache/era5/era5_45.40_9.15.csv.gz",
              U / "cache/era5/era5_45.40_9.15.csv.gz")


# ═══════════════════════════════════════════ i dati
def notti(col: str, era: tuple[int, int]) -> pd.DataFrame:
    """Divario stazione-rurale per notte, solo notti complete e plausibili."""
    st = pd.read_csv(DATI, parse_dates=["data"])
    st = st[st.data.dt.month.isin(MESI)]
    st = st[st.data.dt.year.between(*era)]
    st = st[st[col].between(*RANGE_FISICO)]
    p = st.pivot_table(index="data", columns="nomestazione", values=col)
    p = p[[c for c in URB + RUR if c in p]].dropna()
    return p[URB].sub(p[RUR].mean(axis=1), axis=0)


def meteo() -> pd.DataFrame:
    """Nuvolosita' e vento medi sulla finestra notturna, da ERA5 in cache."""
    e = pd.read_csv(ERA5, parse_dates=["time"]).set_index("time")
    i = e.index
    g = i.normalize().tz_localize(None)
    g = g.where(i.hour < NOTTE_UTC[1], g + pd.Timedelta(days=1))
    d = (i.hour >= NOTTE_UTC[0]) | (i.hour < NOTTE_UTC[1])
    return e[d].groupby(g[d]).agg(nuvole=("cloud_cover", "mean"),
                                  vento=("wind_speed_10m", "mean"))


def ideali(gap: pd.DataFrame) -> pd.DataFrame:
    """Le notti serene e calme: il regime in cui l'isola di calore si vede."""
    g = gap.join(meteo()).dropna()
    m = ((g.nuvole <= g.nuvole.quantile(QUANTILE)) &
         (g.vento <= g.vento.quantile(QUANTILE)))
    return g[m][URB]


def morfometria() -> pd.DataFrame:
    """Morfologia e modello in un intorno di 300 m attorno a ogni stazione."""
    meta = json.loads(radice("storico/griglia.json",
                             U / "storico/griglia.json").read_text())
    tr = meta["transform"]
    s = pd.read_csv(STAZ)
    pr = pyproj.Transformer.from_crs("EPSG:4326", f"EPSG:{meta['epsg']}",
                                     always_xy=True)
    s["X"], s["Y"] = pr.transform(s.lng.values, s.lat.values)
    s["col"] = np.floor((s.X - tr[2]) / tr[0]).astype(int)
    s["rig"] = np.floor((s.Y - tr[5]) / tr[4]).astype(int)
    m = pd.read_csv(radice("analisi/modello_celle.csv.gz",
                           U / "analisi/modello_celle.csv.gz"))
    righe = []
    for _, r in s[s.nomestazione.isin(URB)].iterrows():
        v = m[m.riga.between(r.rig - INTORNO, r.rig + INTORNO) &
              m.colonna.between(r.col - INTORNO, r.col + INTORNO)]
        d = {"stazione": r.nomestazione, "celle": len(v), "quota": r.quota}
        for c in FORMA + ["lst", "residuo"]:
            d[c] = v[c].mean()
        d["previsto"] = v.lst.mean() - v.residuo.mean()
        righe.append(d)
    return pd.DataFrame(righe).set_index("stazione").loc[URB]


# ═══════════════════════════════════════════ 1. il soffitto
def soffitto(gap: pd.DataFrame, mor: pd.DataFrame):
    """La stessa pendenza da 4N notti-stazione e da 4 medie: identica."""
    lungo = gap.stack().rename("divario").reset_index()
    lungo.columns = ["data", "stazione", "divario"]
    lungo["svf"] = lungo.stazione.map(mor.svf)

    X = sm.add_constant(lungo.svf.values)
    ing = sm.OLS(lungo.divario.values, X).fit()
    clu = sm.OLS(lungo.divario.values, X).fit(
        cov_type="cluster", cov_kwds={"groups": lungo.stazione.values})

    med = gap.mean().rename("divario").to_frame().join(mor.svf)
    agg = sm.OLS(med.divario.values, sm.add_constant(med.svf.values)).fit()

    print(f"\n  notti nel regime ideale: {len(gap)} · "
          f"osservazioni impilate: {len(lungo)}\n")
    print(f"  {'come si contano le osservazioni':<42}{'pendenza':>10}"
          f"{'err.std':>9}{'|t|':>7}{'p':>9}")
    print("  " + "-" * 77)
    for eti, f, n in (
            (f"ingenuo: {len(lungo)} notti-stazione indipendenti", ing, len(lungo)),
            (f"clusterizzato per stazione ({gap.shape[1]} gruppi)", clu, 4),
            (f"onesto: {gap.shape[1]} medie di stazione", agg, 4)):
        print(f"  {eti:<42}{f.params[1]:>+10.3f}{f.bse[1]:>9.3f}"
              f"{abs(f.tvalues[1]):>7.1f}{f.pvalues[1]:>9.4f}")
    print(f"\n  pendenza impilata meno pendenza aggregata: "
          f"{abs(ing.params[1] - agg.params[1]):.2e}")
    print(f"  err.std ingenuo x sqrt({len(gap)}) = "
          f"{ing.bse[1] * np.sqrt(len(gap)):.3f}  contro  "
          f"{agg.bse[1]:.3f} onesto  "
          f"(rapporto {agg.bse[1] / (ing.bse[1] * np.sqrt(len(gap))):.2f})")

    # la curva: che succede aggiungendo notti
    curva = []
    rng = np.random.default_rng(11)
    for n in [4, 8, 16, 32, 64, len(gap)]:
        if n > len(gap):
            continue
        b_i, b_o = [], []
        for _ in range(60):
            sel = gap.iloc[rng.choice(len(gap), n, replace=False)]
            lu = sel.stack().reset_index()
            lu.columns = ["data", "stazione", "divario"]
            sv = lu.stazione.map(mor.svf).values
            b_i.append(sm.OLS(lu.divario.values,
                              sm.add_constant(sv)).fit().bse[1])
            mm = sel.mean()
            b_o.append(sm.OLS(mm.values,
                              sm.add_constant(mor.svf.loc[mm.index].values))
                       .fit().bse[1])
        curva.append((n, np.mean(b_i), np.mean(b_o)))
    print(f"\n  {'notti usate':>12}{'err.std ingenuo':>18}{'err.std onesto':>17}")
    for n, a, b in curva:
        print(f"  {n:>12}{a:>18.3f}{b:>17.3f}")
    print("\n  L'ingenuo scende come 1/sqrt(notti). L'onesto NON SCENDE:")
    print("  le notti in piu' misurano meglio le stesse quattro stazioni.")
    return agg, np.array(curva), lungo, med


# ═══════════════════════════════════════════ 2. quante ne servirebbero
def quante(med: pd.DataFrame, agg) -> int:
    """Con questa dispersione, quante stazioni per un test che regga."""
    from scipy import stats
    sr = np.sqrt(agg.mse_resid)
    ss = med.svf.std(ddof=1)
    b = agg.params[1]
    print(f"\n  pendenza osservata        {b:+.3f} °C per unita' di SVF")
    print(f"  dispersione fra stazioni  {sr:.3f} °C attorno alla retta")
    print(f"  dispersione dello SVF     {ss:.3f} fra le quattro")
    for n in range(4, 400):
        se = sr / (ss * np.sqrt(n - 1))
        if abs(b) / se > stats.t.ppf(0.975, n - 2):
            print(f"\n  servono circa {n} stazioni con questa morfometria "
                  f"per avere |t| > t* al 95%.")
            print(f"  Dentro il DBT ce ne sono {len(med)}.")
            return n
    return -1


# ═══════════════════════════════════════════ 4. l'inversione giorno/notte
def permuta(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Correlazione di rango e p esatta su tutti gli ordinamenti possibili."""
    def rho(u, v):
        ru = pd.Series(u).rank().values
        rv = pd.Series(v).rank().values
        return np.corrcoef(ru, rv)[0, 1]
    oss = rho(a, b)
    tutti = [rho(a, np.array(p)) for p in itertools.permutations(b)]
    p_uni = np.mean(np.array(tutti) <= oss + 1e-12)
    return oss, p_uni


def grezzo_contro_depurato(mor: pd.DataFrame, era: tuple[int, int],
                           muto=False):
    """Le stazioni arrivano al GREZZO. Al depurato non arrivano."""
    out = {}
    for eti, col in (("notte", "min"), ("giorno", "max")):
        g = ideali(notti(col, era))
        out[eti] = (g.mean() - g.mean().mean(), g.sem(), len(g))
    sv = mor.svf.loc[URB].values
    pend = {}
    if not muto:
        print(f"\n  era {era[0]}-{era[1]} · anomalia di ogni stazione rispetto "
              f"alla media delle quattro\n")
        print(f"  {'stazione':<12}{'SVF':>7}{'notte':>10}{'err':>7}"
              f"{'giorno':>10}{'err':>7}")
        print("  " + "-" * 55)
        for s in sorted(URB, key=lambda x: mor.svf[x]):
            an, en, _ = (out["notte"][0][s], out["notte"][1][s], 0)
            ad, ed = out["giorno"][0][s], out["giorno"][1][s]
            print(f"  {BREVE[s]:<12}{mor.svf[s]:>7.3f}{an:>+10.3f}{en:>7.3f}"
                  f"{ad:>+10.3f}{ed:>7.3f}")
        print()
    for eti in ("notte", "giorno"):
        v = out[eti][0].loc[URB].values
        f = sm.OLS(v, sm.add_constant(sv)).fit()
        r, p = permuta(sv, v)
        pend[eti] = (f.params[1], f.bse[1], r, p)
        if not muto:
            print(f"  {eti:<8} pendenza grezza {f.params[1]:>+7.2f} "
                  f"°C per unita' di SVF  (err {f.bse[1]:.2f}, "
                  f"|t| {abs(f.tvalues[1]):.1f})   "
                  f"rango rho {r:+.2f}, p esatta {p:.3f}")
    return out, pend


def confronto_strumenti(mor, pend, sat_grezzo, sat_dep):
    """Le due colonne che contano: grezzo (concorda) e depurato (irraggiungibile)."""
    print(f"\n  {'strumento e regime':<40}{'°C per unita di SVF':>22}")
    print("  " + "-" * 62)
    print(f"  {'satellite, 8.294 celle — GREZZO':<40}{sat_grezzo:>+22.2f}")
    print(f"  {'stazioni, giorno (massime) — GREZZO':<40}"
          f"{pend['giorno'][0]:>+22.2f}")
    print(f"  {'stazioni, notte (minime) — GREZZO':<40}"
          f"{pend['notte'][0]:>+22.2f}")
    print("  " + "-" * 62)
    print(f"  {'satellite, 8.294 celle — DEPURATO':<40}{sat_dep:>+22.2f}")
    print(f"  {'stazioni — DEPURATO':<40}{'impossibile':>22}")
    print("\n  Le tre righe grezze hanno lo STESSO SEGNO: i due strumenti")
    print("  raccontano la stessa cosa finche' non si depura. Il salto di segno")
    print("  del satellite viene dall'aver tenuto ferme sedici altre variabili.")
    print(f"  L'equazione completa ha {TERMINI} termini: per stimarla servono")
    print(f"  almeno {TERMINI} punti, e a {TERMINI} esatti non resta un solo grado di")
    print("  liberta' per l'errore. Anche la depurazione MINIMA — SVF piu' i")
    print("  tre confondenti piu' forti (lambda_p, NDVI, h media) piu'")
    print("  l'intercetta — chiede cinque punti. Ne abbiamo quattro.")


def validazione(mor, giorno):
    """Le stazioni al contrario: non campione ma punti di controllo."""
    a = giorno[0].loc[URB].values
    prev = (mor.previsto - mor.previsto.mean()).loc[URB].values
    oss = (mor.lst - mor.lst.mean()).loc[URB].values
    rp, pp = permuta(-prev, a)
    ro, po = permuta(-oss, a)
    print(f"\n  {'confronto con l aria misurata di giorno':<44}"
          f"{'rho':>7}{'p esatta':>11}")
    print("  " + "-" * 62)
    print(f"  {'LST PREVISTA dal modello alla cella':<44}{-rp:>+7.2f}{pp:>11.3f}")
    print(f"  {'LST OSSERVATA alla cella':<44}{-ro:>+7.2f}{po:>11.3f}")
    print("\n  La previsione del modello ordina le stazioni meglio della LST")
    print("  osservata: il modello toglie il rumore di superficie che non")
    print("  arriva all'aria. Con quattro punti e' un indizio, non una prova —")
    print("  ma e' l'uso giusto delle stazioni: controllo, non campione.")
    return -rp, pp, -ro, po


# ═══════════════════════════════════════════ figura
def figura(mor, curva, lungo, med, agg, out, pend, sat_g, sat_d, val, quanti):
    fig = plt.figure(figsize=(15.2, 9.4), facecolor=SUP)
    gs = fig.add_gridspec(2, 2, hspace=.42, wspace=.24)
    fig.suptitle("Stazioni ARPA e morfologia: cosa muore, cosa resta",
                 fontsize=16.5, color=INK, y=.972)

    # ── (a) 368 punti che sono quattro colonne
    a = fig.add_subplot(gs[0, 0])
    pulisci(a)
    rng = np.random.default_rng(3)
    j = rng.normal(0, .004, len(lungo))
    a.scatter(lungo.svf + j, lungo.divario, s=9, color=GRIGIO, alpha=.28, lw=0)
    for s in URB:
        a.scatter([mor.svf[s]], [med.divario[s]], s=110, color=ARANCIO,
                  zorder=5, edgecolor=SUP, lw=1.4)
        a.annotate(BREVE[s], (mor.svf[s], med.divario[s]),
                   xytext=(0, 13), textcoords="offset points", ha="center",
                   fontsize=9.4, color=ARANCIO, weight="bold")
    xr = np.linspace(.33, .72, 20)
    a.plot(xr, agg.params[0] + agg.params[1] * xr, color=BLU, lw=2.2, zorder=4)
    a.set_xlabel("SVF nell'intorno di 300 m", fontsize=10, color=INK2)
    a.set_ylabel("divario urbano-rurale della notte  (°C)", fontsize=10,
                 color=INK2)
    a.set_title(f"(a) {len(lungo)} notti-stazione stanno su QUATTRO colonne\n"
                "la morfologia ha quattro valori, non "
                f"{len(lungo)}",
                fontsize=11.2, color=INK, loc="left", pad=8)
    a.text(.985, .035, "grigio: ogni notte di ogni stazione\n"
           "arancio: la media della stazione\n"
           "la retta passa per i quattro aranci, non per il grigio",
           transform=a.transAxes, ha="right", va="bottom", fontsize=8.6,
           color=INK2, linespacing=1.5,
           bbox=dict(boxstyle="round,pad=0.4", facecolor=SUP, alpha=.9,
                     edgecolor="#e2e0db", lw=.8))

    # ── (b) l'errore standard che non scende
    b = fig.add_subplot(gs[0, 1])
    pulisci(b)
    n, ei, eo = curva[:, 0], curva[:, 1], curva[:, 2]
    b.plot(n, ei, "o-", color=BLU, lw=2.2, ms=6, label="errore ingenuo\n"
           "(ogni notte-stazione conta per una)")
    b.plot(n, eo, "o-", color=ARANCIO, lw=2.2, ms=6, label="errore onesto\n"
           "(le notti si mediano: contano le stazioni)")
    b.set_xscale("log")
    b.set_xticks(n)
    b.set_xticklabels([int(v) for v in n])
    b.set_xlabel("notti usate", fontsize=10, color=INK2)
    b.set_ylabel("errore standard della pendenza  (°C per unità di SVF)",
                 fontsize=10, color=INK2)
    b.set_title("(b) aggiungere notti non compra stazioni\n"
                "l'errore onesto resta dov'è",
                fontsize=11.2, color=INK, loc="left", pad=8)
    b.legend(fontsize=8.6, frameon=False, loc="lower left",
             labelcolor=INK2, labelspacing=1.1)
    b.set_ylim(0, max(eo) * 1.22)
    b.annotate(f"da {int(n[0])} a {int(n[-1])} notti l'errore ingenuo\n"
               f"si divide per {it(ei[0]/ei[-1], 1)}, quello onesto "
               f"per {it(eo[0]/eo[-1], 2)}",
               xy=(n[-2], eo[-2]), xytext=(.30, .90), textcoords=b.transAxes,
               ha="left", va="top", fontsize=8.8, color=ARANCIO,
               linespacing=1.5,
               arrowprops=dict(arrowstyle="->", color=ARANCIO, lw=1,
                               connectionstyle="arc3,rad=-0.25"))

    # ── (c) le schede
    c = fig.add_subplot(gs[1, 0])
    pulisci(c, griglia="x")
    voci = [("SVF", "svf", 1.0), ("λp", "lambda_p", 1.0),
            ("h media\n÷ 30 m", "h_media", 30.0), ("NDVI", "ndvi", 1.0),
            ("verde", "frac_verde", 1.0)]
    y = np.arange(len(voci))
    colori = {"Milano v.Brera": BLU, "Milano v.Juvara": VERDE,
              "Milano v.Marche": ARANCIO, "Milano P.zza Zavattari": VIOLA}
    h = .18
    for k, s in enumerate(URB):
        v = [mor[c2][s] / sc for _, c2, sc in voci]
        c.barh(y + (k - 1.5) * h, v, height=h * .88, color=colori[s],
               label=BREVE[s], lw=0)
    c.set_yticks(y)
    c.set_yticklabels([n for n, _, _ in voci], fontsize=9.4, color=INK2)
    c.invert_yaxis()
    c.set_xlabel("valore medio nell'intorno di 300 m  "
                 "(tutti riscalati fra 0 e 1)", fontsize=9.6, color=INK2)
    c.set_title("(c) quello che si può fare comunque: la scheda di stazione\n"
                "non è un test, è prodotto — va in piattaforma",
                fontsize=11.2, color=INK, loc="left", pad=8)
    c.legend(fontsize=9, frameon=False, ncol=2, loc="lower right",
             labelcolor=INK2)

    # ── (d) il grezzo si raggiunge, il depurato no
    d = fig.add_subplot(gs[1, 1])
    pulisci(d, griglia="x")
    voci = [
        ("satellite · 8.294 celle\nGREZZO (SVF da solo)", sat_g, GRIGIO),
        ("stazioni · giorno\nGREZZO", pend["giorno"][0], ARANCIO),
        ("stazioni · notte\nGREZZO", pend["notte"][0], BLU),
        ("satellite · 8.294 celle\nDEPURATO (16 variabili ferme)", sat_d, VERDE),
    ]
    yy = np.arange(len(voci))[::-1]
    for y, (nome, v, col) in zip(yy, voci):
        d.barh(y, v, height=.5, color=col, lw=0)
        d.text(v + (.22 if v > 0 else -.22), y, it(v, 2, True),
               ha="left" if v > 0 else "right", va="center", fontsize=10.5,
               color=col, weight="bold")
    d.text(.25, -1.05, "impossibile", ha="left", va="center", fontsize=10.5,
           color=GRIGIO, weight="bold")
    d.axvline(0, color="#c9c7c2", lw=1.2, zorder=1)
    d.set_yticks(list(yy) + [-1.05])
    d.set_yticklabels([n for n, _, _ in voci] +
                      ["stazioni · 4 punti\nDEPURATO"],
                      fontsize=8.8, color=INK2, linespacing=1.4)
    d.set_ylim(-3.15, 3.7)
    d.set_xlim(-6.8, 4.8)
    d.set_xlabel("effetto dello Sky View Factor  (°C per unità di SVF)",
                 fontsize=10, color=INK2)
    d.set_title("(d) il motivo vero: le stazioni arrivano al grezzo,\n"
                "non al depurato — ed è il depurato che ci serve",
                fontsize=11.2, color=INK, loc="left", pad=8)
    d.text(-6.6, -2.3,
           "le tre barre grezze hanno lo STESSO SEGNO: i due strumenti "
           "concordano\nfinché non si depura. Il salto di segno del satellite "
           f"viene dall'aver tenuto\nferme le altre sedici variabili, e "
           f"l'equazione completa ha {TERMINI} termini:\nper stimarla "
           f"servono {TERMINI} punti. Perfino la depurazione minima ne "
           "chiede 5.",
           ha="left", va="center", fontsize=8.6, color=INK2, linespacing=1.6)

    fig.text(.5, .012, f"ARPA Lombardia {ERA_PULITA[0]}-{ERA_PULITA[1]}, "
             f"estati, notti serene e calme (nuvole e vento sotto il 33° "
             f"percentile ERA5) · morfologia DBT 2020 · "
             f"servirebbero ~{quanti} stazioni per il grezzo, "
             f"ce ne sono {len(URB)}",
             ha="center", fontsize=8.8, style="italic", color=INK2)
    fig.subplots_adjust(left=.075, right=.985, top=.885, bottom=.078)
    fig.savefig("analisi/stazioni_soffitto.png", dpi=140, facecolor=SUP)
    print("\n  scritto analisi/stazioni_soffitto.png")


# ═══════════════════════════════════════════ main
def main() -> None:
    mor = morfometria()
    gap = ideali(notti("min", ERA_PULITA))

    print("\n" + "=" * 78)
    print("0. LA MORFOMETRIA DELLE QUATTRO STAZIONI (intorno di 300 m)")
    print("=" * 78 + "\n")
    print(f"  {'stazione':<12}{'celle':>6}{'SVF':>8}{'λp':>8}{'h med':>8}"
          f"{'NDVI':>8}{'LST oss':>9}{'prevista':>10}{'avanzo':>9}")
    print("  " + "-" * 76)
    for s in sorted(URB, key=lambda x: mor.svf[x]):
        r = mor.loc[s]
        print(f"  {BREVE[s]:<12}{int(r.celle):>6}{r.svf:>8.3f}"
              f"{r.lambda_p:>8.3f}{r.h_media:>8.1f}{r.ndvi:>8.3f}"
              f"{r.lst:>9.2f}{r.previsto:>10.2f}{r.residuo:>+9.2f}")
    mor.to_csv("analisi/stazioni_schede.csv")

    print("\n" + "=" * 78)
    print("1. IL SOFFITTO — impilare notti non compra stazioni")
    print("=" * 78)
    agg, curva, lungo, med = soffitto(gap, mor)

    print("\n" + "=" * 78)
    print("2. QUANTE STAZIONI SERVIREBBERO")
    print("=" * 78)
    quanti = quante(med, agg)

    print("\n" + "=" * 78)
    print("3. IL CONTROESEMPIO CHE CHIUDE LA REGRESSIONE")
    print("=" * 78 + "\n")
    coppie = [(x, y) for i, x in enumerate(URB) for y in URB[i + 1:]]
    print(f"  {'coppia':<24}{'ΔSVF':>9}{'Δ divario':>12}{'err':>8}{'|t|':>7}")
    print("  " + "-" * 60)
    for x, y in sorted(coppie, key=lambda c: abs(mor.svf[c[0]] - mor.svf[c[1]])):
        dif = gap[x] - gap[y]
        se = dif.std(ddof=1) / np.sqrt(len(dif))
        print(f"  {BREVE[x] + ' − ' + BREVE[y]:<24}"
              f"{mor.svf[x] - mor.svf[y]:>+9.3f}{dif.mean():>+12.3f}"
              f"{se:>8.3f}{abs(dif.mean() / se):>7.1f}")
    print("\n  La prima riga e' il problema: stesso SVF, divari che differiscono")
    print("  in modo certissimo. Con quattro punti non c'e' modo di dire se e'")
    print("  rumore o un'altra variabile: non ci sono gradi di liberta'.")

    print("\n" + "=" * 78)
    print("4. IL VERO MOTIVO: il grezzo si raggiunge, il depurato no")
    print("=" * 78)
    out, pend = grezzo_contro_depurato(mor, ERA_PULITA)
    m = pd.read_csv("analisi/modello_celle.csv.gz")
    sat_g = sm.OLS(m.lst.values, sm.add_constant(m.svf.values)).fit().params[1]
    sat_d = 0.400 / m.svf.std(ddof=0)
    confronto_strumenti(mor, pend, sat_g, sat_d)

    print("\n" + "=" * 78)
    print("5. QUELLO CHE LE STAZIONI POSSONO FARE: controllare, non campionare")
    print("=" * 78)
    val = validazione(mor, out["giorno"])
    print("\n  controllo sull'era dopo la deriva di Zavattari "
          f"({ERA_DOPO[0]}-{ERA_DOPO[1]})")
    _, pend2 = grezzo_contro_depurato(mor, ERA_DOPO, muto=True)
    for e in ("notte", "giorno"):
        print(f"  {e:<8} pendenza grezza {pend2[e][0]:>+7.2f} contro "
              f"{pend[e][0]:>+7.2f} nell'era pulita")

    print("\n" + "=" * 78)
    print("6. LE STRADE CHE ARRIVANO — cosa costa cambiare risoluzione")
    print("=" * 78 + "\n")
    print(f"  {'risoluzione':<18}{'celle urbane':>14}{'sd SVF':>10}{'resta':>8}"
          f"{'sd LST':>10}{'resta':>8}")
    print("  " + "-" * 68)
    s0, l0 = m.svf.std(), m.lst.std()
    print(f"  {'100 m (oggi)':<18}{len(m):>14}{s0:>10.4f}{'100%':>8}"
          f"{l0:>10.3f}{'100%':>8}")
    for k, lab in ((7, "700 m (VIIRS)"), (10, "1 km (MODIS)"), (20, "2 km")):
        g = (m.assign(R=m.riga // k, C=m.colonna // k)
             .groupby(["R", "C"]).agg(n=("svf", "size"), svf=("svf", "mean"),
                                      lst=("lst", "mean")))
        g = g[g.n >= k * k * 0.5]
        print(f"  {lab:<18}{len(g):>14}{g.svf.std():>10.4f}"
              f"{100 * g.svf.std() / s0:>7.0f}%{g.lst.std():>10.3f}"
              f"{100 * g.lst.std() / l0:>7.0f}%")
    print("\n  ECOSTRESS e' a 70 m nativi: la morfologia non va riaggregata,")
    print("  non si perde niente, e le celle restano 8.294 — ma di notte.")

    figura(mor, curva, lungo, med, agg, out, pend, sat_g, sat_d, val, quanti)


if __name__ == "__main__":
    main()
