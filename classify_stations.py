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
È fisicamente motivato: l'UHI dell'aria è un fenomeno di strato limite, la sua
scala è l'agglomerato, non l'isolato.

LA REGOLA
  urbana  : DENTRO il comune  E  costruito(1 km) >= SOGLIA_URB
            -> nucleo denso. Il test sul comune è lo stesso della maschera
               urbana del SUHII satellitare (costruito dentro il comune):
               una stazione densa ma in un comune a sé (Rho, Corsico) è
               conurbazione, non nucleo di Milano.
  rurale  : FUORI dal comune  E  costruito(5 km) <= SOGLIA_AGGL
            E costruito(1 km) <= SOGLIA_PAESE
            -> campagna profonda, fuori dall'influenza dell'agglomerato.
               Il secondo test evita di prendere il centro dei paesi densi.
  esclusa : tutto il resto (periferie, verde urbano, periurbano).
            NON è uno scarto: è ciò che, per definizione, non è un estremo.

air.py NON cambia: legge solo urbana/rurale, quindi ignora le escluse da sé.

Modello "proponi e lascia correggere": la macchina scrive `classe` e i due
punteggi; la colonna `override`, compilata a mano, VINCE sempre.

Le coordinate arrivano dai dati ARPA (colonne lat/lng).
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
# divario misurerebbe orografia e non città.
#
# Perche' larga e non stretta. Su Milano (pianura) non esclude nessuna stazione:
# le quote vanno da 97 a 215 m, tutte entro 150 m dalle urbane (~124 m). E' il
# comportamento giusto — li' non c'e' nulla da correggere: il gruppo rurale e'
# gia' bilanciato in quota (134 m contro 124) e il bias sul divario vale -0.06 C.
# Una tolleranza stretta (+/-50 m) invece scarterebbe Arconate accusando la quota
# di un raffreddamento che per il 76% viene dal suolo asciutto dell'alta pianura,
# e sbilancerebbe il riferimento verso la bassa pianura irrigua (piu' mite).
# Il filtro serve dove il dislivello cambia regime: Torino (Alpi a 20 km, una
# rurale a 500 m contro 240 = 1.7 C di solo dislivello), Firenze, Genova, Bolzano.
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
    alla stazione: col raggio da 5 km, lavorare sull'intera griglia sarebbe
    inutilmente pesante. Core puro, testabile senza rete."""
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
    Se None (nessuna quota nei dati), il filtro altimetrico non si applica.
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


def station_coordinates(recent: pd.DataFrame) -> pd.DataFrame:
    """Estrae le stazioni distinte con coordinate (e quota) dai dati ARPA."""
    cols = ["lat", "lng"]
    for c in ("quota", "nomestazione"):
        if c in recent.columns:
            cols.append(c)
    return recent.groupby("idsensore")[cols].first().reset_index()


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


def _write_back(stazioni_csv: str, citta: str, res: pd.DataFrame) -> pd.DataFrame:
    """Aggiorna stazioni.csv per una città: aggiorna le righe esistenti e
    AGGIUNGE le stazioni non ancora presenti. L'override, se c'è, vince."""
    df = pd.read_csv(stazioni_csv, dtype={"idsensore": str})
    for col in ("classe", "score", "score_aggl", "override", "nome",
                "riferimento", "fonte"):
        if col not in df.columns:
            df[col] = ""
        # queste colonne ospitano sia testo (classe) sia numeri (score): senza
        # object, pandas inchioda una colonna nuova a dtype str e rifiuta i float.
        df[col] = df[col].astype(object)

    mask = df.citta.str.strip().str.lower() == citta.strip().lower()
    fonte = df.loc[mask, "fonte"].dropna()
    fonte = fonte.iloc[0] if not fonte.empty else ""
    noti = set(df.loc[mask, "idsensore"])

    for _, r in res.iterrows():
        sid = str(r.idsensore)
        if sid in noti:
            idx = df[mask & (df.idsensore == sid)].index[0]
        else:                                   # stazione nuova: la aggiungo
            idx = len(df)
            df.loc[idx] = {c: "" for c in df.columns}
            df.at[idx, "citta"] = citta
            df.at[idx, "idsensore"] = sid
            df.at[idx, "fonte"] = fonte
        if r.get("nome") and not str(df.at[idx, "nome"]).strip():
            df.at[idx, "nome"] = r["nome"]
        df.at[idx, "score"] = "" if r.score != r.score else round(float(r.score), 2)
        df.at[idx, "score_aggl"] = ("" if r.score_aggl != r.score_aggl
                                    else round(float(r.score_aggl), 2))
        ov = str(df.at[idx, "override"]).strip()
        has_ov = ov and ov.lower() not in ("nan", "")
        df.at[idx, "classe"] = ov if has_ov else r.auto        # override vince

    df.to_csv(stazioni_csv, index=False)
    return df


def classify_city(citta: str, stazioni_csv: str = "stazioni.csv",
                  data_dir: str = ".",
                  raggio_locale: float = RAGGIO_LOCALE_M,
                  raggio_aggl: float = RAGGIO_AGGL_M,
                  soglia_urb: float = SOGLIA_URB,
                  soglia_aggl: float = SOGLIA_AGGL,
                  soglia_paese: float = SOGLIA_PAESE,
                  tolleranza_quota: float = TOLLERANZA_QUOTA_M,
                  city_query: str | None = None) -> pd.DataFrame:
    """Individua i due estremi (nucleo denso / campagna profonda) e aggiorna il CSV."""
    from pyproj import Transformer
    from shapely.geometry import Point

    from air import load_stations, load_city_air_data
    from config import DEFAULT
    from geometry import resolve_city

    stations = load_stations(citta, stazioni_csv)
    recent, _ = load_city_air_data(citta, stations, data_dir)
    st = station_coordinates(recent)
    if st.empty:
        raise ValueError(f"Nessuna coordinata stazione per '{citta}'")

    # il confine del comune: lo stesso poligono OSM della pipeline SUHII
    geom = resolve_city(city_query or f"{citta}, Italy", DEFAULT)
    comune = geom.city_4326.geometry.union_all()

    # bbox che copre TUTTE le stazioni + margine >= raggio piu' grande: senza,
    # le stazioni lontane (Arconate, Magenta) resterebbero senza punteggio.
    pad = max(0.02, raggio_aggl * 1.4 / 78000)   # gradi, prudente alle latitudini IT
    bbox = (st.lng.min() - pad, st.lat.min() - pad,
            st.lng.max() + pad, st.lat.max() + pad)
    epsg = _utm_epsg(float(st.lng.mean()), float(st.lat.mean()))

    values, xs, ys = _worldcover_utm(bbox, epsg)
    tr = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)

    # --- 1a passata: land cover + comune (senza filtro di quota) -----------
    righe = []
    for _, r in st.iterrows():
        sx, sy = tr.transform(float(r.lng), float(r.lat))
        f_loc = built_fraction(values, xs, ys, sx, sy, raggio_locale)
        f_aggl = built_fraction(values, xs, ys, sx, sy, raggio_aggl)
        dentro = comune.contains(Point(float(r.lng), float(r.lat)))
        righe.append({
            "idsensore": str(r.idsensore),
            "nome": r.get("nomestazione", ""),
            "score": f_loc,             # costruito a raggio locale
            "score_aggl": f_aggl,       # costruito a scala agglomerato
            "quota": float(r.quota) if "quota" in st.columns else float("nan"),
            "dentro_comune": bool(dentro),
            "auto": classify_one(f_loc, f_aggl, dentro, None,
                                 soglia_urb, soglia_aggl, soglia_paese),
        })
    res = pd.DataFrame(righe)

    # --- 2a passata: filtro altimetrico sulle candidate rurali -------------
    # La quota di riferimento e' la media delle URBANE, quindi serve la prima
    # passata per conoscerla: stesso schema del filtro satellitare (quota media
    # urbana, poi si scartano i riferimenti rurali troppo lontani da quella).
    q_urb = res.loc[res.auto == "urbana", "quota"].mean()
    res["dq"] = res.quota - q_urb
    if q_urb == q_urb:                      # esiste una quota urbana di riferimento
        res["auto"] = [
            classify_one(x.score, x.score_aggl, x.dentro_comune, x.dq,
                         soglia_urb, soglia_aggl, soglia_paese, tolleranza_quota)
            for x in res.itertuples()
        ]

    res = res.sort_values("score", ascending=False)
    _write_back(stazioni_csv, citta, res)
    return res


if __name__ == "__main__":
    res = classify_city("Milano")
    print(f"\nI due estremi (Oke) — {len(res)} stazioni esaminate")
    print(f"  nucleo denso     : dentro il comune e costruito(1 km) >= {SOGLIA_URB:.0%}")
    print(f"  campagna profonda: fuori dal comune e costruito(5 km) <= {SOGLIA_AGGL:.0%}\n")
    print("%-26s %7s %7s %-7s %s" % ("stazione", "1 km", "5 km", "dove", "classe"))
    print("-" * 62)
    for _, r in res.iterrows():
        p1 = " n/d" if r.score != r.score else f"{r.score:4.0%}"
        p5 = " n/d" if r.score_aggl != r.score_aggl else f"{r.score_aggl:4.0%}"
        dove = "dentro" if r.dentro_comune else "fuori"
        print("%-26s %7s %7s %-7s %s" % (str(r.nome)[:26], p1, p5, dove, r.auto))
    print("\nConteggio:", dict(res.auto.value_counts()))
    print("\nControlla i due punteggi: se una stazione ti sembra mal classificata,")
    print("scrivi la classe giusta nella colonna 'override' di stazioni.csv.")
