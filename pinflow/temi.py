"""fonte unica di verità per i 6 temi doppi (chiaro e scuro) dell'app e della barra."""
import sys
import time

__all__ = [
    "INTENSITA_BASE",
    "INTENSITA_MAX",
    "INTENSITA_MIN",
    "PALETTE",
    "PALETTE_BARRA_VALIDE",
    "PALETTE_VALIDE",
    "STILE_PREDEFINITO_SOLIDO",
    "TEMI_BARRA_VALIDI",
    "app_scuro",
    "sfondo_app",
    "sistema_scuro",
    "stile_barra",
]

PALETTE_VALIDE = ("carta", "lavagna", "salvia", "oceano", "terracotta", "ametista")
TEMI_BARRA_VALIDI = ("app", "chiaro", "scuro")
PALETTE_BARRA_VALIDE = ("app", *PALETTE_VALIDE)
INTENSITA_MIN, INTENSITA_BASE, INTENSITA_MAX = 0, 50, 100  # % dell'effetto vetro

_CHIARO_COMUNE = {
    "testo_inv": 0xFFFFFF,
    "ambra": 0x8A5000,
    "rosso": 0xD32F33,
    "verde": 0x1A7F40,
    "verde_chiaro": 0x14703A,
}
_SCURO_COMUNE = {
    "testo": 0xFFFFFF,
    "testo_inv": 0x0A0A0A,
    "ambra": 0xFFB340,
    "rosso": 0xFF5A5F,
    "verde": 0x34C759,
    "verde_chiaro": 0x7EE2A0,
}

PALETTE: dict[str, dict[str, dict]] = {
    "carta": {
        "chiaro": {
            "bg": "#faf9f6",
            "barra": {
                "fondo_solido": 0xFAF9F6,
                "vetro_alto": 0xFAF8F3,
                "vetro_basso": 0xEFECE4,
                "superficie": 0xFFFFFF,
                "testo": 0x1C1B19,
                "accento": 0x0A84FF,
                **_CHIARO_COMUNE,
            },
        },
        "scuro": {
            "bg": "#141312",
            "barra": {
                "fondo_solido": 0x0A0A0A,
                "vetro_alto": 0x1E1D1B,
                "vetro_basso": 0x100F0E,
                "superficie": 0x1B1B1B,
                "accento": 0x3B9EFF,
                **_SCURO_COMUNE,
            },
        },
    },
    "lavagna": {
        "chiaro": {
            "bg": "#f4f6f9",
            "barra": {
                "fondo_solido": 0xF4F6F9,
                "vetro_alto": 0xF4F7FC,
                "vetro_basso": 0xE4EAF3,
                "superficie": 0xFFFFFF,
                "testo": 0x111827,
                "accento": 0x2563EB,
                **_CHIARO_COMUNE,
            },
        },
        "scuro": {
            "bg": "#0f131a",
            "barra": {
                "fondo_solido": 0x0F131A,
                "vetro_alto": 0x192130,
                "vetro_basso": 0x0E131C,
                "superficie": 0x1D2432,
                "accento": 0x60A5FA,
                **_SCURO_COMUNE,
            },
        },
    },
    "salvia": {
        "chiaro": {
            "bg": "#f4f6f2",
            "barra": {
                "fondo_solido": 0xF4F6F2,
                "vetro_alto": 0xF2F7F0,
                "vetro_basso": 0xE2EBDF,
                "superficie": 0xFBFCF9,
                "testo": 0x19221B,
                "accento": 0x2F7D57,
                **_CHIARO_COMUNE,
            },
        },
        "scuro": {
            "bg": "#101612",
            "barra": {
                "fondo_solido": 0x101612,
                "vetro_alto": 0x17241B,
                "vetro_basso": 0x0E1611,
                "superficie": 0x1A261E,
                "accento": 0x52B788,
                **_SCURO_COMUNE,
            },
        },
    },
    "oceano": {
        "chiaro": {
            "bg": "#f2f7fa",
            "barra": {
                "fondo_solido": 0xF2F7FA,
                "vetro_alto": 0xF0F8FD,
                "vetro_basso": 0xDFEEF8,
                "superficie": 0xFFFFFF,
                "testo": 0x0F1F2E,
                "accento": 0x0372AC,
                **_CHIARO_COMUNE,
            },
        },
        "scuro": {
            "bg": "#0b141c",
            "barra": {
                "fondo_solido": 0x0B141C,
                "vetro_alto": 0x142536,
                "vetro_basso": 0x0B151F,
                "superficie": 0x152534,
                "accento": 0x38BDF8,
                **_SCURO_COMUNE,
            },
        },
    },
    "terracotta": {
        "chiaro": {
            "bg": "#fbf6f0",
            "barra": {
                "fondo_solido": 0xFBF6F0,
                "vetro_alto": 0xFDF6EE,
                "vetro_basso": 0xF3E6D8,
                "superficie": 0xFFFDF9,
                "testo": 0x261A14,
                "accento": 0xB54C26,
                **_CHIARO_COMUNE,
            },
        },
        "scuro": {
            "bg": "#18120f",
            "barra": {
                "fondo_solido": 0x18120F,
                "vetro_alto": 0x281B14,
                "vetro_basso": 0x160F0C,
                "superficie": 0x261B15,
                "accento": 0xE67E51,
                **_SCURO_COMUNE,
            },
        },
    },
    "ametista": {
        "chiaro": {
            "bg": "#f7f5fb",
            "barra": {
                "fondo_solido": 0xF7F5FB,
                "vetro_alto": 0xF7F3FD,
                "vetro_basso": 0xEAE2F6,
                "superficie": 0xFFFFFF,
                "testo": 0x1D1729,
                "accento": 0x7C4DFF,
                **_CHIARO_COMUNE,
            },
        },
        "scuro": {
            "bg": "#13101a",
            "barra": {
                "fondo_solido": 0x13101A,
                "vetro_alto": 0x201830,
                "vetro_basso": 0x120E1A,
                "superficie": 0x20192E,
                "accento": 0xA78BFA,
                **_SCURO_COMUNE,
            },
        },
    },
}

_cache_sistema: list[float | bool | None] = [None, False]  # [istante monotonic, valore]


def sistema_scuro(cache_s: float = 2.0) -> bool:
    """True se Windows usa il tema scuro per le app; con cache per non leggere il registro a 60 fps."""
    if sys.platform != "win32":
        return False
    ora = time.monotonic()
    ultimo = _cache_sistema[0]
    if cache_s > 0 and isinstance(ultimo, float) and ora - ultimo < cache_s:
        return bool(_cache_sistema[1])
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            valore = winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        valore = False
    _cache_sistema[0], _cache_sistema[1] = ora, valore
    return valore


def app_scuro(imp: dict | None = None) -> bool:
    """Risolve la modalità dell'app: 'scuro', 'chiaro' o 'auto' (segue Windows)."""
    tema = (imp or {}).get("tema", "auto")
    if tema == "scuro":
        return True
    if tema == "chiaro":
        return False
    return sistema_scuro()


def _palette_valida(nome) -> str:
    return nome if nome in PALETTE_VALIDE else "carta"


def sfondo_app(imp: dict | None = None) -> str:
    """Colore di sfondo esadecimale iniziale della finestra, coerente con pannello.css."""
    palette = _palette_valida((imp or {}).get("palette", "carta"))
    return PALETTE[palette]["scuro" if app_scuro(imp) else "chiaro"]["bg"]


def stile_barra(imp: dict | None = None) -> dict:
    """Stile completo per il disegno GDI+ della barra, con override indipendenti dall'app."""
    dati = imp or {}
    tema_barra = dati.get("tema_barra", "app")
    if tema_barra == "scuro":
        scuro = True
    elif tema_barra == "chiaro":
        scuro = False
    else:
        scuro = app_scuro(dati)
    palette_barra = dati.get("palette_barra", "app")
    if palette_barra in PALETTE_VALIDE:
        palette = palette_barra
    else:
        palette = _palette_valida(dati.get("palette", "carta"))
    modo, vetro = "scuro" if scuro else "chiaro", bool(dati.get("vetro", True))
    return {
        "vetro": vetro,
        "intensita": dati.get("vetro_intensita", INTENSITA_BASE) / 100.0,
        "leggero": bool(dati.get("leggera", False)),
        "tenue": (0.60 if vetro else 0.55) if scuro else (0.70 if vetro else 0.64),  # opacità del testo secondario
        "chiaro": not scuro,
        "palette": palette,
        **PALETTE[palette][modo]["barra"],
    }


STILE_PREDEFINITO_SOLIDO = stile_barra({"tema": "scuro", "palette": "carta", "vetro": False})
