"""
avanzo.py — il 50% che il modello non spiega: da cosa e' fatto?

LA DOMANDA. Il modello dello strato Forma (dominio B, 10.096 celle urbane)
spiega il 49,7% delle differenze di temperatura fra celle. L'altra meta' e'
l'AVANZO: la temperatura vera meno quella prevista, cella per cella. Qui si
prova a smontarlo in pezzi, misurando invece di supporre.

QUATTRO PEZZI, ognuno con il suo test.

  0. LA FORMA DELL'AVANZO. Non e' detto che sia "un po' ovunque": si guarda
     quanta parte ne portano poche celle.

  1. IL RUMORE DELLE ESTATI. La temperatura della mappa e' la mediana di 14
     estati. Si rifa' la stessa ricetta di risposta.py due volte, con gli
     anni DISPARI e con quelli PARI, e si guarda quanto le due mappe non
     vanno d'accordo. Quel disaccordo e' la parte che dipende da quali
     estati capitano: nessun modello della forma della citta' la potra' mai
     spiegare, perche' la forma e' la stessa nelle due squadre. E' il
     "tetto" dell'R2.

  2. IL VICINATO. Il modello guarda solo DENTRO la cella. Ma il sensore
     termico di Landsat nasce a 100 m e vede un po' anche intorno, e nella
     realta' un parco rinfresca un po' le strade accanto. Si aggiungono le
     medie di NDVI, lambda_p, SVF e acqua delle celle intorno (su tutto il
     comune, parchi compresi) e si guarda di quanto sale l'R2.

  3. LA CITTA' CHE CAMBIA. Gli edifici sono una fotografia del 2020 (DBT);
     la temperatura e' la mediana 2013-2026. Dove la citta' e' cambiata —
     cantieri, scali, parchi nuovi — la mediana mescola il prima e il dopo,
     e la fotografia ne mostra uno solo. Si confronta ogni cella fra i primi
     cinque anni e gli ultimi cinque, al netto di quanto era calda la citta'
     intera quell'anno.

  4. I POSTI. Quello che resta si guarda sulla mappa: dove stanno le
     macchie piu' calde e piu' fredde del previsto, e cosa hanno.

USO
    python avanzo.py

Legge analisi/modello_celle_esteso.csv.gz (da modello_esteso.py), storico/
e i layer a 100 m in analisi/. Non tocca niente. Nessuna rete.
"""
from __future__ import annotations
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import ndimage

ANALISI = Path("analisi")
DENTRO = Path("storico")
ERA_DA, ERA_A = 2013, 2026
MIN_SGUARDI = 3               # come risposta.py
PRIMI = range(2013, 2018)     # 2013-2017
ULTIMI = range(2022, 2027)    # 2022-2026 — il DBT (2020) sta nel mezzo


def it(x, n=1, segno=False):
    t = f"{x:+,.{n}f}" if segno else f"{x:,.{n}f}"
    return t.replace(",", "@").replace(".", ",").replace("@", ".")


def pct(x, n=1):
    return it(100 * x, n) + "%"


# ── i dati ──────────────────────────────────────────────────────────────────
def anni_buoni() -> list[int]:
    r = pd.read_csv(DENTRO / "riepilogo.csv").drop_duplicates("anno")
    return [int(a) for a in r.anno
            if ERA_DA <= a <= ERA_A and (DENTRO / f"{a}.npz").exists()
            and r.loc[r.anno == a, "verdetto"].iloc[0] == "annuale"]


def strato(anno: int) -> np.ndarray:
    """La mappa di un'estate, con la stessa soglia di risposta.py."""
    z = np.load(DENTRO / f"{anno}.npz")
    g = z["corretta"].astype("float64").copy()
    g[z["conteggio"] < MIN_SGUARDI] = np.nan
    return g


def mediana(anni) -> tuple[np.ndarray, np.ndarray]:
    st = np.stack([strato(a) for a in anni])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(st, axis=0), np.isfinite(st).sum(axis=0)


def maschera_comune() -> pd.DataFrame:
    """Quali celle stanno dentro il confine comunale. Si rilegge la cache se
    c'e'; altrimenti si calcola dal geojson del confine, con la stessa
    funzione di modello_esteso.py, e si salva per la volta dopo."""
    p = ANALISI / "dentro_comune.csv.gz"
    if p.exists():
        return pd.read_csv(p)
    from modello_esteso import dentro_comune
    from risposta import costruisci          # le celle con temperatura
    d = costruisci(zitto=True)[["riga", "colonna"]].copy()
    d["comune"] = dentro_comune(d).values
    d.to_csv(p, index=False, compression="gzip")
    return d


def griglie_comune(forma) -> dict[str, np.ndarray]:
    """NDVI, lambda_p, SVF e acqua su TUTTO il comune (parchi compresi),
    NaN fuori dal confine: servono per le medie del vicinato."""
    def leggi(nome):
        return pd.read_csv(ANALISI / f"{nome}_100m.csv.gz").drop(
            columns=["x", "y"], errors="ignore")
    d = maschera_comune()
    d = d[d.comune]
    for nome in ("morfologia", "svf", "ndvi", "landcover"):
        d = d.merge(leggi(nome), on=["riga", "colonna"], how="left")
    d["lambda_p"] = d["lambda_p"].fillna(0.0)
    d["frac_acqua"] = d["frac_acqua"].fillna(0.0)
    out = {}
    for c in ("ndvi", "lambda_p", "svf", "frac_acqua"):
        g = np.full(forma, np.nan)
        g[d.riga.values, d.colonna.values] = d[c].values
        out[c] = g
    return out


def media_anello(g: np.ndarray, r_in: int, r_out: int) -> np.ndarray:
    """Media delle celle a distanza (in celle, alla scacchiera) fra r_in e
    r_out, ignorando i NaN. Anello 1 = le 8 celle attorno."""
    k = np.ones((2 * r_out + 1, 2 * r_out + 1))
    if r_in > 0:
        c = r_out
        k[c - r_in + 1:c + r_in, c - r_in + 1:c + r_in] = 0
    else:
        k[r_out, r_out] = 0
    v = np.nan_to_num(g)
    n = np.isfinite(g).astype(float)
    s = ndimage.convolve(v, k, mode="constant")
    c = ndimage.convolve(n, k, mode="constant")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(c > 0, s / c, np.nan)


def main() -> None:
    meta = json.loads((DENTRO / "griglia.json").read_text())
    forma = tuple(meta["forma"])
    u = pd.read_csv(ANALISI / "modello_celle_esteso.csv.gz")
    ii, jj = u.riga.values, u.colonna.values
    var_tot = u.lst.var()
    ss_tot = ((u.lst - u.lst.mean()) ** 2).sum()
    res = u.residuo
    r2 = 1 - res.var() / var_tot
    print(f"\n  dominio B: {len(u):,} celle · R2 {r2:.4f} · "
          f"avanzo {1 - r2:.1%} della varianza")

    # ── 0. la forma dell'avanzo ────────────────────────────────────────────
    print("\n0. LA FORMA DELL'AVANZO\n")
    q = (res ** 2).sort_values(ascending=False).values
    print(f"  deviazione standard {it(res.std(), 2)} °C · avanzo tipico "
          f"(mediana di |avanzo|) {it(res.abs().median(), 2)} °C")
    print(f"  se fosse una campana normale, l'avanzo tipico sarebbe "
          f"{it(0.6745 * res.std(), 2)} °C")
    for f in (0.01, 0.05, 0.10):
        k = int(round(f * len(q)))
        print(f"  il {pct(f, 0):>4} delle celle ({k:>5,}) porta il "
              f"{pct(q[:k].sum() / q.sum())} dell'avanzo")
    print(f"  piu' fredde del previsto di oltre 2 °C: {pct((res < -2).mean())}"
          f" · piu' calde di oltre 2 °C: {pct((res > 2).mean())}")

    # ── 1. il rumore delle estati ───────────────────────────────────────────
    print("\n1. IL RUMORE DELLE ESTATI — anni dispari contro anni pari\n")
    anni = anni_buoni()
    disp = [a for a in anni if a % 2]
    pari = [a for a in anni if not a % 2]
    hd, nd = mediana(disp)
    hp, np_ = mediana(pari)
    s = pd.DataFrame({"d": hd[ii, jj], "p": hp[ii, jj],
                      "nd": nd[ii, jj], "np": np_[ii, jj]})
    ok = (s.nd >= 3) & (s.np >= 3) & s.d.notna() & s.p.notna()
    s = s[ok]
    diff = s.d - s.p
    rumore = diff.var() / 4          # rumore della media delle due squadre
    r_meta = np.corrcoef(s.d, s.p)[0, 1]
    r_piena = 2 * r_meta / (1 + r_meta)            # Spearman-Brown
    print(f"  dispari {disp}\n  pari    {pari}")
    print(f"  celle con >= 3 estati in entrambe le squadre: {ok.sum():,} "
          f"su {len(u):,}")
    print(f"  le due mappe differiscono in media di {it(diff.mean(), 2, True)} °C"
          f" (uniforme: non conta) e cella per cella di "
          f"{it(diff.std(), 2)} °C (sd)")
    print(f"  accordo fra le due squadre r = {r_meta:.3f} · per la mappa intera"
          f" (Spearman-Brown) {r_piena:.3f}")
    print(f"  rumore stimato: {it(rumore, 3)} °C² = {pct(rumore / var_tot)} "
          f"della varianza totale")
    print(f"  => TETTO dell'R2 per QUALUNQUE modello della forma: circa "
          f"{pct(1 - rumore / var_tot)}")
    quota_rumore = rumore / var_tot

    # ── 2. il vicinato ─────────────────────────────────────────────────────
    print("\n2. IL VICINATO — cosa c'e' intorno alla cella\n")
    from modello import QUANTO, FORMA
    from modello_esteso import SOLO_EDIFICI
    base_trend = [c for c in u.columns if c.startswith("trend_")]
    Z = pd.DataFrame(index=u.index)
    for c in [c for c in QUANTO + FORMA if c not in SOLO_EDIFICI]:
        Z[c] = (u[c] - u[c].mean()) / u[c].std()
    ha = u.senza_edifici == 0
    for c in SOLO_EDIFICI:
        mu, sd = u.loc[ha, c].mean(), u.loc[ha, c].std()
        Z[c] = ((u[c] - mu) / sd).fillna(0.0)
    Z["senza_edifici"] = u.senza_edifici
    Z[base_trend] = u[base_trend]
    y = u.lst.values
    m_base = sm.OLS(y, sm.add_constant(Z)).fit()
    print(f"  modello di partenza rifatto: R2 {m_base.rsquared:.4f} "
          f"(atteso {r2:.4f})")

    G = griglie_comune(forma)
    vic = {}
    for c, g in G.items():
        for (a, b), eti in (((0, 1), "a1"), ((1, 2), "a2"), ((2, 5), "a5")):
            vic[f"{c}_{eti}"] = media_anello(g, a, b)[ii, jj]
    V = pd.DataFrame(vic, index=u.index)
    V = V.fillna(V.mean())
    Vz = (V - V.mean()) / V.std()
    righe = []
    for eti, cols in (("+ le 8 celle attorno (100 m)",
                       [c for c in Vz if c.endswith("_a1")]),
                      ("+ il secondo giro (200 m)",
                       [c for c in Vz if c.endswith(("_a1", "_a2"))]),
                      ("+ fino a 500 m",
                       list(Vz.columns))):
        m = sm.OLS(y, sm.add_constant(pd.concat([Z, Vz[cols]], axis=1))).fit()
        righe.append((eti, m.rsquared, len(cols)))
        print(f"  {eti:<32} R2 {m.rsquared:.4f}  ({it(100 * (m.rsquared - m_base.rsquared), 1, True)} punti, "
              f"{len(cols)} termini in piu')")
    guad_100 = righe[0][1] - m_base.rsquared
    guad_vic = righe[-1][1] - m_base.rsquared
    m_vic = sm.OLS(y, sm.add_constant(pd.concat([Z, Vz], axis=1))).fit()
    print("\n  i termini del vicinato che pesano di piu' (°C per sd):")
    for c in m_vic.params[Vz.columns].abs().sort_values(ascending=False).index[:6]:
        print(f"    {c:<18} {it(m_vic.params[c], 2, True)}")

    # ── 3. la citta' che cambia ────────────────────────────────────────────
    print("\n3. LA CITTA' CHE CAMBIA — primi cinque anni contro ultimi cinque\n")
    def anomalie(anni_):
        st = []
        for a in anni_:
            g = strato(a)
            v = g[ii, jj]
            st.append(v - np.nanmedian(v))    # al netto di quanto era calda l'estate
        st = np.stack(st)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            return np.nanmedian(st, axis=0), np.isfinite(st).sum(axis=0)
    ap, npr = anomalie([a for a in anni if a in PRIMI])
    au, nul = anomalie([a for a in anni if a in ULTIMI])
    delta = pd.Series(au - ap, index=u.index)
    valido = (npr >= 3) & (nul >= 3) & np.isfinite(delta.values)
    sd_rob = 1.4826 * np.nanmedian(np.abs(delta[valido] - np.nanmedian(delta[valido])))
    soglia = max(3 * sd_rob, 1.0)
    cambiate = valido & (delta.abs() > soglia).values
    u["delta"] = delta
    u["cambiata"] = cambiate
    print(f"  celle con >= 3 estati in entrambe le finestre: {valido.sum():,}")
    print(f"  cambiamento tipico di una cella ferma (rumore): {it(sd_rob, 2)} °C")
    print(f"  soglia 'cambiata davvero': oltre {it(soglia, 2)} °C in piu' o in meno")
    print(f"  celle cambiate davvero: {cambiate.sum():,} "
          f"({pct(cambiate.mean())}) · scaldate {int((cambiate & (delta > 0)).sum()):,}"
          f" · raffreddate {int((cambiate & (delta < 0)).sum()):,}")
    r2c = (res[cambiate] ** 2).sum()
    r2s = (res[~cambiate] ** 2).mean()
    print(f"  portano il {pct(r2c / (res ** 2).sum())} dell'avanzo")
    print(f"  avanzo tipico: cambiate {it(res[cambiate].abs().median(), 2)} °C"
          f" · ferme {it(res[~cambiate].abs().median(), 2)} °C")
    eccesso = (r2c - cambiate.sum() * r2s) / ss_tot
    print(f"  se le cambiate avessero l'avanzo delle ferme, l'R2 salirebbe di "
          f"{it(100 * eccesso, 1)} punti")
    cc = np.corrcoef(res[cambiate], delta[cambiate])[0, 1]
    print(f"  fra le cambiate, avanzo e cambiamento: r = {cc:+.2f} "
          f"(negativo = il DBT 2020 mostra gia' il 'dopo')")

    # ── 4. i posti ─────────────────────────────────────────────────────────
    print("\n4. I POSTI — dove l'avanzo fa macchia\n")
    R = np.full(forma, np.nan)
    R[ii, jj] = res.values

    def somiglia_ai_vicini(r):
        G_ = np.full(forma, np.nan)
        G_[ii, jj] = r
        n = media_anello(G_, 0, 1)[ii, jj]
        ok = np.isfinite(n)
        return np.corrcoef(r[ok], n[ok])[0, 1]
    print(f"  quanto l'avanzo di una cella somiglia a quello delle 8 vicine: "
          f"r = {somiglia_ai_vicini(res.values):.2f} "
          f"(col vicinato nel modello: {somiglia_ai_vicini(m_vic.resid.values):.2f})")
    print("  => non e' sale e pepe: e' fatto a MACCHIE, cioe' a posti\n")
    Rs = media_anello(R, 0, 1)                   # 3x3 senza il centro...
    Rs = np.where(np.isfinite(R), (np.nan_to_num(Rs) * 8 + np.nan_to_num(R))
                  / 9, np.nan)                   # ...+ il centro
    from pyproj import Transformer
    tr = meta["transform"]
    ll = Transformer.from_crs(f"EPSG:{meta['epsg']}", "EPSG:4326", always_xy=True)
    idx = pd.Series(np.arange(len(u)), index=pd.MultiIndex.from_arrays([ii, jj]))
    macchie = []
    for segno in (+1, -1):
        lab, n = ndimage.label(segno * Rs > 1.5, structure=np.ones((3, 3)))
        for k in range(1, n + 1):
            rr, cc_ = np.where(lab == k)
            if len(rr) < 5:
                continue
            sel = idx.reindex(list(zip(rr, cc_))).dropna().astype(int).values
            v = u.iloc[sel]
            x = tr[2] + tr[0] * (cc_.mean() + .5)
            yy = tr[5] + tr[4] * (rr.mean() + .5)
            lon, lat = ll.transform(x, yy)
            macchie.append(dict(
                segno=segno, celle=len(sel), avanzo=v.residuo.mean(),
                peso=(v.residuo ** 2).sum() / (res ** 2).sum(),
                lat=lat, lon=lon, lst=v.lst.mean(), prev=v.previsto.mean(),
                ndvi=v.ndvi.mean(), lp=v.lambda_p.mean(), svf=v.svf.mean(),
                strada=v.frac_strada.mean(), verde=v.frac_verde.mean(),
                altro=v.frac_altro.mean(), senza=v.senza_edifici.mean(),
                h=v.h_media.mean(), delta=v.delta.mean(),
                camb=v.cambiata.mean()))
    M = pd.DataFrame(macchie).sort_values("peso", ascending=False)
    pd.set_option("display.width", 220)
    for segno, nome in ((+1, "PIU' CALDE del previsto"), (-1, "PIU' FREDDE del previsto")):
        t = M[M.segno == segno].head(10)
        print(f"  {nome}: {int((M.segno == segno).sum())} macchie · "
              f"portano il {pct(M.loc[M.segno == segno, 'peso'].sum())} dell'avanzo")
        print(t[["celle", "avanzo", "peso", "lat", "lon", "lst", "prev", "ndvi",
                 "lp", "svf", "strada", "verde", "altro", "senza", "h", "delta",
                 "camb"]].round(3).to_string(index=False))
        print()
    M.to_csv(ANALISI / "avanzo_macchie.csv", index=False)

    # ── 5. rette o curve? ──────────────────────────────────────────────────
    # Prima di chiamare "informazione mancante" il resto, un dubbio da
    # togliere: e se le variabili fossero giuste e fosse il modello a essere
    # troppo rigido (tutte rette)? Si prova un modello a CURVE (gradient
    # boosting) con le stesse variabili, e si confrontano i due FUORI
    # CAMPIONE, a blocchi da 2,5 km: un modello flessibile, lasciato giudicare
    # sulle stesse celle su cui ha imparato, vince sempre.
    print("5. RETTE O CURVE? — stesse variabili, modello flessibile\n")
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor
        from sklearn.linear_model import LinearRegression
        from sklearn.model_selection import GroupKFold
    except ImportError:
        # scikit-learn serve solo a questa prova: senza, il resto gira lo
        # stesso e le curve (circa 2 punti) restano dentro il "resto".
        print("  scikit-learn non c'e' (pip install scikit-learn): prova "
              "saltata, le curve restano nel 'resto'")
        guad_curve = 0.0
    else:
        gr = ((u.riga // 25).astype(str) + "_"
              + (u.colonna // 25).astype(str)).values

        def fuori(fabbrica, X):
            p = np.zeros(len(y))
            for a, b in GroupKFold(n_splits=10).split(X, y, gr):
                m = fabbrica().fit(X.iloc[a], y[a])
                p[b] = m.predict(X.iloc[b])
            return 1 - np.mean((y - p) ** 2) / np.var(y)

        curva = lambda: HistGradientBoostingRegressor(
            max_iter=400, learning_rate=0.05, max_leaf_nodes=31,
            min_samples_leaf=40, l2_regularization=1.0, random_state=0)
        XV = pd.concat([Z, Vz], axis=1)
        r_retta = fuori(LinearRegression, Z)
        r_curva = fuori(curva, Z)
        r_retta_v = fuori(LinearRegression, XV)
        r_curva_v = fuori(curva, XV)
        print(f"  fuori campione: rette {r_retta:.4f} · curve {r_curva:.4f} "
              f"({it(100 * (r_curva - r_retta), 1, True)} punti)")
        print(f"  con il vicinato: rette {r_retta_v:.4f} · curve {r_curva_v:.4f} "
              f"({it(100 * (r_curva_v - r_retta_v), 1, True)} punti)")
        guad_curve = max(r_curva_v - r_retta_v, 0.0)

    # la citta' che cambia, rifatta sui residui del modello COL vicinato:
    # cosi' i pezzi non si contano due volte
    rv = m_vic.resid.values
    eccesso = ((rv[cambiate] ** 2).sum()
               - cambiate.sum() * (rv[~cambiate] ** 2).mean()) / ss_tot
    print(f"\n  citta' che cambia sui residui col vicinato: "
          f"{it(100 * eccesso, 1)} punti")

    # ── il conto ───────────────────────────────────────────────────────────
    print("\n" + "=" * 78)
    print("IL CONTO, in punti su 100 della varianza fra celle\n")
    resto = (1 - r2) - quota_rumore - guad_vic - guad_curve - eccesso
    for eti, v in (("spiegato dal modello", r2),
                   ("vicinato (fino a 500 m)", guad_vic),
                   ("  di cui le 8 celle attorno", guad_100),
                   ("rumore delle estati", quota_rumore),
                   ("citta' che cambia", eccesso),
                   ("curve invece di rette", guad_curve),
                   ("resto: quello che il modello non misura", resto)):
        print(f"  {eti:<42} {it(100 * v, 1):>6}")


if __name__ == "__main__":
    main()
