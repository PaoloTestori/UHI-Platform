"""
rampe.py — le rampe di colore dello strato morfologia, costruite invece che
scelte a occhio.

PERCHE' NON UNA COLORMAP GIA' FATTA. Le sequenziali di matplotlib (Blues,
Greens, Purples) sono nate per fondo BIANCO: partono quasi bianche e
finiscono scure. Su una base scura vanno rovesciate, e rovesciandole
vengono fuori due difetti veri, misurati e non opinabili:

  1. i tre gradini piu' chiari si accavallano — la differenza di
     luminosita' fra l'uno e l'altro scende sotto 0,05 e nella striscia
     di legenda si leggono come un colore solo;
  2. il gradino piu' scuro non stacca dal fondo — #4f1f8b contro la base
     scura fa 1,58:1 di contrasto, cioe' sparisce.

Qui le rampe si costruiscono in OKLCH: si fissa la tinta, si fa variare la
LUMINOSITA' a passi uguali, e la saturazione segue. Cosi' i gradini sono
percettivamente equidistanti per costruzione e l'estremo piu' vicino al
fondo resta sopra la soglia di contrasto.

IL VERSO: IL COLORE DICE QUANTO CE N'E'. Le tre sequenziali vanno da
PALLIDO (poco) a PIENO (tanto): molto NDVI e' verde carico, poco NDVI e'
verde slavato; molto costruito e' viola pieno, niente costruito e' quasi
niente; molto cielo e' azzurro pieno, un canyon e' appena tinto.

Nella prima versione andavano al contrario, perche' avevo applicato la
regola "su fondo scuro la magnitudine si legge come luminosita'". La
regola e' giusta per una grandezza SENZA NOME — un conteggio, un errore —
dove chiaro e scuro non vogliono dire niente da soli. Ma queste tre
variabili una parola ce l'hanno, e la parola vince: se la vista si chiama
"Verde" e il parco esce bianco mentre l'asfalto esce verde scuro, la
mappa dice il contrario di quello che c'e' scritto sopra. Il lettore non
guarda la legenda prima: guarda la mappa e decide che capisce.

Il contrasto sul fondo scuro resta garantito lo stesso, perche' i gradini
sono gli stessi — cambia solo l'ordine, e l'estremo scuro (che adesso e'
il "tanto") e' proprio quello misurato contro il fondo: da 2,18:1 a
2,48:1, sopra la soglia di 2:1.

LE REGOLE RISPETTATE (skill dataviz, checks per rampe ordinali):
  - luminosita' monotona lungo la rampa (il verso non conta, conta che
    non torni indietro);
  - salto di luminosita' fra gradini adiacenti >= 0,06;
  - l'estremo piu' vicino al fondo >= 2,0:1 di contrasto;
  - una tinta sola per le sequenziali;
  - per la divergente: DUE tinte piu' un GRIGIO NEUTRO al centro, mai una
    tinta al centro, e bracci simmetrici.

L'ECCEZIONE DICHIARATA. 'osservata' e 'prevista' restano su `inferno`, che
questi controlli non li passa (parte dal nero). E' voluto: e' la stessa
rampa dello strato Storico, e la stessa temperatura deve avere lo stesso
colore nei due strati. La comparabilita' fra strati vale piu' della
soglia di contrasto sul gradino piu' freddo, e la lettura al clic — che
da' il numero esatto di qualunque cella — e' il canale di riserva che la
regola stessa chiede in cambio.
"""
from __future__ import annotations
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

# fondo della mappa: Stadia alidade_smooth_dark
FONDO = "#1a1a19"

# ── OKLab / OKLCH -> sRGB (Bjorn Ottosson) ──────────────────────────────────
_M2 = np.array([[+4.0767416621, -3.3077115913, +0.2309699292],
                [-1.2684380046, +2.6097574011, -0.3413193965],
                [-0.0041960863, -0.7034186147, +1.7076147010]])
_M1 = np.array([[+0.3963377774, +0.2158037573],
                [-0.1055613458, -0.0638541728],
                [-0.0894841775, -1.2914855480]])


def oklab_srgb(L, a, b):
    lms = (L + _M1 @ np.array([a, b])) ** 3
    lin = _M2 @ lms
    return np.where(lin <= 0.0031308, 12.92 * lin,
                    1.055 * np.abs(lin) ** (1 / 2.4) - 0.055)


def oklch(L, C, h_gradi):
    """Un colore OKLCH in sRGB, con la saturazione ridotta fino a stare in gamut.

    Fuori gamut non si "taglia" il canale che sfora: tagliare cambia la
    tinta e rompe la monotonia della luminosita'. Si abbassa invece la
    saturazione finche' il colore esiste davvero — la tinta e la
    luminosita', che sono quelle che portano il significato, restano.
    """
    h = np.radians(h_gradi)
    lo, hi = 0.0, C
    for _ in range(40):
        c = (lo + hi) / 2
        rgb = oklab_srgb(L, c * np.cos(h), c * np.sin(h))
        if np.all((rgb >= -1e-6) & (rgb <= 1 + 1e-6)):
            lo = c
        else:
            hi = c
    rgb = np.clip(oklab_srgb(L, lo * np.cos(h), lo * np.sin(h)), 0, 1)
    return tuple(float(v) for v in rgb)


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in rgb)


# ── i parametri, in chiaro ──────────────────────────────────────────────────
# L_LO viene da un conto, non dal gusto: perche' il gradino piu' spento
# faccia 2,0:1 contro #1a1a19 serve luminanza relativa >= 0,071, cioe'
# L OKLab >= 0,414 per un grigio. Le tinte scure — il viola su tutte —
# hanno luminanza piu' bassa a parita' di L, quindi il margine serve:
# 0,45. E i gradini di legenda sono SETTE, non nove: con nove il salto
# di luminosita' scende a 0,06 e gli ultimi due si leggono uguali. Sette
# gradini distinguibili dicono piu' di nove che si accavallano.
L_LO, L_HI = 0.45, 0.93           # 7 gradini -> salto 0,08 (soglia 0,06)
C_MAX = 0.16

# divergente: centro grigio a L 0,45 (sopra la soglia di contrasto) e
# quattro gradini per braccio fino a 0,73.
L_CENTRO, L_ESTREMO = 0.45, 0.73
H_FREDDO, H_CALDO = 255.0, 55.0   # blu e arancio, le due tinte del progetto

TINTE = {"svf": 245.0,            # azzurro cielo
         "lambda_p": 305.0,       # viola costruito
         "ndvi": 145.0}           # verde vegetazione


def sequenziale(chiave, n=256):
    """Rampa a tinta unica, da PALLIDO (poco) a PIENO (tanto).

    L e C si costruiscono dal pieno al pallido e poi si ROVESCIA la lista,
    cosi' il valore alto prende l'estremo scuro e saturo — quello che il
    validatore misura contro il fondo, e che qui passa con margine.
    """
    h = TINTE[chiave]
    L = np.linspace(L_LO, L_HI, n)
    # la saturazione sale e poi cala: al massimo di luminosita' il gamut
    # non la reggerebbe comunque, e una punta troppo satura strapperebbe.
    # Il capo pallido resta cosi' anche poco saturo: "quasi niente" si vede
    # che e' quasi niente senza bisogno di leggere la legenda.
    C = C_MAX * np.sin(np.linspace(0.35, 0.95, n) * np.pi) ** 0.6
    colori = [oklch(l, c, h) for l, c in zip(L, C)]
    return LinearSegmentedColormap.from_list(chiave, colori[::-1])


def divergente(n=256):
    """Due tinte e un grigio neutro al centro. Bracci simmetrici."""
    t = np.linspace(-1, 1, n)
    L = L_CENTRO + (L_ESTREMO - L_CENTRO) * np.abs(t)
    C = C_MAX * np.abs(t) ** 0.85
    h = np.where(t < 0, H_FREDDO, H_CALDO)
    return LinearSegmentedColormap.from_list(
        "avanzo", [oklch(l, c, hh) for l, c, hh in zip(L, C, h)])


PASSI_LEGENDA = 7                 # gradini della striscia di legenda


def gradini(cmap, n=PASSI_LEGENDA):
    return [_hex(cmap(i / (n - 1))[:3]) for i in range(n)]


if __name__ == "__main__":
    for k in TINTE:
        print(f"{k:10} {','.join(gradini(sequenziale(k)))}")
    g = gradini(divergente())
    c = len(g) // 2                      # il centro neutro
    print(f"{'avanzo':10} {','.join(g)}")
    # i bracci si validano SENZA il centro: un grigio non ha tinta, e il
    # controllo 'una tinta sola' lo leggerebbe come uno sbalzo di 170 gradi.
    print(f"{'  freddo':10} {','.join(g[c - 1::-1])}")
    print(f"{'  caldo':10} {','.join(g[c + 1:])}")
