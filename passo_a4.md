# Step A4 — Differenziazione intra-urbana: c'è, ed emerge col cielo sereno

## Base
964 notti (2015-2025, giu-ago) con tutte e 7 le stazioni attive.
Divario di ciascuna urbana rispetto alla media di 3 rurali.

## La classifica è sistematica, non rumore
| stazione | divario | err.std |
|---|---|---|
| Juvara | +2.87 | 0.041 |
| Brera | +2.82 | 0.041 |
| Marche | +2.47 | 0.039 |
| Zavattari | +2.13 | 0.038 |

Escursione 0.74 °C. Test a coppie sulla STESSA notte: |t| fra 12.9 e 22.9 su
5 coppie. Unica coppia indistinguibile: **Brera-Juvara** (-0.04, |t|=2.4) —
sono lo stesso tessuto denso.
Zavattari (San Siro/Lotto, tessuto aperto) isolata in fondo.

## RISULTATO PRINCIPALE: la morfologia conta solo col cielo sereno
Nelle 119 notti serene E calme (terzili bassi di nuvole e vento):
| stazione | tutte | ideali | guadagno |
|---|---|---|---|
| Brera | +2.82 | +3.76 | **+0.94** |
| Juvara | +2.87 | +3.61 | +0.74 |
| Marche | +2.47 | +3.07 | +0.60 |
| Zavattari | +2.13 | +2.35 | **+0.22** |

Il guadagno è ORDINATO secondo la densità del tessuto.
**Escursione fra stazioni: 0.74 → 1.41 °C (raddoppia).**

Lettura: quando le condizioni sinottiche permettono all'isola di formarsi
pienamente, il tessuto decide quanto ciascun sito ne beneficia. Con vento o
nuvole il rimescolamento livella la città. Le differenze morfologiche esistono
ma si esprimono solo in regime radiativo favorevole.
→ **Ponte diretto con A2b e con il ramo morfologia (B1): il cielo sereno è il
regime in cui la morfologia è misurabile.**

## Cautele
- Le coppie con Zavattari hanno dev.std alta (1.15 / 1.00 vs 0.55-0.63):
  stazione più variabile — escludere un problema di sito prima di attribuire
  tutto alla morfologia.
- 119 notti ideali = 12% del campione: verificare che non si concentrino in
  pochi anni.
- 4 stazioni: illustrazione forte, non modello. Il quantitativo resta sui pixel.

## Conseguenza operativa per B1
Se si costruirà la regressione morfologia→temperatura sul ramo aria, va fatta
sulle notti a cielo sereno, non su tutte: altrimenti il segnale morfologico
viene diluito dalle notti in cui l'atmosfera lo cancella.

# Step A4b — Zavattari: gradino strumentale nel 2019

## Fatto accertato
Scarto di Zavattari dalle altre 3 urbane, per anno:
  2015-2018: -1.31 / -1.38 / -1.31 / -1.16   (stabile ~-1.3)
  2019-2025: -0.26 ... -0.05 ... -0.16       (stabile ~-0.2)
**Salto di oltre 1 °C nel 2019**, con dev.std invariata (0.73-0.87) prima e dopo.
Non deriva graduale → non è urbanizzazione: è discontinuità strumentale
(sensore sostituito / stazione ricollocata / schermatura cambiata).

## Effetto su A4
Il divario medio di Zavattari (+2.13 su 964 notti) mescola DUE regimi.
La sua posizione isolata in fondo alla classifica intra-urbana è in buona parte
artefatto del periodo pre-2019. **A4 va rifatto su 2019-2025.**

## Altri esiti
- Nessun outlier (0 notti oltre 3σ), distribuzione regolare: non è sporcizia
  nei dati, è un cambio di livello.
- Lo scarto dipende dal VENTO (rho +0.27, |t|=8.7): con vento debole Zavattari
  si stacca di più (-0.96) che con vento forte (-0.34). Coerente con
  l'ipotesi morfologica del sito aperto (cfr. guadagno +0.22 vs +0.94 di Brera).
- La variabilità in eccesso NON è spiegata dal meteo: dev.std delle coppie con
  Zavattari invariata nelle notti ideali (1.15→1.21, 1.00→1.00). Rumore di
  fondo indipendente dalle condizioni → rafforza il sospetto strumentale.

## Prossimo passo
Rifare A4 su 2019-2025 (periodo omogeneo) e verificare se reggono:
(a) l'ordinamento fra le 4 urbane, (b) il raddoppio dell'escursione nelle notti
serene e calme. Se reggono, A4 è salvo con Zavattari meno isolata.

# Step A4c — A4 rifatto sul periodo omogeneo (2019-2025)

## Cosa NON regge: la classifica
611 notti, periodo post-gradino Zavattari.
| stazione | 2015-2025 | 2019-2025 |
|---|---|---|
| Juvara | +2.87 | **+2.93** |
| Brera | +2.82 | +2.66 |
| Marche | +2.47 | +2.51 |
| Zavattari | +2.13 | **+2.52** |

- Escursione: **0.74 → 0.42 °C**.
- Zavattari risale di 0.39 e diventa **indistinguibile da Marche**
  (differenza -0.01, |t|=0.3). Non è più il fanalino isolato: era artefatto
  del gradino pre-2019.
- Brera e Juvara, prima gemelle, ora si separano (-0.27, |t|=14.4):
  **Juvara passa in testa**.

## Cosa REGGE: il meccanismo del cielo sereno
82 notti serene e calme su 611:
| stazione | tutte | ideali | guadagno |
|---|---|---|---|
| Brera | +2.66 | +3.54 | **+0.87** |
| Juvara | +2.93 | +3.60 | +0.67 |
| Marche | +2.51 | +3.01 | +0.50 |
| Zavattari | +2.52 | +2.71 | **+0.19** |

Guadagni quasi identici al periodo contaminato (0.94/0.74/0.60/0.22).
**Escursione 0.42 → 0.89 °C: raddoppia, come prima.**

## Perché i due esiti divergono
Un gradino strumentale sposta il LIVELLO medio ma non altera la RISPOSTA della
stazione al meteo notte per notte. Quindi il livello di Zavattari era
contaminato, la sua reattività no.

## Argomento morfologico rafforzato
Zavattari e Marche hanno ora lo stesso divario medio (+2.52 vs +2.51) ma
guadagni opposti nelle notti favorevoli (+0.19 vs +0.50).
**Stessa isola media, reazione opposta quando le condizioni la lasciano
formare.** Non spiegabile da un offset strumentale → è il sito.

## Conclusione riformulata di A4
La differenziazione intra-urbana NON sta nel livello medio del divario
(0.42 °C, quasi nulla), ma nella **sensibilità alle condizioni sinottiche**.
Il ponte con B1 resta: la morfologia si misura sulle notti a cielo sereno,
e la variabile da spiegare è il guadagno, non il divario medio.

# Step A4d — Incertezza dei guadagni: il risultato regge

## Guadagno per stazione (82 notti ideali vs 529 resto, insiemi disgiunti)
| stazione | guadagno | err.std | \|t\| |
|---|---|---|---|
| Brera | **+1.01** | 0.09 | 10.6 |
| Juvara | +0.77 | 0.09 | 8.3 |
| Marche | +0.58 | 0.10 | 6.0 |
| Zavattari | **+0.22** | 0.10 | 2.3 |

Errori 0.09-0.10, non ~0.25 come temuto: Brera e Zavattari separati da ~8 err.std.

## Test appaiato: TUTTE le coppie si ampliano
| coppia | resto | ideali | Δ | \|t\| |
|---|---|---|---|---|
| Brera - Zavattari | +0.04 | **+0.82** | +0.78 | 7.7 |
| Brera - Marche | +0.10 | +0.53 | +0.43 | 7.1 |
| Juvara - Zavattari | +0.34 | +0.89 | +0.55 | 5.7 |
| Brera - Juvara | -0.30 | -0.06 | +0.23 | 4.4 |
| Marche - Zavattari | -0.06 | +0.30 | +0.35 | 4.1 |
| Juvara - Marche | +0.40 | +0.59 | +0.19 | 2.8 |

Sei coppie su sei, |t| da 2.8 a 7.7. Nessuna eccezione.

## Il risultato, formulato
**La differenza fra siti urbani non sta nel divario medio, sta nella
sensibilità alle condizioni sinottiche.**
- Brera e Zavattari: identiche nelle notti normali (+0.04), separate di +0.82
  in quelle serene e calme.
- Marche e Zavattari: indistinguibili in media (-0.06), distinte nel regime
  favorevole (+0.30).
Mediando su tutte le notti i tessuti si confondono; selezionando il regime
radiativo giusto si separano nell'ordine atteso dalla densità.

## Conseguenza per B1 (morfologia)
La variabile da spiegare NON è il divario medio ma il **guadagno in regime
favorevole**. Una regressione morfologia→temperatura fatta su tutte le notti
diluirebbe il segnale fino a farlo sparire.