# Punto A2 — Cosa governa l'isola di calore notturna di Milano

**Base dati:** 973 notti estive (giu–ago, 2015–2025), composizione fissa —
3 urbane (Brera, Juvara, Marche) + 3 rurali (Lacchiarella, San Colombano,
Arconate). Rodano esclusa perché urbanizzata (vedi A1).
**Misura del caldo:** t2m ERA5 (Open-Meteo) sul punto rurale 45.40/9.15, lo
stesso usato sul ramo satellitare. Indipendente dal divario per costruzione:
correlare una differenza con un suo termine darebbe rho spurio.

---

## 1. Il risultato cercato: il contrasto fra i due prodotti

Stessa città, stessa variabile, stessa Spearman:

| prodotto | rho con t2m |
|---|---|
| SUHII satellitare (superficie, ~10:00) | **+0.03** — nullo |
| Divario notturno dell'aria | **+0.24 … +0.46** |

Il gradiente per terzile di temperatura notturna è monotòno:
**2.41 → 2.75 → 3.02 °C**.
Nelle notti da ondata di calore (t2m ≥ 90° percentile): **+3.18 °C** contro
**+2.68 °C** delle altre → **+0.51 °C**.

**Perché sul satellite si cancella e qui no.** Con t2m giornaliera, urbano e
rurale correlano entrambi fortissimo (+0.90 e +0.83): il caldo alza tutti e due,
come sul satellitare. Ma l'urbana sale *un po' di più*, e quella asimmetria è
tutta l'intensificazione. Sul satellitare le due classi salivano identiche.

---

## 2. Il controllo: era davvero il caldo, o l'anticiclone?

Le ondate arrivano con alta pressione — cielo sereno e vento debole, che
massimizzano l'UHI di per sé. Verifica per stratificazione (non regressione:
la tabella si legge e si verifica).

**Il vento non era un confondente:** `t2m_prec ~ vento = +0.07`, cioè le notti
calde non sono sistematicamente più calme. E a vento costante il divario cresce
comunque lungo ogni riga (2.42→3.35 calme, 2.23→3.00 medie, 2.46→2.73 ventose).
Il caldo ha un effetto proprio.

**Il vento però modula l'intensità del legame** — è interazione, non
confondimento:

| strato vento | rho(gap, caldo) |
|---|---|
| calmo | **+0.40** |
| medio | +0.28 |
| ventoso | +0.11 (appena significativo) |

Il rimescolamento distrugge la stratificazione notturna che permette al divario
di formarsi.

---

## 3. La scoperta principale: la nuvolosità batte il caldo

`gap ~ nuvole = **−0.50**` — la correlazione più forte dell'intero lavoro,
doppia rispetto al legame col caldo.

| cielo | divario medio |
|---|---|
| sereno | **3.35 °C** |
| misto | 2.85 °C |
| coperto | **2.03 °C** |

**1.3 °C** fra sereno e coperto, contro i **0.5 °C** fra ondata e resto.

È il meccanismo di Oke misurato direttamente: sotto le nubi la controradiazione
infrarossa impedisce alla campagna di raffreddarsi per irraggiamento, e il
divario si comprime.

---

## 4. Ipotesi di saturazione *(da verificare, non affermare)*

| strato cielo | rho(gap, caldo) |
|---|---|
| sereno | +0.07 — piatto (3.29 → 3.39 → 3.38) |
| misto | +0.22 |
| coperto | +0.26 |

A cielo terso l'UHI sembra già al massimo consentito dalla fisica: aggiungere
caldo non la fa crescere. Sotto le nubi c'è margine e il caldo lo riempie.
**Il cielo pone il tetto; la temperatura conta solo finché si è sotto il tetto.**

---

## 5. Riformulazione del risultato

Non *"l'isola di calore cresce durante le ondate di calore"*, ma:

> **L'UHI notturna di Milano è governata in primo luogo dalla condizione
> radiativa (copertura nuvolosa), modulata dal vento, e la temperatura la
> intensifica solo dove non è già saturata.**

---

## 6. Limiti dichiarati

- **Celle sbilanciate:** i terzili di caldo sono globali, quindi dentro uno
  strato la distribuzione si sbilancia (nel sereno: 81 notti fresche vs 133
  calde). Il +0.07 va confermato con terzili calcolati dentro ogni strato.
- **t2m_giorno (+0.46) predice meglio di t2m_prec (+0.26)**, ma è in parte
  *effetto*: la media del giorno D include la mattina successiva alla notte.
  Come predittore principale va usato **t2m_prec** — più debole, più difendibile.
- **Campioni non appaiati** nel confronto fra i due prodotti: satellitare 51
  scene 2021–2026, aria 973 notti 2015–2025. Il contrasto regge
  qualitativamente, ma va dichiarato.
- La misura è il minimo delle medie orarie sul giorno solare, non un minimo
  istantaneo — coerente con la convenzione ARPA Lombardia.