"""
classify_stations.py — individua i DUE ESTREMI dell'isola di calore dell'aria.

OBIETTIVO (definizione classica, Oke): l'intensità dell'UHI è il contrasto fra
il NUCLEO URBANO DENSO e la CAMPAGNA PROFONDA. Non è la media della rete urbana
contro la media della rete rurale: è il contrasto massimo fra due estremi puliti.
Questo modulo non "classifica tutte le stazioni": SELEZIONA i due estremi e
scarta tutto ciò che sta in mezzo.

DUE RAGGI, non uno. La land cover a un raggio solo non distingue due situazioni
opposte, perché guarda i tetti e non l'agglomerato:

  - Arconate: paese di campagna. Molti tetti entro 1 km (la stazione sta
    nell'abitato: le centraline si mettono dove c'è infrastruttura, non in mezzo
    ai campi), ma nulla entro 5 km. => campagna profonda.
  - Cinisello Parco Nord: pochi tetti entro 1 km (è dentro un parco), ma
    conurbazione fitta entro 5 km. => dentro l'agglomerato, NON è campagna.

Con un raggio solo i due si invertono. Con due raggi si separano:
  raggio LOCALE (1 km)      -> il carattere del sito
  raggio AGGLOMERATO (5 km) -> se sei dentro o fuori la città diffusa

LA REGOLA
  urbana  : DENTRO il comune  E  costruito(1 km) >= SOGLIA_URB   -> nucleo denso
  rurale  : FUORI dal comune  E  costruito(5 km) <= SOGLIA_AGGL
            E costruito(1 km) <= SOGLIA_PAESE                    -> campagna profonda
  esclusa : tutto il resto (periferie, verde urbano, periurbano).

ARCHITETTURA (source-agnostic). Il cuore — costruito a due raggi, test sul
comune, filtro di quota — è indipendente dalla fonte: opera su una TABELLA
CANONICA di stazioni con colonne (station_id, nome, lat, lon, quota) in gradi.
Ogni rete ARPA fornisce un ADAPTER che produce quella tabella:
  - load_stations_lombardia : le coordinate vivono nei dati aria (per idsensore)
  - load_stations_arpae     : coordinate e quota già nel CSV derivato (Bologna)
Aggiungere una regione = aggiungere un adapter, non toccare la classificazione.

Modello "proponi e lascia correggere": la macchina scrive `classe` e i due
punteggi; la colonna `override` in stazioni.csv, compilata a mano, VINCE sempre.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

BUILT_CLASS = 50          # ESA WorldCover: 50 = built-up

RAGGIO_LOCALE_M = 1000.0  # carattere del sito (raggio validato su Milano)
RAGGIO_AGGL_M = 5000.0    # scala dell'agglomerato

SOGLIA_URB = 0.50         # nucleo denso: costruito locale >= 50%
SOGLIA_AGGL = 0.30        # campagna profonda: costruito a 5 km <= 30%
SOGLIA_PAESE = 0.50       # rete di sicurezza: non nel centro di un paese denso

# Rete anti-montagna, non regolazione fine. Stessa tolleranza del filtro
# altimetrico satellitare (cfg.elev_tolerance_m): scarta i riferimenti rurali
# che stanno in un ALTRO regime (versante alpino, fondovalle, collina), dove il
# divario misurerebbe orografia e non città. Su Milano (pianura) non esclude
# nessuno; su Bologna, con l'Appennino subito a sud, per la prima volta morde.
TOLLERANZA_QUOTA_M = 150.0


def _utm_epsg(lon: float, lat: float) -> int:
    """EPSG UTM per una coordinata (nord/sud + fuso)."""
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def built_fraction(values: np.ndarray, xs: np.ndarray, ys: np.ndarray,
                   sx: float, sy: float, radius_m: float,
                   built_class: int = BUILT_CLASS) -> float:
    """Frazione di pixel 'costruito' entro `radius_m` dalla stazione (sx, sy),
    in coordinate metriche UTM. Ritaglia prima una finestra quadrata attorno
    alla stazione. Core puro, testabile senza rete."""
    ix = np.abs(xs - sx) <= radius_m
    iy = np.abs(ys - sy) <= radius_m
    if not ix.any() or not iy.any():
        return float("nan")
    sub = values[np.ix_(iy, ix)]
    dx = xs[ix][None, :] - sx
    dy = ys[iy][:, None] - sy
    within = (dx * dx + dy * dy) <= radius_m * radius_m
    sel = sub[within]
    return float((sel == built_class).mean()) if sel.size else float("nan")


def classify_one(f_loc: float, f_aggl: float, dentro_comune: bool,
                 dq: float | None = None,
                 soglia_urb: float = SOGLIA_URB,
                 soglia_aggl: float = SOGLIA_AGGL,
                 soglia_paese: float = SOGLIA_PAESE,
                 tolleranza_quota: float = TOLLERANZA_QUOTA_M) -> str:
    """La regola dei due estremi. Core puro: nessuna rete, facile da testare.

    dq = quota della stazione MENO la quota media delle urbane, in metri.
    Se None (nessuna quota), il filtro altimetrico non si applica.
    """
    if f_loc != f_loc or f_aggl != f_aggl:          # NaN: dati mancanti
        return "esclusa"
    if dentro_comune and f_loc >= soglia_urb:
        return "urbana"                              # nucleo denso
    if (not dentro_comune) and f_aggl <= soglia_aggl and f_loc <= soglia_paese:
        # candidata rurale: ma a un'altra quota misurerebbe orografia, non citta'
        if dq is not None and dq == dq and abs(dq) > tolleranza_quota:
            return "esclusa"
        return "rurale"                              # campagna profonda
    return "esclusa"                                 # tutto ciò che sta in mezzo


# ---------------------------------------------------------------------------
# ADAPTER PER FONTE: producono la tabella canonica (station_id, nome, lat, lon, quota)
# ---------------------------------------------------------------------------

def station_coordinates(recent: pd.DataFrame) -> pd.DataFrame:
    """(ARPA Lombardia) Estrae le stazioni distinte con coordinate dai dati aria."""
    cols = ["lat", "lng"]
    for c in ("quota", "nomestazione"):
        if c in recent.columns:
            cols.append(c)
    return recent.groupby("idsensore")[cols].first().reset_index()


def load_stations_lombardia(citta: str, stazioni_csv: str = "stazioni.csv",
                            data_dir: str = ".") -> pd.DataFrame:
    """Adapter ARPA Lombardia: in questa rete le coordinate NON stanno in un
    registro, ma dentro i dati aria (una lat/lng per idsensore)."""
    from air import load_stations, load_city_air_data
    stations = load_stations(citta, stazioni_csv)
    recent, _ = load_city_air_data(citta, stations, data_dir)
    st = station_coordinates(recent)
    return pd.DataFrame({
        "station_id": st.idsensore.astype(str),
        "nome": st["nomestazione"] if "nomestazione" in st.columns else "",
        "lat": st.lat.astype(float),
        "lon": st.lng.astype(float),                 # Lombardia usa 'lng' -> canonico 'lon'
        "quota": st["quota"].astype(float) if "quota" in st.columns else np.nan,
    })


def load_stations_arpae(raw_csv: str) -> pd.DataFrame:
    """Adapter ARPAE Emilia-Romagna: coordinate e quota sono gia' nel CSV
    derivato da air.py (es. stazioni_bologna.csv). Identita' stabile = rete +
    coordinate, perche' idsensore non esiste e i nomi possono cambiare."""
    df = pd.read_csv(raw_csv)
    sid = (df.network.astype(str) + ":" +
           df.lon.map(lambda v: f"{v:.5f}") + ":" +
           df.lat.map(lambda v: f"{v:.5f}"))
    return pd.DataFrame({
        "station_id": sid,
        "nome": df.nome.fillna(""),
        "lat": df.lat.astype(float),
        "lon": df.lon.astype(float),
        "quota": df.quota.astype(float),
    })


# ---------------------------------------------------------------------------
# CORE GENERICO: classifica una tabella canonica, qualunque sia la fonte
# ---------------------------------------------------------------------------

def _worldcover_utm(bbox: tuple, epsg: int):
    """Scarica ESA WorldCover per il bbox e lo riproietta in UTM (10 m).
    Ritorna (values2d, xs, ys) in metri. Import locali: richiede rete."""
    import planetary_computer
    import pystac_client
    import odc.stac

    cat = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace,
    )
    items = list(cat.search(collections=["esa-worldcover"], bbox=bbox).items())
    if not items:
        raise RuntimeError(f"Nessun tile WorldCover per bbox {bbox}")

    ds = odc.stac.load(items, bands=["map"], bbox=bbox,
                       crs=f"EPSG:{epsg}", resolution=10, chunks={})
    da = ds["map"]
    if "time" in da.dims:               # più epoche (2020/2021): la più recente
        da = da.isel(time=-1)
    da = da.compute()
    return da.values, da.x.values, da.y.values


def classify_stations(stations: pd.DataFrame, city_query: str,
                      raggio_locale: float = RAGGIO_LOCALE_M,
                      raggio_aggl: float = RAGGIO_AGGL_M,
                      soglia_urb: float = SOGLIA_URB,
                      soglia_aggl: float = SOGLIA_AGGL,
                      soglia_paese: float = SOGLIA_PAESE,
                      tolleranza_quota: float = TOLLERANZA_QUOTA_M) -> pd.DataFrame:
    """Individua i due estremi da una tabella CANONICA di stazioni
    (station_id, nome, lat, lon, quota, in gradi). Nessun accoppiamento alla
    fonte: Lombardia e ARPAE producono la stessa tabella e passano di qui."""
    from pyproj import Transformer
    from shapely.geometry import Point
    from config import DEFAULT
    from geometry import resolve_city

    if stations.empty:
        raise ValueError("Nessuna stazione da classificare")

    # il confine del comune: lo stesso poligono OSM della pipeline SUHII
    geom = resolve_city(city_query, DEFAULT)
    comune = geom.city_4326.geometry.union_all()

    # bbox che copre TUTTE le stazioni + margine >= raggio piu' grande
    pad = max(0.02, raggio_aggl * 1.4 / 78000)       # gradi, prudente alle latitudini IT
    bbox = (stations.lon.min() - pad, stations.lat.min() - pad,
            stations.lon.max() + pad, stations.lat.max() + pad)
    epsg = _utm_epsg(float(stations.lon.mean()), float(stations.lat.mean()))

    values, xs, ys = _worldcover_utm(bbox, epsg)
    tr = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)

    # --- 1a passata: land cover + comune (senza filtro di quota) -----------
    righe = []
    for r in stations.itertuples():
        sx, sy = tr.transform(float(r.lon), float(r.lat))
        f_loc = built_fraction(values, xs, ys, sx, sy, raggio_locale)
        f_aggl = built_fraction(values, xs, ys, sx, sy, raggio_aggl)
        dentro = comune.contains(Point(float(r.lon), float(r.lat)))
        righe.append({
            "station_id": str(r.station_id),
            "nome": r.nome,
            "score": f_loc,                          # costruito a raggio locale
            "score_aggl": f_aggl,                    # costruito a scala agglomerato
            "quota": float(r.quota) if r.quota == r.quota else float("nan"),
            "dentro_comune": bool(dentro),
            "auto": classify_one(f_loc, f_aggl, dentro, None,
                                 soglia_urb, soglia_aggl, soglia_paese),
        })
    res = pd.DataFrame(righe)

    # --- 2a passata: filtro altimetrico sulle candidate rurali -------------
    # La quota di riferimento e' la media delle URBANE, quindi serve la prima
    # passata per conoscerla (stesso schema del filtro satellitare).
    q_urb = res.loc[res.auto == "urbana", "quota"].mean()
    res["dq"] = res.quota - q_urb
    if q_urb == q_urb:                               # esiste una quota urbana di riferimento
        res["auto"] = [
            classify_one(x.score, x.score_aggl, x.dentro_comune, x.dq,
                         soglia_urb, soglia_aggl, soglia_paese, tolleranza_quota)
            for x in res.itertuples()
        ]

    return res.sort_values("score", ascending=False)


def _write_back(stazioni_csv: str, citta: str, res: pd.DataFrame,
                fonte_default: str = "") -> pd.DataFrame:
    """Aggiorna stazioni.csv per una città: aggiorna le righe esistenti e
    AGGIUNGE le stazioni nuove. L'override, se c'è, vince. La colonna 'idsensore'
    ospita l'identita' canonica (intero per Lombardia, stringa rete:lon:lat per ARPAE)."""
    try:
        df = pd.read_csv(stazioni_csv, dtype={"idsensore": str})
    except FileNotFoundError:
        df = pd.DataFrame(columns=["citta", "idsensore", "nome", "classe",
                                   "riferimento", "fonte", "score", "override",
                                   "score_aggl"])
    for col in ("classe", "score", "score_aggl", "override", "nome",
                "riferimento", "fonte", "citta", "idsensore"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].astype(object)

    mask = df.citta.astype(str).str.strip().str.lower() == citta.strip().lower()
    fonte_esistente = df.loc[mask, "fonte"].dropna()
    fonte = (str(fonte_esistente.iloc[0]) if not fonte_esistente.empty
             and str(fonte_esistente.iloc[0]).strip() else fonte_default)
    noti = set(df.loc[mask, "idsensore"].astype(str))

    for r in res.itertuples():
        sid = str(r.station_id)
        if sid in noti:
            idx = df[mask & (df.idsensore.astype(str) == sid)].index[0]
        else:                                        # stazione nuova: la aggiungo
            idx = len(df)
            df.loc[idx] = {c: "" for c in df.columns}
            df.at[idx, "citta"] = citta
            df.at[idx, "idsensore"] = sid
            df.at[idx, "fonte"] = fonte
        if getattr(r, "nome", "") and not str(df.at[idx, "nome"]).strip():
            df.at[idx, "nome"] = r.nome
        df.at[idx, "score"] = "" if r.score != r.score else round(float(r.score), 2)
        df.at[idx, "score_aggl"] = ("" if r.score_aggl != r.score_aggl
                                    else round(float(r.score_aggl), 2))
        ov = str(df.at[idx, "override"]).strip()
        has_ov = ov and ov.lower() not in ("nan", "")
        df.at[idx, "classe"] = ov if has_ov else r.auto        # override vince

    df.to_csv(stazioni_csv, index=False)
    return df


def classify_city(citta: str, source: str = "lombardia", *,
                  stazioni_csv: str = "stazioni.csv", data_dir: str = ".",
                  raw_csv: str | None = None, city_query: str | None = None,
                  fonte: str | None = None,
                  raggio_locale: float = RAGGIO_LOCALE_M,
                  raggio_aggl: float = RAGGIO_AGGL_M,
                  soglia_urb: float = SOGLIA_URB,
                  soglia_aggl: float = SOGLIA_AGGL,
                  soglia_paese: float = SOGLIA_PAESE,
                  tolleranza_quota: float = TOLLERANZA_QUOTA_M) -> pd.DataFrame:
    """Orchestratore: sceglie l'adapter per fonte, classifica, aggiorna il CSV."""
    if source == "lombardia":
        stations = load_stations_lombardia(citta, stazioni_csv, data_dir)
        fonte = fonte or "arpa_lombardia"
    elif source == "arpae":
        if raw_csv is None:
            raise ValueError("source='arpae' richiede raw_csv (es. 'stazioni_bologna.csv')")
        stations = load_stations_arpae(raw_csv)
        fonte = fonte or "arpae_emilia"
    else:
        raise ValueError(f"fonte sconosciuta: {source!r} (attese: 'lombardia', 'arpae')")

    res = classify_stations(
        stations, city_query or f"{citta}, Italy",
        raggio_locale, raggio_aggl, soglia_urb, soglia_aggl,
        soglia_paese, tolleranza_quota,
    )
    _write_back(stazioni_csv, citta, res, fonte_default=fonte)
    return res


if __name__ == "__main__":
    import sys

    # uso: python classify_stations.py [citta] [source]
    #   python classify_stations.py Bologna arpae     (usa stazioni_bologna.csv)
    #   python classify_stations.py Milano  lombardia
    citta = sys.argv[1] if len(sys.argv) > 1 else "Bologna"
    source = sys.argv[2] if len(sys.argv) > 2 else "arpae"
    extra = {"raw_csv": "stazioni_bologna.csv"} if source == "arpae" else {}

    res = classify_city(citta, source=source, **extra)

    print(f"\nI due estremi (Oke) — {citta} [{source}] — {len(res)} stazioni")
    print(f"  nucleo denso     : dentro il comune e costruito(1 km) >= {SOGLIA_URB:.0%}")
    print(f"  campagna profonda: fuori dal comune e costruito(5 km) <= {SOGLIA_AGGL:.0%}\n")
    print("%-26s %7s %7s %-7s %6s %s" % ("stazione", "1 km", "5 km", "dove", "quota", "classe"))
    print("-" * 70)
    for _, r in res.iterrows():
        p1 = " n/d" if r.score != r.score else f"{r.score:4.0%}"
        p5 = " n/d" if r.score_aggl != r.score_aggl else f"{r.score_aggl:4.0%}"
        dove = "dentro" if r.dentro_comune else "fuori"
        q = "  n/d" if r.quota != r.quota else f"{r.quota:5.0f}"
        print("%-26s %7s %7s %-7s %6s %s" % (str(r.nome)[:26], p1, p5, dove, q, r.auto))
    print("\nConteggio:", dict(res.auto.value_counts()))
    print("\nStazioni su acqua (canali, fiumi) e casi ambigui: correggi la colonna")
    print("'override' di stazioni.csv — l'acqua smorza il raffreddamento notturno.")