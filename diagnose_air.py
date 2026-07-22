"""
diagnose_air.py — chi tira giù la media urbana e chi tira su quella rurale.

Non è parte della pipeline: è uno strumento di ispezione. Serve a decidere gli
override guardando i DATI, invece di muovere le soglie finché il numero piace.

Stampa tre cose:

  1. TABELLA PER STAZIONE — classe, i due punteggi di costruito (1 km e 5 km) e
     la minima notturna media del mese. È qui che si vede se una stazione
     "rurale" è davvero fredda come la campagna, o se è calda come la città.

  2. GLI ESTREMI — media notturna del nucleo urbano, della campagna, e il
     divario. È il numero che finisce nel prodotto.

  3. LASCIA-FUORI-UNA (leave-one-out) — per ogni stazione: quanto diventa il
     divario se la togli. È la misura di quanto il risultato dipende da una
     singola centralina. Se togliendo una stazione il divario si muove di mezzo
     grado, quella stazione sta decidendo il risultato da sola: o la si
     giustifica, o la si esclude — ma consapevolmente.

Uso:  python diagnose_air.py
"""
from __future__ import annotations

import pandas as pd

from air import load_stations, load_city_air_data, _slug


def station_month(recent: pd.DataFrame, month: int = 6, year: int = 2026) -> pd.DataFrame:
    """Per ogni stazione: minima notturna media, massima diurna media, giorni."""
    m = recent[(recent.data.dt.month == month) & (recent.data.dt.year == year)]
    return (m.groupby("idsensore")
              .agg(t_min=("min", "mean"), t_max=("max", "mean"),
                   giorni=("data", "count"))
              .reset_index())


def _gap(tab: pd.DataFrame, urb: list[str], rur: list[str]) -> tuple:
    """Divario notturno fra due insiemi di stazioni (media delle minime)."""
    u = tab[tab.idsensore.isin(urb)].t_min.mean()
    r = tab[tab.idsensore.isin(rur)].t_min.mean()
    return u, r, u - r


def diagnose(citta: str = "Milano", stazioni_csv: str = "stazioni.csv",
             data_dir: str = ".", month: int = 6, year: int = 2026) -> pd.DataFrame:
    stations = load_stations(citta, stazioni_csv)
    recent, _ = load_city_air_data(citta, stations, data_dir)
    tab = station_month(recent, month, year)

    # la configurazione risolta (classe già tiene conto dell'override)
    cfgst = pd.read_csv(stazioni_csv, dtype={"idsensore": str})
    cfgst = cfgst[cfgst.citta.str.strip().str.lower() == citta.strip().lower()]
    keep = ["idsensore", "nome", "classe"]
    for c in ("score", "score_aggl"):
        if c in cfgst.columns:
            keep.append(c)
    tab = tab.merge(cfgst[keep], on="idsensore", how="left")

    urb = stations["urban"]
    rur = stations["rural"]

    # --- 1. tabella per stazione -----------------------------------------
    print(f"\n=== {citta} — {month:02d}/{year}: stazioni, contesto, notte ===\n")
    print("%-26s %-8s %6s %6s %8s %6s" % ("stazione", "classe", "1 km", "5 km",
                                          "notte", "gg"))
    print("-" * 66)
    for _, r in tab.sort_values("t_min", ascending=False).iterrows():
        def pc(v):
            return "  n/d" if pd.isna(v) else f"{float(v)*100:4.0f}%"
        s1 = pc(r.get("score")) if "score" in tab else "  n/d"
        s5 = pc(r.get("score_aggl")) if "score_aggl" in tab else "  n/d"
        print("%-26s %-8s %6s %6s %7.1f° %5d" % (
            str(r.get("nome", r.idsensore))[:26], str(r.classe), s1, s5,
            r.t_min, r.giorni))

    # --- 2. gli estremi ---------------------------------------------------
    u, rr, gap = _gap(tab, urb, rur)
    print(f"\n=== gli estremi ===")
    print(f"  nucleo urbano ({len(urb)} staz.) : {u:5.1f}° di notte")
    print(f"  campagna      ({len(rur)} staz.) : {rr:5.1f}° di notte")
    print(f"  DIVARIO NOTTURNO             : {gap:+.1f}°C")

    # --- 3. lascia-fuori-una ---------------------------------------------
    print(f"\n=== lascia-fuori-una: quanto pesa ogni stazione ===")
    print("  (divario se TOGLI quella stazione — scarto dal divario attuale)\n")
    nomi = dict(zip(tab.idsensore, tab.get("nome", tab.idsensore)))
    for etichetta, pool in (("URBANE", urb), ("RURALI", rur)):
        print(f"  {etichetta}")
        for sid in pool:
            u2 = [x for x in urb if x != sid]
            r2 = [x for x in rur if x != sid]
            if not u2 or not r2:
                continue
            _, _, g2 = _gap(tab, u2, r2)
            print("    senza %-24s -> %+.1f°C  (%+.1f)" % (
                str(nomi.get(sid, sid))[:24], g2, g2 - gap))
        print()

    return tab


if __name__ == "__main__":
    diagnose()
