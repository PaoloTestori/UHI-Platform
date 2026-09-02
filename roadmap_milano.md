# Verticalizzazione su Milano — roadmap

**Obiettivo:** passare da copertura (111 città) a profondità su un caso.
**Destinatario:** contatto DAStU (Colaninno). Il formato d'arrivo è una NOTA con
figure, non una nuova piattaforma. La piattaforma esistente resta come
credenziale di ingegneria, non come veicolo del risultato.

**Regola:** ogni analisi parte dall'audit del dato, non dall'ipotesi.

---

## A — Fattibili con i dati già sul disco

- [X] **A1 · Trend trentennale del divario notturno (1989–2026)**
  L'UHI di Milano si sta intensificando? Il divario è una differenza: il
  riscaldamento globale si cancella, resta il cambiamento di territorio.
  - [ ] Audit di omogeneità: spostamenti stazione, cambi sensore
  - [ ] Verificare rurali urbanizzate (Rodano, Lacchiarella): se la campagna
        diventa periferia il divario cala per anagrafica, non per clima
  - [ ] Sottoinsieme di stazioni costante sull'intero periodo
  - [ ] Trend + significatività
  > Senza l'audit di omogeneità il risultato non è presentabile. Rodano compromessa, Arconate da verificare

- [X] **A2 · Correlazione divario notturno vs ondate di calore**
  Previsione falsificabile: rho positivo dove il satellitare dava ≈0.
  - [ ] Serie giornaliera del divario + audit copertura per anno
  - [ ] Aggancio ERA5/t2m (NON usare la minima rurale: correlare una
        differenza con un suo termine genera correlazione spuria)
  - [ ] Spearman su t2m continua (confrontabile per costruzione col satellitare)
  - [ ] Versione a soglia (percentile / giorni consecutivi) per la frase comunicabile
  - [ ] Replica su Bologna, dichiarandone i limiti (2 urbane, una in quota)

- [X] **A3 · Confronto puntuale superficie-vs-aria alle stazioni**
  Alle coordinate di ogni stazione ci sono entrambe le misure: LST 30 m diurna
  e aria notturna. La più calda di notte è la più calda di giorno?
  Trasforma il contrasto fra i due prodotti da temporale a spaziale.

- [X] **A4 · Differenziazione intra-urbana**
  Brera (centro storico) vs Juvara / Marche / Zavattari: quanto varia il divario?
  Risponde a "QUALE città è calda", non "quanto".
  > 4 punti: illustrazione e verifica, mai regressione.

- [X] **A5 · Ciclo orario di Oke per stazione** *(ramo dedicato, avviato)*
  Non una curva urbana media ma la famiglia di curve: come differisce il ciclo
  notturno fra centro e periferia.

- [ ] **A6 · Stagionalità del divario**
  Gli storici sono annuali, non solo estivi. L'inverno padano (riscaldamento
  domestico, inversioni persistenti) è metà del dato che non stai usando.

- [X] **A7 · Divario vs condizioni sinottiche**
  Notti serene e calme vs ventose/nuvolose. Con ERA5 già agganciato è la
  verifica del meccanismo di Oke: dimostrare la fisica invece di citarla.

- [X] **A8 · Lapse rate rurale (−1,25 °C/100 m)**
  Già trovato. Circa il doppio dello standard ICAO. Lettura scelta: gradiente
  orizzontale fra superfici con bilanci energetici diversi, non gradiente
  verticale. Era il gancio previsto per la mail.

- [ ] **A9 · Controlli aperti sul ramo satellitare** *(abilitante)*
  - [ ] Audit azimutale dell'anello rurale
  - [ ] Esclusione scene con artefatti
  - [ ] Separazione path 193/194
  > Non producono scoperte: rendono difendibile tutto il resto. Da fare PRIMA
  > di presentare A1 o A2.

- [ ] **A10 · Mappa di anomalia LST assoluta**
  Anomalia di un'estate vs mediana pluriennale. Comunicazione, non ricerca.
  Da tenere separata dalla SUHII, mai mescolata.

---

## B — Richiedono nuova acquisizione

- [ ] **B1 · Morfologia urbana** ← *filone di maggior interesse*
  Il salto da "misuro" a "spiego": quali caratteristiche del tessuto predicono
  il calore. Decine di migliaia di celle = i gradi di libertà che le 4 stazioni
  non danno.
  - [ ] **Audit DBT altezze edifici Comune di Milano** ← prerequisito assoluto:
        senza altezze niente SVF né H/W, il ramo non parte
  - [ ] Tessellation ~100 m (momepy / OSMnx)
  - [ ] Calcolo SVF, H/W, densità, copertura
  - [ ] Regressione morfologia → LST diurna (VIF, NDVI e albedo come controlli)
  - [ ] **Integrazione col ramo stazioni:** NON un modello unico, ma due modelli
        separati sulle stesse variabili, e confronto dei coefficienti.
        Atteso: SVF con segno POSITIVO su LST diurna (più radiazione in ingresso)
        e NEGATIVO sull'UHI notturna (il canyon irraggia e si raffredda).
        L'inversione di segno È il risultato.
  - [ ] Morfometria attorno alle stazioni su intorno 300–500 m (area sorgente),
        non sul pixel; verificare sensibilità al raggio
  - [ ] Dichiarare i supporti spaziali diversi fra i due lati del confronto

- [ ] **B2 · Local Climate Zones (Stewart & Oke 2012)**
  Classificare Milano in LCZ e riportare la SUHII per zona. È il vocabolario
  standard: rende i numeri confrontabili con la letteratura internazionale.

- [ ] **B3 · LST notturna satellitare (CDS, 1 km)**
  Chiuderebbe il quadrante mancante (hai superficie-diurna e aria-notturna,
  manca superficie-notturna). Ma 1 km è incompatibile con i 30 m: prodotto
  separato, non integrabile.

- [ ] **B4 · Esposizione della popolazione**
  Incrocio anomalia × dati censuari ISTAT: quante persone, quali fasce d'età
  nelle aree più calde. L'unica voce che risponde a "e allora?".
  La più spendibile verso enti (AMAT, Comune).

- [ ] **B5 · Validazione contro UrbClim**
  Copernicus/VITO copre Milano a 100 m. Capitolo di validazione contro un
  prodotto istituzionale.

---

## Priorità

**Per la mail a Colaninno (costo di acquisizione zero):** A2, A1, A8.
**Per dimostrare di saper fare il loro mestiere:** B1, B2 — settimane, non sere.
**Per il "e allora?":** B4.
**Abilitante e non negoziabile prima di presentare:** A9.

## Impacchettamento

- [ ] Nota metodologica con figure (4–5 pagine) — il veicolo del risultato
- [ ] Eventuale pagina di case study linkata dalla piattaforma (una pagina,
      da leggere scorrendo — NON una seconda piattaforma)
- [ ] Mail: tre righe + link piattaforma + nota

> Non costruire il contenitore prima di avere il risultato.