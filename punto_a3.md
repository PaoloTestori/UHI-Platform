# Step A3 — Superficie vs aria alle stazioni (Milano)

## Metodo
Anomalie parallele rispetto al rurale, sugli stessi punti:
- superficie: anomalia LST dalla griglia del bundle, finestra 3x3 (~1,1 km)
- aria: minima estiva 2021-2025 meno media delle 3 rurali (rif. 19,37 °C)

## Verifica incrociata: SUPERATA
Urbane positive su entrambi i prodotti (LST +6,4/+8,1 · aria +2,5/+2,8),
rurali nettamente sotto (LST +3,1/+4,2 · aria +0,4/+0,6).
Satellite e stazioni a terra concordano su chi è caldo: cross-validation
riuscita fra due strumenti indipendenti.

## Il risultato: gli ordinamenti divergono DENTRO l'urbano
| stazione | rango LST | rango aria |
|---|---|---|
| Juvara | 3ª | **1ª** |
| Brera | 2ª | 2ª |
| Marche | **1ª** | 3ª |
| Zavattari | 4ª | 4ª |

La più calda di giorno (Marche) è 3ª di notte; la più calda di notte (Juvara)
è 3ª di giorno. **Versione spaziale del risultato di A2**: i due prodotti
rispondono a meccanismi diversi.

**rho = +0,71 NON va citato**: nasce dal contrasto urbano-rurale, che i due
prodotti condividono per costruzione. Il contenuto è nell'ordinamento interno.

## Prudenza obbligatoria
- Scarti minimi: Marche e Zavattari pari nell'aria (+2,5 entrambe).
- Ampiezze diverse: 1,7 °C fra prima e ultima in LST, 0,3 °C in aria.
- 4 punti, celle ~370 m → **illustrazione, non dimostrazione**.

## Scoperta laterale (più forte del risultato principale)
Stazioni senza dato aria ma con LST:
- **Rho Scalo Fiorenza +9,7** — più calda di ogni urbana milanese
- **Corsico +7,8** — pari a Brera
- **Cinisello Parco Nord +2,1**, **Lambrate +1,0** — anomalie da rurale
  dentro l'agglomerato
Conseguenze: (a) la variabilità intra-agglomerato supera di molto quella fra
le 4 urbane → l'intra-urbano si studia sui pixel, non sulle stazioni (conferma
il limite di A4); (b) Cinisello Parco Nord è la validazione empirica della
regola dei due raggi di classify_stations.py.

## Limite da sanare se serve solidità
LST dal composito **100 m** (anteprima) con griglia popup sottocampionata a
~370 m: ogni stazione "vede" ~1 km di tessuto misto. Rifare sul prodotto a 30 m
prima di dare peso agli scarti fra le urbane.