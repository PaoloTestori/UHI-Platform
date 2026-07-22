# UHI Platform — Isola di calore urbana multi-città

Piattaforma per misurare e mappare l'isola di calore urbana su più città
italiane, a partire da una pipeline validata su Milano. Due prodotti complementari:

- **SUHII (superficie):** intensità dell'isola di calore superficiale, fenomeno
  diurno, da temperatura superficiale Landsat (contrasto urbano–rurale).
- **Aria (notturna):** isola di calore notturna da stazioni ARPA a terra,
  fenomeno complementare alla SUHII, con fisica, tempistica e fonte diverse.

## Architettura

Pipeline Python (STAC/Landsat + WorldCover + ARPA) → dati precalcolati
(`web_data/`) → frontend statico React/Vite che li serve come file.
Nessun server a runtime: il sito è interamente statico.

## Come eseguire

Backend (rigenera i dati):
    python precompute.py          # genera web_data/ per tutte le città in citta.csv
    # poi copia i dati nel frontend:
    cp web_data/* uhi-frontend/public/data/

Frontend:
    cd uhi-frontend
    npm install
    npm run dev                   # sviluppo
    npm run build                 # build statica in dist/

## Fonti dati e licenze

- **Temperatura superficiale (LST):** Landsat 8/9, USGS/NASA, via Microsoft
  Planetary Computer.
- **Copertura del suolo:** ESA WorldCover.
- **Baseline climatologica:** ERA5 / ERA5-Land (Copernicus/ECMWF), via Open-Meteo.
- **Temperatura dell'aria (stazioni al suolo):** ARPA Lombardia, tramite il
  portale Open Data di Regione Lombardia (https://dati.lombardia.it), rilasciati
  con licenza Italian Open Data License v2.0 (IODL 2.0):
  https://www.dati.gov.it/content/italian-open-data-license-v20

  I prodotti "aria" di questa piattaforma sono lavori derivati da tali dati.
  Questo progetto è indipendente e non ufficiale: non è approvato né promosso
  da ARPA Lombardia o Regione Lombardia.

## Licenza

Codice: MIT (vedi LICENSE). I dati derivati restano soggetti alle licenze
delle rispettive fonti sopra indicate.