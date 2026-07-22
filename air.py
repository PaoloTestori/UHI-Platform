"""
air.py — il prodotto "aria" (isola di calore notturna, da stazioni a terra).

Distinto dal SUHII satellitare: quello è temperatura di SUPERFICIE (diurna),
questo è temperatura dell'ARIA (l'isola di calore dell'aria è notturna). Sono
due facce complementari, da tenere separate.

Per ogni città con copertura di stazioni produce <slug>_air.json con:
  - la serie giornaliera aggregata urbano vs rurale (min e max) del mese scelto
  - la climatologia storica di giugno da una stazione di riferimento di lungo
    periodo (media mensile per anno + notti tropicali per anno)
  - i numeri sintetici: divario notturno, divario diurno, anomalia dell'anno

Due filosofie di aggregazione, entrambe corrette:
  - MESE recente: si aggregano TUTTE le stazioni urbane vs rurali (contrasto
    spaziale attuale; tutte trasmettono adesso).
  - STORIA: UNA stazione di riferimento di lungo periodo (omogeneità su decenni;
    aggregare una rete che cambia ogni anno introdurrebbe salti spuri).

Il core (build_air) è agnostico alla fonte: riceve tabelle giornaliere già
nella forma standard (data, idsensore, mean, max, min). Come si ottengono quei
CSV (ARPA Lombardia, altra ARPA regionale, Open-Meteo...) è a monte, per fonte.
"""
from __future__ import annotations
import os
import re
import json
import math
import unicodedata

import pandas as pd


def _slug(nome: str) -> str:
    """'Milano, Italy' -> 'milano'; 'Reggio Emilia' -> 'reggio_emilia'."""
    base = nome.split(",")[0].strip().lower()
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", base).strip("_")


def _r(x, nd: int = 1):
    """Arrotonda a float JSON-safe; None se mancante (NaN)."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(float(x), nd)


def load_stations(citta: str, csv_path: str = "stazioni.csv") -> dict:
    """Legge la configurazione stazioni di una città dal CSV esterno.
    Colonne attese: citta, idsensore, nome, classe (urbana/rurale), riferimento, fonte."""
    st = pd.read_csv(csv_path, dtype={"idsensore": str})
    st = st[st.citta.str.strip().str.lower() == citta.strip().lower()]
    if st.empty:
        raise ValueError(f"Nessuna stazione per '{citta}' in {csv_path}")
    urban = st[st.classe == "urbana"].idsensore.tolist()
    rural = st[st.classe == "rurale"].idsensore.tolist()
    rif = st[st.riferimento.fillna("") == "storico"].idsensore
    reference = rif.iloc[0] if not rif.empty else (urban[0] if urban else None)
    # la fonte è un attributo della città (costante sulle sue righe)
    fonte = None
    if "fonte" in st.columns and st.fonte.notna().any():
        fonte = st.fonte.dropna().iloc[0]
    return {"urban": urban, "rural": rural, "reference": reference, "fonte": fonte}


def _daily_class(df: pd.DataFrame, ids: list[str]) -> pd.DataFrame:
    """Serie giornaliera aggregata (media tra stazioni) di min e max per una classe."""
    sub = df[df.idsensore.isin(ids)]
    return sub.groupby("data").agg(tmin=("min", "mean"), tmax=("max", "mean"))


def _station_gap_error(df: pd.DataFrame, stations: dict) -> float:
    """Errore standard del divario notturno, dalla dispersione FRA le stazioni.

    Per ogni stazione si prende la sua minima media del mese; dentro ciascun
    gruppo (urbano/rurale) la deviazione standard fra stazioni, diviso radice(n),
    dà l'errore standard della media di gruppo. I due si combinano in quadratura.
    Con una sola stazione in un gruppo l'errore non è stimabile: ritorna NaN.
    """
    import numpy as np

    def se(ids: list[str]) -> float:
        per_staz = (df[df.idsensore.isin(ids)]
                    .groupby("idsensore")["min"].mean())
        n = per_staz.count()
        if n < 2:
            return float("nan")
        return float(per_staz.std(ddof=1) / np.sqrt(n))

    su, sr = se(stations["urban"]), se(stations["rural"])
    if su != su or sr != sr:            # NaN in un gruppo
        return float("nan")
    return float((su ** 2 + sr ** 2) ** 0.5)


def build_air(recent: pd.DataFrame, storico: pd.DataFrame, stations: dict,
              slug: str, name: str, month: int = 6, year: int = 2026,
              min_giorni: int = 25, notte_trop: float = 20.0) -> dict:
    """Costruisce il pacchetto dati 'aria' per una città (source-agnostic)."""
    # --- mese recente: aggregazione urbano vs rurale ----------------------
    m = recent[(recent.data.dt.month == month) & (recent.data.dt.year == year)]
    urb = _daily_class(m, stations["urban"])
    rur = _daily_class(m, stations["rural"])
    daily = urb.join(rur, lsuffix="_urb", rsuffix="_rur", how="outer").sort_index()

    gap_notturno = (daily.tmin_urb - daily.tmin_rur).mean()   # città più calda di notte
    gap_diurno = (daily.tmax_urb - daily.tmax_rur).mean()     # di giorno il contrasto è minore

    # le due componenti del divario: le minime medie del mese, urbana e rurale
    urb_min_mean = daily.tmin_urb.mean()
    rur_min_mean = daily.tmin_rur.mean()

    # incertezza del divario: nasce dalla dispersione FRA le stazioni (non fra i
    # giorni). Con poche stazioni per gruppo, il divario dipende da quali stazioni
    # capitano; l'errore standard di ciascuna media di gruppo lo quantifica, e i
    # due si combinano in quadratura. È il ±0.4 che rende onesto il numero.
    gap_err = _station_gap_error(m, stations)

    daily_list = [
        {"data": d.strftime("%Y-%m-%d"),
         "urb_min": _r(row.tmin_urb), "urb_max": _r(row.tmax_urb),
         "rur_min": _r(row.tmin_rur), "rur_max": _r(row.tmax_rur)}
        for d, row in daily.iterrows()
    ]

    # --- serie storica: una stazione di riferimento di lungo periodo -------
    ref = storico[storico.idsensore == stations["reference"]].copy()
    ref = ref[ref.data.dt.month == month]
    ref["anno"] = ref.data.dt.year
    ann = (ref.groupby("anno")
              .agg(media=("mean", "mean"),
                   notti=("min", lambda x: int((x >= notte_trop).sum())),
                   giorni=("mean", "count"))
              .reset_index())
    ann = ann[ann.giorni >= min_giorni]     # solo i mesi quasi completi

    storico_list = [{"anno": int(a), "media": _r(md), "notti_trop": int(n)}
                    for a, md, n in zip(ann.anno, ann.media, ann.notti)]

    # dove cade l'anno corrente rispetto al passato
    passato = ann[ann.anno < year]
    media_clima = passato.media.mean() if not passato.empty else float("nan")
    cur = ann[ann.anno == year]
    anomalia = percentile = rank = notti_anno = None
    if not cur.empty and not passato.empty:
        v = cur.iloc[0]
        anomalia = _r(v.media - media_clima)
        percentile = _r((passato.media < v.media).mean() * 100, 0)
        rank = int((ann.media > v.media).sum() + 1)
        notti_anno = int(v.notti)

    return {
        "slug": slug, "name": name,
        "month": month, "year": year,
        "n_urban": len(stations["urban"]), "n_rural": len(stations["rural"]),
        "reference_station": stations["reference"],
        # numeri firma
        "gap_notturno": _r(gap_notturno), "gap_diurno": _r(gap_diurno),
        "gap_err": _r(gap_err),                        # incertezza del divario (±)
        "urb_min_mean": _r(urb_min_mean),              # componente urbana del divario
        "rur_min_mean": _r(rur_min_mean),              # componente rurale del divario
        "media_clima": _r(media_clima), "anomalia": anomalia,
        "percentile": percentile, "rank": rank,
        "anni_totali": int(len(ann)), "notti_anno": notti_anno,
        # serie per i grafici
        "daily": daily_list,        # grafico a bande urbano vs rurale
        "storico": storico_list,    # istogrammi: media giugno + notti tropicali
    }


def export_air(air: dict, out_dir: str = "web_data") -> str:
    """Scrive <slug>_air.json nella cartella dei dati del frontend."""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{air['slug']}_air.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(air, f, ensure_ascii=False)
    return path


# --- adattatori per fonte (non per città) ----------------------------------
# Ogni adattatore parla la lingua locale della sua ARPA in ingresso e restituisce
# SEMPRE la forma standard (data, idsensore, mean, max, min). Un adattatore per
# FONTE/regione serve tutte le città di quella regione: uno solo per la Lombardia
# copre Milano, Bergamo, Brescia... Aggiungere una città in una regione già
# coperta = zero codice (una riga in stazioni.csv).

def load_arpa_lombardia(citta: str, stations: dict | None = None,
                        data_dir: str = ".") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Adattatore ARPA Lombardia. Legge i CSV per convenzione di nome:
    arpa_<slug>_giornaliero.csv (mese recente) e arpa_<slug>_storico.csv (serie)."""
    slug = _slug(citta)
    recent = pd.read_csv(os.path.join(data_dir, f"arpa_{slug}_giornaliero.csv"),
                         parse_dates=["data"])
    storico = pd.read_csv(os.path.join(data_dir, f"arpa_{slug}_storico.csv"),
                          parse_dates=["data"])
    recent["idsensore"] = recent.idsensore.astype(str)
    storico["idsensore"] = storico.idsensore.astype(str)
    return recent, storico


# il registry: una stringa di config (fonte) sceglie quale adattatore eseguire
SOURCES = {
    "arpa_lombardia": load_arpa_lombardia,
    # "arpa_piemonte": load_arpa_piemonte,   # <- si aggiunge qui, una riga
    # "arpa_emilia":   load_arpa_emilia,
}


def load_city_air_data(citta: str, stations: dict,
                       data_dir: str = ".") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sceglie l'adattatore giusto in base alla fonte della città e lo chiama.
    Il codice qui NON sa nulla delle singole ARPA: legge la fonte, prende la
    funzione dal registry, la esegue."""
    fonte = stations.get("fonte")
    if fonte not in SOURCES:
        raise ValueError(
            f"Nessun adattatore per la fonte '{fonte}'. "
            f"Fonti disponibili: {list(SOURCES)}. "
            f"Aggiungi load_<fonte> e registralo in SOURCES."
        )
    return SOURCES[fonte](citta, stations, data_dir)


if __name__ == "__main__":
    citta = "Milano"
    stations = load_stations(citta)
    recent, storico = load_city_air_data(citta, stations)   # sceglie l'adattatore
    air = build_air(recent, storico, stations, slug=_slug(citta), name=citta)
    path = export_air(air)
    print(f"Aria {citta} (fonte: {stations['fonte']}): "
          f"divario notturno {air['gap_notturno']:+.1f}°C, diurno {air['gap_diurno']:+.1f}°C")
    print(f"Giugno {air['year']}: anomalia {air['anomalia']:+.1f}°C, "
          f"{air['rank']}° più caldo su {air['anni_totali']} anni")
    print(f"-> {path}")
