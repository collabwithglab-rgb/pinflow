"""Il logo di PinFlow come linee: una P che è anche un uccellino di profilo, con le barre della voce sotto il becco.

Le stesse misure di docs/logo.svg e della barra del titolo in pannello.html.
"""
import re

__all__ = ["ALONE", "BARRE", "CENTRO", "FONDO", "GRIGIO", "LATO", "OCCHIO", "SEGNO", "SEGNO_GRIGIO", "VETRO", "tratti"]

FONDO, GRIGIO = 0x211F26, 0x9B9A9F
VETRO = (0x45444A, 0x2B2C33, 0x2A292E, 0x151417)  # bordo in alto e in basso, interno in alto e in basso
ALONE, LATO = 0xB4B8C0, 1470.0  # filo di luce del bordo; lato del quadrato di vetro
CENTRO = (1000.0, 1000.0)
OCCHIO = (954.1, 838.9, 93.6, 93.6)
BARRE = ((1040.2, 1281.4, 45.9, 137.8, 0x9A999F), (1151.0, 1224.0, 45.9, 195.2, 0xD0CFD4), (1259.2, 1307.2, 45.9, 112.0, 0x69676D))
SEGNO = (
    "M696.2 1399.9 L696.2 885.7 C696.2 723.7 823.0 590.1 984.8 581.5 C1146.5 573.0 1286.7 692.5 1303.8 853.6 L1371.8 885.7 "
    "L1303.8 917.9 C1287.3 1072.8 1156.7 1190.4 1000.9 1190.4 L734.7 1190.4 L734.7 1399.9 C734.7 1410.6 726.1 1419.2 715.5 "
    "1419.2 C704.9 1419.2 696.2 1410.6 696.2 1399.9 Z M734.7 885.7 L734.7 1151.9 L1000.9 1151.9 C1147.9 1151.9 1267.0 "
    "1032.7 1267.0 885.7 C1267.0 738.7 1147.9 619.6 1000.9 619.6 C853.9 619.6 734.7 738.7 734.7 885.7 Z"
)
SEGNO_GRIGIO = (
    "M817.1 885.7 C817.1 784.2 899.4 702.0 1000.9 702.0 C1102.3 702.0 1184.6 784.2 1184.6 885.7 C1184.6 987.2 1102.3 1069.5 "
    "1000.9 1069.5 C991.3 1069.5 983.6 1061.8 983.6 1052.3 C983.6 1042.7 991.3 1035.0 1000.9 1035.0 C1083.3 1035.0 1150.2 "
    "968.2 1150.2 885.7 C1150.2 803.3 1083.3 736.4 1000.9 736.4 C918.4 736.4 851.6 803.3 851.6 885.7 C851.6 895.2 843.9 "
    "903.0 834.3 903.0 C824.8 903.0 817.1 895.2 817.1 885.7 Z"
)


def tratti(d: str = SEGNO) -> list[tuple[str, list[float]]]:
    """Il disegno a pezzi: M (inizio), L (linea), C (curva), Z (chiuso)."""
    return [(c, [float(n) for n in re.findall(r"[\d.]+", numeri)]) for c, numeri in re.findall(r"([MLCZ])([^MLCZ]*)", d)]
