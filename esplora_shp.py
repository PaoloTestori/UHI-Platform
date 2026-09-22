"""
esplora_shp.py — cos'e' uno shapefile, mostrato invece che raccontato.

Non serve al progetto UHI: serve a capire lo strumento. Prende uno shapefile
qualunque e lo smonta in sette passi, stampando a schermo quello che trova e
disegnando alla fine una figura con quattro pannelli.

LA RISPOSTA IN UNA RIGA, per chi non vuole leggere il resto:
    uno shapefile e' UNA TABELLA in cui una colonna, invece di contenere
    numeri o testo, contiene FORME. Tutto il resto discende da qui.

    "e' una tabella?"      si'
    "si vede in una mappa?" si', perche' una delle colonne e' disegnabile
    sono la stessa cosa guardata da due lati: la tabella e' la mappa.

USO
    python esplora_shp.py "percorso/al/file.shp"
    python esplora_shp.py "file.shp" --colore UN_VOL_AV --zoom 400

Serve geopandas e matplotlib. Nessuna rete.
"""
from __future__ import annotations
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")          # niente finestra: si salva un PNG e basta
import matplotlib.pyplot as plt

USCITA = Path("shapefile_spiegato.png")
p = "DBT_2020/DBT 2020 - SHAPE/UN_VOL.shp"
g = gpd.read_file(p)

def riga(titolo: str) -> None:
    print(f"\n\n{'=' * 72}\n{titolo}\n{'=' * 72}\n")


def scegli_colore(g: gpd.GeoDataFrame, voluto: str | None) -> str | None:
    """La colonna numerica piu' interessante da colorare.

    Non la piu' variabile in assoluto (lo scarto quadratico medio premia le
    colonne con i numeri grossi: una quota sul livello del mare vince sempre
    contro un'altezza di edificio), ma quella con la variabilita' RELATIVA
    piu' alta — std / media. E' la colonna che, colorata, mostra un contrasto
    invece di una macchia uniforme.
    """
    if voluto:
        return voluto
    num = [c for c in g.columns
           if c != "geometry" and pd.api.types.is_numeric_dtype(g[c])]
    if not num:
        return None

    def cv(c: str) -> float:
        m, s = g[c].mean(skipna=True), g[c].std(skipna=True)
        if not np.isfinite(m) or not np.isfinite(s) or abs(m) < 1e-9:
            return 0.0
        return abs(s / m)

    return max(num, key=cv)


def main(percorso: str, colore: str | None, zoom: float) -> None:
    p = Path(percorso)
    if not p.exists():
        raise SystemExit(f"non trovo {p}")

    # ---------------------------------------------------------------- 0
    riga("0. I QUATTRO FILE — perche' uno shapefile non e' un file")
    print("  Uno shapefile e' un formato del 1998 nato prima che i formati")
    print("  sapessero stare in un contenitore solo. Sono quattro file con lo")
    print("  stesso nome, che devono stare nella stessa cartella:\n")
    estensioni = {".shp": "le FORME (le coordinate dei vertici)",
                  ".dbf": "gli ATTRIBUTI (la tabella vera e propria)",
                  ".shx": "l'INDICE (dove inizia ogni forma dentro il .shp)",
                  ".prj": "il SISTEMA DI RIFERIMENTO (cosa significano i numeri)",
                  ".cpg": "la codifica dei caratteri (opzionale)"}
    for est, cosa in estensioni.items():
        f = p.with_suffix(est)
        if f.exists():
            mb = f.stat().st_size / 1e6
            print(f"    {est}  {mb:>8.2f} MB   {cosa}")
        elif est != ".cpg":
            print(f"    {est}  {'MANCA':>11}   {cosa}")
    print("\n  Tu passi solo il .shp: gli altri li trova da se'. Ma se ne")
    print("  sposti uno solo, il dato si rompe. Copiali SEMPRE tutti insieme.")

    g = gpd.read_file(p)

    # ---------------------------------------------------------------- 1
    riga("1. SI', E' UNA TABELLA")
    print(f"  {len(g)} righe x {len(g.columns)} colonne\n")
    print("  Ogni RIGA e' un oggetto del mondo: un edificio, una strada, un")
    print("  albero. Ogni COLONNA e' una sua proprieta'.\n")
    print("  Le prime cinque righe (colonne non geometriche):\n")
    attributi = [c for c in g.columns if c != "geometry"]
    with pd.option_context("display.width", 120, "display.max_columns", 20):
        print(g[attributi].head().to_string(index=True))
    print("\n  Tipi di dato:\n")
    for c in attributi:
        n_uniche = g[c].nunique(dropna=True)
        print(f"    {c:<16} {str(g[c].dtype):<10} {n_uniche:>8} valori distinti")
    print("\n  Da qui in poi vale tutto quello che sai di pandas: g['colonna'],")
    print("  g.groupby(...), g[g.colonna > 10]. Un GeoDataFrame E' un")
    print("  DataFrame. Non c'e' niente di nuovo da imparare sul lato tabella.")

    # ---------------------------------------------------------------- 2
    riga("2. LA COLONNA IN PIU': 'geometry'")
    geo = g.geometry
    print(f"  tipo di forme: {sorted(set(geo.geom_type.astype(str)))}")
    print(f"  la colonna si chiama {geo.name!r} e contiene oggetti, non numeri.\n")

    # una forma di media complessita', cosi' il testo si legge
    nv = geo.count_coordinates() if hasattr(geo, "count_coordinates") else \
        geo.apply(lambda s: len(s.exterior.coords) if s.geom_type == "Polygon"
                  else 0)
    i = int(np.argsort(np.abs(np.asarray(nv) - 6))[0])
    forma = geo.iloc[i]
    testo = forma.wkt
    print(f"  guardiamo la riga {i}. Stampata, la sua geometria e' questa:\n")
    print(f"    {testo[:300]}{'...' if len(testo) > 300 else ''}\n")
    print("  Togli la parola POLYGON e le parentesi e resta una LISTA DI")
    print("  COORDINATE, a coppie: x y, x y, x y. L'ultima coppia e' uguale")
    print("  alla prima, perche' un poligono e' una linea che si richiude.\n")
    print(f"    vertici di questa forma : {int(np.asarray(nv)[i])}")
    print(f"    vertici in tutto il file: {int(np.asarray(nv).sum()):,}")
    print("\n  ECCO IL PUNTO: la forma NON e' un'immagine. Non ci sono pixel,")
    print("  non c'e' un colore, non c'e' uno spessore di linea. Sono solo")
    print("  numeri. Il disegno lo fa dopo chi guarda — QGIS, matplotlib, il")
    print("  browser — e ognuno puo' disegnarlo diverso. Per questo lo stesso")
    print("  shapefile e' grigio nel progetto vestito e colorato qui sotto.")

    # ---------------------------------------------------------------- 3
    riga("3. IL CRS: cosa significano quei numeri")
    print(f"  CRS dichiarato: {g.crs.name if g.crs else 'NESSUNO'}")
    print(f"  EPSG: {g.crs.to_epsg() if g.crs else '—'}")
    print(f"  unita' di misura: "
          f"{g.crs.axis_info[0].unit_name if g.crs else '—'}\n")
    ovest, sud, est, nord = g.total_bounds
    print(f"  il dato sta tutto dentro questo rettangolo:")
    print(f"    x da {ovest:,.0f} a {est:,.0f}   ({(est - ovest) / 1000:.1f} km)")
    print(f"    y da {sud:,.0f} a {nord:,.0f}   ({(nord - sud) / 1000:.1f} km)")
    if g.crs and g.crs.to_epsg() != 4326:
        centro = gpd.GeoSeries(
            gpd.points_from_xy([(ovest + est) / 2], [(sud + nord) / 2]),
            crs=g.crs).to_crs(4326)
        print(f"\n  il centro del rettangolo, in coordinate proiettate, e'")
        print(f"    {(ovest + est) / 2:,.0f} , {(sud + nord) / 2:,.0f}")
        print(f"  che in latitudine/longitudine fa")
        print(f"    {centro.y.iloc[0]:.5f} N , {centro.x.iloc[0]:.5f} E")
        print("\n  Sono LO STESSO PUNTO scritto in due lingue. Senza il .prj")
        print("  la traduzione non e' possibile: resterebbero numeri muti.")
    print("\n  Il vantaggio delle coordinate proiettate: sono METRI. Puoi")
    print("  sottrarle, fare Pitagora, calcolare aree. Con i gradi no — un")
    print("  grado di longitudine a Milano vale 74 km, all'equatore 111.")

    # ---------------------------------------------------------------- 4
    riga("4. LA GEOMETRIA SA FARE I CONTI")
    ar = geo.area
    print("  Perche' la colonna contiene forme e non testo, si puo' chiedere")
    print("  loro qualcosa. Sono le stesse operazioni dei 'geoprocessing'")
    print("  di QGIS, ma scritte:\n")
    print(f"    g.geometry.area        -> mediana {ar.median():,.0f} "
          f"{'m2' if g.crs and g.crs.axis_info[0].unit_name == 'metre' else ''}"
          f" · totale {ar.sum() / 1e6:,.1f} km2")
    print(f"    g.geometry.length      -> perimetro mediano "
          f"{geo.length.median():,.0f} m")
    print(f"    g.geometry.centroid    -> il punto al centro di ogni forma")
    print(f"    g.geometry.bounds      -> il rettangolo che contiene ognuna")
    print(f"    g.geometry.buffer(10)  -> ogni forma allargata di 10 m")
    print(f"    a.intersects(b)        -> si toccano? (il cuore dei join "
          f"spaziali)")
    print("\n  Un indicatore vero, calcolato adesso, per far vedere che sono")
    print("  conti normali — la COMPATTEZZA di ogni forma, cioe' quanto")
    print("  assomiglia a un cerchio (1 = cerchio perfetto):\n")
    comp = (4 * np.pi * ar) / (geo.length ** 2)
    comp = comp.replace([np.inf, -np.inf], np.nan).dropna()
    print(f"    mediana {comp.median():.2f} · p05 {comp.quantile(.05):.2f} · "
          f"p95 {comp.quantile(.95):.2f}")
    print("  Edifici bassi e squadrati stanno intorno a 0.7-0.8; forme lunghe")
    print("  e strette scendono verso zero. E' morfologia, in due righe.")

    # ---------------------------------------------------------------- 5
    col = scegli_colore(g, colore)
    riga("5. FILTRARE LA TABELLA = FILTRARE LA MAPPA")
    if col:
        soglia = g[col].quantile(.9)
        alti = g[g[col] > soglia]
        print(f"  g[g['{col}'] > {soglia:.1f}]  ->  {len(alti):,} righe su "
              f"{len(g):,}\n")
        print("  Questa e' una selezione di pandas, identica a quelle che fai")
        print("  su un CSV. Ma siccome le righe si portano dietro la forma,")
        print("  il risultato e' ANCHE una mappa: e' il quarto pannello della")
        print("  figura. Selezionare righe e selezionare pezzi di territorio")
        print("  sono la stessa operazione. E' tutto qui il 'GIS'.")
    else:
        print("  (nessuna colonna numerica: salto)")

    # ---------------------------------------------------------------- 6
    riga("6. LA FIGURA")
    fig, ax = plt.subplots(2, 2, figsize=(13, 12))
    fig.suptitle(f"Uno shapefile, quattro modi di guardarlo — {p.name}",
                 fontsize=14, y=0.98)

    # (a) una forma sola, con i vertici
    a = ax[0, 0]
    xs, ys = forma.exterior.xy
    a.plot(xs, ys, "-", color="#1f4e79", lw=1.5)
    a.fill(xs, ys, color="#1f4e79", alpha=.15)
    a.plot(xs, ys, "o", color="#c0392b", ms=6, zorder=3)
    for k, (vx, vy) in enumerate(zip(xs[:-1], ys[:-1])):
        a.annotate(f"{vx:.0f}\n{vy:.0f}", (vx, vy), fontsize=6.5,
                   ha="center", va="bottom", color="#c0392b",
                   xytext=(0, 6), textcoords="offset points")
    a.set_title(f"(a) UNA riga = UNA forma\nriga {i}, "
                f"{int(np.asarray(nv)[i])} vertici — sono solo coordinate",
                fontsize=10)
    a.set_aspect("equal"); a.margins(.3)
    a.ticklabel_format(style="plain", useOffset=False)
    a.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(3))
    a.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(4))
    a.tick_params(labelsize=6)
    plt.setp(a.get_xticklabels(), rotation=20, ha="right")

    # (b) uno zoom: le forme diventano un pezzo di citta'
    b = ax[0, 1]
    cx, cy = (ovest + est) / 2, (sud + nord) / 2
    cen = geo.representative_point()
    dentro = ((cen.x > cx - zoom) & (cen.x < cx + zoom) &
              (cen.y > cy - zoom) & (cen.y < cy + zoom))
    fetta = g[dentro.values]
    if len(fetta) < 5:            # centro geometrico vuoto: uso il piu' denso
        cx, cy = cen.x.median(), cen.y.median()
        dentro = ((cen.x > cx - zoom) & (cen.x < cx + zoom) &
                  (cen.y > cy - zoom) & (cen.y < cy + zoom))
        fetta = g[dentro.values]
    fetta.plot(ax=b, color="#34495e", edgecolor="white", lw=.3)
    b.set_title(f"(b) {len(fetta)} righe insieme\n"
                f"finestra {2 * zoom:.0f} x {2 * zoom:.0f} m — "
                f"nessuno ha disegnato una citta': emerge",
                fontsize=10)
    b.set_aspect("equal"); b.set_xticks([]); b.set_yticks([])

    # (c) stesso zoom, colorato da una colonna: tabella -> mappa
    c = ax[1, 0]
    if col and len(fetta):
        fetta.plot(ax=c, column=col, cmap="magma", edgecolor="white", lw=.3,
                   legend=True, legend_kwds={"shrink": .6, "label": col})
        c.set_title(f"(c) la stessa fetta, colorata dalla colonna «{col}»\n"
                    f"il colore viene dalla TABELLA, la forma dal .shp",
                    fontsize=10)
    else:
        c.text(.5, .5, "nessuna colonna numerica", ha="center")
        c.set_title("(c)", fontsize=10)
    c.set_aspect("equal"); c.set_xticks([]); c.set_yticks([])

    # (d) tutto il file, e la selezione sopra. A questa scala un edificio e'
    # piu' piccolo di un pixel: si disegnano i CENTROIDI come punti, altrimenti
    # i poligoni spariscono e la mappa sembra vuota.
    d = ax[1, 1]
    d.scatter(cen.x, cen.y, s=.06, c="#c8ccd0", lw=0, rasterized=True)
    if col:
        ca = alti.geometry.representative_point()
        d.scatter(ca.x, ca.y, s=.35, c="#c0392b", lw=0, rasterized=True)
        d.set_title(f"(d) tutto il file, un punto per riga · in rosso "
                    f"g[{col} > {soglia:.0f}]\nuna riga di pandas che diventa "
                    f"geografia: gli edifici alti",
                    fontsize=10)
    else:
        d.set_title("(d) tutto il file, un punto per riga", fontsize=10)
    d.set_aspect("equal"); d.set_xticks([]); d.set_yticks([])

    fig.tight_layout(rect=(0, 0.02, 1, 0.96), h_pad=4.0)
    fig.text(.5, .005,
             "una tabella in cui una colonna contiene forme: "
             "e' tutta qui la definizione di shapefile",
             ha="center", fontsize=9, style="italic", color="#555")
    fig.savefig(USCITA, dpi=130)
    print(f"  scritto {USCITA.resolve()}")

    # ---------------------------------------------------------------- 7
    riga("7. SCRIVERE — e vedere i quattro file nascere")
    fuori = Path("prova_scrittura")
    fuori.mkdir(exist_ok=True)
    campioncino = g.head(200)
    dst = fuori / "campione.shp"
    campioncino.to_file(dst)
    print(f"  ho salvato le prime 200 righe in {fuori}/ :\n")
    for f in sorted(fuori.iterdir()):
        print(f"    {f.name:<20} {f.stat().st_size / 1024:>8.1f} KB")
    print("\n  Eccoli: da una riga di codice sono comparsi tutti e quattro.")
    print("  Prova a cancellare il .dbf e a rileggere: le forme ci sono ma")
    print("  gli attributi spariscono. Prova a cancellare il .prj: i numeri")
    print("  restano ma nessuno sa piu' dove sono nel mondo.\n")
    print("  Se questa cosa dei quattro file ti da' fastidio, hai ragione:")
    print("  esiste il GeoPackage (.gpkg), UN file solo, senza limiti sui")
    print("  nomi delle colonne (lo shapefile li taglia a 10 caratteri!) e")
    print("  senza il tetto dei 2 GB. Si converte cosi':\n")
    print("      g.to_file('dati.gpkg', driver='GPKG')\n")
    print("  Lo shapefile sopravvive solo perche' nel 1998 ha vinto e ora")
    print("  ce l'hanno tutti. Il DBT te lo danno cosi'; tu, per i file che")
    print("  produci, usa .gpkg.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Smonta uno shapefile per capire cos'e'.")
    ap.add_argument("percorso", help="il file .shp")
    ap.add_argument("--colore", default=None,
                    help="colonna da usare per i colori (default: la piu' "
                         "variabile)")
    ap.add_argument("--zoom", type=float, default=300,
                    help="semilato in metri della finestra di zoom "
                         "(default 300)")
    a = ap.parse_args()
    main(a.percorso, a.colore, a.zoom)
