"""Il logo di PinFlow come linee: una P che è anche un uccellino di profilo, con le barre della voce sotto il becco.

Le stesse misure di docs/logo.svg e della barra del titolo in pannello.html.
"""
import re

__all__ = ["ALONE", "BARRE", "CENTRO", "FONDO", "GRIGIO", "LATO", "LUCE", "OCCHIO", "SEGNO", "SEGNO_GRIGIO", "VETRO", "tratti"]

FONDO, GRIGIO = 0x211F26, 0x8E8C91
VETRO = (0x4C4B51, 0x3A3F4A, 0x2C2A2F, 0x1A1A19)  # bordo in alto e in basso, interno in alto e in basso
ALONE, LATO = 0xB4B8C0, 1470.0  # filo di luce del bordo; lato del quadrato di vetro
CENTRO = (1000.0, 1000.0)
LUCE = (1485.0, 461.0, 58.0, 58.0)  # il punto verde in alto a destra: x, y, largo, alto
OCCHIO = (942.0, 829.0, 116.0, 116.0)
BARRE = ((1033.0, 1275.0, 64.0, 152.0, 0x8E8D93), (1141.5, 1216.0, 64.0, 211.0, 0xCBC9CE), (1251.0, 1275.0, 64.0, 152.0, 0x64636B))
SEGNO = (
    "M685.0 887.0 C685.0 725.5 807.2 590.1 967.8 573.6 C1128.5 557.2 1275.6 664.9 1308.4 823.0 L1420.0 887.0 L1308.4 951.0 "
    "C1276.7 1103.8 1137.8 1210.4 982.0 1201.5 L982.0 1394.5 C982.0 1412.4 967.4 1427.0 949.5 1427.0 C931.6 1427.0 917.0 "
    "1412.4 917.0 1394.5 L917.0 1122.8 C1019.7 1159.0 1134.0 1124.5 1199.5 1037.6 C1265.1 950.7 1266.9 831.4 1204.0 742.5 "
    "C1141.1 653.7 1027.9 615.8 924.2 648.8 C820.4 681.8 750.0 778.1 750.0 887.0 L750.0 1394.5 C750.0 1412.4 735.4 1427.0 "
    "717.5 1427.0 C699.6 1427.0 685.0 1412.4 685.0 1394.5 Z"
)
SEGNO_GRIGIO = (
    "M800.0 887.0 C800.0 798.3 858.5 720.1 943.6 695.1 C1028.8 670.1 1120.2 704.2 1168.2 778.8 C1216.2 853.5 1209.3 950.8 "
    "1151.2 1017.9 C1093.1 1085.0 997.7 1105.8 917.0 1069.0 L917.0 993.5 C966.6 1032.1 1036.2 1031.4 1085.0 991.8 C1133.9 "
    "952.3 1148.9 884.2 1121.3 827.8 C1093.7 771.3 1030.8 741.3 969.6 755.5 C908.4 769.6 865.0 824.2 865.0 887.0 L865.0 "
    "1394.5 C865.0 1412.4 850.4 1427.0 832.5 1427.0 C814.6 1427.0 800.0 1412.4 800.0 1394.5 Z"
)


def tratti(d: str = SEGNO) -> list[tuple[str, list[float]]]:
    """Il disegno a pezzi: M (inizio), L (linea), C (curva), Z (chiuso)."""
    return [(c, [float(n) for n in re.findall(r"[\d.]+", numeri)]) for c, numeri in re.findall(r"([MLCZ])([^MLCZ]*)", d)]
