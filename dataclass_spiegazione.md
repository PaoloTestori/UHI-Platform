# Le dataclass — cosa sono e come funzionano

### In generale, e nel contesto della piattaforma UHI

Documento esplicativo sulle dataclass: il concetto generale e il ruolo che hanno nel
progetto, dove sono l'ossatura invisibile che rende il sistema modulare.

---

## Il problema che risolvono

Immagina di voler rappresentare un "risultato SUHII": un oggetto che tiene insieme il
numero, la temperatura urbana, quella rurale, il raster, e così via. In Python
"classico", per creare una classe che fa questo devi scrivere parecchia impalcatura
ripetitiva — il costruttore, dove elenchi ogni campo e lo assegni:

```python
class SUHIIResult:
    def __init__(self, suhii, t_urban, t_rural, n_urban, n_rural, anomaly, lst):
        self.suhii = suhii
        self.t_urban = t_urban
        self.t_rural = t_rural
        self.n_urban = n_urban
        # ...e così via, ripetendo ogni nome tre volte
    def __repr__(self):
        return f"SUHIIResult(suhii={self.suhii}, t_urban={self.t_urban}, ...)"
    def __eq__(self, other):
        return (self.suhii, self.t_urban, ...) == (other.suhii, ...)
```

Noiosissimo, e soprattutto *fragile*: ogni campo lo scrivi tre o quattro volte (nel
costruttore, nell'assegnazione, nel `repr`, nell'uguaglianza), e basta un errore di
battitura per introdurre un bug silenzioso.

## Cosa fa la dataclass

Il decoratore `@dataclass` genera tutta quell'impalcatura **al posto tuo**,
automaticamente. Tu dichiari solo i campi, con il loro tipo, e lui scrive costruttore,
`__repr__` e `__eq__` da sé:

```python
from dataclasses import dataclass

@dataclass
class SUHIIResult:
    suhii: float
    t_urban: float
    t_rural: float
    n_urban: int
    n_rural: int
    anomaly: xr.DataArray
    lst: xr.DataArray
```

Questo è *equivalente* al blocco lungo di prima, ma il nome di ogni campo lo scrivi
una volta sola. È questa la magia: `@dataclass` legge le annotazioni `nome: tipo` che
hai scritto e, al momento in cui la classe viene creata, ci "cuce sopra" i metodi
standard. `SUHIIResult(suhii=7.4, t_urban=46.1, ...)` funziona senza che tu abbia
scritto un `__init__`; e se stampi l'oggetto ottieni una descrizione leggibile invece
di `<oggetto all'indirizzo 0x7f...>`.

## Le tre caratteristiche che usi nel tuo codice

**I valori di default.** In `UHIConfig` ogni campo ha un default
(`start_year: int = 2021`). Questo è ciò che ti permette di scrivere
`DEFAULT = UHIConfig()` senza passare nulla: prende tutti i default. Ma puoi anche
sovrascriverne uno solo. È la stessa idea dietro `at_resolution`.

**Il congelamento (`frozen=True`).** `UHIConfig` è dichiarata `@dataclass(frozen=True)`:
significa che una volta creata, **non la puoi più modificare** — se provi a fare
`cfg.resolution = 100` ottieni un errore. Perché lo vuoi? Perché la configurazione è
un insieme di parametri che *definiscono* un calcolo, e mutarli a metà strada per
sbaglio sarebbe un bug insidioso (calcoli metà pipeline a 30 m e metà a 100 m senza
accorgertene). Congelandola, Python ti protegge da quell'errore. Ed è anche il motivo
per cui `at_resolution` non modifica la config ma ne crea una *copia* con il valore
nuovo (`dataclasses.replace`): non potrebbe modificarla, è congelata.

**I metodi.** Una dataclass resta una classe normale: il decoratore genera solo
l'impalcatura, ma tu puoi aggiungere comportamento. Per questo `UHIConfig` ha
`at_resolution`, `SUHIIResult` ha `save_anomaly`, `CityUHI` ha `to_dict`. I dati e le
operazioni su quei dati stanno insieme, dove ha senso.

## Perché contano *in questo* contesto — sono i contratti tra i moduli

Qui arriviamo al punto centrale. Guarda il flusso: `geometry.py` produce un
`CityGeometry`, che `data_access`, `lst` e `landcover` ricevono e usano. `suhii.py`
produce un `SUHIIResult`, che `viz` e `pipeline` consumano. `pipeline` produce un
`CityUHI`, che il precalcolo salva e domani l'API servirà.

Ognuna di queste dataclass è **l'interfaccia tra un modulo e il successivo**: un
pacchetto con una forma precisa e dichiarata. Quando `viz.py` riceve un `SUHIIResult`,
*sa esattamente* cosa c'è dentro — `.suhii`, `.t_urban`, `.anomaly` — perché la
dataclass lo dichiara nero su bianco, con i tipi. Questo è ciò che rende i moduli
indipendenti: `viz` non ha bisogno di sapere *come* `suhii` ha calcolato il risultato,
gli basta conoscere la *forma* del pacchetto che riceve.

Per capire quanto valga, guarda l'alternativa. Avresti potuto passare i risultati come
**dizionari** (`{"suhii": 7.4, "t_urban": 46.1}`) o come **tuple**
(`(7.4, 46.1, 38.7)`). Funzionerebbe, ma:

- con un dizionario, se scrivi `result["t_urbana"]` invece di `t_urban` il programma
  non se ne accorge finché non crasha da qualche parte lontana; non hai i tipi, non
  hai il completamento automatico nell'editor, e nessuno *documenta* quali chiavi
  esistono.
- con una tupla è ancora peggio: `result[3]` — cos'è il quarto elemento? Devi andare a
  controllare ogni volta.

La dataclass ti dà invece accesso **per nome, tipato e auto-documentato**: scrivi
`result.t_urban`, l'editor te lo suggerisce, e se sbagli nome te lo segnala subito. Il
codice diventa leggibile e gli errori emergono presto.

## Il legame con "modificabile senza rompere tutto"

Ecco perché le dataclass sono "i contratti", e perché vanno evoluti *per aggiunta*.
Se domani aggiungi un campo `stazioni` a `CityUHI`, o `start_year` al `to_dict`, tutto
il codice che leggeva i campi vecchi continua a trovarli identici — hai solo aggiunto
qualcosa in più. È additivo, quindi sicuro. Ciò che romperebbe i consumatori a valle è
*rinominare* o *cambiare significato* a un campo esistente (`viz` cerca `.t_rural` e
non lo trova più). Finché aggiungi e non stravolgi, i contratti reggono e il sistema
non si accorge del cambiamento. È esattamente questa proprietà che rende la base
estendibile senza traumi — e sono le dataclass a incarnarla.

## In una frase

Una dataclass è una classe in cui dichiari solo i *dati* (nome e tipo di ogni campo) e
Python ti scrive gratis tutta l'impalcatura; nel progetto sono i pacchetti tipati che
i moduli si passano l'un l'altro, ed è la loro forma esplicita e dichiarata a rendere
il sistema modulare e sicuro da far crescere.

---

### Le dataclass della piattaforma UHI (riferimento rapido)

| Dataclass | Prodotta da | Consumata da | Contiene (in sintesi) |
|---|---|---|---|
| `UHIConfig` | `config.py` (`DEFAULT`) | tutti i moduli | parametri del calcolo (anni, mesi, soglie, classi…) — *frozen* |
| `CityGeometry` | `geometry.py` | data_access, lst, landcover, viz | AOI, proiezione UTM, anello, bbox |
| `LandsatSearch` | `data_access.py` | lst | scene trovate, conteggio, flag dati radi |
| `SUHIIResult` | `suhii.py` | viz, pipeline | SUHII, medie, raster di anomalia e LST |
| `CityUHI` | `pipeline.py` | precompute, (futura API) | risultato completo + `to_dict()` per i metadati |
