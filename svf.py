"""
svf.py — Sky View Factor dagli edifici, senza fonti nuove.

E' il passo B1.3, e la variabile chiave dell'intero disegno: l'attesa e' che
lo SVF abbia segno POSITIVO sulla LST diurna (piu' cielo aperto, piu'
radiazione in ingresso sulla superficie) e NEGATIVO sull'UHI notturna (il
canyon non riesce a irraggiare verso il cielo e resta caldo). L'inversione di
segno fra i due lati non e' un dettaglio: e' il risultato.

COS'E'. Lo Sky View Factor e' la frazione di volta celeste visibile da un
punto. Vale 1 in mezzo a un campo, 0 in fondo a un pozzo. Non e' una
metafora: e' un rapporto di angoli solidi, e si calcola.

COME SI CALCOLA QUI. Non serve nessun dato che non ci sia gia'.

  1. Si rasterizza il costruito: una griglia fine in cui ogni pixel porta
     l'altezza dell'edificio che ci sta sopra, e zero dove non c'e' niente.
     E' un modello di superficie, costruito da impronte + altezze.

  2. Da ogni pixel di SUOLO si guarda l'orizzonte in N direzioni. Lungo ogni
     raggio si cerca l'angolo di elevazione massimo: e' il tetto piu' alto
     rispetto alla distanza, cioe' quanto in alto bisogna alzare lo sguardo
     prima di vedere cielo.

  3. Si combina:  SVF = 1 - (1/N) * somma di sin^2(beta_i)

     Il seno al quadrato non e' una scelta estetica. La frazione di volta
     celeste nascosta da un ostacolo che si alza fino all'angolo beta, in un
     settore azimutale, vale sin^2(beta). Sommando i settori e togliendo da
     1 resta il cielo. La formula e' di Watson & Johnson (1987), che
     formalizzano l'approssimazione di Steyn (1980); SAGA la usa in questa
     forma, UMEP nella variante di Lindberg & Grimmond (2010). Vedere
     nota_svf_sin2.md per la derivazione e le fonti verificate.

TRE SCELTE, dichiarate:

  - SOLO I PIXEL DI SUOLO. Lo SVF sul tetto di un palazzo non interessa: la
    LST di quel pixel la fa il tetto, non il canyon. Si calcola dove
    l'altezza e' zero, e si media per cella. Le celle costruite quasi al 100%
    hanno pochi pixel di suolo, e va saputo: lo script riporta quanti sono.

  - TERRENO PIATTO. Si assume che il piano campagna sia orizzontale. Su
    Milano e' vero entro qualche metro su distanze di 100-150 m (l'audit del
    DBT ha misurato il piano campagna: p05 109 m, p95 136 m su TUTTA la
    citta', cioe' meno di 30 m su 18 km). Su una citta' collinare questa
    riga andrebbe riscritta.

  - RAGGIO MASSIMO 150 m. Oltre, un edificio deve essere altissimo per
    contare: a 150 m un palazzo di 20 m sta a 7.6 gradi, e sin^2 di 7.6
    gradi vale 0.017. Il parametro e' esposto e la sensibilita' si misura
    con --sensibilita invece di essere assunta.

USO
    python svf.py "percorso/UN_VOL.shp"
    python svf.py "percorso/UN_VOL.shp" --risoluzione 2 --direzioni 32
    python svf.py "percorso/UN_VOL.shp" --sensibilita     # prova i parametri
    python svf.py --autotest                              # solo i casi noti

Serve geopandas e rasterio. Legge storico/griglia.json. Nessuna rete.
"""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

DENTRO = Path("storico")
FUORI = Path("analisi")
EPSG = 32632
PORZIONE = "01"
H_MINIMA = 1.0

# I valori predefiniti sono quelli del file che usano B1 e la piattaforma
# (analisi/svf_100m.csv.gz: 2 m e 32 direzioni), trovati il 29 settembre
# rifacendo il conto. Prima qui c'erano 4 m e 16 direzioni, e lanciare lo
# script senza opzioni dava uno SVF diverso da quello in uso. Da adesso
# ogni giro scrive i suoi parametri in analisi/svf_100m.json.
RISOLUZIONE = 2.0        # m per pixel del modello di superficie
DIREZIONI = 32           # azimut equispaziati
RAGGIO = 150.0           # m: distanza massima di ricerca dell'orizzonte


# ============================================================ il cuore: SVF
def svf_da_dsm(dsm: np.ndarray, res: float, direzioni: int = DIREZIONI,
               raggio: float = RAGGIO) -> np.ndarray:
    """SVF per ogni pixel, con l'osservatore a quota del suolo (0).

    Il conto e' vettorizzato sull'intera mappa: invece di lanciare un raggio
    per pixel (centinaia di milioni di cicli), per ogni coppia (direzione,
    distanza) si TRASLA tutta la matrice e si confronta. Il risultato e'
    identico e ci mette secondi invece di ore.
    """
    ny, nx = dsm.shape
    passi = max(int(round(raggio / res)), 1)
    azimut = np.linspace(0, 2 * np.pi, direzioni, endpoint=False)

    # Si accumula direzione per direzione invece di tenerne 16 in memoria.
    # Su Milano a 4 m la mappa e' ~20 milioni di pixel: sedici copie sarebbero
    # 1.2 GB, due sono 160 MB. Il risultato e' identico — la media sulle
    # direzioni si puo' fare a pezzi.
    nascosto = np.zeros((ny, nx), dtype="float32")
    tan_max = np.empty((ny, nx), dtype="float32")

    for a in azimut:
        tan_max.fill(0.0)                 # 0 = orizzonte libero
        dx_u, dy_u = np.sin(a), np.cos(a)
        for k in range(1, passi + 1):
            d = k * res
            dx = int(round(dx_u * k))
            dy = int(round(dy_u * k))
            if dx == 0 and dy == 0:
                continue
            # vista traslata: il pixel (r,c) guarda il pixel (r-dy, c+dx).
            # Le fette evitano di allocare copie dell'intera matrice.
            r0, r1 = max(0, dy), min(ny, ny + dy)
            c0, c1 = max(0, -dx), min(nx, nx - dx)
            if r0 >= r1 or c0 >= c1:
                continue
            vicino = dsm[r0 - dy:r1 - dy, c0 + dx:c1 + dx]
            np.maximum(tan_max[r0:r1, c0:c1], vicino / d,
                       out=tan_max[r0:r1, c0:c1])
        # beta = arctan(t); sin^2(beta) = t^2 / (1 + t^2), senza chiamare
        # arcotangente e seno su venti milioni di valori.
        t2 = tan_max * tan_max
        nascosto += t2 / (1.0 + t2)

    nascosto /= direzioni
    return (1.0 - nascosto).astype("float32")


# ====================================================== verifica su casi noti
def autotest() -> None:
    """Tre geometrie con la risposta nota in forma chiusa.

    Un calcolo di SVF senza questo controllo e' un numero che nessuno puo'
    contestare perche' nessuno sa cosa dovrebbe venire. Con questo, si sa.
    """
    print("\nAUTOTEST — geometrie con risposta analitica\n")
    res = 0.5
    ok = True

    # (1) piano libero: nessun edificio, SVF = 1 ovunque
    v = svf_da_dsm(np.zeros((60, 60), "float32"), res)
    print(f"  campo aperto            atteso 1.000   ottenuto {v.mean():.3f}")
    ok &= abs(v.mean() - 1) < 1e-6

    # (2) canyon infinito, H/W noto. Formula esatta per il centro strada:
    #     SVF = cos(beta), con tan(beta) = 2H/W  (Oke 1987)
    #     Il canyon si simula con due pareti lunghe e un corridoio in mezzo.
    for H, W in ((10, 20), (20, 20), (30, 20), (10, 40)):
        larghezza_px = int(W / res)
        muro_px = int(40 / res)
        n = larghezza_px + 2 * muro_px
        dsm = np.zeros((300, n), "float32")
        dsm[:, :muro_px] = H
        dsm[:, muro_px + larghezza_px:] = H
        v = svf_da_dsm(dsm, res, direzioni=64, raggio=120)
        centro = v[120:180, muro_px + larghezza_px // 2]
        atteso = np.cos(np.arctan(2 * H / W))
        got = float(centro.mean())
        buono = abs(got - atteso) < 0.05
        ok &= buono
        print(f"  canyon H={H:>2} W={W:>2} (H/W={H/W:.2f})   "
              f"atteso {atteso:.3f}   ottenuto {got:.3f}   "
              f"{'ok' if buono else 'FUORI TOLLERANZA'}")

    # (3) pozzo quadrato: dentro un cortile chiuso lo SVF deve crollare
    dsm = np.full((200, 200), 20.0, "float32")
    dsm[90:110, 90:110] = 0
    v = svf_da_dsm(dsm, res, direzioni=64, raggio=100)
    print(f"  cortile 10x10 m, muri 20 m   SVF al centro "
          f"{v[100, 100]:.3f}   (deve essere « 1)")
    ok &= v[100, 100] < 0.2

    print(f"\n  {'TUTTI I CASI PASSANO' if ok else 'QUALCOSA NON TORNA'}")
    if not ok:
        raise SystemExit(1)


# ================================================== dal DBT al raster e via
def carica_volumi(percorso: Path) -> gpd.GeoDataFrame:
    uv = gpd.read_file(percorso)
    uv = uv[uv.UN_VOL_POR.astype("string") == PORZIONE].copy()
    uv["geometry"] = shapely.force_2d(uv.geometry.values)
    uv = uv.to_crs(EPSG)
    uv = uv[~uv.CEDIUV.astype("string").str.startswith("EDI_MIN")]
    uv = uv[uv.UN_VOL_AV >= H_MINIMA]
    return uv.reset_index(drop=True)


def costruisci_dsm(uv: gpd.GeoDataFrame, meta: dict, res: float):
    """Rasterizza le altezze su una griglia fine ALLINEATA a quella da 100 m.

    L'allineamento non e' pedanteria: se il pixel fine non e' un sottomultiplo
    esatto della cella, l'aggregazione finale mescola pezzi di celle vicine e
    la morfologia finisce mezzo passo fuori posto rispetto alla LST.
    """
    from rasterio.features import rasterize
    from rasterio.transform import Affine

    tr = meta["transform"]
    passo = tr[0]
    if abs(passo / res - round(passo / res)) > 1e-9:
        raise SystemExit(f"la risoluzione {res} m non divide la cella "
                         f"{passo} m: scegline una che lo faccia (2, 4, 5...)")
    fattore = int(round(passo / res))

    minx, miny, maxx, maxy = uv.total_bounds
    # si estende di un raggio, altrimenti gli edifici di bordo non fanno
    # ombra sui pixel appena fuori e lo SVF li' esce troppo alto
    margine = RAGGIO + passo
    j0 = int(np.floor((minx - margine - tr[2]) / passo))
    j1 = int(np.ceil((maxx + margine - tr[2]) / passo))
    i0 = int(np.floor((tr[5] - (maxy + margine)) / passo))
    i1 = int(np.ceil((tr[5] - (miny - margine)) / passo))

    ox = tr[2] + j0 * passo
    oy = tr[5] - i0 * passo
    ncol = (j1 - j0) * fattore
    nrig = (i1 - i0) * fattore
    trasf = Affine(res, 0, ox, 0, -res, oy)

    print(f"  griglia fine: {nrig} x {ncol} px a {res} m "
          f"({nrig * ncol / 1e6:.1f} milioni) · {fattore} px per lato di cella")
    dsm = rasterize(
        ((g, h) for g, h in zip(uv.geometry.values, uv.UN_VOL_AV.values)),
        out_shape=(nrig, ncol), transform=trasf, fill=0.0,
        merge_alg=__import__("rasterio").enums.MergeAlg.replace,
        dtype="float32", all_touched=False)
    coperto = (dsm > 0).mean()
    print(f"  pixel costruiti: {coperto:.1%} · altezza massima "
          f"{dsm.max():.1f} m")
    return dsm, (i0, j0, fattore)


def aggrega(svf: np.ndarray, dsm: np.ndarray, ancora, meta) -> pd.DataFrame:
    """Media dello SVF sui soli pixel di SUOLO, cella per cella."""
    i0, j0, f = ancora
    nrig, ncol = svf.shape
    suolo = dsm <= 0

    # blocchi f x f = una cella. reshape invece di un ciclo su 13.000 celle.
    ni, nj = nrig // f, ncol // f
    s = svf[:ni * f, :nj * f].reshape(ni, f, nj, f)
    m = suolo[:ni * f, :nj * f].reshape(ni, f, nj, f)
    n_suolo = m.sum(axis=(1, 3))
    somma = np.where(m, s, 0).sum(axis=(1, 3))
    with np.errstate(invalid="ignore"):
        media = np.where(n_suolo > 0, somma / n_suolo, np.nan)

    # anche lo SVF su TUTTI i pixel, tetti compresi: serve a far vedere
    # perche' la scelta "solo suolo" conta, non a essere usato nel modello
    tutti = s.mean(axis=(1, 3))

    ii, jj = np.meshgrid(np.arange(ni) + i0, np.arange(nj) + j0, indexing="ij")
    d = pd.DataFrame({
        "riga": ii.ravel(), "colonna": jj.ravel(),
        "svf": media.ravel(), "svf_tutto": tutti.ravel(),
        "px_suolo": n_suolo.ravel(), "px_cella": f * f,
    })
    d["quota_suolo"] = d.px_suolo / d.px_cella
    d = d.dropna(subset=["svf"])
    # coordinate del centro cella: servono a chi disegna, non al join —
    # la chiave della cella resta (riga, colonna)
    tr = meta["transform"]
    d["x"] = tr[2] + tr[0] * (d.colonna + .5)
    d["y"] = tr[5] + tr[4] * (d.riga + .5)
    return d


def celle_poligoni(d: pd.DataFrame, meta: dict) -> "gpd.GeoDataFrame":
    """Le stesse celle come quadrati, per QGIS.

    Il CSV compresso non si apre col provider 'testo delimitato' di QGIS
    (non decomprime i .gz), quindi ogni prodotto per cella esce anche in
    GeoPackage: un file solo, con geometria e sistema di riferimento dentro,
    che si apre trascinandolo nella finestra.
    """
    tr = meta["transform"]
    passo = tr[0]
    x0 = tr[2] + tr[0] * d.colonna.values
    y0 = tr[5] + tr[4] * d.riga.values
    return gpd.GeoDataFrame(
        d.reset_index(drop=True),
        geometry=shapely.box(x0, y0 - passo, x0 + passo, y0), crs=EPSG)


def controlla(d: pd.DataFrame) -> None:
    """Lo SVF deve scendere quando il costruito sale. Se non lo fa, e'
    sbagliato — e questo si vede senza aspettare il modello."""
    m = FUORI / "morfologia_100m.csv.gz"
    if not m.exists():
        print(f"\n  (salto il controllo: manca {m})")
        return
    mm = pd.read_csv(m).drop(columns=["x", "y"], errors="ignore")
    j = d.merge(mm, on=["riga", "colonna"], how="inner")
    print("\n\n3b. CONTROLLO — lo SVF si comporta come deve?\n")
    print(f"  {'contro':<24} {'r':>8}")
    for c in ("h_volumetrica", "lambda_p", "rapporto_facciate", "h_max",
              "h_media"):
        print(f"  {c:<24} {j[['svf', c]].corr().iloc[0, 1]:>+8.3f}")
    print("\n  devono essere tutte NEGATIVE: piu' costruito, meno cielo.")
    print("  La piu' forte deve essere con la densita' volumetrica, che e'")
    print("  la grandezza fisicamente piu' vicina a 'quanto e' chiuso'.\n")
    j["dec"] = pd.qcut(j.lambda_p, 10, labels=False)
    g = j.groupby("dec")
    print(f"  {'decile di lambda_p':<20} {'lambda_p':>9} {'h_media':>9} "
          f"{'SVF':>8}")
    for k, s in g:
        print(f"  {k:<20} {s.lambda_p.median():>9.3f} "
              f"{s.h_media.median():>9.1f} {s.svf.median():>8.3f}")
    mono = g.svf.median().is_monotonic_decreasing
    print(f"\n  monotono decrescente: {'SI' if mono else 'NO — da guardare'}")

    # --- verifica incrociata fra due pipeline indipendenti -----------------
    # `quota_suolo` viene contata sui PIXEL del raster fine; `lambda_p` viene
    # dall'overlay VETTORIALE di morfologia.py, con i poligoni tagliati sul
    # bordo cella. Misurano la stessa cosa (1 - quota_suolo = lambda_p) per
    # due strade che non si parlano: una discreta, una geometrica esatta.
    # Se l'allineamento della griglia fine fosse sbagliato — il pixel non
    # sottomultiplo della cella, l'origine spostata di mezzo passo — qui
    # comparirebbe uno scarto sistematico invece di puro arrotondamento.
    j["lp_da_raster"] = 1.0 - j.quota_suolo
    dif = j.lp_da_raster - j.lambda_p
    rr = j[["lambda_p", "lp_da_raster"]].corr().iloc[0, 1]
    print("\n\n3c. VERIFICA INCROCIATA — raster contro vettoriale\n")
    print(f"  lambda_p (overlay vettoriale)  mediana "
          f"{j.lambda_p.median():.4f}")
    print(f"  1 - quota_suolo (raster)       mediana "
          f"{j.lp_da_raster.median():.4f}")
    print(f"  differenza: mediana {dif.median():+.4f} · "
          f"p05 {dif.quantile(.05):+.4f} · p95 {dif.quantile(.95):+.4f}")
    print(f"  correlazione {rr:.5f}")
    # tolleranza: l'errore di discretizzazione atteso e' dell'ordine di
    # (perimetro x mezzo pixel) / area della cella, cioe' qualche millesimo.
    # Un bias di mediana sopra il centesimo non e' arrotondamento.
    ok = abs(dif.median()) < 0.01 and rr > 0.99
    print(f"\n  {'coerenti: le due pipeline concordano' if ok else 'SCARTO ANOMALO: controllare allineamento e risoluzione'}")


def sensibilita(uv, meta) -> None:
    print("\n\nSENSIBILITA' AI PARAMETRI\n")
    print("  Si rifa' il conto su una finestra di 2 km attorno al centro,")
    print("  cambiando un parametro alla volta. Se lo SVF si muove piu' di")
    print("  qualche centesimo, il parametro va dichiarato nel metodo.\n")
    cx = (uv.total_bounds[0] + uv.total_bounds[2]) / 2
    cy = (uv.total_bounds[1] + uv.total_bounds[3]) / 2
    finestra = uv.cx[cx - 1000:cx + 1000, cy - 1000:cy + 1000]
    print(f"  {'risoluzione':>12} {'direzioni':>10} {'raggio':>8} "
          f"{'SVF medio':>11} {'secondi':>9}")
    base = None
    # le risoluzioni devono dividere la cella da 100 m: 10, 5, 4, 2
    for res, dirz, rag in ((10, 16, 150), (5, 16, 150), (4, 16, 150),
                           (2, 16, 150),
                           (4, 8, 150), (4, 32, 150),
                           (4, 16, 75), (4, 16, 300)):
        t = time.time()
        dsm, _ = costruisci_dsm_silenzioso(finestra, meta, res)
        v = svf_da_dsm(dsm, res, dirz, rag)
        m = float(v[dsm <= 0].mean())
        if base is None:
            base = m
        print(f"  {res:>12} {dirz:>10} {rag:>8} {m:>11.3f} "
              f"{time.time() - t:>9.1f}")


def costruisci_dsm_silenzioso(uv, meta, res):
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        return costruisci_dsm(uv, meta, res)


def main(percorso: str, res: float, direzioni: int, raggio: float,
         fai_sensibilita: bool) -> None:
    gr = DENTRO / "griglia.json"
    if not gr.exists():
        raise SystemExit(f"manca {gr}: lancia dalla cartella del progetto.")
    meta = json.loads(gr.read_text())

    autotest()

    print("\n\n1. IL MODELLO DI SUPERFICIE\n")
    t = time.time()
    uv = carica_volumi(Path(percorso))
    print(f"  {len(uv):,} volumi (POR 01, senza EDI_MIN, altezza >= "
          f"{H_MINIMA} m)")
    dsm, ancora = costruisci_dsm(uv, meta, res)
    print(f"    [{time.time() - t:.1f}s]")

    if fai_sensibilita:
        sensibilita(uv, meta)
        return

    print(f"\n\n2. SKY VIEW FACTOR\n")
    print(f"  {direzioni} direzioni · raggio {raggio:.0f} m · "
          f"{int(raggio / res)} passi per direzione")
    t = time.time()
    v = svf_da_dsm(dsm, res, direzioni, raggio)
    print(f"    [{time.time() - t:.1f}s]")
    suolo = dsm <= 0
    print(f"  SVF sui pixel di suolo, su TUTTA la finestra: mediana "
          f"{np.median(v[suolo]):.3f}")
    print("  (vale 1 quasi ovunque perche' la finestra include la campagna")
    print("   attorno al comune: la mediana qui non dice niente sulla citta'.")
    print("   I numeri che contano sono per cella, qui sotto.)")
    print("\n  Nota sui pixel di TETTO: in questo modello l'osservatore sta")
    print("  sempre a quota suolo, quindi su un tetto il conto e' privo di")
    print("  significato — l'edificio stesso gli sta davanti. Non si usano:")
    print("  lo SVF di cella e' la media sui SOLI pixel di suolo.")

    print("\n\n3. AGGREGAZIONE ALLA CELLA\n")
    d = aggrega(v, dsm, ancora, meta)
    print(f"  celle con almeno un pixel di suolo: {len(d):,}")
    costruite = d[d.quota_suolo < 0.995]
    print(f"  di cui con del costruito dentro: {len(costruite):,}\n")
    print(f"  {'indicatore':<22} {'p05':>9} {'mediana':>9} {'p95':>9}")
    for c in ("svf", "svf_tutto", "quota_suolo"):
        s = costruite[c]
        print(f"  {c:<22} {s.quantile(.05):>9.3f} {s.median():>9.3f} "
              f"{s.quantile(.95):>9.3f}")
    print("  (sulle sole celle con del costruito: sulle altre lo SVF vale 1")
    print("   per costruzione e schiaccerebbe ogni statistica)")

    controlla(d)

    FUORI.mkdir(exist_ok=True)
    fuori = FUORI / "svf_100m.csv.gz"
    d.round(4).to_csv(fuori, index=False, compression="gzip")
    print(f"\n\n4. SCRITTO\n\n  {fuori} · {len(d):,} celle "
          f"({fuori.stat().st_size / 1e6:.1f} MB)   (per pandas)")
    gpkg = FUORI / "svf_100m.gpkg"
    celle_poligoni(d.round(4), meta).to_file(gpkg, driver="GPKG",
                                             layer="celle")
    print(f"  {gpkg} · le stesse celle come quadrati "
          f"({gpkg.stat().st_size / 1e6:.1f} MB)   (per QGIS: trascinalo "
          f"dentro)")
    # I parametri accanto al risultato: senza, fra un mese nessuno sa piu'
    # con che ricetta e' stato fatto il file (e' successo: debito A4).
    import datetime as dt
    par = FUORI / "svf_100m.json"
    par.write_text(json.dumps({
        "script": "svf.py",
        "calcolato": dt.datetime.now().isoformat(timespec="seconds"),
        "risoluzione_m": res, "direzioni": direzioni, "raggio_m": raggio,
        "volumi": {"file": Path(percorso).name, "porzione": PORZIONE,
                   "altezza_minima_m": H_MINIMA, "esclusi": "EDI_MIN"},
        "osservatori": "solo pixel di suolo, a quota zero",
        "terreno": "piatto",
    }, indent=2, ensure_ascii=False))
    print(f"  {par} · i parametri di questo giro")
    print("\n  si unisce alla morfologia e alla risposta su (riga, colonna).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Sky View Factor dagli edifici.")
    ap.add_argument("percorso", nargs="?", help="UN_VOL.shp del DBT")
    ap.add_argument("--risoluzione", type=float, default=RISOLUZIONE)
    ap.add_argument("--direzioni", type=int, default=DIREZIONI)
    ap.add_argument("--raggio", type=float, default=RAGGIO)
    ap.add_argument("--sensibilita", action="store_true",
                    help="prova i parametri su una finestra e confronta")
    ap.add_argument("--autotest", action="store_true",
                    help="solo i casi con risposta nota, senza dati")
    a = ap.parse_args()
    if a.autotest:
        autotest()
    elif not a.percorso:
        ap.error("serve il percorso di UN_VOL.shp (o --autotest)")
    else:
        main(a.percorso, a.risoluzione, a.direzioni, a.raggio, a.sensibilita)
