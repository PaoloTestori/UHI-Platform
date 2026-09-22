"""
export_storico.py — dai .npz agli overlay per il frontend. Nessuna rete.

Produce in storico/web/:
  <anno>_corretta.png   overlay RGBA della LST corretta all'orario di rif.
  <anno>_grezza.png     stessa cosa, come osservata (per il toggle)
  <anno>_copertura.png  quanti sguardi ha ogni pixel
  manifest.json         bounds, scala colore, anni con verdetto e numeri
  serie.json            le due linee: LST assoluta che sale, SUHII piatta

SCELTE.

1. SCALA DI COLORE FISSA per tutti gli anni, calcolata sui PIXEL e non
   sulle mediane annuali (che darebbero un intervallo troppo stretto in
   mezzo e troppo largo agli estremi). Se ogni anno si normalizzasse sui
   propri estremi, l'animazione non direbbe nulla: il colore deve
   significare la stessa temperatura in ogni fotogramma.

2. PIXEL SOTTO SOGLIA TRASPARENTI. Un pixel con meno di SOGLIA_SGUARDI
   osservazioni non e' una mediana, e' un'osservazione singola travestita.
   Gli anni magri devono apparire BUCATI, non finti: e' la regola "bianco
   invece che interpolato" portata al singolo pixel. Il 1987 restera'
   coperto al 35%, ed e' giusto cosi'.

3. RIPROIEZIONE A EPSG:4326 perche' Leaflet ragiona in gradi, con NaN
   trasparenti (la stessa tecnica di viz.py: senza nodata=NaN gli angoli
   del quadrilatero UTM ruotato si riempirebbero di zeri).

4. DUE VERSIONI, corretta e grezza. Pesano poco e la trasparenza sulla
   correzione oraria e' il differenziatore del progetto: si mostra il
   dato come osservato E come standardizzato, dichiarando la differenza.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
import xarray as xr
import matplotlib
import matplotlib.image
import rioxarray  # noqa: F401  (registra l'accessor .rio)

FUORI = Path("storico")
WEB = FUORI / "web"
SOGLIA_SGUARDI = 3
PASSO_VALORI = 3          # sottocampionamento della griglia leggibile al clic
CMAP = "inferno"                  # sequenziale: e' una temperatura assoluta
CMAP_COP = "viridis"
PERC = (1, 99)                    # percentili dei pixel per la scala colore


def griglia_xr(a, meta):
    """DataArray georeferenziato dai valori e dai metadati di griglia."""
    tr = meta["transform"]
    ny, nx = a.shape
    x = tr[2] + tr[0] * (np.arange(nx) + 0.5)
    y = tr[5] + tr[4] * (np.arange(ny) + 0.5)
    da = xr.DataArray(a, dims=("y", "x"), coords={"y": y, "x": x})
    return da.rio.write_crs(f"EPSG:{meta['epsg']}").rio.write_nodata(np.nan)


def in_gradi(a, meta):
    return griglia_xr(a, meta).rio.reproject("EPSG:4326", nodata=np.nan)


def png(arr, percorso, vmin, vmax, cmap):
    """RGBA con i NaN trasparenti."""
    norm = matplotlib.colors.Normalize(vmin=vmin, vmax=vmax)
    rgba = matplotlib.colormaps[cmap](norm(arr))
    rgba[~np.isfinite(arr)] = [0, 0, 0, 0]
    matplotlib.image.imsave(percorso, (rgba * 255).astype("uint8"))
    return percorso.stat().st_size


# ------------------------------------------------------------------ setup
WEB.mkdir(parents=True, exist_ok=True)
meta = json.loads((FUORI / "griglia.json").read_text())
msk = np.load(FUORI / "maschere.npz")
u_msk, r_msk = msk["urbano"], msk["rurale"]

# Ritaglio alla zona di studio (comune + anello), come la mappa SUHII: tutte
# le statistiche dichiarate sono calcolate li' dentro, quindi mostrare gli
# angoli del rettangolo — che e' solo il bounding box di download — farebbe
# leggere come risultato dei pixel che non entrano in nessun numero.
# La maschera la scrive maschera_zona.py; senza, si esporta il rettangolo.
zona = msk["zona"] if "zona" in msk else None
if zona is None:
    print("[attenzione] maschere.npz non ha la chiave 'zona': overlay "
          "rettangolari. Lancia maschera_zona.py per il ritaglio.")

import pandas as pd
rie = (pd.read_csv(FUORI / "riepilogo.csv")
         .drop_duplicates(subset="anno").sort_values("anno"))
anni = [int(a) for a in rie.anno if (FUORI / f"{a}.npz").exists()]
print(f"anni con griglia: {len(anni)} ({anni[0]}-{anni[-1]})")

# --------------------------------------- prima passata: la scala di colore
campioni = []
for anno in anni:
    z = np.load(FUORI / f"{anno}.npz")
    a = z["corretta"].astype("float32")
    a[z["conteggio"] < SOGLIA_SGUARDI] = np.nan
    if zona is not None:
        a[~zona] = np.nan
    v = a[np.isfinite(a)]
    if v.size:
        campioni.append(np.random.default_rng(anno).choice(
            v, size=min(20000, v.size), replace=False))
tutti = np.concatenate(campioni)
lo, hi = np.percentile(tutti, PERC)
VMIN, VMAX = float(np.floor(lo)), float(np.ceil(hi))
print(f"\nscala di colore dai PIXEL: p{PERC[0]} {lo:.1f} · p{PERC[1]} {hi:.1f} "
      f"-> fissata a {VMIN:.0f} / {VMAX:.0f} °C")
print(f"  (per confronto, le mediane annuali stanno fra "
      f"{rie.t_rur.min():.0f} e {rie.t_urb.max():.0f})")

cnt_max = 0
for anno in anni:
    cnt_max = max(cnt_max, int(np.load(FUORI / f"{anno}.npz")["conteggio"].max()))
print(f"scala copertura: 0 - {cnt_max} sguardi\n")

# ------------------------------------------------------------- esportazione
voci, peso = [], 0
for anno in anni:
    z = np.load(FUORI / f"{anno}.npz")
    cnt = z["conteggio"]
    sotto = cnt < SOGLIA_SGUARDI
    r = rie[rie.anno == anno].iloc[0]

    griglie = {}
    for nome, chiave in (("corretta", "corretta"), ("grezza", "grezza")):
        a = z[chiave].astype("float32").copy()
        a[sotto] = np.nan
        if zona is not None:
            a[~zona] = np.nan
        g = in_gradi(a, meta).values
        griglie[nome] = g
        peso += png(g, WEB / f"{anno}_{nome}.png", VMIN, VMAX, CMAP)

    c = cnt.astype("float32")
    if zona is not None:
        c[~zona] = np.nan
    c = in_gradi(c, meta).values
    peso += png(c, WEB / f"{anno}_copertura.png", 0, cnt_max, CMAP_COP)

    # griglia "congelata" per la lettura al clic, sottocampionata: e' la
    # stessa tecnica di viz.py/CityMap, qui in un file per anno caricato solo
    # al primo clic (come il profilo orario del ramo aria). ~60 KB gzippati.
    def sub(a, intero=False):
        v = a[::PASSO_VALORI, ::PASSO_VALORI]
        v = np.where(np.isfinite(v), np.round(v, 0 if intero else 1), None)
        return v.tolist()

    gb = in_gradi(z["corretta"].astype("float32"), meta).rio.bounds()
    (WEB / f"{anno}_valori.json").write_text(json.dumps({
        "bounds": [gb[1], gb[0], gb[3], gb[2]],      # [sud, ovest, nord, est]
        "passo_m": meta["risoluzione_m"] * PASSO_VALORI,
        "corretta": sub(griglie["corretta"]),
        "grezza": sub(griglie["grezza"]),
        "conteggio": sub(c, intero=True),
    }))
    peso += (WEB / f"{anno}_valori.json").stat().st_size

    voci.append(dict(
        anno=anno, verdetto=str(r.verdetto), scene=int(r.usate),
        ora_utc=round(float(r.ora), 2),
        urbana=round(float(r.t_urb), 2),
        urbana_corretta=round(float(r.t_urb_corr), 2),
        rurale=round(float(r.t_rur), 2), suhii=round(float(r.suhii), 2),
        copertura=round(float((~sotto)[zona].mean() if zona is not None
                              else (~sotto).mean()), 3),
        sguardi_mediani=int(np.median(cnt[u_msk | r_msk]))))
    print(f"  {anno} {r.verdetto:<8} copertura {voci[-1]['copertura']:.0%}")

# bounds in gradi: si prendono da una griglia riproiettata qualunque
z = np.load(FUORI / f"{anni[0]}.npz")
g = in_gradi(z["corretta"].astype("float32"), meta)
ovest, sud, est, nord = [float(v) for v in g.rio.bounds()]

pubbl = rie[rie.verdetto == "annuale"]
d1 = pubbl[pubbl.anno <= pubbl.anno.min() + 9].t_urb_corr.mean()
d2 = pubbl[pubbl.anno >= pubbl.anno.max() - 9].t_urb_corr.mean()
g1 = pubbl[pubbl.anno <= pubbl.anno.min() + 9].t_urb.mean()
g2 = pubbl[pubbl.anno >= pubbl.anno.max() - 9].t_urb.mean()

(WEB / "manifest.json").write_text(json.dumps({
    "citta": "Milano",
    "prodotto": "LST estiva mediana (giugno-agosto), Landsat C2L2",
    "risoluzione_m": meta["risoluzione_m"],
    "bounds_4326": [sud, ovest, nord, est],
    # i colori si mandano al frontend come lista di hex, non come nome di
    # colormap: e' la convenzione gia' usata da CityMap (city.legend_colors),
    # e permette di costruire il gradiente CSS senza dipendenze lato JS.
    "scala_colore": {"min": VMIN, "max": VMAX, "unita": "°C",
                     "colori": [matplotlib.colors.rgb2hex(
                         matplotlib.colormaps[CMAP](i / 8)) for i in range(9)]},
    "scala_copertura": {"min": 0, "max": cnt_max, "unita": "sguardi",
                        "colori": [matplotlib.colors.rgb2hex(
                            matplotlib.colormaps[CMAP_COP](i / 8))
                            for i in range(9)]},
    "soglia_sguardi": SOGLIA_SGUARDI,
    "correzione_oraria": {
        "ora_riferimento_utc": meta["ora_riferimento_utc"],
        "tasso_c_per_ora": meta["tasso_correzione_c_ora"],
        "incertezza_c_per_ora": 1.3,
        "nota": ("additiva e uniforme sui pixel: non altera la SUHII, "
                 "che resta il prodotto non corretto")},
    "delta": {"prima": f"{int(pubbl.anno.min())}-{int(pubbl.anno.min()) + 9}",
              "dopo": f"{int(pubbl.anno.max()) - 9}-{int(pubbl.anno.max())}",
              "corretto": round(float(d2 - d1), 1),
              "grezzo": round(float(g2 - g1), 1)},
    "anni": voci,
}, indent=2, ensure_ascii=False))

(WEB / "serie.json").write_text(json.dumps({
    "nota": ("due linee sullo stesso grafico: la LST assoluta sale, la "
             "SUHII no. E' la ragione per cui i due prodotti non sono "
             "intercambiabili."),
    "punti": [{"anno": v["anno"], "lst": v["urbana_corretta"],
               "suhii": v["suhii"], "verdetto": v["verdetto"]}
              for v in voci],
}, indent=2, ensure_ascii=False))

print(f"\nscritti {len(anni) * 3} PNG + manifest.json + serie.json "
      f"in {WEB} ({peso / 1e6:.1f} MB)")
print(f"\nCARD DEL DELTA: corretto {d2 - d1:+.1f} °C · grezzo {g2 - g1:+.1f} °C")
print("  la differenza fra i due e' la quota che era orologio: va dichiarata")
print("  accanto al numero, non nascosta.")
