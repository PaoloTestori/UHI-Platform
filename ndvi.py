"""
ndvi.py — la vegetazione, per separare la geometria dalla superficie.

PERCHE' ESISTE QUESTO FILE. Il ramo B1 ha misurato solo GEOMETRIA: quanto e'
costruito (lambda_p), quanto e' alto, quanto cielo si vede (SVF). Ma la
temperatura di superficie la fanno DUE cose:

    com'e' fatto lo spazio   (geometria: ombre, canyon, massa)
    di cosa e' fatta la superficie   (asfalto? prato? acqua?)

Senza la seconda, la prima si prende meriti che non sono suoi. Il caso
concreto e' gia' emerso tre volte: nel terzile a copertura bassa finiscono
insieme i parchi (freschi, tanto cielo) e i piazzali industriali (caldissimi,
tanto cielo). Stessa geometria, superficie opposta. Finche' non si distingue,
il coefficiente dello SVF e' un miscuglio dei due.

L'NDVI e' l'indice piu' semplice che separi le due cose, e il piu' usato in
letteratura UHI — quindi anche il piu' facile da difendere:

    NDVI = (NIR - Rosso) / (NIR + Rosso)

Funziona perche' la clorofilla assorbe il rosso (fotosintesi) e la struttura
interna della foglia riflette moltissimo l'infrarosso vicino. Una superficie
viva ha quindi i due valori molto diversi; asfalto, cemento e terra nuda li
hanno simili. Valori tipici: acqua sotto zero, asfalto e cemento 0.0-0.15,
erba secca 0.2-0.3, prato e chiome 0.5-0.9.

TRE SCELTE, tutte fatte per potersi UNIRE alla risposta senza attriti.

1. LE STESSE IDENTICHE SCENE della LST. Stessa ricerca, stesse esclusioni
   (p194/r29 che vede solo l'anello sud; L7 dal 2019 per la deriva d'orbita),
   stessa maschera QA_PIXEL, stessa era omogenea 2013-2026, stessa mediana
   estiva. Non e' pedanteria: se l'NDVI venisse da un altro insieme di giorni
   starebbe misurando un'altra estate, e il controllo statistico sarebbe
   sporco proprio dove serve pulito.

2. NDVI PRIMA, MEDIA DOPO. L'NDVI e' un RAPPORTO, e la media di rapporti non
   e' il rapporto delle medie. Una cella meta' asfalto e meta' chiome, se si
   mediano prima le riflettanze, restituisce l'NDVI di una superficie
   intermedia che non esiste. Quindi: si carica alla risoluzione nativa di
   30 m, si calcola l'NDVI pixel per pixel, e SOLO ALLA FINE si porta sulla
   griglia da 100 m mediando (Resampling.average).
   E' anche il motivo per cui 30 e 100 non si incastrano (100/30 = 3.33) e
   serve una riproiezione vera invece di un semplice raggruppamento.

3. SI TIENE LA MEDIANA, NON LA MEDIA, sul tempo. Come per la LST: e' robusta
   ai residui di nuvola che la maschera QA non prende.

RETE: resumabile per anno, stato in storico/ndvi/fatti.txt. Se cade la
connessione si rilancia e riprende dall'anno interrotto.

USO
    python ndvi.py                 # tutti gli anni dell'era omogenea
    python ndvi.py --da 2013 --a 2026
    python ndvi.py --autotest      # solo i controlli, senza rete

Serve lo stesso ambiente della pipeline (odc.stac, rioxarray) piu' i moduli
del progetto: config, geometry, data_access.
"""
from __future__ import annotations
import argparse
import json
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

DENTRO = Path("storico")
FUORI = Path("analisi")
CACHE = DENTRO / "ndvi"
FATTI = CACHE / "fatti.txt"

CITTA = "Milano, Italy"
RES_NATIVA = 30           # risoluzione ottica di Landsat
ERA_DA, ERA_A = 2013, 2026
MESI = (6, 7, 8)
SENSORI = ("landsat-4", "landsat-5", "landsat-7", "landsat-8", "landsat-9")
L7_DERIVA_DA = 2019
MIN_ANNI = 8              # come per la risposta: celle viste in almeno 8 estati

# Scala e offset della RIFLETTANZA di superficie in Landsat Collection 2
# Level-2. Sono diversi da quelli della temperatura (st_scale/st_offset in
# config.py) e valgono uguali su tutti i sensori della Collection 2.
SR_SCALA, SR_OFFSET = 0.0000275, -0.2
# riflettanze fisicamente impossibili: fuori da qui il pixel e' rotto
SR_MIN, SR_MAX = -0.2, 1.6

# Nomi delle bande sul catalogo Planetary Computer. A differenza della banda
# termica (lwir11 / lwir), qui i nomi coincidono su tutti i sensori — ma si
# VERIFICA sugli asset invece di darlo per scontato, stessa disciplina di
# lst.py: se un giorno cambia la nomenclatura, qui si rompe rumorosamente.
BANDA_ROSSO, BANDA_NIR = "red", "nir08"


# ============================================================ il conto puro
def ndvi_da_dn(dn_rosso: np.ndarray, dn_nir: np.ndarray) -> np.ndarray:
    """Da numeri digitali C2L2 a NDVI, con i pixel impossibili messi a NaN."""
    # DN = 0 e' il valore di riempimento della Collection 2, non una
    # riflettanza nulla: va tolto qui, non solo a monte, cosi' la funzione e'
    # sicura anche presa da sola.
    vuoto = (dn_rosso <= 0) | (dn_nir <= 0)
    rosso = dn_rosso * SR_SCALA + SR_OFFSET
    nir = dn_nir * SR_SCALA + SR_OFFSET
    fuori = (vuoto | (rosso < SR_MIN) | (rosso > SR_MAX) |
             (nir < SR_MIN) | (nir > SR_MAX))
    somma = nir + rosso
    with np.errstate(divide="ignore", invalid="ignore"):
        v = (nir - rosso) / somma
    # somma quasi nulla: il rapporto esplode senza significato
    v = np.where(np.abs(somma) < 1e-6, np.nan, v)
    v = np.where(fuori, np.nan, v)
    return np.clip(v, -1.0, 1.0).astype("float32")


def autotest() -> None:
    """Controlli con la risposta nota, senza toccare la rete."""
    print("\nAUTOTEST — NDVI su valori noti\n")
    ok = True

    def dn(r):                       # riflettanza -> numero digitale
        return (r - SR_OFFSET) / SR_SCALA

    casi = [
        ("vegetazione fitta", 0.03, 0.45, 0.85, 0.90),
        ("prato",             0.06, 0.28, 0.55, 0.70),
        ("asfalto",           0.10, 0.12, 0.00, 0.15),
        ("cemento chiaro",    0.25, 0.30, 0.05, 0.15),
        ("acqua",             0.04, 0.02, -0.60, 0.00),
    ]
    print(f"  {'superficie':<20} {'rosso':>7} {'NIR':>7} {'NDVI':>8}   atteso")
    for nome, r, n, lo, hi in casi:
        v = float(ndvi_da_dn(np.array([dn(r)]), np.array([dn(n)]))[0])
        buono = lo <= v <= hi
        ok &= buono
        print(f"  {nome:<20} {r:>7.2f} {n:>7.2f} {v:>8.3f}   "
              f"{lo:+.2f}..{hi:+.2f}  {'ok' if buono else 'FUORI'}")

    # il rapporto e' non lineare: mediare le riflettanze NON da' lo stesso
    # risultato che mediare gli NDVI. E' il motivo della scelta 2.
    r1, n1 = dn(0.03), dn(0.45)      # chioma
    r2, n2 = dn(0.10), dn(0.12)      # asfalto
    medie_prima = float(ndvi_da_dn(np.array([(r1 + r2) / 2]),
                                   np.array([(n1 + n2) / 2]))[0])
    ndvi_prima = float(np.mean(ndvi_da_dn(np.array([r1, r2]),
                                          np.array([n1, n2]))))
    print(f"\n  meta' chioma + meta' asfalto:")
    print(f"    NDVI delle riflettanze medie : {medie_prima:.3f}   (sbagliato)")
    print(f"    media degli NDVI             : {ndvi_prima:.3f}   (giusto)")
    print(f"    differenza                   : {abs(medie_prima - ndvi_prima):.3f}"
          f"  <- non trascurabile: ecco perche' NDVI prima, media dopo")
    ok &= abs(medie_prima - ndvi_prima) > 0.01

    # pixel rotti: riempimento (DN=0), valori assurdi, e un caso buono in
    # mezzo — perche' un filtro che scarta tutto passerebbe il test lo stesso
    v = ndvi_da_dn(np.array([0.0, 1e9, dn(0.06)]),
                   np.array([0.0, 1e9, dn(0.28)]))
    buono = np.isnan(v[0]) and np.isnan(v[1]) and np.isfinite(v[2])
    print(f"\n  riempimento e valori assurdi -> NaN, il pixel buono resta: "
          f"{'ok' if buono else 'NON gestiti'}")
    ok &= bool(buono)

    print(f"\n  {'TUTTI I CASI PASSANO' if ok else 'QUALCOSA NON TORNA'}")
    if not ok:
        raise SystemExit(1)


# ================================================== scarico e calcolo annuale
def banda(item, voluta: str) -> str:
    if voluta in item.assets:
        return voluta
    raise ValueError(f"{item.id}: manca la banda '{voluta}'. "
                     f"Asset disponibili: {sorted(item.assets)}")


def ndvi_scena(item, ls, geom, cfg):
    """NDVI di UNA scena, a 30 m, con la stessa maschera QA della LST."""
    import odc.stac

    b_r = banda(item, BANDA_ROSSO)
    b_n = banda(item, BANDA_NIR)
    ds = odc.stac.load(
        [item], bands=[b_r, b_n, cfg.qa_band],
        bbox=ls.bbox, crs=geom.epsg_utm, resolution=RES_NATIVA,
        groupby="solar_day", chunks={"x": 2048, "y": 2048},
        fail_on_error=False,
    )
    qa = ds[cfg.qa_band].astype("uint16")
    cattivo = (qa & cfg.qa_bad_bits) != 0          # nuvole, cirri, ombre
    r = ds[b_r].where(~cattivo).where(ds[b_r] > 0)  # DN=0 = fill
    n = ds[b_n].where(~cattivo).where(ds[b_n] > 0)
    v = ndvi_da_dn(r.values.squeeze(), n.values.squeeze())
    modello = ds[b_r].isel(time=0) if "time" in ds[b_r].dims else ds[b_r]
    return v, modello


def alla_griglia(v: np.ndarray, modello, meta: dict) -> np.ndarray:
    """Dai 30 m nativi alla griglia da 100 m dell'analisi, mediando.

    Non si puo' fare con un reshape a blocchi: 100 non e' multiplo di 30, le
    due griglie non si incastrano. Serve una riproiezione vera, con
    Resampling.average — che e' anche l'unica che conserva il valore medio
    invece di prendere il pixel piu' vicino.
    """
    import xarray as xr
    import rioxarray  # noqa: F401  (registra l'accessor .rio)
    from rasterio.enums import Resampling
    from rasterio.transform import Affine

    da = xr.DataArray(v, dims=("y", "x"),
                      coords={"y": modello.y.values, "x": modello.x.values})
    da = da.rio.write_crs(f"EPSG:{meta['epsg']}").rio.write_nodata(np.nan)
    tr = meta["transform"]
    fuori = da.rio.reproject(
        f"EPSG:{meta['epsg']}",
        shape=tuple(meta["forma"]),
        transform=Affine(tr[0], tr[1], tr[2], tr[3], tr[4], tr[5]),
        resampling=Resampling.average, nodata=np.nan)
    return fuori.values.astype("float32")


def anno_ndvi(anno, scene, ls, geom, cfg, meta):
    strati, usate, scarti = [], 0, []
    for it in scene:
        try:
            v, modello = ndvi_scena(it, ls, geom, cfg)
        except Exception as e:
            scarti.append(f"{it.id}: {type(e).__name__}")
            continue
        if not np.isfinite(v).any():
            scarti.append(f"{it.id}: tutta mascherata")
            continue
        strati.append(alla_griglia(v, modello, meta))
        usate += 1
    if not strati:
        return None, 0, scarti
    st = np.stack(strati)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(st, axis=0).astype("float32")
    cnt = np.isfinite(st).sum(axis=0).astype("int16")
    return (med, cnt), usate, scarti


# ================================================================= il montaggio
def combina(meta) -> pd.DataFrame:
    """Mediana sull'era degli NDVI annuali, e tabella per cella."""
    anni = sorted(int(p.stem) for p in CACHE.glob("*.npz"))
    if not anni:
        raise SystemExit(f"nessun anno in {CACHE}: lancia prima lo scarico.")
    strati, conteggi = [], []
    for a in anni:
        z = np.load(CACHE / f"{a}.npz")
        strati.append(z["ndvi"])
        conteggi.append(z["conteggio"] > 0)
    st = np.stack(strati)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(st, axis=0)
    n_anni = np.stack(conteggi).sum(axis=0)
    buono = np.isfinite(med) & (n_anni >= MIN_ANNI)

    print(f"\n  {len(anni)} estati ({anni[0]}-{anni[-1]}) · "
          f"celle con almeno {MIN_ANNI} estati: {int(buono.sum()):,}")
    tr = meta["transform"]
    ny, nx = med.shape
    jj, ii = np.meshgrid(np.arange(nx), np.arange(ny))
    d = pd.DataFrame({
        "riga": ii[buono], "colonna": jj[buono],
        "ndvi": med[buono], "anni_ndvi": n_anni[buono],
        "x": tr[2] + tr[0] * (jj[buono] + .5),
        "y": tr[5] + tr[4] * (ii[buono] + .5),
    })
    np.savez_compressed(DENTRO / "ndvi.npz", ndvi=med.astype("float32"),
                        anni=n_anni.astype("int16"))
    return d


def controlla(d: pd.DataFrame) -> None:
    """L'NDVI deve comportarsi come deve: verde dove c'e' verde."""
    print("\n\nCONTROLLO\n")
    print(f"  {'':<22} {'p05':>8} {'mediana':>9} {'p95':>8}")
    print(f"  {'ndvi':<22} {d.ndvi.quantile(.05):>8.3f} "
          f"{d.ndvi.median():>9.3f} {d.ndvi.quantile(.95):>8.3f}")
    m = FUORI / "morfologia_100m.csv.gz"
    if not m.exists():
        print(f"\n  (salto il confronto: manca {m})")
        return
    mm = pd.read_csv(m).drop(columns=["x", "y"], errors="ignore")
    j = d.merge(mm, on=["riga", "colonna"], how="inner")
    print(f"\n  celle con NDVI e morfologia: {len(j):,}")
    print(f"  {'contro':<24} {'r':>8}")
    for c in ("lambda_p", "h_volumetrica", "h_media"):
        if c in j:
            print(f"  {c:<24} {j[['ndvi', c]].corr().iloc[0, 1]:>+8.3f}")
    s = FUORI / "svf_100m.csv.gz"
    if s.exists():
        ss = pd.read_csv(s).drop(columns=["x", "y"], errors="ignore")
        j2 = j.merge(ss, on=["riga", "colonna"], how="inner")
        r = j2[["ndvi", "svf"]].corr().iloc[0, 1]
        print(f"  {'svf':<24} {r:>+8.3f}")
        print("\n  ATTESO: NDVI NEGATIVO con la copertura costruita (dove c'e'")
        print("  cemento non c'e' verde) e POSITIVO con lo SVF (il verde sta")
        print("  negli spazi aperti). Quest'ultima e' esattamente la ragione")
        print("  per cui serve come controllo: senza, il coefficiente dello")
        print("  SVF si porta dentro anche l'effetto del verde.")


def main(da: int, a: int) -> None:
    gr = DENTRO / "griglia.json"
    if not gr.exists():
        raise SystemExit(f"manca {gr}: lancia dalla cartella del progetto.")
    meta = json.loads(gr.read_text())
    autotest()

    from config import DEFAULT
    from geometry import resolve_city
    from data_access import search_landsat

    CACHE.mkdir(parents=True, exist_ok=True)
    print("\n\n1. LE SCENE — le stesse della LST\n")
    cfg = replace(DEFAULT, start_year=da, end_year=a,
                  platforms=SENSORI, summer_months=MESI)
    cfg = cfg.at_resolution(RES_NATIVA)
    geom = resolve_city(CITTA, cfg)
    ls = search_landsat(geom, cfg)

    def intero(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return -1

    per_anno: dict[int, list] = {}
    for it in ls.items:
        if (intero(it.properties.get("landsat:wrs_path")) == 194
                and intero(it.properties.get("landsat:wrs_row")) == 29):
            continue                                  # vede solo l'anello sud
        anno = pd.Timestamp(it.datetime).year
        sat = str(it.properties.get("platform", ""))
        if sat.endswith("7") and anno >= L7_DERIVA_DA:
            continue                                  # orbita derivata
        per_anno.setdefault(anno, []).append(it)
    tot = sum(len(v) for v in per_anno.values())
    print(f"  {geom.name} · {tot} scene su {len(per_anno)} estati · "
          f"{RES_NATIVA} m nativi -> griglia {meta['risoluzione_m']} m")

    fatti = (set(int(r) for r in FATTI.read_text().split())
             if FATTI.exists() else set())
    anni = [x for x in sorted(per_anno) if x not in fatti]
    print(f"  da fare: {len(anni)} · gia' in cassa: {len(fatti)}\n")

    print("\n2. SCARICO E CALCOLO (resumabile)\n")
    for anno in anni:
        scene = sorted(per_anno[anno], key=lambda it: it.datetime)
        esito, usate, scarti = anno_ndvi(anno, scene, ls, geom, cfg, meta)
        if esito is None:
            print(f"  {anno}: nessuna scena usabile")
        else:
            med, cnt = esito
            np.savez_compressed(CACHE / f"{anno}.npz", ndvi=med, conteggio=cnt)
            v = med[np.isfinite(med)]
            print(f"  {anno}: {usate}/{len(scene)} scene · "
                  f"NDVI mediano {np.median(v):.3f} · "
                  f"celle valide {v.size:,}")
        for s in scarti:
            print(f"      scartata {s}")
        with FATTI.open("a") as f:
            f.write(f"{anno}\n")

    print("\n\n3. MEDIANA SULL'ERA\n")
    d = combina(meta)
    controlla(d)

    FUORI.mkdir(exist_ok=True)
    fuori = FUORI / "ndvi_100m.csv.gz"
    d.round(4).to_csv(fuori, index=False, compression="gzip")
    print(f"\n\n4. SCRITTO\n\n  {fuori} · {len(d):,} celle   (per pandas)")
    try:
        import geopandas as gpd
        import shapely
        passo = meta["transform"][0]
        x0 = meta["transform"][2] + passo * d.colonna.values
        y0 = meta["transform"][5] - passo * d.riga.values
        g = gpd.GeoDataFrame(d.reset_index(drop=True),
                             geometry=shapely.box(x0, y0 - passo,
                                                  x0 + passo, y0),
                             crs=meta["epsg"])
        gp = FUORI / "ndvi_100m.gpkg"
        g.to_file(gp, driver="GPKG", layer="celle")
        print(f"  {gp} · le stesse celle come quadrati   (per QGIS)")
    except ImportError:
        print("  (geopandas assente: salto il GeoPackage)")
    print(f"  {DENTRO}/ndvi.npz · la griglia intera, per riusarla\n")
    print("  si unisce alla morfologia, allo SVF e alla risposta su "
          "(riga, colonna).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="NDVI estivo sulla griglia dell'analisi.")
    ap.add_argument("--da", type=int, default=ERA_DA)
    ap.add_argument("--a", type=int, default=ERA_A)
    ap.add_argument("--autotest", action="store_true",
                    help="solo i controlli con risposta nota, senza rete")
    args = ap.parse_args()
    if args.autotest:
        autotest()
    else:
        main(args.da, args.a)
