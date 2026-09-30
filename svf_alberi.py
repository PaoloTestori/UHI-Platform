"""
svf_alberi.py — lo Sky View Factor con gli alberi, e l'ombra all'ora dello
scatto.

C1, terzo passo. Lo SVF di B1 (svf.py) vede solo gli edifici. Qui gli alberi
entrano nello stesso modello della superficie, e dallo stesso modello escono
due grandezze per cella:

  - lo SVF con gli alberi;
  - l'ombra nel momento in cui passa Landsat.

svf.py NON si tocca: e' il riferimento di B1. Questo script ne importa le
funzioni (stessi volumi, stessa griglia fine) e come prima cosa rifa' lo SVF
dei soli edifici, che deve coincidere con analisi/svf_100m.csv.gz. Se
coincide, tutto quello che cambia dopo e' merito (o colpa) degli alberi, non
di una ricetta diversa.

I PARAMETRI SONO QUELLI DEL FILE DI B1, MISURATI. analisi/svf_100m.csv.gz non
dice con che parametri e' stato fatto (e' il debito A4). Rifacendo il conto
con varie combinazioni, lo riproduce esattamente una sola: 2 m, 32
direzioni, raggio 150 m. Le note dicevano 16 direzioni. Da adesso i
parametri si scrivono in analisi/svf_alberi.json, accanto all'uscita.

GLI ALBERI NEL MODELLO DELLA SUPERFICIE, tre regole.

  1. OGNI ALBERO E' UN DISCO alto h_m e largo chioma_m (dall'elenco di
     alberi_comune.py). Dove due chiome si toccano vince la piu' alta. Una
     chioma piu' piccola di un pixel accende comunque il pixel del tronco:
     altrimenti gli alberi piccoli sparirebbero a caso, a seconda di dove
     cade il centro del pixel. Sui tetti comanda l'edificio.
  2. LA CHIOMA E' UN OSTACOLO «BUCATO»: nasconde il cielo ma ne lascia
     passare il 3% (TRASMISSIVITA). E' il valore predefinito di SOLWEIG
     (UMEP), lo strumento di Zendeli et al., dalle misure di Konarska et al.
     su alberi urbani.
  3. IL SUOLO SOTTO LA CHIOMA NON E' UN OSSERVATORE, come il suolo sotto un
     tetto: dall'alto il satellite vede la chioma, non quello che c'e' sotto.
     La chioma entra per conto suo, come frazione di cella (frac_chioma).

IL CONTO, per ogni direzione. Lungo il raggio si cercano due angoli massimi:
quello degli edifici (beta_e) e quello delle chiome (beta_a). La parte di
cielo nascosta in quel settore e'

    sin^2(beta_e) + (1 - TRASMISSIVITA) * max(0, sin^2(beta_a) - sin^2(beta_e))

Gli edifici nascondono tutto fino a beta_e; le chiome aggiungono solo la
parte che sporge SOPRA gli edifici, e la nascondono al 97%. Senza alberi il
secondo termine vale zero e la formula torna quella di svf.py.

L'OMBRA ALL'ORA DELLO SCATTO. Stesso conto, in UNA direzione sola: quella del
sole. Un pixel e' in ombra se lungo quella direzione qualcosa sale sopra
l'altezza del sole. Ombra di un edificio: 1; di una chioma: 0,97. Il sole si
prende all'ora di riferimento di griglia.json (10:07 UTC, le 12:07 d'estate)
in tre giorni, 15 giugno, 15 luglio e 15 agosto; l'ombra di cella e' la
media dei tre. Per l'ombra il raggio e' 250 m: un palazzo di 200 m a fine
agosto fa quasi 170 m d'ombra.

UNA SEMPLIFICAZIONE DICHIARATA: IL TRONCO NON C'E'. La chioma scende fino a
terra. SOLWEIG lascia libero un tronco pari al 25% dell'altezza, sotto cui si
vede il cielo basso. Qui quello spiraglio e' chiuso: vicino agli alberi lo
SVF esce un po' piu' basso del vero, soprattutto sui prati con alberi
isolati. Nelle strade conta poco, perche' a quegli angoli bassi il cielo lo
nascondono gia' le case.

USO
    python svf_alberi.py "DBT_2020/DBT 2020 - SHAPE/UN_VOL.shp"
    python svf_alberi.py --autotest

Legge storico/griglia.json, analisi/alberi_unione.csv.gz (da
alberi_comune.py) e analisi/svf_100m.csv.gz (per il controllo). Scrive
analisi/svf_alberi_100m.csv.gz e .gpkg, e analisi/svf_alberi.json con i
parametri del giro. Serve geopandas, rasterio e pyproj. Nessuna rete.
Memoria: circa 3 GB. Tempo: una ventina di minuti.
"""
from __future__ import annotations
import argparse
import datetime as dt
import io
import contextlib
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

import svf as B1          # la ricetta di B1: volumi, griglia fine, orizzonte

DENTRO = Path("storico")
FUORI = Path("analisi")
EPSG = 32632

RISOLUZIONE = 2.0        # m: come il file di B1
DIREZIONI = 32           # come il file di B1 (misurato, non dichiarato)
RAGGIO = 150.0           # m: come il file di B1
RAGGIO_OMBRA = 250.0     # m: per le ombre lunghe delle torri
TRASMISSIVITA = 0.03     # frazione di cielo (o di sole) che passa da una chioma
GIORNI_SOLE = ("06-15", "07-15", "08-15")
ANNO_SOLE = 2024         # l'anno sposta il sole di pochi centesimi di grado


# ======================================================== il sole, a mano
def sole(giorno: dt.date, ora_utc: float, lat: float, lon: float):
    """Elevazione e azimut del sole in gradi (azimut da nord, in senso
    orario). Formule della NOAA: errore sotto il mezzo grado, che per
    un'ombra di 20 m vale una ventina di centimetri."""
    g = 2 * math.pi / 365 * (giorno.timetuple().tm_yday - 1 + (ora_utc - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
           - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
           - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    ha = math.radians((ora_utc * 60 + eqt + 4 * lon) / 4 - 180)
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha)
    el = 90 - math.degrees(math.acos(cz))
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(la)
                                 - math.tan(dec) * math.cos(la))) + 180
    return el, az % 360


# ============================================ il cuore: l'orizzonte doppio
def orizzonte(dsm_e: np.ndarray, dsm_a: np.ndarray, res: float,
              azimut: float, raggio: float):
    """Tangente dell'angolo massimo lungo una direzione: per gli edifici e
    per le chiome, nello stesso giro. Stessa traslazione di svf.py, passo
    per passo: con dsm_a tutto a zero il primo risultato e' identico al suo.
    """
    ny, nx = dsm_e.shape
    te = np.zeros((ny, nx), dtype="float32")
    ta = np.zeros((ny, nx), dtype="float32")
    dx_u, dy_u = np.sin(azimut), np.cos(azimut)
    for k in range(1, max(int(round(raggio / res)), 1) + 1):
        d = k * res
        dx = int(round(dx_u * k))
        dy = int(round(dy_u * k))
        if dx == 0 and dy == 0:
            continue
        r0, r1 = max(0, dy), min(ny, ny + dy)
        c0, c1 = max(0, -dx), min(nx, nx - dx)
        if r0 >= r1 or c0 >= c1:
            continue
        sl = (slice(r0, r1), slice(c0, c1))
        np.maximum(te[sl], dsm_e[r0 - dy:r1 - dy, c0 + dx:c1 + dx] / d, out=te[sl])
        np.maximum(ta[sl], dsm_a[r0 - dy:r1 - dy, c0 + dx:c1 + dx] / d, out=ta[sl])
    return te, ta


def svf_con_alberi(dsm_e, dsm_a, res, direzioni=DIREZIONI, raggio=RAGGIO,
                   tau=TRASMISSIVITA):
    """Due SVF nello stesso giro: solo edifici, ed edifici + chiome."""
    nasc_e = np.zeros(dsm_e.shape, dtype="float32")
    nasc_ea = np.zeros(dsm_e.shape, dtype="float32")
    for a in np.linspace(0, 2 * np.pi, direzioni, endpoint=False):
        te, ta = orizzonte(dsm_e, dsm_a, res, a, raggio)
        # sin^2(beta) = t^2 / (1 + t^2), come in svf.py
        te *= te
        te /= 1.0 + te
        ta *= ta
        ta /= 1.0 + ta
        nasc_e += te
        # le chiome contano solo sopra gli edifici, e al 97%
        ta -= te
        np.maximum(ta, 0.0, out=ta)
        ta *= 1.0 - tau
        ta += te
        nasc_ea += ta
        del te, ta
    nasc_e /= direzioni
    nasc_ea /= direzioni
    return 1.0 - nasc_e, 1.0 - nasc_ea


def ombra(dsm_e, dsm_a, res, elevazione, azimut, raggio=RAGGIO_OMBRA,
          tau=TRASMISSIVITA):
    """1 = ombra di un edificio, 1 - tau = ombra di una chioma, 0 = sole."""
    te, ta = orizzonte(dsm_e, dsm_a, res, math.radians(azimut), raggio)
    t_sole = math.tan(math.radians(elevazione))
    oe = te >= t_sole
    o = oe.astype("float32")
    o[(ta >= t_sole) & ~oe] = 1.0 - tau
    return o, oe


# =============================================== verifica su casi noti
def autotest() -> None:
    """Quattro casi con la risposta nota prima di fare il conto."""
    print("\nAUTOTEST — casi con risposta nota\n")
    ok = True
    rng = np.random.default_rng(1)

    # (1) senza alberi il conto deve essere IDENTICO a quello di svf.py
    dsm = np.zeros((160, 160), "float32")
    for _ in range(25):
        r, c = rng.integers(0, 150, 2)
        dsm[r:r + rng.integers(3, 10), c:c + rng.integers(3, 10)] = rng.integers(5, 40)
    v_b1 = B1.svf_da_dsm(dsm, 1.0, 16, 60)
    v_e, v_ea = svf_con_alberi(dsm, np.zeros_like(dsm), 1.0, 16, 60, 0.03)
    d1 = float(max(np.abs(v_e - v_b1).max(), np.abs(v_ea - v_b1).max()))
    print(f"  senza alberi, contro svf.py          scarto massimo {d1:.1e}")
    ok &= d1 == 0.0

    # (2) un canyon fatto di chiome invece che di muri (H = 20 m, W = 20 m)
    res, H, W = 0.5, 20.0, 20.0
    wpx, mpx = int(W / res), int(40 / res)
    muri = np.zeros((300, wpx + 2 * mpx), "float32")
    muri[:, :mpx] = H
    muri[:, mpx + wpx:] = H
    zero = np.zeros_like(muri)
    centro = (slice(120, 180), mpx + wpx // 2)
    s_muri, _ = svf_con_alberi(muri, zero, res, 64, 120, 0.03)
    atteso_muri = float(s_muri[centro].mean())
    for tau, atteso, nome in ((0.0, atteso_muri, "chiome opache (0%)"),
                              (1.0, 1.0, "chiome trasparenti (100%)"),
                              (0.03, 1 - 0.97 * (1 - atteso_muri), "chiome al 3%")):
        _, s = svf_con_alberi(zero, muri, res, 64, 120, tau)
        got = float(s[centro].mean())
        buono = abs(got - atteso) < 1e-4
        ok &= buono
        print(f"  canyon di {nome:<27} atteso {atteso:.4f}   ottenuto {got:.4f}"
              f"   {'ok' if buono else 'NO'}")
    print(f"    (il canyon di muri vale {atteso_muri:.3f}; la formula esatta "
          f"cos(arctan(2H/W)) = {math.cos(math.atan(2 * H / W)):.3f})")

    # (3) l'ombra di un muro alto 20 m, sole da sud a 45 gradi: deve essere
    #     lunga 20 / tan(45) = 20 m, cioe' 40 pixel da mezzo metro
    res = 0.5
    campo = np.zeros((200, 20), "float32")
    campo[150:, :] = 20.0                 # il muro, a sud (righe in basso)
    o, _ = ombra(campo, np.zeros_like(campo), res, 45.0, 180.0, raggio=60)
    colonna = o[:150, 10]
    lunghezza = int(colonna.sum()) * res
    buono = abs(lunghezza - 20.0) <= res
    ok &= buono
    print(f"  ombra di un muro di 20 m, sole a 45 gradi   attesa 20.0 m   "
          f"ottenuta {lunghezza:.1f} m   {'ok' if buono else 'NO'}")
    o, _ = ombra(np.zeros_like(campo), campo, res, 45.0, 180.0, raggio=60)
    buono = abs(float(o[:150, 10].max()) - 0.97) < 1e-6
    ok &= buono
    print(f"  la stessa ombra fatta da una chioma         vale 0.97   "
          f"ottenuta {float(o[:150, 10].max()):.2f}   {'ok' if buono else 'NO'}")

    # (4) il sole: il 21 giugno a mezzogiorno vero, a 45,5 gradi di
    #     latitudine, l'elevazione e' 90 - 45.5 + 23.44 = 67.9 gradi
    el, az = sole(dt.date(2024, 6, 21), 12 - 9.19 / 15 + 0.03, 45.5, 9.19)
    buono = abs(el - 67.9) < 0.3 and abs(az - 180) < 3
    ok &= buono
    print(f"  sole a mezzogiorno vero, 21 giugno          atteso 67.9 gradi a sud"
          f"   ottenuto {el:.1f} a {az:.0f}   {'ok' if buono else 'NO'}")

    print(f"\n  {'TUTTI I CASI PASSANO' if ok else 'QUALCOSA NON TORNA'}")
    if not ok:
        raise SystemExit(1)


# ================================================= le chiome sulla griglia
def costruisci_chiome(alberi: pd.DataFrame, dsm_e: np.ndarray, trasf,
                      res: float) -> np.ndarray:
    from rasterio.enums import MergeAlg
    from rasterio.features import rasterize
    a = alberi.sort_values("h_m")         # il piu' alto per ultimo: vince
    dischi = shapely.buffer(shapely.points(a.x.to_numpy(), a.y.to_numpy()),
                            a.chioma_m.to_numpy() / 2.0, quad_segs=8)
    ch = rasterize(zip(dischi, a.h_m.to_numpy()), out_shape=dsm_e.shape,
                   transform=trasf, fill=0.0, merge_alg=MergeAlg.replace,
                   dtype="float32", all_touched=False)
    # il pixel del tronco, per le chiome piu' piccole di un pixel
    c = np.floor((a.x.to_numpy() - trasf.c) / res).astype(int)
    r = np.floor((trasf.f - a.y.to_numpy()) / res).astype(int)
    dentro = (r >= 0) & (r < ch.shape[0]) & (c >= 0) & (c < ch.shape[1])
    np.maximum.at(ch, (r[dentro], c[dentro]),
                  a.h_m.to_numpy()[dentro].astype("float32"))
    ch[dsm_e > 0] = 0.0                   # sul tetto comanda l'edificio
    return ch


def per_cella(valori, peso, f):
    """Media di `valori` sui pixel dove `peso` e' vero, cella per cella."""
    ni, nj = valori.shape[0] // f, valori.shape[1] // f
    v = valori[:ni * f, :nj * f].reshape(ni, f, nj, f)
    m = peso[:ni * f, :nj * f].reshape(ni, f, nj, f)
    n = m.sum(axis=(1, 3))
    s = np.where(m, v, 0).sum(axis=(1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, s / n, np.nan), n


def frazione(maschera, f):
    ni, nj = maschera.shape[0] // f, maschera.shape[1] // f
    return maschera[:ni * f, :nj * f].reshape(ni, f, nj, f).mean(axis=(1, 3))


def main(percorso: str) -> None:
    from rasterio.transform import Affine
    from pyproj import Transformer
    t0 = time.time()
    meta = json.loads((DENTRO / "griglia.json").read_text())
    tr = meta["transform"]

    autotest()

    print("\n\n1. IL MODELLO DELLA SUPERFICIE: EDIFICI\n")
    uv = B1.carica_volumi(Path(percorso))
    print(f"  {len(uv):,} volumi")
    dsm_e, (i0, j0, f) = B1.costruisci_dsm(uv, meta, RISOLUZIONE)
    trasf = Affine(RISOLUZIONE, 0, tr[2] + j0 * tr[0], 0, -RISOLUZIONE,
                   tr[5] - i0 * tr[0])

    print("\n\n2. IL MODELLO DELLA SUPERFICIE: CHIOME\n")
    alberi = pd.read_csv(FUORI / "alberi_unione.csv.gz")
    dsm_a = costruisci_chiome(alberi, dsm_e, trasf, RISOLUZIONE)
    chioma = dsm_a > 0
    area_dischi = float((np.pi * (alberi.chioma_m / 2) ** 2).sum()) / 1e6
    print(f"  {len(alberi):,} alberi · {chioma.sum() * RISOLUZIONE ** 2 / 1e6:.2f} km2"
          f" di chioma sulla griglia (somma dei dischi, contando due volte "
          f"quelli che si toccano: {area_dischi:.2f} km2)")
    print(f"  altezza delle chiome: mediana {np.median(dsm_a[chioma]):.1f} m · "
          f"p95 {np.quantile(dsm_a[chioma], .95):.1f} m")

    print(f"\n\n3. SKY VIEW FACTOR: {DIREZIONI} direzioni · raggio {RAGGIO:.0f} m\n")
    t = time.time()
    svf_e, svf_ea = svf_con_alberi(dsm_e, dsm_a, RISOLUZIONE)
    print(f"    [{time.time() - t:.0f} s]")

    print("\n\n4. L'OMBRA ALLE 12:07 D'ESTATE\n")
    cx = tr[2] + tr[0] * meta["forma"][1] / 2
    cy = tr[5] + tr[4] * meta["forma"][0] / 2
    lon, lat = Transformer.from_crs(EPSG, 4326, always_xy=True).transform(cx, cy)
    ora = meta["ora_riferimento_utc"]
    soli = []
    om = np.zeros(dsm_e.shape, "float32")
    om_e = np.zeros(dsm_e.shape, "float32")
    for g in GIORNI_SOLE:
        giorno = dt.date.fromisoformat(f"{ANNO_SOLE}-{g}")
        el, az = sole(giorno, ora, lat, lon)
        o, oe = ombra(dsm_e, dsm_a, RISOLUZIONE, el, az)
        om += o
        om_e += oe
        soli.append({"giorno": g, "elevazione": round(el, 2), "azimut": round(az, 2)})
        print(f"  {giorno:%d %B}: sole a {el:.1f} gradi, da {az:.0f} gradi (sud-est)"
              f" · un albero di 7 m fa {7 / math.tan(math.radians(el)):.1f} m d'ombra")
        del o, oe
    om /= len(GIORNI_SOLE)
    om_e /= len(GIORNI_SOLE)

    print("\n\n5. PER CELLA\n")
    suolo = dsm_e <= 0
    vista = suolo & ~chioma
    s_e, n_suolo = per_cella(svf_e, suolo, f)
    s_ev, n_vista = per_cella(svf_e, vista, f)
    s_ea, _ = per_cella(svf_ea, vista, f)
    o_m, _ = per_cella(om, vista, f)
    o_e, _ = per_cella(om_e, vista, f)
    ni, nj = s_e.shape
    ii, jj = np.meshgrid(np.arange(ni) + i0, np.arange(nj) + j0, indexing="ij")
    d = pd.DataFrame({
        "riga": ii.ravel(), "colonna": jj.ravel(),
        "svf_edifici": s_e.ravel(),          # = lo svf di B1
        "svf_edifici_vista": s_ev.ravel(),   # stessi ostacoli, senza il suolo sotto le chiome
        "svf_alberi": s_ea.ravel(),          # edifici + chiome, suolo visto dall'alto
        "ombra": o_m.ravel(),                # frazione del suolo visto in ombra, 12:07
        "ombra_edifici": o_e.ravel(),        # la stessa, se ci fossero solo le case
        "frac_chioma": frazione(chioma, f).ravel(),
        "quota_suolo": frazione(suolo, f).ravel(),
        "quota_vista": frazione(vista, f).ravel(),
        "px_cella": f * f,
    }).dropna(subset=["svf_edifici"])
    d["x"] = tr[2] + tr[0] * (d.colonna + .5)
    d["y"] = tr[5] + tr[4] * (d.riga + .5)
    del svf_e, svf_ea, om, om_e

    print("  CONTROLLO 1 — gli edifici da soli devono ridare lo SVF di B1")
    rif = pd.read_csv(FUORI / "svf_100m.csv.gz")[["riga", "colonna", "svf"]]
    j = d.merge(rif, on=["riga", "colonna"])
    scarto = float((j.svf_edifici.round(4) - j.svf).abs().max())
    print(f"    {len(j):,} celle in comune · scarto massimo {scarto:.4f}"
          f"   {'identico' if scarto < 1e-4 else 'DIVERSO: fermarsi e capire'}")
    print("\n  CONTROLLO 2 — gli alberi possono solo togliere cielo")
    c = d.dropna(subset=["svf_alberi"])
    sale = int((c.svf_alberi > c.svf_edifici_vista + 1e-6).sum())
    print(f"    celle dove lo SVF con gli alberi supera quello senza: {sale}")

    costruite = d[(d.quota_suolo < 0.995) & d.svf_alberi.notna()]
    print(f"\n  sulle {len(costruite):,} celle con del costruito:\n")
    print(f"  {'':<20} {'p05':>7} {'mediana':>8} {'p95':>7}")
    for k in ("svf_edifici", "svf_edifici_vista", "svf_alberi", "ombra",
              "ombra_edifici", "frac_chioma"):
        s = costruite[k]
        print(f"  {k:<20} {s.quantile(.05):>7.3f} {s.median():>8.3f} "
              f"{s.quantile(.95):>7.3f}")

    FUORI.mkdir(exist_ok=True)
    uscita = FUORI / "svf_alberi_100m.csv.gz"
    d.round(4).to_csv(uscita, index=False, compression="gzip")
    B1.celle_poligoni(d.round(4), meta).to_file(
        FUORI / "svf_alberi_100m.gpkg", driver="GPKG", layer="celle")
    (FUORI / "svf_alberi.json").write_text(json.dumps({
        "script": "svf_alberi.py",
        "calcolato": dt.datetime.now().isoformat(timespec="seconds"),
        "risoluzione_m": RISOLUZIONE, "direzioni": DIREZIONI,
        "raggio_m": RAGGIO, "raggio_ombra_m": RAGGIO_OMBRA,
        "trasmissivita": TRASMISSIVITA,
        "tronco": "assente: la chioma scende fino a terra",
        "alberi": {"file": "analisi/alberi_unione.csv.gz", "n": len(alberi)},
        "ora_utc": ora, "anno_sole": ANNO_SOLE, "sole": soli,
        "centro_citta": {"lat": round(lat, 4), "lon": round(lon, 4)},
    }, indent=2, ensure_ascii=False))
    print(f"\n\n6. SCRITTO\n\n  {uscita} · {len(d):,} celle   (per pandas)")
    print(f"  {FUORI / 'svf_alberi_100m.gpkg'}   (per QGIS)")
    print(f"  {FUORI / 'svf_alberi.json'}   (i parametri di questo giro)")
    print(f"\n  [{(time.time() - t0) / 60:.0f} minuti]")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="SVF con gli alberi e ombra allo scatto.")
    ap.add_argument("percorso", nargs="?", help="UN_VOL.shp del DBT")
    ap.add_argument("--autotest", action="store_true",
                    help="solo i casi con risposta nota, senza dati")
    a = ap.parse_args()
    if a.autotest:
        autotest()
    elif not a.percorso:
        ap.error("serve il percorso di UN_VOL.shp (o --autotest)")
    else:
        main(a.percorso)
