"""A7 (): ✅/❌ nella scheda. Logica pura (nessuna finestra)."""
from pinflow.barra_conferma import ALTO_BOT, Conferme
from pinflow.barra_scheda import INTERNO, LARGO, PAD, Scheda

__all__ = []


def _misura(s: str, *_a) -> float:
    return 7.0 * len(s)


def _scheda(conf=True):
    d = {"domanda": "metti la palestra", "testo": "Confermi?", "piede": {"token": 9}}
    if conf:
        d["conferme"] = [{"chiave": "abcDEF123456", "testo": "Aggiungo Palestra domani 18:00 " * 5}]
    return Scheda(d, _misura)


def test_senza_conferme_la_scheda_resta_com_era():
    s = _scheda(False)
    assert s.conf is None and s.tiene is False and s.passo(1.0)["conf"] == []


def test_testo_lungo_su_due_righe_con_puntini():
    c = Conferme([{"chiave": "k" * 12, "testo": "parola " * 80}], _misura, INTERNO)
    assert len(c.voci[0]["righe"]) == 2 and c.voci[0]["righe"][1].endswith("…")


def test_conferma_solo_dopo_un_secondo_e_mai_da_tastiera():
    s = _scheda()
    w, h = LARGO, s.h
    (xn, yb, wn), (xs, _, ws) = s.conf.bottoni(s.conf.voci[0])

    def punto(xb, yb_):  # dal riquadro al centro della scheda
        return xb - w / 2.0 + PAD, yb_ - h / 2.0 + s.y_conf

    y = yb + ALTO_BOT / 2.0
    s.passo(s.t_piede + 0.5)
    assert s.elemento(*punto(xs + ws / 2.0, y), w, h, True) == ""  # ancora in carica
    assert s.elemento(*punto(xn + wn / 2.0, y), w, h, True) == "cn0"  # «No» subito
    s.passo(s.t_piede + 1.3)
    assert s.elemento(*punto(xs + ws / 2.0, y), w, h, True) == "cs0"
    assert s.y_piede > s.y_conf + s.conf.h and s.tiene


def test_esito_libera_la_scheda_e_toglie_le_emoji():
    s = _scheda()
    assert s.evento_conferma({"chiave": "abcDEF123456", "stato": "faccio"}, 2.0) and s.tiene
    assert s.evento_conferma({"chiave": "abcDEF123456", "stato": "fatto", "ok": True, "testo": "✅ Evento creato."}, 3.0)
    assert s.conf.voci[0]["esito"] == "Evento creato." and not s.tiene
    assert not s.evento_conferma({"chiave": "altra", "stato": "fatto"}, 3.0)
    assert s.elemento(0.0, 0.0, LARGO, s.h, True) in ("", "tk")  # niente più pulsanti
    assert not s.fermo(3.1) and s.fermo(s.t_piede + 5.0)


def test_app_tocca_conferma_una_volta_e_manda_l_esito():
    from pinflow.app_agente import AgenteMixin

    class _App(AgenteMixin):
        pass
    a = _App.__new__(_App)
    eventi, chiamate = [], []
    a.su_agente, a._conferme = eventi.append, ["abcDEF123456"]
    a.fn_conferma = lambda k, s: chiamate.append((k, s)) or {"ok": True, "testo": "✅ Fatto."}
    a.tocca_conferma("cs0")
    a.tocca_conferma("cs0")  # doppio clic
    assert chiamate == [("abcDEF123456", "s")]
    assert [e["stato"] for e in eventi] == ["faccio", "fatto"] and eventi[-1]["testo"] == "✅ Fatto."
    a._conferme, eventi[:] = ["xyzXYZ123456"], []
    a.fn_conferma = lambda k, s: {"ok": False, "errore": "Domanda scaduta"}
    a.tocca_conferma("cn0")
    assert eventi[-1] == {"fase": "conferma", "chiave": "xyzXYZ123456", "stato": "fatto", "ok": False, "testo": "Domanda scaduta"}
    a.tocca_conferma("cs9")  # indice che non c'è: niente
    assert len(eventi) == 2


def test_vista_passa_la_conferma_alla_barra():
    from pinflow.barra_agente import VistaAgente
    visti = []
    v = VistaAgente(lambda *a, **k: None, visti.append)
    v.su_agente({"fase": "conferma", "chiave": "k" * 12, "stato": "faccio"})
    assert visti and visti[0]["fase"] == "conferma"
