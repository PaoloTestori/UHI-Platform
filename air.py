"""
air.py — il prodotto "aria" (isola di calore notturna, da stazioni a terra).

Distinto dal SUHII satellitare: quello è temperatura di SUPERFICIE (diurna),
questo è temperatura dell'ARIA (l'isola di calore dell'aria è notturna). Sono
due facce complementari, da tenere separate.

Il core (build_air) è agnostico alla fonte: riceve tabelle giornaliere già
nella forma standard (data, idsensore, mean, max, min). Come si ottengono quei
CSV (ARPA Lombardia, ARPAE Emilia-Romagna, Open-Meteo...) è a monte, per fonte.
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
    Con una sola stazione in un gruppo l'errore non è stimabile: ritorna NaN."""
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


def _notti_tropicali(serie_min: pd.Series, soglia: float) -> int:
    """Conta le notti con minima >= soglia (eventi sommabili tra mesi)."""
    return int((serie_min >= soglia).sum())


def build_air(recent: pd.DataFrame, storico: pd.DataFrame, stations: dict,
              slug: str, name: str,
              summer_months: tuple[int, ...] = (6, 7, 8), year: int = 2026,
              min_giorni_mese: int = 25, notte_trop: float = 20.0) -> dict:
    """Costruisce il pacchetto dati 'aria' per una città (source-agnostic).

    summer_months: i mesi che compongono l'estate (giu-lug-ago di default).
    Il confronto storico (rank/anomalia) usa la FINESTRA COMUNE: l'anno corrente,
    se incompleto, e' confrontato con gli anni passati troncati alla stessa
    data di calendario (mele con mele)."""
    mesi = tuple(summer_months)

    # --- finestra recente: aggregazione urbano vs rurale su TUTTA l'estate ---
    m = recent[recent.data.dt.month.isin(mesi) & (recent.data.dt.year == year)]

    # stazioni EFFETTIVAMENTE presenti nel periodo (non le classificate in anagrafica):
    # e' il numero onesto, quello che regge davvero il divario.
    urb_attive = int(m[m.idsensore.isin(stations["urban"])].idsensore.nunique())
    rur_attive = int(m[m.idsensore.isin(stations["rural"])].idsensore.nunique())
    urb = _daily_class(m, stations["urban"])
    rur = _daily_class(m, stations["rural"])
    daily = urb.join(rur, lsuffix="_urb", rsuffix="_rur", how="outer").sort_index()

    gap_notturno = (daily.tmin_urb - daily.tmin_rur).mean()
    gap_diurno = (daily.tmax_urb - daily.tmax_rur).mean()
    urb_min_mean = daily.tmin_urb.mean()
    rur_min_mean = daily.tmin_rur.mean()
    gap_err = _station_gap_error(m, stations)

    daily_list = [
        {"data": d.strftime("%Y-%m-%d"),
         "urb_min": _r(row.tmin_urb), "urb_max": _r(row.tmax_urb),
         "rur_min": _r(row.tmin_rur), "rur_max": _r(row.tmax_rur)}
        for d, row in daily.iterrows()
    ]

    # --- serie storica: stazione di riferimento di lungo periodo ------------
    ref = storico[storico.idsensore == stations["reference"]].copy()
    ref = ref[ref.data.dt.month.isin(mesi)]
    ref["anno"] = ref.data.dt.year
    # 'giorno_estate' = posizione nel calendario (mese, giorno): serve per la
    # finestra comune, confrontando gli stessi giorni tra anni diversi.
    ref["md"] = list(zip(ref.data.dt.month, ref.data.dt.day))

    # (a) ESTATE PIENA per anno: media su tutti i giorni, notti tropicali per mese
    per_anno = {}
    for anno, g in ref.groupby("anno"):
        # scomposizione mensile delle notti tropicali (per l'istogramma impilato)
        notti_mese = {}
        for mese in mesi:
            gm = g[g.data.dt.month == mese]
            if len(gm) >= min_giorni_mese:
                notti_mese[mese] = _notti_tropicali(gm["min"], notte_trop)
        # un anno entra nello storico solo se ha TUTTI i mesi quasi completi
        completo = len(notti_mese) == len(mesi)
        per_anno[anno] = {
            "media": g["mean"].mean(),          # media pesata sui giorni (~92)
            "notti_tot": sum(notti_mese.values()) if notti_mese else 0,
            "notti_mese": notti_mese,
            "completo": completo,
            "giorni": len(g),
        }

        # storico_list: anni con estate completa PIU' l'anno corrente anche se parziale.
        # Il 2026 (senza agosto) deve VEDERSI nel grafico, ma resta fuori dal rank,
        # che si calcola a parte sulla finestra comune.
        storico_list = [
            {"anno": int(a),
             "media": _r(v["media"]),
             "notti_trop": int(v["notti_tot"]),
             "notti_mese": {str(k): int(n) for k, n in v["notti_mese"].items()},
             "parziale": (not v["completo"])}  # marca l'anno incompleto
            for a, v in sorted(per_anno.items())
            if v["completo"] or a == year  # l'anno corrente entra comunque
        ]

    # (b) RANK/ANOMALIA sulla FINESTRA COMUNE ---------------------------------
    # I giorni-calendario effettivamente presenti nell'anno corrente:
    md_correnti = set(ref.loc[ref.anno == year, "md"])
    anomalia = percentile = rank = notti_anno = media_clima = None
    if md_correnti:
        # per ogni anno, media SOLO sui giorni-calendario presenti nel corrente
        comuni = ref[ref.md.isin(md_correnti)]
        media_finestra = comuni.groupby("anno")["mean"].mean()
        # un anno passato conta nel rank solo se copre almeno l'80% di quei giorni
        copertura = comuni.groupby("anno").size() / len(md_correnti)
        validi = media_finestra[copertura >= 0.80]

        if year in validi.index:
            cur = validi[year]
            passato = validi[validi.index < year]
            if not passato.empty:
                media_clima = passato.mean()
                anomalia = _r(cur - media_clima)
                percentile = _r((passato < cur).mean() * 100, 0)
                rank = int((validi > cur).sum() + 1)
        # notti tropicali dell'anno corrente sulla finestra effettiva
        notti_anno = _notti_tropicali(
            ref.loc[ref.anno == year, "min"], notte_trop)

    return {
        "slug": slug, "name": name,
        "summer_months": list(mesi), "year": year,
        "n_urban": len(stations["urban"]),
        "n_rural": len(stations["rural"]),
        "n_urban_attive": urb_attive,       # <- con dati nel periodo
        "n_rural_attive": rur_attive,       # <- il numero vero
        "reference_station": stations["reference"],
        "gap_notturno": _r(gap_notturno), "gap_diurno": _r(gap_diurno),
        "gap_err": _r(gap_err),
        "urb_min_mean": _r(urb_min_mean), "rur_min_mean": _r(rur_min_mean),
        "media_clima": _r(media_clima), "anomalia": anomalia,
        "percentile": percentile, "rank": rank,
        "anni_totali": int(len(storico_list)), "notti_anno": notti_anno,
        # flag: l'anno corrente e' un'estate completa o una finestra parziale?
        "anno_corrente_completo": bool(
            per_anno.get(year, {}).get("completo", False)),
        "daily": daily_list,
        "storico": storico_list,
    }

def export_air(air: dict, out_dir: str = "web_data") -> str:
    """Scrive <slug>_air.json nella cartella dei dati del frontend."""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{air['slug']}_air.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(air, f, ensure_ascii=False)
    return path


# ===========================================================================
# ADATTATORI PER FONTE (non per città)
# ===========================================================================

def load_arpa_lombardia(citta: str, stations: dict | None = None,
                        data_dir: str = ".") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Adattatore ARPA Lombardia. CSV gia' giornalieri per convenzione di nome."""
    slug = _slug(citta)
    recent = pd.read_csv(os.path.join(data_dir, f"arpa_{slug}_giornaliero.csv"),
                         parse_dates=["data"])
    storico = pd.read_csv(os.path.join(data_dir, f"arpa_{slug}_storico.csv"),
                          parse_dates=["data"])
    recent["idsensore"] = recent.idsensore.astype(str)
    storico["idsensore"] = storico.idsensore.astype(str)
    return recent, storico


# --- ARPAE Emilia-Romagna: mensili regionali JSONL, aggregati da noi ---------
ARPAE_STORICO = "https://dati-simc.arpae.it/opendata/osservati/meteo/storico"
ARPAE_TZ = "Europe/Rome"
B_TEMP = "B12101"                     # temperatura aria (kelvin), livello 2 m


def _arpae_mesi(anno_da: int, anno_a: int) -> list[str]:
    """Etichette 'YYYY-MM' dei mesi estivi (giu-lug-ago) nel range di anni."""
    return [f"{a}-{m:02d}" for a in range(anno_da, anno_a + 1) for m in (6, 7, 8)]


def _arpae_chiave(lon: float, lat: float) -> str:
    """Identita' della stazione = coordinate a 5 decimali (~1 m). Niente network:
    la rete puo' cambiare (simnbo->simnpr), le coordinate no. UNA sola definizione."""
    return f"{lon:.5f}:{lat:.5f}"


def _arpae_scarica(mese: str, cache_dir: str, tentativi: int = 3) -> str | None:
    """Scarica un mensile in cache, atomico (.part -> rename) e con ritenti."""
    import urllib.request, ssl, certifi, time

    os.makedirs(cache_dir, exist_ok=True)
    dst = os.path.join(cache_dir, f"{mese}.json.gz")
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst

    url = f"{ARPAE_STORICO}/{mese}.json.gz"
    ctx = ssl.create_default_context(cafile=certifi.where())
    tmp = dst + ".part"
    ultimo = None
    for k in range(1, tentativi + 1):
        try:
            with urllib.request.urlopen(url, context=ctx, timeout=180) as r:
                atteso = r.headers.get("Content-Length")
                data = r.read()
            if atteso is not None and len(data) != int(atteso):
                raise IOError(f"troncato: {len(data)}/{atteso} byte")
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dst)
            return dst
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print(f"[arpae] {mese}: assente (404)")
                return None
            ultimo = e
        except Exception as e:
            ultimo = e
        if os.path.exists(tmp):
            os.remove(tmp)
        if k < tentativi:
            time.sleep(2 * k)
    print(f"[arpae] {mese}: fallito dopo {tentativi} tentativi ({ultimo})")
    return None


def _arpae_estrai(path: str, tenere: set[str]) -> pd.DataFrame:
    """Legge un mensile gzip in streaming, tiene solo le stazioni in `tenere`,
    estrae la T ISTANTANEA a 2 m (kelvin->C). Righe: (idsensore, ts_utc, temp_c).

    Le stazioni ARPAE espongono B12101 come istantanea (timerange [254,0,0]),
    non come media 15-min: quello e' il blocco da tenere."""
    import gzip

    righe = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for r in f:
            try:
                rec = json.loads(r)
            except json.JSONDecodeError:
                continue
            lon, lat = rec.get("lon"), rec.get("lat")
            if lon is None or lat is None:
                continue
            sid = _arpae_chiave(lon / 1e5, lat / 1e5)   # chiave a sole coordinate
            if sid not in tenere:
                continue
            for b in rec.get("data", []):
                lvl, tr = b.get("level"), b.get("timerange")
                if not lvl or lvl[0] != 103 or lvl[1] != 2000:   # 2 m dal suolo
                    continue
                if not tr or tr[0] != 254:                       # dato ISTANTANEO
                    continue
                v = b.get("vars", {}).get(B_TEMP, {}).get("v")
                if v is None or not (223.15 <= v <= 323.15):     # range fisico (K)
                    continue
                righe.append((sid, rec["date"], v - 273.15))
                break
    return pd.DataFrame(righe, columns=["idsensore", "ts_utc", "temp_c"])


def _arpae_giornaliero(sub: pd.DataFrame) -> pd.DataFrame:
    """Da istantanei a giornaliero, coerente con ARPA Lombardia:
    (1) medie orarie; (2) min/max/media di quelle sul giorno solare locale."""
    if sub.empty:
        return pd.DataFrame(columns=["data", "idsensore", "mean", "max", "min", "count"])

    local = pd.to_datetime(sub.ts_utc, utc=True).dt.tz_convert(ARPAE_TZ)
    sub = sub.assign(
        ora=local.dt.floor("h").dt.tz_localize(None),
        giorno=local.dt.normalize().dt.tz_localize(None),
    )
    orarie = (sub.groupby(["idsensore", "giorno", "ora"])["temp_c"]
                 .mean().rename("t_ora").reset_index())
    gg = (orarie.groupby(["idsensore", "giorno"])
                .agg(mean=("t_ora", "mean"), min=("t_ora", "min"),
                     max=("t_ora", "max"), count=("t_ora", "count"))
                .reset_index()
                .rename(columns={"giorno": "data"}))
    gg["data"] = pd.to_datetime(gg["data"])
    return gg[["data", "idsensore", "mean", "max", "min", "count"]]


def load_arpae_emilia(citta: str, stations: dict,
                      data_dir: str = ".", forza: bool = False
                      ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Adattatore ARPAE. Prima esecuzione: costruisce i due CSV dai mensili
    regionali. Successive: li rilegge (a meno di forza=True)."""
    slug = _slug(citta)
    giorno_csv = os.path.join(data_dir, f"arpa_{slug}_giornaliero.csv")
    storico_csv = os.path.join(data_dir, f"arpa_{slug}_storico.csv")

    if not forza and os.path.exists(giorno_csv) and os.path.exists(storico_csv):
        print(f"[arpae] {slug}: rileggo i CSV esistenti (forza=True per rigenerare)")
        recent = pd.read_csv(giorno_csv, parse_dates=["data"])
        storico = pd.read_csv(storico_csv, parse_dates=["data"])
        recent["idsensore"] = recent.idsensore.astype(str)
        storico["idsensore"] = storico.idsensore.astype(str)
        return recent, storico

    print(f"[arpae] {slug}: rigenero dai mensili (forza={forza})")
    cache_dir = os.path.join(data_dir, "cache_arpae")
    tenere = set(stations["urban"]) | set(stations["rural"])
    if stations.get("reference"):
        tenere.add(stations["reference"])

    def raccogli(mesi: list[str]) -> pd.DataFrame:
        parti = []
        for mese in mesi:
            path = _arpae_scarica(mese, cache_dir)
            if path is None:
                continue
            sub = _arpae_estrai(path, tenere)
            if not sub.empty:
                parti.append(_arpae_giornaliero(sub))
        cols = ["data", "idsensore", "mean", "max", "min", "count"]
        return pd.concat(parti, ignore_index=True) if parti else pd.DataFrame(columns=cols)

    recent = raccogli(_arpae_mesi(2026, 2026))
    storico = raccogli(_arpae_mesi(2006, 2026))

    recent.to_csv(giorno_csv, index=False)
    storico[["idsensore", "data", "mean", "min", "max"]].to_csv(storico_csv, index=False)
    recent["idsensore"] = recent.idsensore.astype(str)
    storico["idsensore"] = storico.idsensore.astype(str)
    return recent, storico


# il registry: una stringa di config (fonte) sceglie quale adattatore eseguire
SOURCES = {
    "arpa_lombardia": load_arpa_lombardia,
    "arpae_emilia":   load_arpae_emilia,
    # "arpa_piemonte": load_arpa_piemonte,
}


def load_city_air_data(citta: str, stations: dict, data_dir: str = ".",
                       forza: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sceglie l'adattatore in base alla fonte della città e lo chiama."""
    fonte = stations.get("fonte")
    if fonte not in SOURCES:
        raise ValueError(
            f"Nessun adattatore per la fonte '{fonte}'. "
            f"Fonti disponibili: {list(SOURCES)}. "
            f"Aggiungi load_<fonte> e registralo in SOURCES."
        )
    adapter = SOURCES[fonte]
    # solo gli adapter che lo supportano ricevono 'forza' (ARPAE si', Lombardia no)
    if fonte == "arpae_emilia":
        return adapter(citta, stations, data_dir, forza=forza)
    return adapter(citta, stations, data_dir)


if __name__ == "__main__":
    import sys

    citta = sys.argv[1] if len(sys.argv) > 1 else "Milano"
    # forza=True durante il debug dell'adapter ARPAE; per Milano e' ignorato
    forza = "--rigenera" in sys.argv or citta.lower() == "bologna"

    stations = load_stations(citta)
    recent, storico = load_city_air_data(citta, stations, forza=forza)

    print(f"\n[{citta}] fonte={stations['fonte']} | "
          f"urbane={len(stations['urban'])} rurali={len(stations['rural'])}")
    if len(recent):
        print(f"recent: {len(recent)} righe, {recent.data.min()} -> {recent.data.max()}")
        for mese, anno in ((6, 2026), (7, 2025)):
            q = recent[(recent.data.dt.month == mese) & (recent.data.dt.year == anno)]
            print(f"  {mese:02d}/{anno}: {len(q)} righe, {q.idsensore.nunique()} stazioni")
    else:
        print("recent VUOTO")

    air = build_air(recent, storico, stations, slug=_slug(citta), name=citta,
                    summer_months=(6, 7, 8))
    path = export_air(air)

    # composizione effettiva del mese: chi contribuisce al divario
    m = recent[(recent.data.dt.month == 6) & (recent.data.dt.year == 2026)]
    urb_presenti = sorted(set(m.idsensore) & set(stations["urban"]))
    rur_presenti = sorted(set(m.idsensore) & set(stations["rural"]))
    print(f"\ncomposizione giugno 2026:")
    print(f"  urbane presenti: {len(urb_presenti)}/{len(stations['urban'])}  {urb_presenti}")
    print(f"  rurali presenti: {len(rur_presenti)}/{len(stations['rural'])}")

    g, e = air["gap_notturno"], air["gap_err"]
    print(f"\ndivario notturno: {g:+.1f} ± {e}°C" if g is not None
          else "\ndivario notturno: N/D")
    print(f"divario diurno:   {air['gap_diurno']:+.1f}°C")
    print(f"urb_min={air['urb_min_mean']}  rur_min={air['rur_min_mean']}")
    print(f"-> {path}")