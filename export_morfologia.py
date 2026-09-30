"""
export_morfologia.py — lo strato morfologia per la mappa. Nessuna rete.

COSA PRODUCE, in storico/web/:
  morf_<vista>.png      sei overlay RGBA in EPSG:4326, NaN trasparenti
  morfologia.json       manifest: riquadro, scale di colore, numeri del modello
  morfologia_valori.json  le sei griglie ritagliate, per la lettura al clic

LE SEI VISTE, in due famiglie.

  IL MODELLO — tre immagini che si leggono in fila:
    osservata   la LST estiva mediana, com'e'
    prevista    quello che il modello spiega
    avanzo      osservata meno prevista: cio' che resta inspiegato

  LE VARIABILI — i tre predittori che pesano di piu':
    svf         quanto cielo vede la cella
    lambda_p    quanta parte della cella e' costruita
    ndvi        quanto verde c'e'

DUE DOMINI, E VANNO TENUTI DISTINTI.

  Le VARIABILI e l'OSSERVATA sono MISURE: esistono in ogni cella del
  comune dove il DBT ha dati e il satellite ha una risposta. Si disegnano
  su tutto il comune, parchi compresi. Non c'e' niente da stimare.

  PREVISTA e AVANZO sono un MODELLO, e un modello ha un dominio. Il suo e'
  "le celle urbane del comune" (dominio B di modello_esteso.py): 10.096
  celle, comprese le 1.813 urbane senza edifici, che entrano con
  l'interruttore `senza_edifici`. I parchi restano fuori — allargando fino
  a loro (dominio D) lambda_p smette di contare e il verde cambia segno:
  il modello risponderebbe a un'altra domanda.

  Nella mappa questo si VEDE: l'osservata copre tutto, la prevista si
  ferma alla citta' costruita. E' il dominio del modello, disegnato.

IL CONFINE, E PERCHE' SERVE. `landcover_100m.csv.gz` e `svf_100m.csv.gz`
hanno 30.854 righe, ma il comune e' 181,8 km2, cioe' 18.185 celle. Le
altre 12.669 stanno fuori dal confine, dove il DBT non ha tematismi: la
pipeline ha scritto lo stesso una riga con frac_altro = 1, lambda_p = 0 e
SVF = 1. Sembrano campagna aperta, sono assenza di dato. Disegnarle
vorrebbe dire disegnare una bugia, quindi qui c'e' la maschera comunale e
niente esce dal confine.

ALTRE SCELTE, e perche'.

1. OSSERVATA E PREVISTA CONDIVIDONO LA SCALA, ED E' QUELLA DELLO STRATO
   STORICO. Fra loro perche' sono la stessa grandezza: con due scale
   diverse il confronto — che e' tutto il punto — direbbe una cosa falsa.
   E uguale a quella dello Storico (28-51 °C, letta dal suo manifest)
   perche' altrimenti lo stesso arancione varrebbe 44 °C in uno strato e
   41 nell'altro, e chi passa dall'uno all'altro ci cascherebbe. Una sola
   scala, letta da un solo file.

   (Prima versione: percentili di questo strato, 39-49 °C quando il
   dominio era la sola citta' costruita. Allargando al comune entrano i
   parchi e l'acqua, il 18% delle celle scende sotto i 39 °C, e su quella
   scala sarebbero finite tutte sul nero — invisibili sul fondo scuro.
   Tornare alla scala dello Storico risolve le due cose insieme.)

2. L'AVANZO E' DIVERGENTE E SIMMETRICO SULLO ZERO. Il colore neutro deve
   cadere esattamente dove il modello ci prende. Una scala non centrata
   sposterebbe il "qui va bene" su un valore che non e' zero — l'errore
   piu' facile da fare e il piu' difficile da vedere.

3. IL CENTRO DELL'AVANZO E' GRIGIO SCURO, NON BIANCO. La mappa sta su una
   base scura: se il centro fosse chiaro, le celle in cui il modello
   funziona sarebbero le piu' luminose. Il contrario di quel che serve.

4. IL COLORE DICE QUANTO CE N'E'. Le tre sequenziali vanno da PALLIDO
   (poco) a PIENO (tanto): molto NDVI e' verde carico, poco NDVI e' verde
   slavato. Il contrario — che e' la regola generale su fondo scuro, dove
   la magnitudine si legge come luminosita' — qui direbbe il falso: una
   vista che si chiama "Verde" con i parchi bianchi e l'asfalto verde
   scuro si legge al rovescio, e chi guarda non apre la legenda prima.
   Vedere il docstring di rampe.py.

5. RITAGLIO AL RIQUADRO UTILE prima di riproiettare, e passo di
   riproiezione scelto a mano: vedere in_gradi().

USO
    python modello_esteso.py     # prima: scrive il modello del dominio B
    python export_morfologia.py

Legge analisi/{modello_celle_esteso.csv.gz, modello_esteso.json},
i layer *_100m.csv.gz e storico/griglia.json.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
import matplotlib
import matplotlib.image
from matplotlib.colors import Normalize
import rioxarray  # noqa: F401  (registra l'accessor .rio)

from rampe import sequenziale, divergente, gradini, PASSI_LEGENDA  # noqa: F401
from modello_esteso import dentro_comune

FUORI = Path("storico")
WEB = FUORI / "web"
ANALISI = Path("analisi")
MARGINE = 2                      # celle di aria attorno al riquadro utile

AVANZO = divergente()

# Le descrizioni sono quelle scritte a mano in
# uhi-frontend/public/data/storico/morfologia.json (22 settembre), copiate
# qui parola per parola il 30 settembre: cosi' rilanciare lo script e
# ricopiare i file non le cancella piu'.
VISTE = [
    dict(id="osservata", famiglia="modello", eti="Osservata", dominio="misura",
         col="lst", cmap="inferno", unita="°C", nd=1,
         desc="La temperatura superficiale terrestre(LST) (mediana sulle "
              "estati riportata alle 10.12 UTC)"),
    dict(id="prevista", famiglia="modello", eti="Prevista", dominio="modello",
         col="previsto", cmap="inferno", unita="°C", nd=1,
         desc="La temperatura prevista dal modello a partire da forma, verde "
              "e posizione (stessa scala dell'osservata)."),
    dict(id="avanzo", famiglia="modello", eti="Avanzo", dominio="modello",
         col="residuo", cmap=AVANZO, unita="°C", nd=1, divergente=True,
         desc="La differenza fra osservata e prevista: arancione dove fa più "
              "caldo del previsto, blu dove fa più fresco, grigio dove il "
              "modello ci prende."),
    dict(id="svf", famiglia="variabili", eti="Cielo (SVF)", dominio="misura",
         col="svf", cmap=sequenziale("svf"), unita="", nd=2,
         desc="Quanta volta celeste vede la cella: 1 è campo aperto, 0,1 è "
              "un canyon urbano del centro storico."),
    dict(id="lambda_p", famiglia="variabili", eti="Costruito (λp)",
         dominio="misura", col="lambda_p", cmap=sequenziale("lambda_p"),
         unita="", nd=2,
         desc="Quanto è costruita ogni cella: 0 = nessun edificio, "
              "0,5 = metà cella."),
    dict(id="ndvi", famiglia="variabili", eti="Verde (NDVI)", dominio="misura",
         col="ndvi", cmap=sequenziale("ndvi"), unita="", nd=2,
         desc="Indice di vegetazione normalizzato: 0,1 su asfalto e cemento, "
              "0,7-1 nei parchi. Misurato d'estate, dal satellite."),
]


def griglia_xr(a, tr, epsg):
    ny, nx = a.shape
    x = tr[2] + tr[0] * (np.arange(nx) + 0.5)
    y = tr[5] + tr[4] * (np.arange(ny) + 0.5)
    da = xr.DataArray(a, dims=("y", "x"), coords={"y": y, "x": x})
    return da.rio.write_crs(f"EPSG:{epsg}").rio.write_nodata(np.nan)


def in_gradi(a, tr, epsg, risoluzione_m):
    """Riproiezione in gradi con il passo scelto a mano, non dedotto.

    Lasciando decidere a rioxarray, il passo in gradi esce uno solo per
    entrambi gli assi e alla latitudine di Milano un grado di longitudine
    vale meno di un grado di latitudine: il risultato comprimerebbe le
    righe e una cella su cinque sparirebbe dalla griglia leggibile al
    clic. Qui il passo e' quello PIU' FINE dei due.
    """
    passo = risoluzione_m / 111_320.0        # un grado di latitudine, in metri
    return (griglia_xr(a, tr, epsg)
            .rio.reproject("EPSG:4326", resolution=passo, nodata=np.nan))


def png(arr, percorso, vmin, vmax, cmap):
    """RGBA con i NaN trasparenti — la stessa tecnica di export_storico."""
    rgba = cmap(Normalize(vmin=vmin, vmax=vmax)(arr))
    rgba[~np.isfinite(arr)] = [0, 0, 0, 0]
    matplotlib.image.imsave(percorso, (rgba * 255).astype("uint8"))
    return percorso.stat().st_size


def arrotonda(v, passo):
    return float(np.ceil(v / passo) * passo)


def dati() -> tuple[pd.DataFrame, dict]:
    """Le misure su tutto il comune, piu' il modello dove arriva."""
    from modello import carica
    K = ["riga", "colonna"]
    d = carica()
    d = d[dentro_comune(d)].copy()
    d["lambda_p"] = d["lambda_p"].fillna(0.0)   # nessun edificio = zero
    misura = d.dropna(subset=["lst", "svf", "ndvi"])[K + ["lst", "svf",
                                                          "lambda_p", "ndvi"]]
    mod = pd.read_csv(ANALISI / "modello_celle_esteso.csv.gz")
    meta = json.loads((ANALISI / "modello_esteso.json").read_text())
    tab = misura.merge(mod[K + ["previsto", "residuo"]], on=K, how="left")
    return tab, meta


def main() -> None:
    WEB.mkdir(parents=True, exist_ok=True)
    g = json.loads((FUORI / "griglia.json").read_text())
    tr, forma = g["transform"], g["forma"]
    m, meta = dati()
    n_mis = len(m)
    n_mod = int(m.previsto.notna().sum())
    print(f"celle dentro il comune con misure: {n_mis:,}")
    print(f"  di cui coperte dal modello:      {n_mod:,} "
          f"({n_mis - n_mod:,} solo misura — parchi e simili)")

    r0 = max(int(m.riga.min()) - MARGINE, 0)
    r1 = min(int(m.riga.max()) + MARGINE + 1, forma[0])
    c0 = max(int(m.colonna.min()) - MARGINE, 0)
    c1 = min(int(m.colonna.max()) + MARGINE + 1, forma[1])
    tr_rit = [tr[0], tr[1], tr[2] + c0 * tr[0], tr[3], tr[4], tr[5] + r0 * tr[4]]
    print(f"riquadro utile  righe {r0}-{r1}  colonne {c0}-{c1}  "
          f"({r1 - r0}x{c1 - c0} celle)")

    def posa(col):
        v = m[col]
        ok = v.notna().values
        a = np.full((r1 - r0, c1 - c0), np.nan, dtype="float32")
        a[m.riga.values[ok] - r0, m.colonna.values[ok] - c0] = v.values[ok]
        return a

    # La scala della LST e' quella dello strato Storico, letta dal suo
    # manifest: un solo posto dove sta scritta, cosi' non puo' divergere.
    # Se il manifest non c'e' (primo giro, o export_storico mai lanciato)
    # si ripiega sui percentili di questo strato, e lo si dice.
    man = WEB / "manifest.json"
    if man.exists():
        sc = json.loads(man.read_text())["scala_colore"]
        scala_lst = (float(sc["min"]), float(sc["max"]))
        fonte_scala = "manifest dello Storico"
    else:
        lo, hi = np.percentile(m.lst, [2, 99])
        scala_lst = (float(np.floor(lo)), float(np.ceil(hi)))
        fonte_scala = "percentili 2-99 di questo strato (manifest assente)"
    tagliate = float(((m.lst < scala_lst[0]) | (m.lst > scala_lst[1])).mean())
    res = m.residuo.dropna()
    lim = arrotonda(2 * float(res.std()), 0.5)
    oltre = float((res.abs() > lim).mean())
    print(f"scala LST condivisa  {scala_lst[0]:.0f} / {scala_lst[1]:.0f} °C  "
          f"({fonte_scala}) · celle fuori scala {tagliate:.1%}")
    print(f"  la LST del comune sta fra {m.lst.min():.1f} e {m.lst.max():.1f} °C: "
          f"usa dal {(m.lst.quantile(.02)-scala_lst[0])/(scala_lst[1]-scala_lst[0]):.0%} "
          f"al {(m.lst.quantile(.99)-scala_lst[0])/(scala_lst[1]-scala_lst[0]):.0%} "
          f"della rampa")
    print(f"limite avanzo simmetrico  ±{lim:.1f} °C  = 2 sd "
          f"({res.std():.3f}) · celle oltre il limite {oltre:.1%}")

    voci, griglie, peso = [], {}, 0
    for v in VISTE:
        a = posa(v["col"])
        if v.get("divergente"):
            vmin, vmax = -lim, lim
        elif v["cmap"] == "inferno":
            vmin, vmax = scala_lst
        else:
            q = np.percentile(m[v["col"]].dropna(), [1, 99])
            passo = 0.05
            vmin = float(np.floor(q[0] / passo) * passo)
            vmax = float(np.ceil(q[1] / passo) * passo)
        cmap = (matplotlib.colormaps[v["cmap"]] if isinstance(v["cmap"], str)
                else v["cmap"])
        gr = in_gradi(a, tr_rit, g["epsg"], g["risoluzione_m"])
        peso += png(gr.values, WEB / f"morf_{v['id']}.png", vmin, vmax, cmap)
        griglie[v["id"]] = gr.values
        voci.append(dict(
            id=v["id"], famiglia=v["famiglia"], etichetta=v["eti"],
            descrizione=v["desc"], unita=v["unita"], decimali=v["nd"],
            divergente=bool(v.get("divergente")), dominio=v["dominio"],
            celle=int(m[v["col"]].notna().sum()),
            scala=dict(min=round(vmin, 3), max=round(vmax, 3),
                       colori=gradini(cmap))))
        print(f"  morf_{v['id']:<10} scala {vmin:>7.2f} / {vmax:>6.2f} "
              f"{v['unita']:<3} {gr.shape[0]}x{gr.shape[1]} px · "
              f"{voci[-1]['celle']:,} celle")

    ovest, sud, est, nord = [float(x) for x in
                             in_gradi(posa("lst"), tr_rit, g["epsg"],
                                      g["risoluzione_m"]).rio.bounds()]

    def sub(a, nd):
        return np.where(np.isfinite(a), np.round(a, nd), None).tolist()

    valori = {"bounds": [sud, ovest, nord, est],
              "passo_m": g["risoluzione_m"]}
    for v in VISTE:
        valori[v["id"]] = sub(griglie[v["id"]], v["nd"])
    (WEB / "morfologia_valori.json").write_text(json.dumps(valori))
    peso += (WEB / "morfologia_valori.json").stat().st_size

    (WEB / "morfologia.json").write_text(json.dumps({
        "citta": "Milano",
        "prodotto": "Modello della forma urbana sulla LST estiva diurna",
        "risoluzione_m": g["risoluzione_m"],
        "bounds_4326": [sud, ovest, nord, est],
        "dominio_misura": ("tutte le celle del comune con dato DBT e "
                           "risposta satellitare"),
        "dominio_modello": meta["dominio"],
        "celle_misura": n_mis,
        "celle": int(meta["celle"]),
        "senza_edifici": int(meta["senza_edifici"]),
        "blocchi": int(meta["blocchi"]),
        "termini": int(meta["termini"]),
        "r2": meta["r2"],
        "delta_r2_forma": meta["delta_r2_forma"],
        "quota_spiegata_forma": meta["quota_spiegata_forma"],
        "avanzo_sd": meta["avanzo_sd"],
        "avanzo_tipico": meta["avanzo_tipico"],
        "avanzo_limite": lim,
        "avanzo_oltre_limite": round(oltre, 4),
        "lst_fuori_scala": round(tagliate, 4),
        "lst_scala_da": fonte_scala,
        "confronto_b1": meta["confronto_b1"],
        "fonte": ("Landsat C2L2 1984-2026 · DBT Comune di Milano 2020 · "
                  "vedere sintesi_svf_modello.md e nota_strato_morfologia.md"),
        "viste": voci,
    }, indent=2, ensure_ascii=False))

    b1 = meta["confronto_b1"]
    print(f"\nmodello del dominio B: R2 {meta['r2']} · "
          f"deltaR2 forma {meta['delta_r2_forma']:+} "
          f"({meta['quota_spiegata_forma']:.1%})")
    print(f"  per confronto, il dominio del ramo B1 (sole celle con edifici, "
          f"{b1['celle']:,}):")
    print(f"  R2 {b1['r2']} · deltaR2 forma {b1['delta_r2_forma']:+} "
          f"({b1['quota_spiegata_forma']:.1%})")
    print(f"\nscritti 6 PNG + morfologia.json + morfologia_valori.json "
          f"in {WEB} ({peso / 1e6:.1f} MB)")
    print("\nDa copiare in uhi-frontend/public/data/storico/:")
    print("  morf_*.png  morfologia.json  morfologia_valori.json")


if __name__ == "__main__":
    main()
