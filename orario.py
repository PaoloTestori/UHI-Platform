"""
orario.py — il profilo orario urbano/rurale per il ciclo giornaliero dell'UHI.

Il prodotto aria (air.py) lavora sul giornaliero: una minima e una massima per
giorno. Qui si conserva il passo orario, che serve a una cosa sola ma preziosa:
mostrare il ciclo di Oke su un giorno reale — le due curve che convergono nel
pomeriggio e divergono di notte.

Fonte: i CSV orari scaricati dal portale ARPA Lombardia, uno per stazione,
colonne "Id Sensore, Data-Ora, Medio" (con BOM e spazi nell'intestazione).
Le classi urbana/rurale vengono da stazioni.csv, come nel resto della piattaforma.

Due convenzioni non negoziabili, entrambe con conseguenze visibili a schermo:

  ORA SOLARE. ARPA Lombardia pubblica sempre in UTC+1, tutto l'anno. Le "00:00"
  del dato sono l'01:00 dell'orologio milanese d'estate. Non si converte qui: si
  dichiara, e il frontend etichetta di conseguenza.

  FINESTRA 15->14, ETICHETTATA COL MATTINO. Ogni profilo va dalle 15:00 di un
  giorno alle 14:00 del successivo, così la notte resta intera invece di essere
  spezzata a mezzanotte. La chiave e' il giorno in cui cade il MATTINO, perche'
  e' quello il giorno la cui minima l'utente ha cliccato nel grafico. Costo:
  il primo giorno della serie non ha profilo (manca il pomeriggio precedente).
"""
from __future__ import annotations
import datetime as dt
import glob
import json
import os

import pandas as pd

from air import (_arpae_estrai, _arpae_mesi, _arpae_scarica, _slug,
                 load_stations)

# ARPA marca le misure non valide con -999; il range fisico le toglie insieme a
# qualsiasi altro assurdo. Filtro applicato alla SINGOLA lettura, mai alla media:
# una stazione a -999 su quattro sposta la media urbana di -256 gradi.
T_MIN, T_MAX = -30.0, 45.0

ORA_TAGLIO = 15          # la finestra parte dalle 15:00 (ora solare)
FUSO = "solare (UTC+1)"

UTC_PIU_1 = dt.timezone(dt.timedelta(hours=1))   # ora solare fissa

# Avvertenze specifiche di una citta', mostrate dal pannello quando ci sono.
NOTE = {
    "Bologna": ("Delle due stazioni urbane, Torre Asinelli ha il sensore a ~90 m "
                "dal suolo: di notte concorda con l'altra, di giorno legge aria "
                "piu' fresca perche' sta sopra lo strato a contatto col suolo."),
}

def leggi_cartella(cartella: str) -> pd.DataFrame:
    """Tutti i CSV orari di una cartella in un unico frame lungo.

    Ritorna colonne (idsensore, ts, t). Il nome del file non conta: la stazione
    e' identificata dalla colonna 'Id Sensore', che e' la chiave di stazioni.csv.
    """
    files = sorted(glob.glob(os.path.join(cartella, "*.csv")))
    if not files:
        raise FileNotFoundError(f"Nessun CSV in {cartella}")

    pezzi = []
    for f in files:
        d = pd.read_csv(f, encoding="utf-8-sig")
        d.columns = [c.strip() for c in d.columns]
        mancanti = {"Id Sensore", "Data-Ora", "Medio"} - set(d.columns)
        if mancanti:
            raise ValueError(f"{os.path.basename(f)}: colonne mancanti {mancanti}")
        pezzi.append(pd.DataFrame({
            "idsensore": d["Id Sensore"].astype(str).str.strip(),
            "ts": pd.to_datetime(d["Data-Ora"], format="%Y/%m/%d %H:%M"),
            "t": pd.to_numeric(d["Medio"], errors="coerce"),
        }))

    df = pd.concat(pezzi, ignore_index=True)
    df["t"] = df["t"].where(df["t"].between(T_MIN, T_MAX))   # sentinel -> NaN
    return df.drop_duplicates(subset=["idsensore", "ts"]).sort_values(["idsensore", "ts"])


def medie_orarie(df: pd.DataFrame, stations: dict) -> pd.DataFrame:
    """Medie orarie per classe, col numero di stazioni che le sostengono.

    Il conteggio non e' decorativo: quando una stazione va in sentinel la media
    cambia denominatore in silenzio, e un gradino nel divario sembra fisica
    mentre e' anagrafica. Chi legge il profilo deve poterlo sapere.
    """
    def classe(ids: list[str], nome: str) -> pd.DataFrame:
        sub = df[df.idsensore.isin(ids)]
        if sub.empty:
            raise ValueError(f"Nessun dato per le stazioni {nome}: {ids}")
        return sub.groupby("ts")["t"].agg(**{f"t_{nome}": "mean", f"n_{nome}": "count"})

    out = classe(stations["urban"], "urb").join(classe(stations["rural"], "rur"), how="inner")
    out["uhi"] = out["t_urb"] - out["t_rur"]
    return out.reset_index()


def profili(orarie: pd.DataFrame) -> dict:
    """Spezza la serie in finestre 15:00 -> 14:00, indicizzate dal giorno del mattino."""
    d = orarie.copy()
    # sottrarre 15 ore porta il pomeriggio nel giorno precedente; +1 giorno
    # riporta l'etichetta sul mattino, che e' il giorno cliccato nel grafico.
    d["giorno"] = (d.ts - pd.Timedelta(hours=ORA_TAGLIO)).dt.normalize() + pd.Timedelta(days=1)

    out = {}
    for giorno, s in d.groupby("giorno"):
        if len(s) < 24:          # finestre monche: i due bordi della serie
            continue
        s = s.sort_values("ts")
        out[giorno.strftime("%Y-%m-%d")] = {
            "t0": s.ts.iloc[0].strftime("%Y-%m-%dT%H:%M"),
            "urb": [None if pd.isna(v) else round(v, 1) for v in s.t_urb],
            "rur": [None if pd.isna(v) else round(v, 1) for v in s.t_rur],
            "n_urb": [int(v) for v in s.n_urb],
            "n_rur": [int(v) for v in s.n_rur],
        }
    return out

def leggi_arpae(stations: dict, data_dir: str = ".",
                anno: int = 2026, mesi_estivi=("06", "07", "08")) -> pd.DataFrame:
    """Il ramo Emilia: da letture istantanee a medie orarie, in UTC+1 fisso.

    Le ore di Bologna sono RICOSTRUITE, non pubblicate: e' lo stesso stadio che
    _arpae_giornaliero calcola e poi collassa. Qui viene trattenuto.

    Il fuso e' UTC+1 fisso e non Europe/Rome, per allinearsi ad ARPA Lombardia:
    diversamente i cicli delle due citta' risulterebbero sfasati di un'ora
    d'estate, e sembrerebbe clima mentre e' convenzione di orologio. Il
    giornaliero resta su Europe/Rome, perche' li' il giorno e' quello civile.
    """
    cache_dir = os.path.join(data_dir, "cache_arpae")
    tenere = set(stations["urban"]) | set(stations["rural"])

    parti = []
    for mese in [m for m in _arpae_mesi(anno, anno) if str(m)[-2:] in mesi_estivi]:
        path = _arpae_scarica(mese, cache_dir)
        if path is None:
            print(f"  ! mensile {mese} non disponibile: la serie si ferma prima")
            continue
        sub = _arpae_estrai(path, tenere)
        if not sub.empty:
            parti.append(sub)
    if not parti:
        raise FileNotFoundError("nessun mensile ARPAE utilizzabile")

    ist = pd.concat(parti, ignore_index=True)
    local = pd.to_datetime(ist.ts_utc, utc=True).dt.tz_convert(UTC_PIU_1)
    ist = ist.assign(ts=local.dt.floor("h").dt.tz_localize(None))
    return (ist.groupby(["idsensore", "ts"])["temp_c"].mean()
               .rename("t").reset_index())

def build_orario(citta: str, origine: str | None = None,
                 stations: dict | None = None, data_dir: str = ".") -> dict:
    """Il prodotto completo. `origine` e' la cartella dei CSV per ARPA Lombardia;
    per ARPAE si ignora, perche' i dati vengono dai mensili in cache."""
    stations = stations or load_stations(citta)
    fonte = stations.get("fonte")

    if fonte == "arpae_emilia":
        df = leggi_arpae(stations, data_dir)
    else:
        df = leggi_cartella(origine or f"orari_{_slug(citta)}")

    noti = set(stations["urban"]) | set(stations["rural"])
    trovati = set(df.idsensore.unique())
    if trovati - noti:
        print(f"  ! sensori nel dato ma non in stazioni.csv: {sorted(trovati - noti)}")
    assenti = noti - trovati
    if assenti:
        print(f"  ! {len(assenti)} stazioni classificate senza dato orario")

    orarie = medie_orarie(df, stations)
    g = profili(orarie)
    return {
        "citta": citta,
        "slug": _slug(citta),
        "fuso": FUSO,
        "finestra": f"{ORA_TAGLIO}:00 -> {ORA_TAGLIO - 1}:00 del giorno seguente",
        # le stazioni ATTIVE, non le classificate: Bologna ne dichiara 40 rurali
        # e ne ha 6 nel dato, e confrontare con 40 marcherebbe ogni ora incompleta.
        "n_urbane": len(trovati & set(stations["urban"])),
        "n_rurali": len(trovati & set(stations["rural"])),
        "nota": NOTE.get(citta),
        "giorni": g,
    }


def export_orario(orario: dict, out_dir: str = "web_data") -> str:
    """Scrive <slug>_orario.json accanto agli altri dati del frontend."""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{orario['slug']}_orario.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(orario, f, ensure_ascii=False, separators=(",", ":"))
    return path


if __name__ == "__main__":
    import sys

    citta = sys.argv[1] if len(sys.argv) > 1 else "Milano"
    origine = sys.argv[2] if len(sys.argv) > 2 else None
    o = build_orario(citta, origine)
    giorni = o["giorni"]
    print(f"{o['citta']}: {len(giorni)} profili completi "
          f"({o['n_urbane']} urbane, {o['n_rurali']} rurali), ore in {o['fuso']}")
    if not giorni:
        raise SystemExit("nessun profilo completo: controlla la copertura dei CSV")

    chiavi = sorted(giorni)
    print(f"dal {chiavi[0]} al {chiavi[-1]}")
    print("scritto", export_orario(o))

    # ore con classe incompleta: quelle che il frontend dovra' marcare
    incomplete = [(k, i) for k in chiavi for i in range(24)
                  if giorni[k]["n_urb"][i] < o["n_urbane"]
                  or giorni[k]["n_rur"][i] < o["n_rurali"]]
    print(f"ore con stazioni mancanti: {len(incomplete)}")

    # il ciclo di Oke mediato su tutti i profili: la prova che il dato regge
    import statistics as st
    print("\nUHI media per posizione nella finestra (ora solare):")
    for i in range(24):
        vals = [giorni[k]["urb"][i] - giorni[k]["rur"][i] for k in chiavi
                if giorni[k]["urb"][i] is not None and giorni[k]["rur"][i] is not None]
        ora = (ORA_TAGLIO + i) % 24
        m = st.mean(vals)
        print(f"  {ora:02d}:00  {m:+5.2f}  {'#' * max(0, round(m * 8))}")
