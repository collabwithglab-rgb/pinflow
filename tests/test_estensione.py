"""L'aggiunta personale: senza non cambia niente, con lei passa tutto da lei, e se è rotta l'app non parte coi motori di serie."""
import types

import pytest

from pinflow import agente, agente_cli, barra_agente, chiave, correzione, estensione, impostazioni, locale_ai, motore, pannello, ritratto, ritratto_dati, vault, voce_risposta
from pinflow.estensione import VERSIONE, Aggiunta, Cervello, NonParte


@pytest.fixture(autouse=True)
def _pulita(monkeypatch, tmp_path_factory):
    monkeypatch.setattr(impostazioni, "FILE_IMPOSTAZIONI", tmp_path_factory.mktemp("imp") / "i.json")
    monkeypatch.setattr(barra_agente, "NOMI", dict(barra_agente.NOMI))
    monkeypatch.setattr(barra_agente, "GLIFI", dict(barra_agente.GLIFI))
    estensione.azzera()
    yield
    estensione.azzera()


def _cervelli(riservato="p"):
    return {k: Cervello(f"Nome {k}", f"Etichetta {k}", f"Descrizione {k}", "x", k == riservato) for k in "gpc"}


def _motore(**altro):
    chiamate = []

    def segna(nome, esito):
        return lambda *a, **k: (chiamate.append((nome, a, k)), esito)[1]
    m = types.SimpleNamespace(chiamate=chiamate, trascrivi=segna("trascrivi", "ciao"), scalda=segna("scalda", {"caldo": True}), stato=segna("stato", {"caldo": True}),
                              prepara=segna("prepara", "fatto"), pezzo=segna("pezzo", {"righe": []}))
    m.__dict__.update(altro)
    return m


def _agente():
    return types.SimpleNamespace(chiedi=lambda testo, cervello, su, **k: {"ok": True, "testo": f"{cervello}:{testo}", **k}, comando=lambda n, c: {"ok": True, "testo": n})


def test_senza_aggiunta_tutto_come_di_serie(tmp_path):
    assert estensione.carica(tmp_path / "manca.txt") is False
    assert motore.esterno() is None and not motore.modello_pronto()
    assert [estensione.riservato(k) for k in ("g", "p", "c", None)] == [True, False, False, False]
    assert b"const CERVELLI={},MOTORE_TUO=false;" in pannello._nella_lingua(pannello.CARTELLA / "lingua.js")


def test_il_motore_passa_tutto_all_aggiunta(tmp_path):
    m = _motore()
    estensione.usa(Aggiunta(VERSIONE, motore=m))
    assert motore.modello_pronto() and motore.trascrivi(b"W", "it", ["Whisper"], 60) == "ciao"
    assert motore.trascrivi(b"") == "" and motore.stato(inizio=True) == {"caldo": True}
    assert motore.scalda(60) == {"caldo": True} and motore.prepara(60) == "fatto" and motore.pezzo(tmp_path / "a.wav", 3.0) == {"righe": []}
    assert [c[0] for c in m.chiamate] == ["trascrivi", "stato", "scalda", "prepara", "pezzo"] and m.chiamate[1][2] == {"inizio": True}
    assert motore.memoria_gb() == 2.2


def test_l_agente_e_i_nomi(monkeypatch):
    def mai(*a, **k):
        raise AssertionError("gli agenti di serie non devono partire")
    monkeypatch.setattr(locale_ai, "chiedi", mai)
    monkeypatch.setattr(agente_cli, "chiedi", mai)
    estensione.usa(Aggiunta(VERSIONE, agente=_agente(), cervelli=_cervelli()))
    assert [agente.chiedi("x", k, print)["testo"] for k in "gpc"] == ["g:x", "p:x", "c:x"]
    assert agente.chiedi("x", "g", print, pronto="maniglia")["pronto"] == "maniglia" and agente.comando("compact", "p")["testo"] == "compact"
    barra_agente.rinomina(estensione.attiva().cervelli)
    assert barra_agente.NOMI["p"] == "Nome p" and barra_agente.NOMI["m"] == "Domanda"
    assert b'"etichetta": "Etichetta c"' in pannello._nella_lingua(pannello.CARTELLA / "lingua.js")


def test_il_cervello_riservato_lo_dice_l_aggiunta():
    estensione.usa(Aggiunta(VERSIONE, agente=_agente(), cervelli=_cervelli("p")))
    assert [estensione.riservato(k) for k in ("g", "p", "c")] == [False, True, False]


@pytest.mark.parametrize("rotta", [
    None, Aggiunta(VERSIONE + 1), Aggiunta(VERSIONE, motore=_motore(pezzo=None)), Aggiunta(VERSIONE, agente=types.SimpleNamespace(chiedi=print)),
    Aggiunta(VERSIONE, agente=_agente()), Aggiunta(VERSIONE, agente=_agente(), cervelli={"p": _cervelli()["p"]}),
    Aggiunta(VERSIONE, agente=_agente(), cervelli={**_cervelli(), "p": Cervello("P", "P", "", "x", None)})])
def test_un_aggiunta_incompleta_non_parte(rotta):
    with pytest.raises(NonParte):
        estensione.usa(rotta)
    assert estensione.attiva().agente is None


def _su_disco(tmp_path, codice):
    casa = tmp_path / "mia aggiunta"
    casa.mkdir()
    (casa / "__init__.py").write_text(codice, encoding="utf-8")
    (casa / "pezzo.py").write_text("VALE = 7", encoding="utf-8")
    f = tmp_path / "estensione.txt"
    f.write_text(f'"{casa}"\n', encoding="utf-8")
    return f


def test_si_carica_da_una_cartella_con_i_suoi_moduli(tmp_path):
    f = _su_disco(tmp_path, "from pinflow.estensione import Aggiunta\nfrom .pezzo import VALE\ndef aggiunta():\n    return Aggiunta(1, chiave_groq=lambda: str(VALE))\n")
    assert estensione.carica(f) is True and chiave.chiave_groq() == "7"


@pytest.mark.parametrize("codice", ["def aggiunta():\n    raise ValueError('chiave-segreta')\n", "import modulo_che_non_esiste\n", "x = 1\n", "def aggiunta():\n    return 3\n"])
def test_un_aggiunta_rotta_ferma_l_app_senza_dire_dettagli(tmp_path, codice):
    with pytest.raises(NonParte) as e:
        estensione.carica(_su_disco(tmp_path, codice))
    assert "segreta" not in str(e.value) and str(tmp_path) not in str(e.value)


@pytest.mark.parametrize("riga", ["", "cartella/relativa", r"C:\non\esiste\davvero"])
def test_un_percorso_sbagliato_ferma_l_app(tmp_path, riga):
    f = tmp_path / "estensione.txt"
    f.write_text(riga, encoding="utf-8")
    with pytest.raises(NonParte):
        estensione.carica(f)


def test_un_cervello_sconosciuto_vale_come_riservato():
    estensione.usa(Aggiunta(VERSIONE, agente=_agente(), cervelli=_cervelli("p")))
    assert [estensione.riservato(k) for k in ("x", "m", None, "")] == [True, False, False, False]


def test_se_l_aggiunta_sparisce_l_app_si_ferma(tmp_path):
    f = _su_disco(tmp_path, "from pinflow.estensione import Aggiunta\ndef aggiunta():\n    return Aggiunta(1)\n")
    assert estensione.carica(f) is True and impostazioni.carica()["aggiunta"] is True
    with pytest.raises(NonParte, match="nessuna"):
        estensione.carica(tmp_path / "sparito.txt")
    f.write_text("nessuna", encoding="utf-8")
    assert estensione.carica(f) is False
    assert estensione.carica(tmp_path / "sparito.txt") is False  # tolta apposta: si torna di serie


def test_note_e_voci(tmp_path):
    class Voce(voce_risposta.Motore):
        def voci(self):
            return ["Ada"]

        def disponibile(self):
            return True
    estensione.usa(Aggiunta(VERSIONE, voci={"mia": (Voce, {"mia:Ada": "Ada (online)"})}, cartella_note=lambda s: tmp_path / s if s == "Chiamate" else None,
                            note_ritratto=lambda: [("Obiettivi", "x" * 9000)]))
    assert vault.cartella_note("Chiamate") == tmp_path / "Chiamate" and vault.cartella_note("Ritratti").parent.name == "PinFlow"
    assert [(n, len(t)) for n, t in ritratto_dati.note_vault()] == [("Obiettivi", ritratto_dati.MAX_NOTA)]
    assert voce_risposta.spezza_voce("mia:Ada") == ("mia", "Ada")
    elenco = voce_risposta.VoceRisposta(lambda: {"voce_nome": "mia:Ada"}).elenco()
    assert elenco["voci"][0] == {"id": "mia:Ada", "nome": "Ada (online)"} and elenco["scelta"] == "mia:Ada"


def test_il_ritratto_si_salva_anche_come_nota(tmp_path, monkeypatch):
    monkeypatch.setattr(ritratto, "_cartella_note", lambda: tmp_path / "note")
    r = {"data": "2026-01-02", "titolo": "T", "sintesi": "S", "osservazioni": [], "tratti": {}, "temi": [], "numeri": {}}
    ritratto._salva(r, tmp_path)
    aperte = []
    assert (tmp_path / "note" / "Ritratto 2026-01-02.md").is_file()
    assert ritratto.apri(tmp_path, lambda n: aperte.append(n.name) or True) and aperte == ["Ritratto 2026-01-02.md"]


def test_la_correzione_usa_la_lingua_in_cui_si_detta(monkeypatch):
    viste = []
    monkeypatch.setattr(correzione, "_prova", lambda *a: (viste.append(a[-1]), (a[0], "groq"))[1])
    correzione.correggi("this is a long enough sentence to be corrected", lingua="en")
    assert viste == ["en"]
