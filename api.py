"""
api.py — il server che espone i dati della piattaforma al frontend.

Il frontend React e il backend Python sono due programmi separati: non possono
chiamarsi le funzioni a vicenda. Comunicano via HTTP. Questo server è lo
"sportello" del backend: riceve richieste dal frontend e risponde con i dati.

Espone tre cose, tutte lette da web_data/ (prodotta da precompute.py):
  GET /api/catalog        -> la lista delle città pronte (indice)
  GET /api/city/{slug}    -> il pacchetto completo di una città (JSON)
  GET /overlays/<file>.png -> le immagini overlay (file statici)

Avvio:  uvicorn api:app --reload     (oppure: python api.py)
"""
import os
import json

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

# cartella dei dati del frontend (configurabile via variabile d'ambiente)
WEB_DIR = os.environ.get("UHI_WEB_DIR", "web_data")
os.makedirs(WEB_DIR, exist_ok=True)

app = FastAPI(title="UHI Platform API", version="0.1.0")

# --- CORS ------------------------------------------------------------------
# Il browser, per sicurezza, blocca le chiamate tra ORIGINI diverse: il
# frontend gira su http://localhost:5173, l'API su http://localhost:8000 —
# origini diverse (porta diversa). Qui autorizziamo esplicitamente il frontend
# di sviluppo a chiamare l'API. In produzione si mette il dominio reale.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def _read_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# --- endpoint: dati dinamici (JSON) ----------------------------------------
@app.get("/api/catalog")
def catalog():
    """La lista delle città pronte (indice del catalogo), con il flag has_air."""
    path = os.path.join(WEB_DIR, "catalogo.json")
    if not os.path.exists(path):
        return []
    entries = _read_json(path)
    # has_air: il prodotto aria è OPZIONALE (solo le città con stazioni) e vive di
    # vita propria — air.py lo scrive quando gli pare, precompute.py non lo sa.
    # Lo rileviamo qui guardando i file invece di fissarlo nel catalogo: così
    # l'ordine in cui girano i due moduli non conta e il flag non diventa mai vecchio.
    for e in entries:
        e["has_air"] = os.path.exists(
            os.path.join(WEB_DIR, f"{e['slug']}_air.json"))
    return entries


@app.get("/api/city/{slug}/air")
def city_air(slug: str):
    """Il prodotto aria: serie urbano/rurale + climatologia di giugno.
    Presente solo per le città con copertura di stazioni a terra."""
    path = os.path.join(WEB_DIR, f"{slug}_air.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404,
                            detail=f"Nessun dato aria per: {slug}")
    return _read_json(path)


@app.get("/api/city/{slug}")
def city(slug: str):
    """Il pacchetto completo di una città: bounds, metadati, legenda, griglia."""
    path = os.path.join(WEB_DIR, f"{slug}.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"Città non trovata: {slug}")
    return _read_json(path)


# --- file statici: le immagini overlay -------------------------------------
# Le immagini sono solo file: non serve logica, si servono direttamente.
# /overlays/milano_overlay.png -> web_data/milano_overlay.png
app.mount("/overlays", StaticFiles(directory=WEB_DIR), name="overlays")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)
