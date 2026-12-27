"""Che cosa può uscire dal PC: ogni scelta delle Impostazioni, provata guardando dove si andrebbe davvero."""
import types

import pytest

from pinflow import agente, agente_cli, app_lavoro, chiave, correzione, estensione, impostazioni, locale_ai, mcp, nuvola, riscrivi, sforzo, uscite
from pinflow.collegamento import Collegamento
from pinflow.estensione import VERSIONE, Aggiunta, Cervello
from pinflow.voce_risposta import Motore, VoceRisposta

vera_carica = impostazioni.carica
FRASE = "una frase abbastanza lunga da correggere"


@pytest.fixture(autouse=True)
def _pulita(monkeypatch):
    estensione.azzera()
    chiave.azzera_groq()
    monkeypatch.setenv("GROQ_API_KEY", "finta")
    monkeypatch.setattr(sforzo, "sotto_sforzo", lambda *a, **k: True)
    yield
    estensione.azzera()


@pytest.fixture()
def imp(monkeypatch):
    """Le impostazioni «su disco»: si cambiano con imp(chiave=valore)."""
    ora = impostazioni.predefiniti() | {"groq": True, "correzione": True, "a_pezzi": True}
    monkeypatch.setattr(impostazioni, "carica", lambda *a: dict(ora))

    def cambia(**k):
        ora.update(k)
        return dict(ora)
    return cambia


def _aggiunta():
    """Come una vera: «p» è riservato, gli altri due no."""
    finto = types.SimpleNamespace(chiedi=lambda testo, c, su, **k: {"ok": True, "testo": c}, comando=print)
    estensione.usa(Aggiunta(VERSIONE, agente=finto, cervelli={k: Cervello(k, k, "", "x", k == "p") for k in "gpc"}))


class _App(app_lavoro.LavoroMixin):
    def __init__(self, imp, agente_acceso=True):
        self.impostazioni, self._nuvola, self._motivo_cpu, self._motore_caldo = imp, nuvola.Nuvola(), "", True
        self.agente_attivo, self.locali, self.passate = lambda: agente_acceso, [], []
        self._fn_trascrivi = lambda *a: self.locali.append(1) or "dal pc"
        self._stato_lavoro = self._suona = lambda *a: None
        self._passa_all_agente = lambda testo, lavoro: self.passate.append(testo)


@pytest.fixture()
def groq(monkeypatch):
    andati = []
    monkeypatch.setattr(sforzo, "trascrivi_groq", lambda wav, lingua: andati.append(wav) or "dal cloud")
    return andati


@pytest.mark.parametrize("scelta, online", [({}, False), ({"audio_privato": True}, True), ({"audio_privato": True, "solo_pc": True}, False)])
@pytest.mark.parametrize("con_aggiunta", [False, True])
def test_la_voce_delle_domande_riservate(imp, groq, scelta, online, con_aggiunta):
    if con_aggiunta:
        _aggiunta()
    a = _App(imp(**scelta))
    a._elabora({"wav": b"x", "secondi": 1.0, "agente": "p" if con_aggiunta else "g"})
    a._trascrivi_pezzo(b"y")  # mentre parli: per chi è non si sa ancora, vale la regola più stretta
    assert len(a.passate) == 1 and (len(groq), len(a.locali)) == ((2, 0) if online else (0, 2))


def test_i_pezzi_di_una_dettatura_normale(imp, groq):
    assert _App(imp(), agente_acceso=False)._trascrivi_pezzo(b"x") == "dal cloud"
    senza = imp(agente=impostazioni.predefiniti()["agente"] | {"attivi": ["c"], "predefinito": "c"})
    assert _App(senza)._trascrivi_pezzo(b"x") == "dal cloud" and len(groq) == 2  # nessun cervello riservato acceso
    assert _App(imp(solo_pc=True), agente_acceso=False)._trascrivi_pezzo(b"x") == "dal pc" and len(groq) == 2


def _rete(monkeypatch):
    visti = []

    def apri(req, timeout=0):
        visti.append(req.full_url)
        raise OSError("spento")
    monkeypatch.setattr(correzione.urllib.request, "urlopen", apri)
    return visti


@pytest.mark.parametrize("scelta, online", [({}, True), ({"groq_testo": False}, False), ({"solo_pc": True}, False)])
def test_i_testi(imp, monkeypatch, scelta, online):
    visti, i = _rete(monkeypatch), imp(**scelta)
    nuvola.Nuvola().correggi(FRASE, i, False)
    riscrivi.riscrivi(FRASE, "più corto", privato=not uscite.testo(i))
    assert sum("groq" in u for u in visti) == (2 if online else 0) and any("127.0.0.1" in u for u in visti)


def test_il_testo_riservato_mai_online(imp, monkeypatch):
    visti = _rete(monkeypatch)
    nuvola.Nuvola().correggi(FRASE, imp(audio_privato=True), True)
    assert visti and not any("groq" in u for u in visti)


def test_tutto_sul_pc_nasconde_la_chiave_a_chiunque(imp):
    assert chiave.chiave_groq() == "finta" and chiave.presente()
    imp(solo_pc=True)
    assert chiave.chiave_groq() == "" and chiave.presente()  # c'è ancora, ma nessuno la può usare
    estensione.usa(Aggiunta(VERSIONE, chiave_groq=lambda: "sua"))
    assert chiave.chiave_groq() == ""


@pytest.mark.parametrize("url, va", [("http://127.0.0.1:1234/v1", True), ("http://localhost:11434/v1", True), ("https://api.esempio.it/v1", False),
                                     ("http://127.0.0.1.esempio.it/v1", False), ("http://127.0.0.1@esempio.it/v1", False), ("http://[rotto/v1", False)])
def test_il_motore_locale_deve_essere_locale(imp, monkeypatch, url, va):
    imp(locale_url=url)
    assert locale_ai.url() == url
    visti = _rete(monkeypatch)
    imp(solo_pc=True)
    if va:
        assert locale_ai.url() == url
    else:
        with pytest.raises(ConnectionError):
            locale_ai.url()
        assert not locale_ai.acceso() and locale_ai.chiedi("ciao", print)["ok"] is False
        riscrivi.riscrivi(FRASE, "più corto")
        assert visti == []


def test_tutto_sul_pc_ferma_gli_agenti_online(imp, monkeypatch):
    monkeypatch.setattr(agente_cli, "chiedi", lambda *a: {"ok": True, "testo": "online"})
    monkeypatch.setattr(locale_ai, "chiedi", lambda *a: {"ok": True, "testo": "casa"})
    assert agente.chiedi("x", "c", print)["testo"] == "online"
    imp(solo_pc=True)
    assert [agente.chiedi("x", c, print)["ok"] for c in "gpc"] == [True, False, False]
    assert agente.chiedi("x", "c", print)["errore"] == uscite.NON_ORA
    _aggiunta()
    assert [agente.chiedi("x", c, print)["ok"] for c in "gpc"] == [False, True, False]


def test_tutto_sul_pc_chiude_la_porta_agli_agenti_e_il_vault(imp, tmp_path):
    ag = impostazioni.predefiniti()["agente"] | {"mcp": True, "vault": True}
    app = types.SimpleNamespace(impostazioni=imp(agente=ag))
    c = Collegamento(app, None, tmp_path / "c.json")
    try:
        c.regola()
        assert c.srv is not None
        app.impostazioni = imp(solo_pc=True)
        c.regola()
        assert c.srv is None and not (tmp_path / "c.json").exists()
    finally:
        c.chiudi()
    assert mcp._chiama("vault_search", {"query": "x"})[1] is True


def _voci(scelte):
    dette, pronte = [], []

    def motore(nome, casa):
        class M(Motore):
            sul_pc = casa

            def parla(self, testo, voce):
                dette.append(nome)
                return nome != "rotta"

            def prepara(self, voce):
                pronte.append(nome)
        return M
    fabbriche = {"windows": motore("windows", True), "kokoro": motore("kokoro", True), "nuvola": motore("nuvola", False), "rotta": motore("rotta", True)}
    estensione.usa(Aggiunta(VERSIONE, voci={k: (crea, {}) for k, crea in fabbriche.items()}))
    return VoceRisposta(lambda: {"voce_risposta": True, "voce_nome": "nuvola:Ada", "voce_riserva": "nuvola:Bea", **scelte}), dette, pronte


@pytest.mark.parametrize("scelte, riservata, chi", [
    ({}, True, ["nuvola"]), ({"voce_privato": "kokoro:im_nicola"}, True, ["kokoro"]), ({"voce_privato": "kokoro:im_nicola"}, False, ["nuvola"]),
    ({"voce_privato": "rotta:x"}, True, ["rotta", "windows"]),  # la riserva è online: si salta
    ({"solo_pc": True}, False, ["windows"]), ({"solo_pc": True, "voce_privato": "nuvola:Ada"}, True, ["windows"])])
def test_chi_legge_le_risposte(scelte, riservata, chi):
    v, dette, _ = _voci(scelte)
    assert v.parla("Ciao", riservata) and dette == chi


def test_anche_la_preparazione_e_la_prova_non_vanno_online():
    v, dette, pronte = _voci({"solo_pc": True})
    v.prepara()
    assert not v.prova("nuvola:Ada") and v.prova("windows:x") and (dette, pronte) == (["windows"], [])
    v, _, pronte = _voci({"voce_privato": "kokoro:im_nicola"})
    v.prepara(True)
    v.prepara(False)
    assert pronte == ["kokoro", "nuvola"]


def test_una_voce_che_non_dice_dove_lavora_conta_come_online():
    assert Motore.sul_pc is False


def test_di_serie_e_valori_strani():
    p = impostazioni.predefiniti()
    assert (p["solo_pc"], p["audio_privato"], p["groq_testo"], p["voce_privato"], p["groq"]) == (False, False, True, "", False)
    n = impostazioni.normalizza({"solo_pc": True, "audio_privato": "si", "groq_testo": False, "voce_privato": " kokoro:x\n"})
    assert (n["solo_pc"], n["audio_privato"], n["groq_testo"], n["voce_privato"]) == (True, False, False, "kokoro:x")


def test_due_scelte_insieme_non_si_cancellano(tmp_path, monkeypatch):
    """Prima il secondo salvataggio poteva riaccendere quello che il primo aveva appena spento."""
    import threading
    import time

    from pinflow import app

    vera = impostazioni.salva
    monkeypatch.setattr(impostazioni, "salva", lambda d, p=None: (time.sleep(0.05), vera(d, p))[1])
    a = app.AppDettatura(file_impostazioni=tmp_path / "i.json", file_statistiche=tmp_path / "s.json", fn_suono=lambda n: None)
    fili = [threading.Thread(target=a.aggiorna_impostazioni, args=(d,)) for d in ({"solo_pc": True}, {"suoni": False}, {"voce_privato": "kokoro:x"}, {"groq_testo": False})]
    [f.start() for f in fili]
    [f.join() for f in fili]
    a.chiudi()
    i = vera_carica(tmp_path / "i.json")
    assert (i["solo_pc"], i["suoni"], i["voce_privato"], i["groq_testo"]) == (True, False, "kokoro:x", False)
