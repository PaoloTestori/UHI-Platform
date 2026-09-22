"""
coefficiente.py — da dove esce il coefficiente di UN predittore.

La domanda a cui risponde: il coefficiente non e' prodotto dalla formula
dello z. Lo z e' un cambio di unita' (passo 1, non guarda mai la LST); il
coefficiente lo scelgono i minimi quadrati (passo 2, guarda solo quella).

Lo script calcola lo stesso numero per TRE strade indipendenti, e verifica
che coincidano:

  A. forza bruta   — prova tante dosi, tiene quella con la somma dei quadrati
                     piu' piccola (ri-ottimizzando ogni volta gli altri)
  B. formula       — il caso semplice, con il solo predittore: e' la
                     correlazione per la deviazione standard della LST
  C. Frisch-Waugh  — si depura il predittore dagli altri, si depura la LST
                     dagli altri, si misura la pendenza fra i due avanzi

Cambiando PREDITTORE in cima funziona per qualunque colonna del modello.

USO
    python coefficiente.py                # lambda_p
    python coefficiente.py svf            # un altro predittore

Scrive analisi/coefficiente.npz per figura_coefficiente.py. Nessuna rete.
"""
from __future__ import annotations
import sys
from pathlib import Path

import numpy as np
import statsmodels.api as sm

from modello import carica, trend, QUANTO, FORMA, GRADO_TREND

PREDITTORE = "lambda_p"
ANALISI = Path("analisi")
DOSI = np.round(np.arange(-0.2, 0.851, 0.025), 4)  # griglia per la forza bruta
MOSTRA = (0.0, 0.1, 0.2, 0.25, 0.3, 0.32, 0.35, 0.4, 0.5, 0.687)  # righe stampate


def main(nome: str = PREDITTORE) -> None:
    grezzi = QUANTO + FORMA
    if nome not in grezzi:
        raise SystemExit(f"'{nome}' non e' un predittore: scegli fra {grezzi}")

    # ---------------------------------------------------------- il dato
    d = carica()
    u = d[d.urbano].copy()
    for c in ("frac_verde", "frac_agricolo", "frac_acqua", "frac_strada"):
        u[c] = u[c].fillna(0.0)
    p = u.dropna(subset=grezzi + ["lst"]).copy()
    nt = trend(p, GRADO_TREND)
    mu, sd = p[grezzi].mean(), p[grezzi].std()
    Z = (p[grezzi] - mu) / sd
    Z[nt] = p[nt]
    y = p.lst.values
    cols = nt + grezzi
    altri = [c for c in cols if c != nome]
    A = sm.add_constant(Z[altri])

    pieno = sm.OLS(y, sm.add_constant(Z[cols])).fit()
    b = pieno.params[nome]

    print(f"\n{'=' * 70}\nIL PREDITTORE: {nome}\n{'=' * 70}")
    print(f"\n  celle urbane con tutti i predittori: {len(p):,}")
    print(f"  coefficiente nel modello completo:   {b:+.6f} °C per "
          f"deviazione standard")

    # ------------------------------------------- passo 1: il cambio di unita'
    print(f"\n{'=' * 70}\nPASSO 1 — lo z: un cambio di unita', che NON guarda "
          f"la LST\n{'=' * 70}")
    print(f"\n  mu = {mu[nome]:.4f}   sigma = {sd[nome]:.4f}\n")
    print(f"  {'quantile':<12} {'valore':>10} {'z':>9} {'contributo':>12}")
    for q in (0, .25, .5, .75, .95, 1):
        v = p[nome].quantile(q)
        zq = (v - mu[nome]) / sd[nome]
        print(f"  {'q' + str(int(q * 100)):<12} {v:>10.4f} {zq:>+9.3f} "
              f"{b * zq:>+11.3f} °C")
    print(f"\n  la colonna z ha media {Z[nome].mean():.12f} e "
          f"dev.st. {Z[nome].std():.6f}")
    print("  (esatte per costruzione: e' tutto qui il mestiere dello z)")
    print("\n  NOTA: il coefficiente e' lo STESSO su ogni riga. Cambia lo z,")
    print("  quindi cambia il contributo. Il coefficiente descrive la citta',")
    print("  il contributo descrive la cella.")

    # --------------------------------------------------- A. la forza bruta
    print(f"\n{'=' * 70}\nPASSO 2A — forza bruta: prova tutte le dosi\n{'=' * 70}")
    sse = []
    for c0 in DOSI:
        r = sm.OLS(y - c0 * Z[nome].values, A).fit()
        sse.append((r.resid ** 2).sum())
    sse = np.array(sse)

    def somma(c0):
        return (sm.OLS(y - c0 * Z[nome].values, A).fit().resid ** 2).sum()

    minimo = somma(b)
    righe = sorted(set(MOSTRA) | {round(b, 3)})
    print(f"\n  {'dose':>8} {'somma dei quadrati':>22} {'peggio del minimo':>20}")
    for c0 in righe:
        s2 = somma(c0)
        tag = "   <- il minimo" if abs(c0 - round(b, 3)) < 1e-9 else ""
        print(f"  {c0:>+8.3f} {s2:>22,.1f} {s2 - minimo:>+20.1f}{tag}")
    cf = np.polyfit(DOSI, sse, 2)
    vertice = -cf[1] / (2 * cf[0])
    print(f"\n  vertice esatto della parabola: {vertice:+.5f}")
    print("  (a ogni dose provata gli altri coefficienti sono ri-ottimizzati:")
    print("   ogni riga e' il meglio possibile DATA quella dose)")

    # ------------------------------------------------ B. la formula semplice
    print(f"\n{'=' * 70}\nPASSO 2B — la formula, nel caso di un predittore "
          f"solo\n{'=' * 70}")
    s = sm.OLS(y, sm.add_constant(Z[[nome]])).fit()
    r_pears = np.corrcoef(Z[nome], y)[0, 1]
    print(f"\n  corr(z, LST) = {r_pears:+.4f}")
    print(f"  dev.st. LST  = {y.std(ddof=1):.4f} °C")
    print(f"  prodotto     = {r_pears * y.std(ddof=1):+.4f}  <- la pendenza "
          f"grezza")
    print(f"  (OLS con il solo {nome}: {s.params[nome]:+.4f}, R2 "
          f"{s.rsquared:.4f})")
    print("\n  NON e' il coefficiente del modello: e' la risposta alla domanda")
    print("  ingenua, senza «a parita' di tutto il resto».")

    # --------------------------------------------------- C. Frisch-Waugh
    print(f"\n{'=' * 70}\nPASSO 2C — Frisch-Waugh-Lovell: depura, poi misura"
          f"\n{'=' * 70}")
    dep = sm.OLS(Z[nome], A).fit()
    rx = dep.resid
    ry = sm.OLS(y, A).fit().resid
    fw = sm.OLS(ry, sm.add_constant(rx)).fit()
    print(f"\n  gli altri {len(altri)} predittori spiegano il "
          f"{dep.rsquared:.2%} di {nome}")
    print(f"  VIF = 1/(1-R2) = {1 / max(1 - dep.rsquared, 1e-12):.2f}")
    print(f"  resta il {1 - dep.rsquared:.2%} su cui misurare la pendenza\n")
    print(f"  pendenza sugli avanzi:        {fw.params.iloc[1]:+.10f}")
    print(f"  coefficiente modello completo:{b:+.10f}")
    print(f"  differenza:                    {abs(fw.params.iloc[1] - b):.2e}"
          f"   {'OK' if abs(fw.params.iloc[1] - b) < 1e-9 else 'PROBLEMA'}")
    print("\n  E' la definizione operativa di «a parita' di tutto il resto»:")
    print("  la pendenza misurata sulla parte del predittore che non somiglia")
    print("  a nient'altro.")

    # ------------------------------------------------------- per la figura
    ANALISI.mkdir(exist_ok=True)
    np.savez(ANALISI / "coefficiente.npz",
             nome=nome, b=b, mu=mu[nome], sd=sd[nome],
             z=Z[nome].values, lam=p[nome].values, lst=y,
             rx=rx.values, ry=ry.values, fw=fw.params.iloc[1],
             semplice=s.params[nome], r2_dep=dep.rsquared,
             cand=DOSI, sse=sse)
    print(f"\n  scritto {ANALISI}/coefficiente.npz per figura_coefficiente.py\n")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else PREDITTORE)
