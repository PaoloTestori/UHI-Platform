"""
morfologia.py — dal DBT alle metriche morfologiche per cella da 100 m.

E' il passo B1.2: la variabile RISPOSTA esiste gia' (griglia_analisi.py), qui
si costruiscono le variabili ESPLICATIVE. Il risultato e' un CSV con una riga
per cella e una colonna per indicatore, che si innesta su griglia_100m.csv.gz
con un join su (riga, colonna).

TRE DECISIONI, e il perche' di ognuna.

1. L'UNITA' DI CALCOLO NON E' L'UNITA' VOLUMETRICA, E' L'EDIFICIO.
   Nel DBT un palazzo con torre e ala bassa e' due UN_VOL. Le metriche di
   FORMA (elongazione, convessita', muri condivisi) su un frammento non
   significano niente: due pezzi dello stesso edificio risulterebbero
   "adiacenti", e l'ala di un cortile risulterebbe "allungata" quando
   l'edificio e' un quadrato. Quindi si fondono i volumi per CEDIUV.
   L'ALTEZZA pero' e' dei volumi, non dell'edificio: si conserva come media
   pesata sull'impronta, piu' massimo e dispersione.
   Verificato sul dato: i volumi di uno stesso edificio NON si sovrappongono
   (somma delle aree = area dell'unione, rapporto 1.000), quindi pesare sulle
   aree e' lecito e non conta niente due volte.

2. SI ESCLUDONO EDI_MIN E LE ALTEZZE NON POSITIVE.
   `CEDIUV` punta a due classi: EDIFC (edifici, altezza mediana 15.3 m) e
   EDI_MIN (edifici minori — baracche, box auto, portinerie: altezza mediana
   2.8 m). Non e' una soglia numerica inventata, e' una distinzione che il
   dato dichiara. Un box da 2.8 m non fa canyon. Restano fuori anche le 286
   unita' con altezza <= 0, che sono un difetto vero.
   Chi vuole rifare i conti includendoli: --con-minori.

3. DUE STRADE DIVERSE PER DUE TIPI DI GRANDEZZA. E' il punto meno ovvio.
   - Le grandezze ESTENSIVE (area coperta, volume) si SPEZZANO sul confine
     di cella: un edificio a cavallo di due celle contribuisce a entrambe in
     proporzione. Si fa con un overlay geometrico, ed e' verificabile —
     la somma delle aree dei pezzi deve dare la somma originale.
   - Le grandezze INTENSIVE di forma (elongazione, convessita', muri
     condivisi) NON si spezzano: sono proprieta' di un oggetto intero, meta'
     di un'elongazione non esiste. Si attribuiscono alla cella in cui cade il
     centroide dell'edificio, e si mediano.
   Confondere le due cose e' l'errore silenzioso classico: nessun messaggio
   di errore, numeri plausibili, e una densita' costruita sbagliata del 10-20%
   sulle celle di bordo.

USO
    python morfologia.py "percorso/UN_VOL.shp"
    python morfologia.py "percorso/UN_VOL.shp" --con-minori

Serve geopandas e momepy. Legge storico/griglia.json. Nessuna rete.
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
import momepy

EPSG = 32632
DENTRO = Path("storico")
FUORI = Path("analisi")
PORZIONE = "01"          # volume chiuso: il corpo dell'edificio
# Altezza minima fisica. Non e' una soglia di comodo per togliere i bassi —
# quella l'ha gia' fatta l'esclusione di EDI_MIN — ma un filtro sui VALORI
# IMPOSSIBILI: nel DBT compaiono altezze di 0.001 m, che sono un segnaposto
# per "non rilevata", non edifici da un millimetro. Sono 13 casi su 33.526,
# ma bastano a produrre un form_factor di 751 contro una mediana di 5.9 —
# e un outlier cosi' fa saltare sia la classificazione in QGIS sia i
# coefficienti di una regressione.
H_MINIMA = 1.0


def cronometro(etichetta: str, t0: float) -> float:
    print(f"    [{time.time() - t0:.1f}s] {etichetta}")
    return time.time()


def media_pesata(v: np.ndarray, w: np.ndarray) -> float:
    w = np.where(np.isfinite(v), w, 0.0)
    return float(np.nansum(v * w) / np.sum(w)) if np.sum(w) > 0 else np.nan


# =========================================================== 1. preparazione
def prepara(percorso: Path, con_minori: bool) -> gpd.GeoDataFrame:
    print("\n1. PREPARAZIONE DEI VOLUMI\n")
    t = time.time()
    uv = gpd.read_file(percorso)
    print(f"  letti {len(uv):,} record")

    uv = uv[uv.UN_VOL_POR.astype("string") == PORZIONE].copy()
    print(f"  UN_VOL_POR == '{PORZIONE}' (volume chiuso): {len(uv):,}")

    # Le geometrie del DBT sono 3D Polygon: la terza coordinata non serve a
    # niente qui (l'altezza sta in UN_VOL_AV, non nella Z) e fa inciampare
    # alcune operazioni. Si appiattisce una volta sola, all'inizio.
    uv["geometry"] = shapely.force_2d(uv.geometry.values)
    uv = uv.to_crs(EPSG)

    uv["minore"] = uv.CEDIUV.astype("string").str.startswith("EDI_MIN")
    n_min = int(uv.minore.sum())
    if not con_minori:
        uv = uv[~uv.minore]
        print(f"  esclusi {n_min:,} volumi di EDI_MIN (edifici minori)")
    else:
        print(f"  TENUTI {n_min:,} volumi di EDI_MIN (--con-minori)")

    cattive = ~(uv.UN_VOL_AV >= H_MINIMA)
    if cattive.any():
        nulle = int((~(uv.UN_VOL_AV > 0)).sum())
        print(f"  esclusi {int(cattive.sum())} volumi con altezza < {H_MINIMA} m "
              f"(di cui {nulle} <= 0)")
        uv = uv[~cattive]

    uv = uv.reset_index(drop=True)
    uv["area_vol"] = uv.geometry.area
    print(f"\n  volumi in gioco: {len(uv):,} · impronta totale "
          f"{uv.area_vol.sum() / 1e6:.1f} km2")
    cronometro("preparazione", t)
    return uv


# ====================================================== 2. volumi -> edifici
def costruisci_edifici(uv: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    print("\n\n2. DA VOLUME A EDIFICIO\n")
    t = time.time()

    uv["_ah"] = uv.area_vol * uv.UN_VOL_AV
    g = uv.groupby("CEDIUV")
    att = pd.DataFrame({
        "n_volumi": g.size(),
        "area_vol": g.area_vol.sum(),
        # media pesata sull'impronta: e' il "punto 3" applicato gia' qui.
        # Una torre da 80 m su 200 m2 e un annesso da 4 m su 800 m2 non
        # possono valere uguale, e la media semplice direbbe 42 m.
        "h_media": g._ah.sum() / g.area_vol.sum(),
        "h_max": g.UN_VOL_AV.max(),
        "h_min": g.UN_VOL_AV.min(),
    })
    ed = uv.dissolve(by="CEDIUV")[["geometry"]].join(att).reset_index()

    # dissolve restituisce SEMPRE MultiPolygon, anche quando la parte e' una
    # sola. Alcune funzioni di momepy (courtyard_area) lavorano sull'anello
    # esterno e su un MultiPolygon danno risultati senza senso (aree di
    # cortile negative). Si riportano a Polygon quelli monoparte.
    gv = ed.geometry.values
    mono = shapely.get_num_geometries(gv) == 1
    ed.loc[mono, "geometry"] = shapely.get_geometry(gv[mono], 0)
    print(f"  {len(ed):,} edifici · di cui {int((~mono).sum()):,} in piu' "
          f"parti staccate ({(~mono).mean():.1%})")

    ed["area"] = ed.geometry.area
    ed["perimetro"] = ed.geometry.length
    ed["volume"] = ed.area * ed.h_media
    # controllo: se i volumi si sovrapponessero, questo rapporto sarebbe > 1
    r = (ed.area_vol / ed.area).median()
    print(f"  controllo somma volumi / area unione: {r:.3f} "
          f"({'ok, non si sovrappongono' if abs(r - 1) < .01 else 'ATTENZIONE'})")
    print(f"  altezza mediana {ed.h_media.median():.1f} m · "
          f"p95 {ed.h_media.quantile(.95):.1f} · max {ed.h_media.max():.1f}")
    cronometro("fusione", t)
    return ed


# =============================================== 3. le metriche per edificio
def metriche_edificio(ed: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    print("\n\n3. METRICHE PER EDIFICIO (momepy)\n")
    t = time.time()

    # form factor: superficie esterna / volume^(2/3). E' l'indicatore di
    # quanta pelle ha un edificio per unita' di volume — piu' e' alto, piu'
    # l'edificio scambia calore con l'esterno rispetto a quanto ne contiene.
    # E' la variabile piu' vicina alla fisica dell'UHI di tutto l'elenco.
    ed["form_factor"] = momepy.form_factor(ed, ed.h_media)

    # elongazione: 1 = quadrato, verso 0 = lungo e stretto. Distingue la
    # stecca dal blocco, e le stecche fanno canyon veri.
    ed["elongazione"] = momepy.elongation(ed)

    # convessita': area / area dell'inviluppo convesso. 1 = nessun rientro;
    # sotto 0.8 sono corti interne, cortili aperti, forme a C o a U.
    ed["convessita"] = momepy.convexity(ed)

    # orientamento: deviazione dell'asse principale dai punti cardinali,
    # 0-45 gradi. Serve per l'esposizione solare delle facciate e per capire
    # se il tessuto e' a griglia (valori concentrati) o organico (sparsi).
    ed["orientamento"] = momepy.orientation(ed)

    # muri condivisi: metri di parete in comune con l'edificio accanto.
    # E' il vero indicatore di "tessuto compatto vs case isolate", e conta
    # per l'UHI perche' un muro condiviso non e' una facciata che irraggia.
    ed["muri_condivisi"] = momepy.shared_walls(ed)
    ed["quota_muri_condivisi"] = (ed.muri_condivisi / ed.perimetro).clip(0, 1)

    # cortili: area dei buchi interni. Un edificio a corte si comporta come
    # un canyon chiuso. Solo sui monoparte (sui multiparte non e' definita).
    solo_poly = ed.geom_type == "Polygon"
    ed["area_cortili"] = np.nan
    ed.loc[solo_poly, "area_cortili"] = momepy.courtyard_area(ed[solo_poly])

    # superficie delle facciate: perimetro x altezza. Non e' di momepy, e' un
    # prodotto, ma e' la grandezza che poi diventa il rapporto H/W: quanta
    # parete verticale c'e' per metro quadro di suolo.
    ed["area_facciate"] = ed.perimetro * ed.h_media

    print(f"  {'metrica':<24} {'p05':>9} {'mediana':>9} {'p95':>9}")
    for c in ("area", "perimetro", "h_media", "form_factor", "elongazione",
              "convessita", "orientamento", "quota_muri_condivisi",
              "area_facciate"):
        v = pd.to_numeric(ed[c], errors="coerce")
        print(f"  {c:<24} {v.quantile(.05):>9.2f} {v.median():>9.2f} "
              f"{v.quantile(.95):>9.2f}")
    print(f"\n  edifici con almeno un muro condiviso: "
          f"{(ed.muri_condivisi > 0).mean():.1%}")
    cronometro("metriche", t)
    return ed


# =========================================== 4. aggregazione alla cella 100 m
def griglia_celle(meta: dict, bounds) -> gpd.GeoDataFrame:
    """Le celle della griglia di analisi, come poligoni, ma solo quelle che
    servono: costruirle tutte (136.061) per poi buttarne 100.000 e' spreco."""
    tr = meta["transform"]
    ny, nx = meta["forma"]
    ox, oy, res = tr[2], tr[5], tr[0]
    minx, miny, maxx, maxy = bounds
    j0 = max(int((minx - ox) // res), 0)
    j1 = min(int((maxx - ox) // res) + 1, nx - 1)
    i0 = max(int((oy - maxy) // res), 0)
    i1 = min(int((oy - miny) // res) + 1, ny - 1)
    ii, jj = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1),
                         indexing="ij")
    ii, jj = ii.ravel(), jj.ravel()
    x0, y0 = ox + jj * res, oy - ii * res
    return gpd.GeoDataFrame(
        {"riga": ii, "colonna": jj},
        geometry=shapely.box(x0, y0 - res, x0 + res, y0), crs=EPSG)


def aggrega(uv: gpd.GeoDataFrame, ed: gpd.GeoDataFrame,
            meta: dict) -> pd.DataFrame:
    print("\n\n4. AGGREGAZIONE ALLA CELLA DA 100 m\n")
    t = time.time()
    res = meta["transform"][0]
    area_cella = res * res

    celle = griglia_celle(meta, uv.total_bounds)
    print(f"  celle candidate: {len(celle):,}")

    # --- (a) grandezze ESTENSIVE: si spezzano sul confine ------------------
    # L'overlay taglia ogni volume sul bordo delle celle. Un edificio a
    # cavallo produce due pezzi, ognuno con la sua area, e l'altezza viaggia
    # con il pezzo. E' l'unico modo di avere una densita' costruita giusta
    # anche sui bordi.
    pezzi = gpd.overlay(uv[["CEDIUV", "UN_VOL_AV", "geometry"]], celle,
                        how="intersection", keep_geom_type=True)
    pezzi["a"] = pezzi.geometry.area
    conserva = pezzi.a.sum() / uv.area_vol.sum()
    print(f"  pezzi dopo il taglio: {len(pezzi):,} "
          f"({len(pezzi) / len(uv):.2f} per volume)")
    print(f"  conservazione dell'area: {conserva:.6f} "
          f"({'ok' if abs(conserva - 1) < 1e-4 else 'ATTENZIONE: si perde area'})")
    t = cronometro("overlay", t)

    pezzi["_ah"] = pezzi.a * pezzi.UN_VOL_AV
    pezzi["_vol"] = pezzi.a * pezzi.UN_VOL_AV
    gp = pezzi.groupby(["riga", "colonna"])
    est = pd.DataFrame({
        "area_costruita": gp.a.sum(),
        "volume": gp._vol.sum(),
        "h_max": gp.UN_VOL_AV.max(),
        "n_volumi": gp.size(),
    })
    est["h_media"] = gp._ah.sum() / gp.a.sum()

    # dispersione delle altezze DENTRO la cella, pesata sull'impronta.
    # E' la "rugosita'" del tessuto: due celle con la stessa altezza media
    # ma una piatta e una a denti di sega si comportano diversamente, perche'
    # gli sporgenti ombreggiano e intrappolano.
    def sd_pesata(s: pd.DataFrame) -> float:
        w, v = s.a.values, s.UN_VOL_AV.values
        m = np.average(v, weights=w)
        return float(np.sqrt(np.average((v - m) ** 2, weights=w)))
    est["h_sd"] = pezzi.groupby(["riga", "colonna"])[["a", "UN_VOL_AV"]] \
                       .apply(sd_pesata)

    est["lambda_p"] = est.area_costruita / area_cella      # frazione coperta
    est["h_volumetrica"] = est.volume / area_cella         # volume per m2
    t = cronometro("grandezze estensive", t)

    # --- (b) grandezze INTENSIVE: appartengono all'oggetto intero ----------
    # Meta' di un'elongazione non esiste. Si attribuisce ogni edificio alla
    # cella del suo centroide e si media. E' un'approssimazione, e va detta:
    # un edificio grande a cavallo di due celle "conta" solo in una.
    cen = ed.geometry.representative_point()
    tr = meta["transform"]
    ed = ed.assign(
        riga=np.floor((cen.y.values - tr[5]) / tr[4]).astype(int),
        colonna=np.floor((cen.x.values - tr[2]) / tr[0]).astype(int))
    ge = ed.groupby(["riga", "colonna"])
    forma = pd.DataFrame({
        "n_edifici": ge.size(),
        "elongazione": ge.elongazione.median(),
        "convessita": ge.convessita.median(),
        "orientamento": ge.orientamento.mean(),
        "form_factor": ge.form_factor.median(),
        "quota_muri_condivisi": ge.quota_muri_condivisi.mean(),
        "area_cortili": ge.area_cortili.sum(),
        "area_facciate": ge.area_facciate.sum(),
        "area_edificio_mediana": ge.area.median(),
    })
    # rapporto facciate/suolo: quanta parete verticale per metro quadro di
    # cella. E' il parente povero (ma calcolabile oggi) del rapporto H/W:
    # cresce sia con l'altezza sia con la frammentazione del costruito.
    forma["rapporto_facciate"] = forma.area_facciate / area_cella
    t = cronometro("grandezze intensive", t)

    d = est.join(forma, how="outer").reset_index()
    d["n_edifici"] = d.n_edifici.fillna(0).astype(int)

    # Coordinate del CENTRO della cella. Il CSV di per se' non e' mappabile:
    # (riga, colonna) sono indici di matrice, non posizioni sul pianeta. Con
    # x e y invece si apre direttamente in QGIS come "Testo delimitato", e si
    # guarda il risultato senza passare da Python.
    d["x"] = tr[2] + tr[0] * (d.colonna + .5)
    d["y"] = tr[5] + tr[4] * (d.riga + .5)

    # ...e le celle come POLIGONI, da scrivere poi in un GeoPackage. Il CSV
    # compresso e' perfetto per pandas ma QGIS NON lo apre: il provider
    # "testo delimitato" non decomprime i .gz, legge i byte come testo e
    # mostra colonne field_1, field_2... con un'anteprima illeggibile.
    # Invece di far scompattare il file a mano, si scrive anche il formato
    # che QGIS apre trascinandolo dentro — geometria, attributi e sistema di
    # riferimento gia' dentro, e le celle sono quadrati veri invece di punti
    # da travestire da quadrati.
    celle_p = celle.merge(d, on=["riga", "colonna"], how="inner")

    print(f"\n  celle con almeno un volume: {len(d):,}")
    print(f"  {'indicatore':<24} {'p05':>9} {'mediana':>9} {'p95':>9}")
    for c in ("lambda_p", "h_media", "h_max", "h_sd", "h_volumetrica",
              "rapporto_facciate", "elongazione", "convessita",
              "quota_muri_condivisi", "n_edifici"):
        v = pd.to_numeric(d[c], errors="coerce")
        print(f"  {c:<24} {v.quantile(.05):>9.2f} {v.median():>9.2f} "
              f"{v.quantile(.95):>9.2f}")
    return d, celle_p


# ================================================================== 5. scrivi
def main(percorso: str, con_minori: bool) -> None:
    p = Path(percorso)
    if not p.exists():
        raise SystemExit(f"non trovo {p}")
    gr = DENTRO / "griglia.json"
    if not gr.exists():
        raise SystemExit(f"manca {gr}: lancia dalla cartella del progetto.")
    meta = json.loads(gr.read_text())
    if meta.get("epsg") != EPSG:
        print(f"ATTENZIONE: la griglia dichiara EPSG {meta.get('epsg')}, "
              f"lo script lavora in {EPSG}")

    uv = prepara(p, con_minori)
    ed = costruisci_edifici(uv)
    ed = metriche_edificio(ed)
    d, celle_p = aggrega(uv, ed, meta)

    FUORI.mkdir(exist_ok=True)
    nome = "morfologia_100m" + ("_con_minori" if con_minori else "")
    fuori = FUORI / f"{nome}.csv.gz"
    d.round(4).to_csv(fuori, index=False, compression="gzip")
    print(f"\n\n5. SCRITTO\n\n  {fuori} · {len(d):,} celle · "
          f"{fuori.stat().st_size / 1e6:.1f} MB   (per pandas)")
    gpkg = FUORI / f"{nome}.gpkg"
    celle_p.to_file(gpkg, driver="GPKG", layer="celle")
    print(f"  {gpkg} · le stesse celle come quadrati "
          f"({gpkg.stat().st_size / 1e6:.1f} MB)   (per QGIS: trascinalo dentro)")
    ed.to_file(FUORI / f"edifici{'_con_minori' if con_minori else ''}.gpkg",
               driver="GPKG")
    print(f"  {FUORI}/edifici.gpkg · {len(ed):,} edifici con le metriche "
          f"(per guardarli in QGIS)")
    print("\n  il join con la risposta e' su (riga, colonna):")
    print("      m = pd.read_csv('analisi/morfologia_100m.csv.gz')")
    print("      g = pd.read_csv('analisi/griglia_100m.csv.gz')")
    print("      d = g.merge(m, on=['riga','colonna'], how='left')")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Metriche morfologiche per cella da 100 m dal DBT.")
    ap.add_argument("percorso", help="UN_VOL.shp del DBT")
    ap.add_argument("--con-minori", action="store_true",
                    help="includi anche EDI_MIN (baracche, box, portinerie)")
    a = ap.parse_args()
    main(a.percorso, a.con_minori)
