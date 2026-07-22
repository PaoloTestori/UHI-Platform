"""
precompute.py — precalcolo di un catalogo di città, con i dati per il frontend.

Gira in loop sulle città (da citta.csv) chiamando pipeline.run e producendo,
per ciascuna:
  - in output/    : il GeoTIFF dell'anomalia (archivio riusabile) + metadati
  - in web_data/  : PNG + JSON che il frontend React consuma, via web_export

E l'indice web_data/catalogo.json, che è ciò che il frontend legge.

Pensato per girare da solo (anche di notte):
  - ROBUSTO: se una città fallisce, la salta, annota l'errore e prosegue.
  - RIPARTIBILE: se il PNG del frontend esiste già, la salta (resume).
  - INDICIZZATO: alla fine scrive il catalogo delle città riuscite.

La lista città sta in un file ESTERNO (citta.csv), separata dal codice.

Uso:  python precompute.py
"""
from __future__ import annotations
import os
import csv
import json
import time
from datetime import datetime

from config import DEFAULT
from pipeline import run, save, _slug
import web_export


CSV_PATH = "citta.csv"    # catalogo esterno: colonne nome,paese,priorita
OUT_DIR = "output"        # archivio: GeoTIFF + metadati
WEB_DIR = "web_data"      # dati per il frontend React (PNG + JSON + catalogo)
RESOLUTION = 100          # anteprima veloce; alza a 30 per la qualità piena
FOLIUM_MAPS = False       # mappe folium di controllo (il frontend è React)


def load_cities(csv_path: str = CSV_PATH) -> list[str]:
    """Legge il catalogo dal CSV e restituisce le query 'Città, Paese',
    ordinate per priorità crescente (1 = prima)."""
    if not os.path.exists(csv_path):
        raise FileNotFoundError(
            f"Catalogo città non trovato: {csv_path}. "
            f"Crea un CSV con colonne nome,paese,priorita."
        )
    rows = []
    with open(csv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            nome = (r.get("nome") or "").strip()
            paese = (r.get("paese") or "").strip()
            if not nome:
                continue
            try:
                prio = int(r.get("priorita") or 999)
            except ValueError:
                prio = 999
            rows.append((prio, f"{nome}, {paese}" if paese else nome))
    rows.sort(key=lambda x: x[0])
    return [q for _, q in rows]


def _already_done(slug: str, web_dir: str) -> bool:
    # ancora sul deliverable del frontend: il PNG dell'overlay
    return os.path.exists(os.path.join(web_dir, f"{slug}_overlay.png"))


# le chiavi "leggere" della voce di catalogo (per il frontend)
_CAT_KEYS = ("name", "slug", "suhii", "center", "start_year", "end_year",
            "sparse", "n_scenes", "mountain")


def _entry_from_bundle(bundle: dict) -> dict:
    """Estrae dal JSON completo di una città la voce leggera per l'indice.
    Tollerante ai JSON vecchi: le chiavi aggiunte dopo (es. 'mountain') possono
    mancare in un resume misto, quindi si usa .get con un default neutro."""
    return {k: bundle.get(k, False if k == "mountain" else None) for k in _CAT_KEYS}


def precompute(cities: list[str] | None = None, csv_path: str = CSV_PATH,
               out_dir: str = OUT_DIR, web_dir: str = WEB_DIR,
               resolution: int = RESOLUTION, folium_maps: bool = FOLIUM_MAPS,
               resume: bool = True) -> dict:
    """Precalcola tutte le città; isola i fallimenti; scrive i dati per il frontend."""
    if cities is None:
        cities = load_cities(csv_path)

    cfg = DEFAULT.at_resolution(resolution)
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(web_dir, exist_ok=True)

    entries, fallite = [], []
    t0 = time.perf_counter()

    for i, city in enumerate(cities, 1):
        slug = _slug(city)
        avvio = datetime.now()
        print(f"\n[{i}/{len(cities)}] {city}  —  inizio {avvio:%H:%M:%S}")

        if resume and _already_done(slug, web_dir):
            print("  già fatto, salto (resume)")
            bundle_path = os.path.join(web_dir, f"{slug}.json")
            if os.path.exists(bundle_path):
                with open(bundle_path, encoding="utf-8") as f:
                    entries.append(_entry_from_bundle(json.load(f)))
            continue

        t_city = time.perf_counter()
        try:
            result = run(city, cfg, verbose=True)
            # archivio: GeoTIFF (+ mappa folium solo se richiesta)
            save(result, out_dir=out_dir, make_map=folium_maps)
            # dati per il frontend: PNG + JSON, e voce di catalogo
            entries.append(web_export.export_city(result, web_dir))
        except Exception as e:
            print(f"  X FALLITA: {e}")
            fallite.append({"name": city, "error": str(e)})

        fine = datetime.now()
        muro = time.perf_counter() - t_city
        print(f"  fine {fine:%H:%M:%S}  —  {muro:.1f}s all'orologio "
              f"(inclusi scrittura file e attese di rete)")

    # indice del catalogo (per il frontend) + registro dei fallimenti
    cat = web_export.write_catalog(entries, web_dir)
    if fallite:
        with open(os.path.join(web_dir, "fallite.json"), "w", encoding="utf-8") as f:
            json.dump(fallite, f, indent=2, ensure_ascii=False)

    dt = time.perf_counter() - t0
    print(f"\n{'='*48}")
    print(f"Precalcolo finito in {dt/60:.1f} min: "
          f"{len(entries)} riuscite, {len(fallite)} fallite.")
    if fallite:
        print("Fallite:", ", ".join(c["name"] for c in fallite))
    print(f"Dati frontend in '{web_dir}/', indice -> {cat}")

    return {"riuscite": entries, "fallite": fallite}


if __name__ == "__main__":
    precompute()
