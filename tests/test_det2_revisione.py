"""DET-02 W3/W6: i casi limite aggiunti dalla revisione dell'orchestratore ()."""
import pytest

from pinflow import snippet, stile_app

VOCI = [{"dico": "firma mail", "testo": "Saluti,\nAlessia"}, {"dico": "indirizzo di casa", "testo": "Via Roma 1"}]


@pytest.mark.parametrize("titolo,atteso", [
    ("La risposta giusta - Google", "appunti"),  # «risposta» contiene «posta»: non è la posta
    ("Posta in arrivo (3) - Gmail", "mail"),
    ("Proton Mail", "mail"),
    ("(2) WhatsApp", "chat"),
    ("Telegram Web", "chat"),
    ("Discordia tra i popoli - Wikipedia", "appunti"),  # parola intera: «discordia» non è Discord
])
def test_titoli_del_browser_a_parola_intera(titolo, atteso):
    assert stile_app.scegli("chrome.exe", titolo, "Chrome_WidgetWin_1", None) == atteso


def test_in_chat_il_punto_di_una_sigla_resta():
    assert stile_app.rifinisci("Porta pane, latte ecc.", "chat") == "Porta pane, latte ecc."
    assert stile_app.rifinisci("Ci vediamo dopo.", "chat") == "Ci vediamo dopo"
    assert stile_app.rifinisci("Ci vediamo dopo.", "mail") == "Ci vediamo dopo."


def test_finestra_non_cambia_i_tipi_delle_librerie_condivise():
    import ctypes
    import sys
    if sys.platform != "win32":
        pytest.skip("solo Windows")
    prima = ctypes.windll.kernel32.OpenProcess.restype
    stile_app.finestra(ctypes.windll.user32.GetForegroundWindow())
    assert ctypes.windll.kernel32.OpenProcess.restype is prima


@pytest.mark.parametrize("detto,scatta", [
    ("Firma mail.", True),
    ("firma e-mail", True),  # Whisper sulle frasi corte cambia spesso un dettaglio
    ("Firma email", True),
    ("firma mia", False),
    ("ferma", False),
    ("metti la firma mail in fondo", False),  # dentro un discorso resta testo
    ("indirizzo di casa", True),
    ("indirizzo di cosa", True),  # una lettera su 17: è la stessa frase sentita male
    ("indirizzo", False),
])
def test_snippet_tollera_un_dettaglio_ma_non_una_frase_diversa(detto, scatta):
    assert (snippet.trova(detto, VOCI) is not None) is scatta


def test_snippet_uguale_vince_su_quasi_uguale():
    voci = [{"dico": "firma mail", "testo": "A"}, {"dico": "firma email", "testo": "B"}]
    assert snippet.trova("firma email", voci) == "B" and snippet.trova("Firma mail", voci) == "A"


def test_i_file_js_del_pannello_caricati_insieme_non_si_pestano(tmp_path):
    """Gli script della pagina condividono i nomi: due `const` uguali in due file spengono il secondo (visto il 21/11)."""
    import re
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("node non installato")
    cartella = Path(stile_app.__file__).resolve().parent
    nomi = re.findall(r'<script src="/([^"]+)"', (cartella / "pannello.html").read_text(encoding="utf-8"))
    assert "pannello_stili.js" in nomi and "pannello_rifai.js" in nomi and "pannello_snippet.js" in nomi
    tutto = tmp_path / "tutto.js"
    tutto.write_text("\n".join((cartella / n).read_text(encoding="utf-8") for n in nomi), encoding="utf-8")
    r = subprocess.run([node, "--check", str(tutto)], capture_output=True, text=True, timeout=60, check=False)
    assert r.returncode == 0, r.stderr[-400:]
