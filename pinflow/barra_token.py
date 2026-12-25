"""il pannellino dei token DENTRO la scheda. Logica pura, niente Windows.

Contenuto solo con i dati che arrivano davvero (`piede` + `piede["dettagli"]`, chiavi facoltative): una riga manca se manca
il dato, niente valori inventati. Il pannello sta sopra il piè di pagina con margini da 10 px e, se non c'è spazio, perde
le righe meno importanti: non sporge mai dalla scheda. Il disegno sta in `barra_token_disegno.py`.
"""
from collections.abc import Callable
from datetime import datetime

from pinflow.lingua import mille, t

__all__ = ["MARGINE", "PAD_X", "PAD_Y", "StatoToken", "costruisci", "mil", "orario"]

MARGINE, PAD_X, PAD_Y = 10.0, 14.0, 12.0
PAD_C, H_UNA = 9.0, 17.0  # pannello a una riga sola
H_TITOLO, H_META, H_CTX, H_RIGA, H_AVVISO = 19.0, 22.0, 31.0, 21.0, 25.0
LARGO_PANNELLO = 440.0 - 2 * MARGINE  # la scheda è larga 440
SOGLIA_AVVISO = 0.7
ENTRA = 0.25  # s: dissolvenza in entrata e in uscita
Misura = Callable[..., float]


def mil(n: float) -> str:
    return mille(n)


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def orario(iso, adesso: datetime | None = None) -> str:
    """«alle 14:02» (oggi) o «il 15/11 alle 14:02»; vuoto se la data non si legge. L'UTC diventa ora locale."""
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        d = d.astimezone() if d.tzinfo else d
    except (ValueError, TypeError):
        return ""
    adesso = adesso or datetime.now()
    return t(f"alle {d:%H:%M}" if d.date() == adesso.date() else f"il {d:%d/%m} alle {d:%H:%M}")


def _plurale(n: float, uno: str, molti: str) -> str:
    return t(f"{mil(n)} {uno if int(n) == 1 else molti}")


def _meta(det: dict, adesso: datetime | None) -> str:
    pezzi = []
    if det.get("inizio") and (q := orario(det["inizio"], adesso)):
        pezzi.append(t(f"Iniziata {q}"))
    if (m := _num(det.get("messaggi"))) is not None:
        pezzi.append(_plurale(m, "messaggio", "messaggi"))
    if (c := _num(det.get("compressioni"))) is not None:
        pezzi.append(_plurale(c, "compressione", "compressioni"))
    return " · ".join(pezzi)


def _k(n: float) -> str:
    """«64k» (65536 ➜ 64k, la dimensione vera del contesto) o «32k»: migliaia arrotondate."""
    return f"{int(n) // 1024 if n % 1024 == 0 and n >= 1024 else round(n / 1000)}k"


def _contesto(piede: dict, det: dict) -> tuple[str, float, float | None, float | None] | None:
    """(valore, frazione, usati, soglia): token usati su soglia se ci sono, altrimenti la sola percentuale della conversazione.

    Se il plugin manda anche `contesto` (finestra del modello) diverso dalla soglia di compressione: «contesto 12k su 64k ·
    compressione a 32k» (💻: 64k di finestra, compressione a 32k)."""
    usati, soglia, ctx = _num(det.get("usati")), _num(det.get("soglia")), _num(det.get("contesto"))
    if usati is not None and soglia and ctx and ctx != soglia:
        return (t(f"contesto {_k(usati)} su {_k(ctx)} · compressione a {_k(soglia)}"),
                max(0.0, min(1.0, usati / soglia)), usati, soglia)
    if usati is not None and soglia:
        return f"{mil(usati)} / {mil(soglia)}", max(0.0, min(1.0, usati / soglia)), usati, soglia
    conv = _num(piede.get("conv"))
    if conv is not None:
        return f"{int(conv)}%", max(0.0, min(1.0, conv / 100.0)), None, None
    return None


def _avviso(frazione: float, usati: float | None, soglia: float | None) -> str:
    if frazione >= SOGLIA_AVVISO:
        return t(f"Conviene /nuovo: la conversazione è al {int(frazione * 100)}%")
    if usati is not None and soglia:
        manca = round((SOGLIA_AVVISO * soglia - usati) / 100.0) * 100
        return t(f"Al 70% conviene /nuovo: mancano ~{mil(manca)} token")
    return ""


def _righe(piede: dict, det: dict) -> dict[str, tuple[str, str]]:
    """Chiave ➜ (etichetta, valore), solo per i dati presenti."""
    out: dict[str, tuple[str, str]] = {}
    letti, cache, scritti = _num(det.get("letti")), _num(det.get("cache")), _num(det.get("scritti"))
    parti = [t(f"{mil(letti)} letti")] if letti is not None else []
    parti += [t(f"{mil(scritti)} scritti")] if scritti is not None else []
    if parti:
        out["tok"] = (t("Token della sessione"), " · ".join(parti))
    if cache is not None:
        quota = f"{round(100 * cache / (letti + cache))}% · " if letti is not None and letti + cache > 0 else ""
        out["cache"] = (t("Riusati dalla cache"), quota + t(f"{mil(cache)} token"))
    if piede.get("modello"):
        out["mod"] = (t("Modello"), t(str(piede["modello"])))
    oggi, lim = _num(piede.get("oggi")), _num(det.get("limite_oggi"))
    if oggi is not None:
        out["oggi"] = (t("Risposte oggi"), t(f"{mil(oggi)} di ~{mil(lim)}") if lim else mil(oggi))
    if (vel := _num(piede.get("toks"))) is not None:
        out["toks"] = (t("Velocità"), f"{round(vel)} tok/s")
    return out


def costruisci(piede: dict | None, misura: Misura, spazio: float, adesso: datetime | None = None) -> dict | None:
    """Il pannello pronto da disegnare, alto al massimo `spazio` (None senza niente da dire).

    {"w", "h", "ops"}: ops in coordinate del pannello, nell'ordine di disegno: titolo, meta, ctx (+barra), riga, avviso."""
    piede = piede or {}
    det = piede.get("dettagli")
    det = det if isinstance(det, dict) else {}  # 🤖 e plugin vecchio: solo i dati del piè di pagina (conv, modello, oggi)
    larghezza, dentro = LARGO_PANNELLO, LARGO_PANNELLO - 2 * PAD_X
    meta, ctx, righe = _meta(det, adesso), _contesto(piede, det), _righe(piede, det)
    avv = _avviso(ctx[1], ctx[2], ctx[3]) if ctx else ""
    if not (meta or ctx or righe):
        return None
    # (nome, altezza, presente): in ordine di importanza; quello che non ci sta salta
    blocchi = [("titolo", H_TITOLO, True), ("ctx", H_CTX, ctx is not None), ("avviso", H_AVVISO, bool(avv)),
               ("meta", H_META, bool(meta))] + [(k, H_RIGA, True) for k in ("tok", "toks", "oggi", "cache", "mod") if k in righe]
    usato, scelti = 2 * PAD_Y, set()
    for nome, alto, presente in blocchi:
        if presente and usato + alto <= spazio:
            usato += alto
            scelti.add(nome)
    if "titolo" not in scelti or "ctx" not in scelti:  # nemmeno titolo + barra: una riga sola col contesto
        if ctx is None or spazio < 2 * PAD_C + H_UNA:
            return None
        return {"w": larghezza, "h": 2 * PAD_C + H_UNA, "ops": [{"k": "ctx1", "y": PAD_C, "etichetta": t("Contesto usato"), "valore": ctx[0],
                                                                  "x": dentro - misura(ctx[0])}]}
    if len(scelti) < 2:
        return None
    ops, y = [], PAD_Y
    for nome in ("titolo", "meta", "ctx", "tok", "cache", "mod", "oggi", "toks", "avviso"):
        if nome not in scelti:
            continue
        if nome == "titolo":
            ops.append({"k": "titolo", "y": y, "t": t("Conversazione")})
            y += H_TITOLO
        elif nome == "meta":
            ops.append({"k": "meta", "y": y, "t": _taglia(meta, dentro, misura)})
            y += H_META
        elif nome == "ctx":
            ops.append({"k": "ctx", "y": y, "etichetta": t("Contesto usato"), "valore": ctx[0], "x": dentro - misura(ctx[0]),
                        "frazione": ctx[1]})
            y += H_CTX
        elif nome == "avviso":
            ops.append({"k": "avviso", "y": y + 5.0, "t": _taglia(avv, dentro, misura)})
            y += H_AVVISO
        else:
            et, val = righe[nome]
            val = _taglia(val, dentro - misura(et) - 12.0, misura)
            ops.append({"k": "riga", "y": y, "etichetta": et, "valore": val, "x": dentro - misura(val)})
            y += H_RIGA
    return {"w": larghezza, "h": y + PAD_Y, "ops": ops}


def _taglia(testo: str, larghezza: float, misura: Misura) -> str:
    if misura(testo) <= larghezza:
        return testo
    while testo and misura(testo + "…") > larghezza:
        testo = testo[:-1]
    return testo.rstrip() + "…"


class StatoToken:
    """Mouse sopra l'anellino ➜ aperto; clic ➜ resta aperto, secondo clic lo chiude. `passo(t)` dà l'apertura 0..1.

    Coordinate della scheda: origine in alto a sinistra. `mouse` e `tocca` si chiamano dal thread della finestra."""

    def __init__(self, pannello: dict | None, rett: tuple[float, float, float, float] | None, y_fondo: float) -> None:
        self.pannello, self.rett, self.y_fondo = pannello, rett if pannello else None, y_fondo
        self.sopra = self.fisso = self._blocco = False
        self.a, self._t = 0.0, 0.0

    def _dentro(self, x: float, y: float, r: tuple[float, float, float, float]) -> bool:
        return r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]

    def rett_pannello(self, w: float) -> tuple[float, float, float, float]:
        h = self.pannello["h"] if self.pannello else 0.0
        return MARGINE, self.y_fondo - h, w - 2 * MARGINE, h + 6.0  # fino all'anellino: nessun varco che richiude

    def mouse(self, x: float, y: float, w: float, h: float, visibile: bool = True) -> bool:
        """x, y dal centro della scheda. Aggiorna lo stato di «mouse sopra»; vero se il mouse è sull'anellino."""
        if self.rett is None:
            return False
        px, py = x + w / 2.0, y + h / 2.0
        sul_tk = visibile and self._dentro(px, py, self.rett)
        sul_pannello = visibile and (self.sopra or self.fisso) and self._dentro(px, py, self.rett_pannello(w))
        if not (sul_tk or sul_pannello):
            self._blocco = False
        self.sopra = (sul_tk or sul_pannello) and not self._blocco
        return sul_tk

    def tocca(self) -> None:
        if self.rett is None:
            return
        self.fisso = not self.fisso
        if not self.fisso:  # chiuso col secondo clic: resta chiuso finché il mouse non esce e rientra
            self._blocco, self.sopra = True, False

    def bersaglio(self) -> float:
        return 1.0 if self.pannello and (self.sopra or self.fisso) else 0.0

    def passo(self, t: float) -> float:
        dt = max(0.0, min(0.1, t - self._t)) if t >= self._t else 0.0  # t riparte da 0 al cambio di stato
        self._t = t
        b = self.bersaglio()
        self.a += max(-dt / ENTRA, min(dt / ENTRA, b - self.a))
        return self.a * self.a * (3.0 - 2.0 * self.a)

    def fermo(self) -> bool:
        return abs(self.a - self.bersaglio()) < 0.001
