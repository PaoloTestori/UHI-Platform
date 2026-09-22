"""
audit_dbt.py — il DBT edifici regge? Prima di calcolare SVF e H/W.

NON SI ASSUME LA STRUTTURA. I DBT comunali cambiano schema da un ente
all'altro e fra le versioni: qui i layer e i campi si ISPEZIONANO, si
riportano i candidati per l'altezza, e si lascia a te la scelta finale — con
i numeri sotto gli occhi. E' la stessa disciplina del preflight sulla banda
termica: chiedere al dato invece di indovinarlo.

QUATTRO DOMANDE, in ordine di gravita':

  1. CRS. Se non e' l'EPSG della griglia (32632), tutto quello che segue
     cade nel posto sbagliato senza dare errore. Si riproietta, ma va SAPUTO.

  2. QUALE CAMPO E' L'ALTEZZA, e in che unita'. Trappola classica del DBT
     italiano: "quota gronda" e "quota base" sono spesso quote ASSOLUTE sul
     livello del mare (valori 120-160 m a Milano), non altezze dell'edificio.
     L'altezza vera e' la differenza. Lo script lo riconosce dalla
     distribuzione: mediane sopra i 60 m su edifici urbani = quote assolute.

  3. COMPLETEZZA. I DBT hanno buchi sistematici, non casuali: capannoni,
     edifici recenti, annessi. Se manca il 30% degli edifici IN CENTRO il
     problema e' diverso dal mancarne il 30% sparso. Si riporta la
     completezza per fascia di distanza dal centro.

  4. COPERTURA SPAZIALE rispetto alla griglia di analisi: quante celle da
     100 m contengono almeno un edificio con altezza valida. E' il numero che
     dice quante unita' del modello sono davvero utilizzabili.

USO
    python audit_dbt.py SHAPE/UN_VOL.shp
    python audit_dbt.py dbt.gpkg --layer UN_VOL --altezza UN_VOL_AV

Serve geopandas. Nessuna rete.

---------------------------------------------------------------------------
REVISIONE settembre 2026 — dopo aver aperto il progetto vestito del
Geoportale della Lombardia (DBT_MILANO_VESTITO.qgz). Cinque cose sono
cambiate, tutte perche' il DBT vero non somigliava a quello immaginato:

  a) IL FILE GIUSTO E' `UN_VOL.shp`, NON `EDIFC`. Nel DBT lombardo gli
     edifici stanno in tre pezzi: `EDIFC.dbf` (tabella di attributi, senza
     forma), `EDIFC_CR_EDF_IS.shp` (l'impronta a terra) e `UN_VOL.shp`
     (l'unita' volumetrica, il singolo blocco 3D). L'altezza sta SOLO nel
     terzo. Un palazzo con torre e ala bassa e' un EDIFC ma due UN_VOL: per
     SVF e H/W e' esattamente il dettaglio che serve, non un fastidio.

  b) LA LISTA `CANDIDATI` NON PESCAVA NIENTE. I campi si chiamano
     `UN_VOL_QE` e `UN_VOL_AV`: nessuna delle parole cercate ("quota",
     "alt", "gronda"...) e' contenuta in quelle sigle, quindi lo script si
     fermava alla riga "nessun campo con un nome plausibile". Aggiunte le
     sigle del DBT: _QE (quota estradosso), _AV (altezza volumetrica),
     _QI/_QB (quota imposta/base).

  c) IL CRS E' 25832, NON 32632. Stesso fuso UTM 32 nord, ma datum ETRS89
     invece di WGS84: lo scarto sull'Italia e' dell'ordine del mezzo metro,
     trascurabile su celle da 100 m — ma va riproiettato per bene e
     dichiarato, non ignorato. Lo script ora distingue "famiglia
     compatibile" da "sistema sbagliato".

  d) NUOVO CONTROLLO DI COERENZA (2b). Se esistono sia una quota assoluta
     sia un'altezza, la loro differenza DEVE essere il piano campagna: a
     Milano 100-160 m slm. Se non lo e', uno dei due campi non e' quello che
     credi. E' il modo di verificare l'ipotesi sui nomi invece di fidarsi.

  e) NUOVA SEZIONE 2c: i filtri del DBT. Il progetto QGIS carica UN_VOL
     filtrato (`un_vol_por` in 02/03/04) — filtro di VESTIZIONE, fatto per
     disegnare, non per analizzare. Prima di copiarlo bisogna sapere quanti
     edifici toglie. Stessa cosa per lo stato di esistenza.

Piu' due correzioni silenziose: la scelta del campo altezza ora privilegia
la plausibilita' dei numeri sulla numerosita' (un campo con mediana 130 m
non e' un'altezza per quanti valori abbia), e l'indicizzazione sulla griglia
usa floor invece del troncamento verso zero (che faceva finire dentro la
griglia dei centroidi appena a nord del bordo).
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

EPSG_GRIGLIA = 32632
# Stesso fuso UTM 32 nord, datum diverso. Riproiettare si', allarmarsi no.
# RDN2008 (7791/6707) e' la realizzazione ITALIANA di ETRS89, ed e' quella
# che il Geoportale della Lombardia scrive davvero nel .prj — non 25832,
# che e' invece quello che dichiara il progetto QGIS vestito.
EPSG_COMPATIBILI = {
    7791: "RDN2008 / UTM 32N (E-N)", 6707: "RDN2008 / UTM 32N (N-E)",
    25832: "ETRS89 / UTM 32N", 32632: "WGS84 / UTM 32N",
}
FUORI = Path("storico")

# nomi che nei DBT italiani portano quote o altezze; l'elenco e' largo di
# proposito: meglio proporne troppi e scartarli guardando i numeri.
# Le sigle finali sono quelle del DBT lombardo, dove i campi non si chiamano
# a parole ma per acronimo: UN_VOL_QE, UN_VOL_AV.
CANDIDATI = ("quota", "alt", "height", "gronda", "grond", "hmax", "h_",
             "piani", "floors", "elev", "z_",
             "_qe", "_av", "_qi", "_qb", "_qg")
# a Milano il piano campagna sta fra 100 e 160 m slm: una mediana in quella
# fascia tradisce una quota assoluta travestita da altezza
ASSOLUTA = (80, 250)
# altezza di edificio credibile in citta'
ALTEZZA = (2, 60)
# il piano campagna atteso, per il controllo di coerenza quota - altezza
CAMPAGNA = (90, 180)
# nomi di layer che in un contenitore multi-layer sono "gli edifici"
LAYER_EDIFICI = ("un_vol", "unita_vol", "uvol", "edific", "building", "edifc")

# Significato dei codici UN_VOL_POR ("porzione di unita' volumetrica").
# 02, 03 e 04 sono LETTI dalle etichette delle regole di vestizione dentro
# DBT_MILANO_VESTITO.qgz — non indovinati. Il codice 01 non compare nella
# vestizione (il corpo dell'edificio li' lo disegna EDIFC_CR_EDF_IS) e la
# sua natura e' DEDOTTA: e' il 90% dei record, ha impronta mediana 65 m2 e
# altezza mediana 12.4 m. E' il volume edificato vero e proprio.
POR_SIGNIFICATO = {
    "01": "volume chiuso — il corpo dell'edificio (dedotto)",
    "02": "aggetto",
    "03": "soffitto di portico",
    "04": "soffitto di sottopassaggio",
}
# il filtro che il progetto QGIS applica a UN_VOL: tiene SOLO le eccezioni
VESTIZIONE_POR = ("02", "03", "04")


def campi_candidati(colonne) -> list[str]:
    return [c for c in colonne
            if any(k in c.lower() for k in CANDIDATI)]


def descrivi(serie: pd.Series) -> dict:
    v = pd.to_numeric(serie, errors="coerce")
    vv = v.dropna()
    return {
        "validi": len(vv), "quota_validi": len(vv) / max(len(v), 1),
        "positivi": int((vv > 0).sum()),
        "p05": vv.quantile(.05) if len(vv) else np.nan,
        "mediana": vv.median() if len(vv) else np.nan,
        "p95": vv.quantile(.95) if len(vv) else np.nan,
        "max": vv.max() if len(vv) else np.nan,
    }


def e_altezza(d: dict) -> bool:
    return bool(d["validi"]) and ALTEZZA[0] < d["mediana"] < ALTEZZA[1]


def e_quota(d: dict) -> bool:
    return bool(d["validi"]) and ASSOLUTA[0] < d["mediana"] < ASSOLUTA[1]


def scegli_altezza(info: dict) -> str | None:
    """Il campo altezza piu' credibile.

    Prima la PLAUSIBILITA' dei numeri, poi la copertura. La versione
    precedente prendeva semplicemente il campo con piu' valori validi: ma
    `UN_VOL_QE` e `UN_VOL_AV` sono pieni allo stesso modo, e il primo e' una
    quota sul livello del mare. Scegliere per numerosita' significherebbe
    fare la sezione 3 e la sezione 4 sul campo sbagliato senza accorgersene.
    """
    plausibili = [c for c, d in info.items() if e_altezza(d)]
    pool = plausibili or [c for c, d in info.items() if d["validi"]]
    if not pool:
        return None
    return max(pool, key=lambda c: info[c]["validi"])


def apri(percorso: Path, layer: str | None):
    """Apre il dato e dice quale layer ha preso. Uno shapefile ha un layer
    solo; un .gpkg o una .gdb ne hanno decine e vanno scelti."""
    import geopandas as gpd

    try:
        import fiona
        elenco = fiona.listlayers(percorso)
    except Exception:
        return gpd.read_file(percorso), None

    print(f"{percorso.name}: {len(elenco)} layer")
    for l in elenco:
        print(f"    {l}")

    if layer is not None:
        if layer not in elenco:
            raise SystemExit(f"\nlayer {layer!r} non presente. Scegli fra "
                             f"quelli sopra.")
        scelto = layer
    else:
        scelto = next((l for l in elenco
                       if any(k in l.lower() for k in LAYER_EDIFICI)), None)
        if scelto is None and len(elenco) == 1:
            scelto = elenco[0]
        if scelto is None:
            raise SystemExit(
                "\nnessun layer riconosciuto come 'edifici': rilancia con "
                "--layer NOME.\nNel DBT lombardo il layer giusto e' UN_VOL "
                "(unita' volumetrica): e' l'unico che porta l'altezza.\n"
                "EDIFC_CR_EDF_IS e' solo l'impronta a terra, senza quote.")

    print(f"\nlayer scelto: {scelto!r}\n")
    return gpd.read_file(percorso, layer=scelto), scelto


def main(percorso: str, layer: str | None = None,
         altezza: str | None = None, query: str | None = None) -> None:
    p = Path(percorso)
    if not p.exists():
        raise SystemExit(f"non trovo {p}")

    # --- 0. layer disponibili ------------------------------------------------
    g, _ = apri(p, layer)

    # Il filtro si applica QUI, prima di tutto, e si dichiara. Serve a
    # rilanciare l'audit sul sottoinsieme che si e' deciso di modellare
    # (per Milano: UN_VOL_POR == '01', il volume edificato vero) e vedere
    # come cambiano completezza e copertura. Un audit sul dato filtrato e'
    # l'unico che descrive davvero cio' che finira' nel modello.
    if query:
        prima = len(g)
        g = g.query(query).reset_index(drop=True)
        print(f"FILTRO APPLICATO: {query}")
        print(f"  {len(g)} unita' su {prima} ({len(g) / max(prima, 1):.1%})\n")
        if not len(g):
            raise SystemExit("il filtro non lascia niente: controlla la query.")

    # --- 1. CRS e geometrie --------------------------------------------------
    print("1. CRS E GEOMETRIE\n")
    print(f"  CRS dichiarato : {g.crs}")
    epsg = g.crs.to_epsg() if g.crs else None
    if epsg == EPSG_GRIGLIA:
        print(f"  coincide con la griglia (EPSG:{EPSG_GRIGLIA})")
    elif epsg in EPSG_COMPATIBILI:
        # ETRS89 e WGS84 sono lo stesso fuso su datum diversi: sull'Italia
        # divergono di ~0.5 m. Su celle da 100 m non cambia niente, ma la
        # riproiezione va fatta comunque e va DICHIARATA nel metodo.
        print(f"  EPSG:{epsg} ({EPSG_COMPATIBILI[epsg]}) — stesso fuso della "
              f"griglia, datum diverso.")
        print(f"  scarto sull'Italia ~0.5 m: irrilevante su celle da 100 m, "
              f"ma si riproietta\n  esplicitamente a EPSG:{EPSG_GRIGLIA} e lo "
              f"si dichiara nel metodo.")
    elif epsg is None:
        print("  NESSUN CRS DICHIARATO: manca il .prj accanto allo shapefile. "
              "Da risolvere\n  prima di qualunque cosa — nessuna riproiezione "
              "e' possibile alla cieca.")
    else:
        print(f"  DIVERSO dalla griglia (EPSG:{EPSG_GRIGLIA}): serve "
              f"riproiezione prima di qualunque join")

    print(f"  geometrie      : {len(g)} · tipi "
          f"{sorted(set(g.geom_type.astype(str)))}")
    vuote = int(g.geometry.is_empty.sum() + g.geometry.isna().sum())
    invalide = int((~g.geometry.is_valid).sum())
    print(f"  vuote {vuote} · non valide {invalide}"
          + ("  <- da riparare con buffer(0) prima dell'uso" if invalide else ""))

    # si riproietta UNA volta sola e si riusa: il .to_crs su decine di
    # migliaia di poligoni non e' gratis, e ripeterlo tre volte era spreco
    gg = g.to_crs(EPSG_GRIGLIA)
    area = gg.geometry.area
    print(f"  impronta       : mediana {area.median():.0f} m2 · "
          f"p95 {area.quantile(.95):.0f} · totale {area.sum() / 1e6:.1f} km2")

    # --- 2. candidati per l'altezza -----------------------------------------
    print("\n\n2. CAMPI CANDIDATI PER L'ALTEZZA\n")
    cand = campi_candidati(g.columns)
    if not cand:
        print("  nessun campo con un nome plausibile. Colonne disponibili:")
        print("   ", list(g.columns))
        print("\n  se una di queste e' l'altezza, rilancia con --altezza NOME")
        print("  e aggiungila a CANDIDATI: lo script non deve piu' non "
              "trovarla.")
        return
    print(f"  {'campo':<22} {'validi':>8} {'%':>6} {'p05':>8} {'mediana':>9} "
          f"{'p95':>8} {'max':>8}")
    info = {}
    for c in cand:
        d = descrivi(g[c])
        info[c] = d
        if not d["validi"]:
            print(f"  {c:<22} {'—':>8}   (nessun valore numerico)")
            continue
        print(f"  {c:<22} {d['validi']:>8} {d['quota_validi']:>5.0%} "
              f"{d['p05']:>8.1f} {d['mediana']:>9.1f} {d['p95']:>8.1f} "
              f"{d['max']:>8.1f}")

    print("\n  lettura:")
    for c, d in info.items():
        if not d["validi"]:
            continue
        if e_quota(d):
            print(f"    {c}: mediana {d['mediana']:.0f} m -> QUOTA ASSOLUTA "
                  f"(slm), non altezza. L'altezza e' la differenza con la "
                  f"quota di base.")
        elif e_altezza(d):
            print(f"    {c}: mediana {d['mediana']:.0f} m -> plausibile come "
                  f"ALTEZZA dell'edificio.")
        elif d["mediana"] <= 12 and "pian" in c.lower():
            print(f"    {c}: sembra un NUMERO DI PIANI: altezza ~ piani x 3 m, "
                  f"ripiego accettabile se le quote mancano.")

    # coppie esplicite gronda/base, quando il DBT le espone a parole
    coppie = [(a, b) for a in info for b in info
              if a != b and any(k in a.lower() for k in ("gron", "_qe", "_qg"))
              and any(k in b.lower() for k in ("base", "terr", "suolo", "min",
                                               "_qi", "_qb"))]
    for a, b in coppie:
        h = (pd.to_numeric(g[a], errors="coerce")
             - pd.to_numeric(g[b], errors="coerce")).dropna()
        h = h[(h > 0) & (h < 200)]
        if len(h):
            print(f"\n    {a} − {b}: {len(h)} edifici · mediana "
                  f"{h.median():.1f} m · p95 {h.quantile(.95):.1f} m")
            print(f"      e' questa la coppia da usare come altezza.")

    # --- 2b. il controllo di coerenza ---------------------------------------
    # Qui si verifica l'IPOTESI sui nomi invece di fidarsene. Se un campo e'
    # una quota assoluta e un altro e' l'altezza dell'edificio, la loro
    # differenza e' per forza il piano campagna. A Milano deve uscire fra 100
    # e 160 m slm — e' un fatto geografico, non un'opinione. Se esce 3 o 400,
    # uno dei due campi non e' quello che credevi e tutto il ramo morfologia
    # partirebbe storto.
    quote = [c for c, d in info.items() if e_quota(d)]
    altezze = [c for c, d in info.items() if e_altezza(d)]
    if quote and altezze:
        print("\n\n2b. COERENZA: quota assoluta − altezza = piano campagna?\n")
        for q in quote:
            for a in altezze:
                suolo = (pd.to_numeric(g[q], errors="coerce")
                         - pd.to_numeric(g[a], errors="coerce")).dropna()
                if not len(suolo):
                    continue
                med = suolo.median()
                print(f"  {q} − {a}: mediana {med:.1f} m · "
                      f"p05 {suolo.quantile(.05):.1f} · "
                      f"p95 {suolo.quantile(.95):.1f}")
                if CAMPAGNA[0] < med < CAMPAGNA[1]:
                    print(f"    coerente: e' il piano campagna di Milano. "
                          f"{q} e' una quota slm,\n    {a} e' l'altezza "
                          f"dell'edificio. Ipotesi confermata dai numeri.")
                    print(f"    Sottoprodotto: {q} − {a} e' un modello del "
                          f"terreno gratis,\n    utile per controllare che il "
                          f"gradiente urbano non sia orografia.")
                else:
                    print(f"    NON coerente: attesi {CAMPAGNA[0]}-"
                          f"{CAMPAGNA[1]} m slm. Uno dei due campi non e'\n"
                          f"    quello che sembra: guardare la doc del DBT "
                          f"prima di andare avanti.")

    # --- 2c. i filtri del DBT, e quanto tolgono -----------------------------
    # Il progetto QGIS del Geoportale carica UN_VOL con un filtro
    # (un_vol_por in 02/03/04). E' un filtro di VESTIZIONE: serve a disegnare
    # la mappa, non a fare analisi. Copiarlo senza guardare significa buttare
    # via edifici senza saperlo; ignorarlo significa tenere dentro porzioni
    # che non sono volumi edificati. Prima si contano.
    codici = [c for c in ("UN_VOL_POR", "UN_VOL_EX", "EDIFC_STAT", "EDIFC_TY",
                          "EDI_MIN_ST")
              if c in g.columns]
    if codici:
        print("\n\n2c. CODICI E FILTRI — cosa toglierebbe la vestizione\n")
        for c in codici:
            vc = g[c].astype("string").value_counts(dropna=False)
            print(f"  {c}:")
            for k, n in vc.head(8).items():
                senso = (POR_SIGNIFICATO.get(str(k), "")
                         if c == "UN_VOL_POR" else "")
                print(f"    {str(k):<6} {n:>8}  {n / len(g):>6.1%}   {senso}")
            if len(vc) > 8:
                print(f"    (+{len(vc) - 8} altri codici)")
        if "UN_VOL_POR" in g.columns:
            por = g["UN_VOL_POR"].astype("string")
            tenuti = por.isin(VESTIZIONE_POR)
            print(f"\n  ATTENZIONE. Il filtro del progetto QGIS "
                  f"(un_vol_por in {'/'.join(VESTIZIONE_POR)}) terrebbe")
            print(f"  {int(tenuti.sum())} unita' su {len(g)} "
                  f"({tenuti.mean():.0%}) — e sono le ECCEZIONI, non gli "
                  f"edifici:")
            print(f"  aggetti, portici, sottopassaggi. Nel progetto vestito "
                  f"ha senso, perche' li'\n  il corpo dell'edificio lo "
                  f"disegna EDIFC_CR_EDF_IS. Qui NO: per la morfologia\n"
                  f"  serve il codice 01, cioe' esattamente quello che quel "
                  f"filtro butta via.")

    # blocchi per edificio: UN_VOL non e' l'edificio, e' il singolo volume.
    # Serve saperlo prima di aggregare, perche' cambia cosa significa "un caso".
    padre = next((c for c in ("CEDIUV", "CLASSREF", "EDIFC_ID")
                  if c in g.columns), None)
    if padre:
        n_edifici = g[padre].nunique(dropna=True)
        blocchi = g.groupby(padre).size()
        print(f"\n  {padre}: {len(g)} unita' volumetriche su {n_edifici} "
              f"edifici distinti")
        print(f"  blocchi per edificio: mediana {blocchi.median():.0f} · "
              f"p95 {blocchi.quantile(.95):.0f} · max {blocchi.max()}")
        print(f"  edifici in piu' blocchi: {(blocchi > 1).mean():.0%}")
        print("\n  conseguenza: l'unita' del dato NON e' l'edificio. Per SVF e "
              "H/W va bene\n  cosi' (un canyon vede i volumi, non le "
              "particelle); per una statistica\n  'per edificio' si aggrega "
              f"su {padre} prendendo il massimo.")

    # --- 3. completezza, ma per fascia --------------------------------------
    print("\n\n3. COMPLETEZZA — i buchi sono casuali o sistematici?\n")
    cen = gg.geometry.centroid
    # centro come media dei centroidi degli edifici: e' un proxy, e NON e' lo
    # stesso centro di griglia_analisi.py (che usa il centroide delle celle
    # urbane). Qui serve solo a fare le fasce, non entra in nessun modello.
    cx, cy = cen.x.mean(), cen.y.mean()
    dist = np.hypot(cen.x - cx, cen.y - cy)
    fasce = pd.cut(dist, [0, 2000, 5000, 10000, 1e9],
                   labels=["<2 km", "2-5 km", "5-10 km", ">10 km"])
    migliore = altezza or scegli_altezza(info)
    if altezza and altezza not in g.columns:
        raise SystemExit(f"campo {altezza!r} non presente: {list(g.columns)}")
    if migliore:
        d = info.get(migliore) or descrivi(g[migliore])
        etichetta = ("altezza plausibile" if e_altezza(d)
                     else "QUOTA ASSOLUTA — verifica prima di usarlo"
                     if e_quota(d) else "natura incerta")
        ok = pd.to_numeric(g[migliore], errors="coerce").notna()
        tab = pd.DataFrame({"fascia": fasce.values, "ok": ok.values})
        print(f"  campo usato come altezza: {migliore!r}  ({etichetta})")
        print(f"  {'fascia':<10} {'edifici':>9} {'con valore':>12}")
        for f, sub in tab.groupby("fascia", observed=True):
            print(f"  {str(f):<10} {len(sub):>9} {sub.ok.mean():>11.0%}")
        print("\n  se la percentuale crolla in una fascia, il buco e'")
        print("  sistematico e va dichiarato: il modello non lo vede, ma la")
        print("  citta' che manca e' proprio quella dove servirebbe.")

    # --- 4. copertura rispetto alla griglia ---------------------------------
    gr = FUORI / "griglia.json"
    if not gr.exists():
        print("\n(salto il confronto con la griglia: manca storico/griglia.json)")
        return
    meta = json.loads(gr.read_text())
    tr = meta["transform"]
    ny, nx = meta["forma"]
    print("\n\n4. COPERTURA DELLA GRIGLIA DI ANALISI\n")
    # floor, non troncamento: .astype(int) taglia verso lo zero, quindi un
    # centroide appena FUORI dal bordo nord dava indice -0.3 -> 0 e finiva
    # dentro la griglia. Un errore piccolo che gonfia le celle coperte.
    ii = np.floor((cen.y.values - tr[5]) / tr[4]).astype(int)
    jj = np.floor((cen.x.values - tr[2]) / tr[0]).astype(int)
    dentro = (ii >= 0) & (ii < ny) & (jj >= 0) & (jj < nx)
    if migliore:
        valido = pd.to_numeric(g[migliore], errors="coerce").notna().values
    else:
        valido = np.ones(len(g), bool)
    celle_con = set(zip(ii[dentro], jj[dentro]))
    celle_alt = set(zip(ii[dentro & valido], jj[dentro & valido]))
    print(f"  edifici dentro la griglia : {int(dentro.sum())} su {len(g)}")
    print(f"  celle con almeno 1 edificio: {len(celle_con)}")
    print(f"  celle con almeno 1 ALTEZZA : {len(celle_alt)} "
          f"({len(celle_alt) / max(len(celle_con), 1):.0%})")

    # Le maschere vere, invece dei numeri scritti a mano nel commento. Erano
    # gia' leggermente sbagliati (104.386 contro 104.404): un numero copiato
    # a mano invecchia in silenzio ogni volta che si rigenera la griglia.
    ms = FUORI / "maschere.npz"
    if not ms.exists():
        print("\n  (manca storico/maschere.npz: salto il confronto con le "
              "celle urbane)")
        return
    msk = np.load(ms)
    urbano = msk["urbano"]
    zona = msk["zona"] if "zona" in msk else (urbano | msk["rurale"])

    coperta = np.zeros((ny, nx), bool)
    if celle_alt:
        ri, ci = np.array(sorted(celle_alt)).T
        coperta[ri, ci] = True

    # densita' di edificato: quante unita' cadono in ogni cella. Serve a
    # distinguere "cella coperta" da "cella con un capannone solo in mezzo
    # ai campi" — con un edificio solo, SVF e H/W non significano granche'.
    conta = np.zeros((ny, nx), int)
    np.add.at(conta, (ii[dentro & valido], jj[dentro & valido]), 1)

    print(f"\n  {'insieme':<22} {'celle':>8} {'con altezza':>13} {'quota':>8}")
    for nome, m in (("griglia intera", np.ones_like(zona)),
                    ("zona (urb + rur)", zona),
                    ("SOLO URBANE", urbano)):
        tot = int(m.sum())
        cop = int((coperta & m).sum())
        print(f"  {nome:<22} {tot:>8} {cop:>13} {cop / max(tot, 1):>7.0%}")

    cu = conta[urbano & coperta]
    if len(cu):
        print(f"\n  edifici per cella urbana coperta: mediana "
              f"{np.median(cu):.0f} · p05 {np.percentile(cu, 5):.0f} · "
              f"p95 {np.percentile(cu, 95):.0f}")
        print(f"  celle urbane con un solo edificio: "
              f"{(cu == 1).sum()} ({(cu == 1).mean():.1%}) — morfologia "
              f"poco significativa,\n  da valutare come soglia minima "
              f"insieme alla lunghezza di correlazione.")

    print("\n  e' questo il numero di unita' del modello davvero utilizzabili.")
    print("  La riga 'SOLO URBANE' e' il perimetro del ramo morfologia: le")
    print("  celle dove esiste sia la LST sia un edificio con altezza.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Audit del DBT edifici prima del calcolo di SVF e H/W.")
    ap.add_argument("percorso",
                    help="shapefile o contenitore (es. SHAPE/UN_VOL.shp)")
    ap.add_argument("--layer", default=None,
                    help="layer da usare se il contenitore ne ha piu' di uno")
    ap.add_argument("--altezza", default=None,
                    help="forza il campo altezza invece di sceglierlo dai "
                         "numeri (es. UN_VOL_AV)")
    ap.add_argument("--query", default=None,
                    help="filtro pandas applicato prima dell'audit "
                         "(es. \"UN_VOL_POR == '01'\")")
    a = ap.parse_args()
    main(a.percorso, a.layer, a.altezza, a.query)
