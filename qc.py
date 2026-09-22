"""
qc.py — la guardia di plausibilita' fisica del ramo satellitare.

PERCHE' ESISTE. Sei scene Landsat 5 su 406 (tutte 1984-1998) avevano mediane
fra -52 e -19 °C in piena estate: sono nubi con la mascheratura QA fallita,
dove si misura la cima delle nuvole invece della superficie. Bastavano a
portare la tendenza dell'era L5 da +1.94 a +3.80 °C/decennio, cioe' a creare
da sole l'anomalia che stavamo per attribuire a una deriva di calibrazione.

E' la stessa disciplina dei sentinel -999 di ARPA sul ramo aria, dove il
filtro per range fisico e' regola da tempo. Qui mancava.

TRE LIVELLI, perche' uno solo non basta:
  - PIXEL: valori fuori da un intervallo largo a NaN, prima di ogni mediana.
    Prende le nubi alte, non quelle basse (una nube a +5 °C passa).
  - SCENA, mediana: se la mediana urbana o rurale esce dal range fisico, la
    scena non sta guardando la superficie.
  - SCENA, frazione: una nube su meta' citta' lascia la mediana dentro il
    range e falsa tutto lo stesso (1997-08-30: urbana -18.9, rurale +20.3,
    SUHII -39.2). Serve contare quanti pixel sono implausibili, non solo
    dove cade la mediana.

Le soglie sono LARGHE di proposito: devono escludere l'impossibile, non il
raro. Una scena estiva davvero fredda resta dentro.
"""
from __future__ import annotations

import numpy as np

# intervallo di pixel: -20 °C esclude le cime delle nubi alte, +85 lascia
# passare i tetti e l'asfalto piu' caldi mai osservati in Pianura Padana
PIXEL_MIN, PIXEL_MAX = -20.0, 85.0

# mediana di scena su una classe (urbana o rurale), diurna estiva
MEDIANA_MIN, MEDIANA_MAX = 15.0, 65.0

# frazione massima di pixel sotto il pavimento di plausibilita'
PAVIMENTO = 5.0          # °C: sotto questo, d'estate a mezza mattina, non e' suolo
FRAZ_MAX = 0.10          # oltre il 10% -> scena contaminata


def maschera_pixel(da):
    """Porta a NaN i pixel fuori dal range fisico. Accetta DataArray o array."""
    try:                                   # xarray
        return da.where((da > PIXEL_MIN) & (da < PIXEL_MAX))
    except AttributeError:                 # numpy
        a = np.asarray(da, float).copy()
        a[~((a > PIXEL_MIN) & (a < PIXEL_MAX))] = np.nan
        return a


def scena_valida(arr, aoi=None, t_urb=None, t_rur=None):
    """(ok, motivo) per UNA scena. Passa l'array e/o le mediane di classe."""
    for nome, v in (("urbana", t_urb), ("rurale", t_rur)):
        if v is None or not np.isfinite(v):
            continue
        if not (MEDIANA_MIN <= v <= MEDIANA_MAX):
            return False, f"mediana {nome} {v:.1f} fuori range"
    if arr is not None:
        v = np.asarray(arr, float)
        if aoi is not None:
            v = v[np.asarray(aoi, bool)]
        v = v[np.isfinite(v)]
        if v.size:
            fr = float((v < PAVIMENTO).mean())
            if fr > FRAZ_MAX:
                return False, f"{fr:.0%} dei pixel sotto {PAVIMENTO:.0f} °C"
    return True, ""


def filtra_scene(df, colonne=("t_urb", "t_rur"), verbose=True):
    """Toglie da una cache le scene fisicamente implausibili.
    Stampa quante e quali: mai in silenzio (lezione di A9)."""
    ok = np.ones(len(df), bool)
    for c in colonne:
        if c in df.columns:
            v = df[c]
            ok &= ~(v.notna() & ((v < MEDIANA_MIN) | (v > MEDIANA_MAX)))
    scartate = df[~ok]
    if verbose and len(scartate):
        print(f"[qc] scartate {len(scartate)} scene implausibili su {len(df)}:")
        for _, r in scartate.iterrows():
            et = r["data"].date() if "data" in r else r.get("id", "?")
            vals = " · ".join(f"{c} {r[c]:.1f}" for c in colonne
                              if c in r and np.isfinite(r[c]))
            print(f"      {et}  {r.get('sat', '')}  {vals}")
    elif verbose:
        print(f"[qc] nessuna scena implausibile su {len(df)}")
    return df[ok]
