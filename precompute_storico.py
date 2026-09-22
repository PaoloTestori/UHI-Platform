"""
precompute_storico.py — i 43 compositi annuali di Milano, 1984-2026.

Produce, per ogni anno estivo:
  - lst_grezza      mediana temporale della LST (°C), come osservata
  - lst_corretta    stessa cosa, ma ogni scena riportata all'orario di
                    riferimento prima della mediana
  - conteggio       quanti sguardi validi ha ogni pixel (la lezione di A9:
                    un anno "da 5 scene" puo' essere 5 meta' di scena)
e una riga di riepilogo con mediane urbana/rurale, SUHII, orario medio e il
verdetto di pubblicabilita'.

SCELTE, e perche'.

1. RISOLUZIONE 100 m. E' la risoluzione vera del termico (TIRS ~100 m, TM
   120, ETM+ 60): su un prodotto multisensore e' la griglia onesta, rende
   equo il confronto fra ere e alleggerisce il deploy di un fattore nove.
   Il prodotto SUHII a 30 m gia' in piattaforma non si tocca: sono due
   prodotti distinti.

2. CORREZIONE ORARIA PER SCENA, NON PER ANNO. Ogni scena viene spostata di
   TASSO * (ora - ORA_RIF) prima di entrare nella mediana. E' additiva e
   uniforme sui pixel: quindi NON tocca la SUHII (si cancella nella
   differenza), che resta il prodotto robusto.
   Il tasso e' +5.5 °C/ora, stimato sulle stesse scene che finiscono qui
   (9.2-10.2 UTC, senza L7 derivato). Incertezza dichiarata: ±1.3.
   Si salva ANCHE la griglia grezza e l'orario medio dell'anno, cosi' la
   correzione si puo' rifare con un altro tasso senza riscaricare nulla.

3. L7 ESCLUSO DAL 2019. La sua orbita deriva e acquisisce fino a due ore
   prima: e' un altro momento della giornata, non un bias da correggere.

4. p194/r29 ESCLUSO sempre: vede solo l'anello sud (A9).

5. SOGLIA DI PUBBLICAZIONE sul CONTEGGIO PER PIXEL (>= 3 in mediana su
   urbano e rurale), non sul numero di scene. Anni sotto soglia: marcati
   "sottile" o "bianco", MAI interpolati.

RETE: resumabile per anno. Lo stato e' in storico/fatti.txt; se cade la
connessione si rilancia e riprende dall'anno interrotto. Per lavorare a
sessioni, cambia ANNO_DA/ANNO_A.
"""
from __future__ import annotations
import json
import logging
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from config import DEFAULT
from geometry import resolve_city
from data_access import search_landsat
from lst import lst_composite
from landcover import build_masks
from qc import scena_valida

CITTA = "Milano, Italy"
RES = 100
MESI = (6, 7, 8)
ANNO_DA, ANNO_A = 1984, 2026
SENSORI = ("landsat-4", "landsat-5", "landsat-7", "landsat-8", "landsat-9")
L7_DERIVA_DA = 2019

ORA_RIF = 10.12                 # era L8/L9: l'orario a cui si riporta tutto
TASSO = 5.50                    # °C/ora (±1.3) — decomposizione, regime 9.2-10.2
SOGLIA_PIXEL = 3                # sguardi minimi per pixel (mediana su classe)
SOGLIA_SOTTILE = 2

FUORI = Path("storico")
FATTI = FUORI / "fatti.txt"
RIEPILOGO = FUORI / "riepilogo.csv"


def intero(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return -1


def mediana(a, m):
    v = np.asarray(a)[np.asarray(m)]
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size else np.nan


def sotto(ls, scene):
    scene = list(scene)
    return replace(ls, items=scene, n_scenes=len(scene), sparse=False)


class Sorvegliante(logging.Handler):
    """Cattura le letture fallite: una scena letta a meta' non entra muta."""
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.msg: list[str] = []

    def emit(self, record):
        self.msg.append(record.getMessage())


def leggi_scena(ls, it, geom, cfg):
    vig = Sorvegliante()
    root = logging.getLogger()
    liv = root.level
    root.addHandler(vig)
    root.setLevel(min(liv, logging.WARNING))
    try:
        with warnings.catch_warnings(record=True) as avv:
            warnings.simplefilter("always")
            arr = lst_composite(sotto(ls, [it]), geom, cfg).compute().values
        testi = vig.msg + [str(a.message) for a in avv]
    finally:
        root.removeHandler(vig)
        root.setLevel(liv)
    spie = [t for t in testi
            if any(k in t.lower() for k in ("read failure", "ignoring",
                                            "failed", "timeout", "corrupt"))]
    return arr, spie


# ------------------------------------------------------------------ setup
FUORI.mkdir(exist_ok=True)
cfg = replace(DEFAULT, start_year=ANNO_DA, end_year=ANNO_A,
              platforms=SENSORI, summer_months=MESI).at_resolution(RES)
geom = resolve_city(CITTA, cfg)
ls = search_landsat(geom, cfg)

scene = [it for it in ls.items
         if not (intero(it.properties.get("landsat:wrs_path")) == 194
                 and intero(it.properties.get("landsat:wrs_row")) == 29)]
per_anno: dict[int, list] = {}
for it in scene:
    anno = pd.Timestamp(it.datetime).year
    sat = str(it.properties.get("platform", ""))
    if sat.endswith("7") and anno >= L7_DERIVA_DA:      # orbita derivata
        continue
    per_anno.setdefault(anno, []).append(it)
print(f"{geom.name} · {len(scene)} scene · L7 escluso dal {L7_DERIVA_DA} · "
      f"{RES} m")

moderne = [it for it in ls.items
           if str(it.properties.get("platform", "")) == "landsat-8"]
base = lst_composite(sotto(ls, moderne[-6:]), geom, cfg).compute()
urban, rural = build_masks(base, geom, cfg)
u_msk = np.asarray(getattr(urban, "values", urban), bool)
r_msk = np.asarray(getattr(rural, "values", rural), bool)
aoi = u_msk | r_msk
print(f"maschere: {int(u_msk.sum())} urbani · {int(r_msk.sum())} rurali\n")

# geometria e maschere salvate una volta: servono al frontend e alle riprese
if not (FUORI / "griglia.json").exists():
    tr = base.rio.transform()
    ovest, sud, est, nord = base.rio.bounds()
    (FUORI / "griglia.json").write_text(json.dumps({
        "epsg": int(geom.epsg_utm), "risoluzione_m": RES,
        "forma": list(base.shape),
        "transform": [tr.a, tr.b, tr.c, tr.d, tr.e, tr.f],
        "bounds_utm": [ovest, sud, est, nord],
        "ora_riferimento_utc": ORA_RIF, "tasso_correzione_c_ora": TASSO,
    }, indent=2))
    np.savez_compressed(FUORI / "maschere.npz", urbano=u_msk, rurale=r_msk)
    print(f"scritti {FUORI}/griglia.json e maschere.npz\n")

fatti = (set(int(r) for r in FATTI.read_text().split())
         if FATTI.exists() else set())
anni = [a for a in range(ANNO_DA, ANNO_A + 1) if a not in fatti]
print(f"anni da fare: {len(anni)} · gia' in cassa: {len(fatti)}\n")

# ------------------------------------------------------ produzione per anno
for anno in anni:
    lista = sorted(per_anno.get(anno, []), key=lambda it: it.datetime)
    strati, ore, usate, scarti = [], [], [], []
    for it in lista:
        try:
            arr, spie = leggi_scena(ls, it, geom, cfg)
        except Exception as e:
            scarti.append(f"{it.id}: {type(e).__name__}")
            continue
        if spie:
            scarti.append(f"{it.id}: lettura sospetta")
            continue
        ok, motivo = scena_valida(arr, aoi, mediana(arr, u_msk),
                                  mediana(arr, r_msk))
        if not ok:
            scarti.append(f"{it.id}: {motivo}")
            continue
        t = pd.Timestamp(it.datetime).tz_convert(None)
        ora = t.hour + t.minute / 60
        strati.append(arr)
        ore.append(ora)
        usate.append(it.id)

    if not strati:
        riga = dict(anno=anno, scene=len(lista), usate=0, scartate=len(scarti),
                    ora=np.nan, cnt_urb=0, cnt_rur=0, pix_ge3=0.0,
                    t_urb=np.nan, t_rur=np.nan, suhii=np.nan,
                    t_urb_corr=np.nan, verdetto="bianco")
    else:
        st = np.stack(strati)
        ore = np.array(ore)
        # correzione per scena: additiva e uniforme -> la SUHII non cambia
        st_corr = st - TASSO * (ore[:, None, None] - ORA_RIF)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            grezza = np.nanmedian(st, axis=0).astype("float32")
            corretta = np.nanmedian(st_corr, axis=0).astype("float32")
        cnt = np.isfinite(st).sum(axis=0).astype("int16")

        c_urb = float(np.median(cnt[u_msk]))
        c_rur = float(np.median(cnt[r_msk]))
        verdetto = ("annuale" if min(c_urb, c_rur) >= SOGLIA_PIXEL
                    else "sottile" if min(c_urb, c_rur) >= SOGLIA_SOTTILE
                    else "bianco")
        np.savez_compressed(FUORI / f"{anno}.npz", grezza=grezza,
                            corretta=corretta, conteggio=cnt)
        riga = dict(anno=anno, scene=len(lista), usate=len(strati),
                    scartate=len(scarti), ora=float(ore.mean()),
                    cnt_urb=c_urb, cnt_rur=c_rur,
                    pix_ge3=float((cnt[aoi] >= SOGLIA_PIXEL).mean()),
                    t_urb=mediana(grezza, u_msk), t_rur=mediana(grezza, r_msk),
                    t_urb_corr=mediana(corretta, u_msk), verdetto=verdetto)
        riga["suhii"] = riga["t_urb"] - riga["t_rur"]

    pd.DataFrame([riga]).to_csv(RIEPILOGO, mode="a",
                                header=not RIEPILOGO.exists(), index=False)
    with FATTI.open("a") as f:
        f.write(f"{anno}\n")
    print(f"  {anno}: {riga['usate']}/{riga['scene']} scene · "
          f"sguardi/pixel urb {riga['cnt_urb']:.0f} rur {riga['cnt_rur']:.0f} · "
          f"SUHII {riga['suhii']:+.2f} · {riga['verdetto']}")
    for s in scarti:
        print(f"      scartata {s}")

# ------------------------------------------------------------------ esito
if not RIEPILOGO.exists():
    raise SystemExit("nessun anno prodotto")
d = pd.read_csv(RIEPILOGO).drop_duplicates(subset="anno").sort_values("anno")
print(f"\n\nRIEPILOGO ({len(d)} anni)\n")
print(f"{'anno':<6} {'usate':>6} {'ora':>7} {'urb':>7} {'urb.corr':>9} "
      f"{'rur':>7} {'SUHII':>7} {'>=3 sguardi':>12} {'verdetto':>10}")
print("-" * 76)
for _, r in d.iterrows():
    if r.verdetto == "bianco" and not np.isfinite(r.t_urb):
        print(f"{int(r.anno):<6} {int(r.usate):>6}   —  nessuna scena usabile")
        continue
    print(f"{int(r.anno):<6} {int(r.usate):>6} {r.ora:>7.2f} {r.t_urb:>7.2f} "
          f"{r.t_urb_corr:>9.2f} {r.t_rur:>7.2f} {r.suhii:>7.2f} "
          f"{r.pix_ge3:>11.0%} {r.verdetto:>10}")

v = d.verdetto.value_counts()
print(f"\n  annuali {v.get('annuale', 0)} · sottili {v.get('sottile', 0)} · "
      f"bianchi {v.get('bianco', 0)}")

pubbl = d[d.verdetto == "annuale"]
if len(pubbl):
    lo = np.nanpercentile(pubbl.t_rur, 2)
    hi = np.nanpercentile(pubbl.t_urb, 98)
    print(f"\n  SCALA DI COLORE suggerita (fissa per tutti gli anni):")
    print(f"    dalle mediane annuali pubblicabili: {lo:.0f} - {hi:.0f} °C")
    print(f"    con margine per la variabilita' interna: "
          f"{np.floor(lo / 5) * 5 - 10:.0f} - {np.ceil(hi / 5) * 5 + 10:.0f} °C")
    a, b = pubbl.anno.min(), pubbl.anno.max()
    d1 = pubbl[pubbl.anno <= a + 9].t_urb_corr.mean()
    d2 = pubbl[pubbl.anno >= b - 9].t_urb_corr.mean()
    print(f"\n  CARD DEL DELTA (corretta, medie decennali):")
    print(f"    {a}-{a + 9}: {d1:.1f} °C · {b - 9}-{b}: {d2:.1f} °C · "
          f"Δ {d2 - d1:+.1f} °C")

print(f"\nscritti: {FUORI}/<anno>.npz (grezza, corretta, conteggio) · "
      f"{RIEPILOGO} · stato in {FATTI}")
print("prossimo passo: export in overlay PNG + JSON per il frontend")
