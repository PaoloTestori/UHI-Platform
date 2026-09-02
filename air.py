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
    # nomi e note per stazione: servono al blocco per-stazione del JSON (la
    # media di classe nasconde proprio cio' che A4d e A8b hanno misurato —
    # che le stazioni di una classe NON sono intercambiabili).
    nomi = dict(zip(st.idsensore, st.nome)) if "nome" in st.columns else {}
    note = ({k: v for k, v in zip(st.idsensore, st.nota) if isinstance(v, str) and v.strip()}
            if "nota" in st.columns else {})
    return {"urban": urban, "rural": rural, "reference": reference,
            "fonte": fonte, "nomi": nomi, "note": note}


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


# Range fisico per una temperatura dell'aria in Pianura Padana. Serve a
# fermare le SENTINELLE: ARPA marca i dati mancanti con -999, e i CSV per
# stazione scaricati dal portale le contengono a migliaia (giorni senza
# misura, e sempre il giorno dopo l'ultimo disponibile). Estremi ESCLUSI:
# un minimo esattamente -30.0 e' un residuo di sentinella tagliata, non una
# misura.
MIN_FISICO, MAX_FISICO = -30.0, 45.0


def _guardia_fisica(df: pd.DataFrame, etichetta: str) -> pd.DataFrame:
    """Toglie le righe fisicamente impossibili, dicendo quante e di chi.

    PERCHE' QUI E NON NEL FILE. La regola del range fisico e' gia' in uso sul
    ramo orario, ma viveva solo nello script che costruisce i CSV: bastava
    rigenerarli in un altro modo e le sentinelle rientravano. Una sentinella
    a -999 dentro una media di classe sposta il divario di decine di gradi e
    il risultato resta plausibile abbastanza da non farsi notare (e' successo:
    divario notturno +17.6 invece di +2.6). La difesa va dove i dati passano
    SEMPRE, non dove passano una volta.
    """
    col = [c for c in ("mean", "min", "max") if c in df.columns]
    if not col:
        return df
    ok = df[col].apply(
        lambda s: pd.to_numeric(s, errors="coerce")
                    .between(MIN_FISICO, MAX_FISICO, inclusive="neither")
    ).all(axis=1)
    fuori = df[~ok]
    if len(fuori):
        print(f"[aria] {etichetta}: scartate {len(fuori)} righe fuori dal "
              f"range fisico ({MIN_FISICO:+.0f}/{MAX_FISICO:+.0f} °C)")
        per = fuori.groupby(fuori.get("nomestazione", fuori.idsensore)).size()
        for nome, n in per.sort_values(ascending=False).head(8).items():
            print(f"        {nome}: {n}")
        if len(per) > 8:
            print(f"        ... e altre {len(per) - 8} stazioni")
    return df[ok]


def meteo_notturno(lat: float, lon: float, anno_da: int,
                   anno_a: int | None = None,
                   notte_utc: tuple[int, int] = (19, 4)) -> pd.DataFrame:
    """Nuvole e vento medi della NOTTE (19-04 UTC), indicizzati per la data
    del mattino — la stessa convenzione di A2b/A4d, cosi' i regimi calcolati
    qui e nelle analisi sono lo stesso oggetto.

    L'import di climate_context e' locale di proposito: build_air resta
    agnostico alla fonte e questa funzione e' un servizio a monte, come i CSV.
    """
    from climate_context import fetch_era5

    anno_a = anno_a or anno_da
    era = fetch_era5(lat, lon, f"{anno_da}-05-25", f"{anno_a}-09-05")
    i = era.index
    giorno = i.normalize().tz_localize(None)
    # le ore dopo mezzanotte appartengono alla notte del giorno DOPO
    giorno = giorno.where(i.hour < notte_utc[1], giorno + pd.Timedelta(days=1))
    dentro = (i.hour >= notte_utc[0]) | (i.hour < notte_utc[1])
    return (era[dentro].groupby(giorno[dentro])
            .agg(nuvole=("cloud_cover", "mean"), vento=("wind_speed_10m", "mean")))


def _notti_ideali(meteo: pd.DataFrame, q: float = 0.33) -> set:
    """Le notti SERENE E CALME: intersezione dei terzili bassi di nuvole e
    vento, come in A2b/A4d.

    ATTENZIONE AI TERZILI. Vanno calcolati sullo STESSO insieme di notti che
    si analizza, non su una finestra piu' larga: chiedere "il terzile piu'
    calmo dell'estate intera" a un campione che copre solo giugno-luglio ne
    lascia passare pochissime, perche' le notti stabili si concentrano in
    agosto. Chi chiama questa funzione deve percio' passare il meteo GIA'
    ristretto alle notti in esame."""
    m = meteo.dropna(subset=["nuvole", "vento"])
    if len(m) < 10:
        return set()
    ok = (m.nuvole <= m.nuvole.quantile(q)) & (m.vento <= m.vento.quantile(q))
    return set(m.index[ok])


def _confronto_regimi(storico: pd.DataFrame, stations: dict,
                      meteo: pd.DataFrame, mesi: tuple[int, ...]) -> dict | None:
    """Il divario e i valori per stazione in DUE regimi, sullo storico
    pluriennale: tutte le notti contro le serene e calme.

    PERCHE' LO STORICO E NON L'ESTATE CORRENTE. Il regime seleziona un terzo
    scarso delle notti: su una singola estate restano poche decine di casi e
    l'errore standard mangia il segnale (A4d lavora su 611 notti di sette
    estati, di cui 82 ideali, ed e' per questo che regge). Mostrare il
    confronto sull'estate in corso significherebbe mostrare rumore.

    NOTTI COMPLETE. Si tengono solo le notti in cui TUTTE le stazioni
    classificate hanno misurato: cosi' il confronto fra stazioni e' a parita'
    di notti, e la media di classe non cambia denominatore in silenzio.
    """
    ids = [i for i in stations["urban"] + stations["rural"]]
    st = storico[storico.data.dt.month.isin(mesi) & storico.idsensore.isin(ids)]
    if st.empty:
        return None

    piv = st.pivot_table(index="data", columns="idsensore", values="min")
    presenti = [i for i in ids if i in piv.columns]
    piv = piv[presenti].dropna()
    urb = [i for i in stations["urban"] if i in presenti]
    rur = [i for i in stations["rural"] if i in presenti]
    if len(piv) < 30 or not urb or not rur:
        return None

    # terzili sulle SOLE notti complete: e' l'insieme che si analizza
    ideali = _notti_ideali(meteo.reindex(piv.index).dropna())
    if len(ideali) < 10:
        return None

    def blocco(sotto: pd.DataFrame) -> dict:
        gap = (sotto[urb].mean(axis=1) - sotto[rur].mean(axis=1))
        media_st = sotto.mean()
        mu, mr = media_st[urb].mean(), media_st[rur].mean()
        # errore dalla dispersione FRA stazioni, come _station_gap_error
        se_u = media_st[urb].std(ddof=1) / (len(urb) ** 0.5) if len(urb) > 1 else float("nan")
        se_r = media_st[rur].std(ddof=1) / (len(rur) ** 0.5) if len(rur) > 1 else float("nan")
        righe = []
        for classe, gruppo, media_cl in (("urbana", urb, mu), ("rurale", rur, mr)):
            for sid in gruppo:
                righe.append({
                    "id": str(sid),
                    "nome": stations.get("nomi", {}).get(sid, str(sid)),
                    "classe": classe,
                    "min_media": _r(media_st[sid]),
                    "scarto": _r(media_st[sid] - media_cl),
                    "notti": int(len(sotto)),
                })
        return {"gap": _r(gap.mean()),
                "err": _r((se_u ** 2 + se_r ** 2) ** 0.5),
                "notti": int(len(sotto)),
                # escursione fra le urbane: il numero di A4d, quello che si
                # apre col regime; e' IL risultato, quindi si espone
                "escursione_urbane": _r(media_st[urb].max() - media_st[urb].min(), 2),
                "stazioni": righe}

    anni = piv.index.year
    return {
        "periodo": f"{int(anni.min())}–{int(anni.max())}",
        "tutte": blocco(piv),
        "ideali": blocco(piv.loc[piv.index.isin(ideali)]),
    }


def _per_stazione(m: pd.DataFrame, stations: dict) -> list[dict]:
    """Una riga per stazione: la sua minima media estiva e lo SCARTO dalla
    media della propria classe.

    Perche' serve: il divario di citta' (+3.1) e' la definizione canonica e
    va tenuta, ma da sola nasconde il risultato piu' interessante — dentro
    ogni classe le stazioni divergono (A4d: Brera +1.01 contro Zavattari
    +0.22 nelle notti serene; A8b: Arconate fredda in ogni regime). Lo
    spread E' il risultato, non il rumore attorno alla media.

    Lo scarto e' calcolato sulla media di classe COME MEDIA DELLE STAZIONI
    (non media giornaliera), cosi' gli scarti sommano a zero dentro la classe
    e sono leggibili come "quanto questa stazione tira il gruppo".
    """
    nomi, note = stations.get("nomi", {}), stations.get("note", {})
    righe = []
    for classe, ids in (("urbana", stations["urban"]),
                        ("rurale", stations["rural"])):
        sub = m[m.idsensore.isin(ids)]
        if sub.empty:
            continue
        per_st = sub.groupby("idsensore").agg(min_media=("min", "mean"),
                                              notti=("min", "size"))
        media_classe = per_st.min_media.mean()
        for sid, r in per_st.iterrows():
            righe.append({
                "id": str(sid),
                "nome": nomi.get(sid, str(sid)),
                "classe": classe,
                "min_media": _r(r.min_media),
                "scarto": _r(r.min_media - media_classe),
                "notti": int(r.notti),
                **({"nota": note[sid]} if sid in note else {}),
            })
    return righe


def _notti_tropicali(serie_min: pd.Series, soglia: float) -> int:
    """Conta le notti con minima >= soglia (eventi sommabili tra mesi)."""
    return int((serie_min >= soglia).sum())


def build_air(recent: pd.DataFrame, storico: pd.DataFrame, stations: dict,
              slug: str, name: str,
              summer_months: tuple[int, ...] = (6, 7, 8), year: int = 2026,
              min_giorni_mese: int = 25, notte_trop: float = 20.0,
              meteo: pd.DataFrame | None = None) -> dict:
    """Costruisce il pacchetto dati 'aria' per una città (source-agnostic).

    summer_months: i mesi che compongono l'estate (giu-lug-ago di default).
    Il confronto storico (rank/anomalia) usa la FINESTRA COMUNE: l'anno corrente,
    se incompleto, e' confrontato con gli anni passati troncati alla stessa
    data di calendario (mele con mele).

    meteo: se fornito (da meteo_notturno), si calcola ANCHE il regime delle
    notti serene e calme. E' il risultato di A4d reso interattivo: mediando
    su tutte le notti la differenziazione fra le urbane si spegne (escursione
    0.42), nel regime ideale si apre (0.89). La media su tutto NON e' il
    fenomeno: e' il fenomeno diluito."""
    mesi = tuple(summer_months)

    # guardia di plausibilita' PRIMA di qualunque media: una sentinella -999
    # dentro una media di classe non fa rumore, fa un risultato sbagliato
    recent = _guardia_fisica(recent, "recent")
    storico = _guardia_fisica(storico, "storico")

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

    # --- regimi: il confronto sullo STORICO pluriennale ---------------------
    # Non sull'estate corrente: il regime tiene un terzo scarso delle notti, e
    # su una sola estate (per giunta incompleta) restano poche decine di casi.
    regimi = None
    if meteo is not None:
        try:
            regimi = _confronto_regimi(storico, stations, meteo, mesi)
        except Exception as e:            # il regime e' un di piu': non blocca
            print(f"[aria] regimi non calcolati ({type(e).__name__}: {e})")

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
        # una riga per stazione: di cosa e' fatto il divario di citta'
        "stazioni": _per_stazione(m, stations),
        # tutte le notti contro le serene e calme, sullo storico pluriennale
        # (None se manca il meteo o se lo storico e' troppo corto)
        "regimi": regimi,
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



    anni = sorted(storico.data.dt.year.unique())
    try:
        meteo = meteo_notturno(45.40, 9.15, int(anni[0]), int(anni[-1]))
    except Exception as e:
        print(f"[aria] meteo non disponibile ({e}); niente regimi")
        meteo = None
    air = build_air(recent, storico, stations, slug=_slug(citta), name=citta,
                    summer_months=(6, 7, 8), meteo=meteo)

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