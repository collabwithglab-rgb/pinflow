"""test macchina a stati Tasto (120ms, 350ms, modi, Esc, AltGr, vkE8, cambio a caldo)."""
from pinflow.tasto import (
    ANNULLA,
    BLOCCA,
    FERMA,
    INIZIA,
    INIZIA_BLOCCA,
    VK_ESCAPE,
    VK_LCONTROL,
    VK_LMENU,
    VK_LSHIFT,
    VK_RMENU,
    Tasto,
    codici_da_sondare,
)

CTRL_ALT = {VK_LCONTROL, VK_LMENU}
VK_T = 0x54
VK_MOUSE4 = 0x05


def test_tenuto_normale_e_vk_e8():
    chiamate_e8 = []
    t = Tasto(combinazione=[VK_LCONTROL, VK_LMENU], modo="entrambi", su_inizia=lambda: chiamate_e8.append(1))
    assert t.passo(set(), 0) is None
    assert t.passo(CTRL_ALT, 100) is None
    assert t.passo(CTRL_ALT, 219) is None  # 119 ms: non ancora
    assert t.passo(CTRL_ALT, 220) == INIZIA  # 120 ms: parte e invia vkE8
    assert len(chiamate_e8) == 1
    assert t.passo(CTRL_ALT, 400) is None
    assert t.passo(set(), 500) == FERMA  # 400 ms >= 350 ms -> FERMA


def test_altro_tasto_entro_350ms_annulla():
    # 1) Altro tasto prima di 120 ms: non parte nemmeno INIZIA
    t = Tasto()
    assert t.passo(CTRL_ALT, 0) is None
    assert t.passo(CTRL_ALT | {VK_T}, 80) is None
    assert t.passo(CTRL_ALT, 200) is None  # finché non rilascia tutto resta in attesa
    assert t.passo(set(), 250) is None

    # 2) Altro tasto dopo INIZIA ma entro 350 ms (es. Ctrl+Alt+T) -> ANNULLA
    assert t.passo(CTRL_ALT, 1000) is None
    assert t.passo(CTRL_ALT, 1130) == INIZIA
    assert t.passo(CTRL_ALT | {VK_T}, 1280) == ANNULLA
    assert t.passo(set(), 1350) is None


def test_tocco_breve_nei_tre_modi_e_nuova_pressione_ferma():
    # Modo entrambi: rilascio prima di 350 ms -> BLOCCA, nuova pressione -> FERMA
    t = Tasto(modo="entrambi")
    assert t.passo(CTRL_ALT, 0) is None
    assert t.passo(CTRL_ALT, 130) == INIZIA
    assert t.passo(set(), 250) == BLOCCA  # 250 ms < 350 ms
    assert t.passo(set(), 400) is None
    assert t.passo(CTRL_ALT, 500) == FERMA
    assert t.passo(set(), 550) is None

    # Modo tenuto: rilascio prima di 350 ms -> ANNULLA
    t_tenuto = Tasto(modo="tenuto")
    assert t_tenuto.passo(CTRL_ALT, 0) is None
    assert t_tenuto.passo(CTRL_ALT, 130) == INIZIA
    assert t_tenuto.passo(set(), 260) == ANNULLA

    # Modo tocco: anche rilascio dopo 350 ms -> BLOCCA sempre
    t_tocco = Tasto(modo="tocco")
    assert t_tocco.passo(CTRL_ALT, 0) is None
    assert t_tocco.passo(CTRL_ALT, 130) == INIZIA
    assert t_tocco.passo(set(), 600) == BLOCCA
    assert t_tocco.passo(CTRL_ALT, 800) == FERMA


def test_esc_in_qualsiasi_fase_e_altgr_escluso():
    t = Tasto()
    # Esc durante ascolto -> ANNULLA
    t.passo(CTRL_ALT, 0)
    assert t.passo(CTRL_ALT, 130) == INIZIA
    assert t.passo(CTRL_ALT | {VK_ESCAPE}, 200) == ANNULLA
    t.passo(set(), 250)

    # Esc in modo bloccato -> ANNULLA
    t.passo(CTRL_ALT, 1000)
    assert t.passo(CTRL_ALT, 1130) == INIZIA
    assert t.passo(set(), 1200) == BLOCCA
    assert t.passo({VK_ESCAPE}, 1300) == ANNULLA
    t.passo(set(), 1350)

    # AltGr (VK_RMENU = 0xA5, che su Windows alza anche VK_LCONTROL) non fa mai partire INIZIA
    assert t.passo({VK_LCONTROL, VK_RMENU}, 2000) is None
    assert t.passo({VK_LCONTROL, VK_RMENU}, 2200) is None
    assert t.passo({VK_LCONTROL, VK_LMENU, VK_RMENU}, 2400) is None


def test_tocco_piu_rapido_di_120ms_vale_lo_stesso():
    t = Tasto()
    assert t.passo(CTRL_ALT, 1000) is None
    assert t.passo({VK_LMENU}, 1060) is None  # i due tasti non si alzano mai insieme
    assert t.passo(set(), 1090) == INIZIA_BLOCCA
    assert t.passo(CTRL_ALT, 2000) == FERMA

    corto = Tasto(modo="tenuto")
    corto.passo(CTRL_ALT, 1000)
    assert corto.passo(set(), 1060) is None
    assert corto.a_riposo()


def test_scorciatoia_ctrl_alt_lettera_non_parte_mai():
    t = Tasto()
    t.passo(CTRL_ALT, 1000)
    assert t.passo(CTRL_ALT | {VK_T}, 1060) is None
    assert t.passo(CTRL_ALT, 1300) is None
    assert t.passo(set(), 1400) is None and t.a_riposo()


def test_a_riposo_si_sondano_solo_i_tasti_della_combinazione():
    a, b = Tasto(), Tasto([VK_LCONTROL, VK_LSHIFT, 0xDC], "tenuto")
    assert codici_da_sondare([a, b]) == {VK_LCONTROL, VK_LMENU, VK_LSHIFT, 0xDC}
    a.passo(CTRL_ALT, 1000)
    assert len(codici_da_sondare([a, b])) > 200  # appena parte serve sapere se è una scorciatoia


def test_cambio_a_caldo_e_tasto_mouse():
    t = Tasto()
    t.imposta([VK_MOUSE4], modo="tenuto")
    assert t.passo({VK_MOUSE4}, 0) is None
    assert t.passo({VK_MOUSE4}, 125) == INIZIA
    assert t.passo(set(), 500) == FERMA

    t.imposta([VK_LCONTROL, VK_LSHIFT], modo="entrambi")
    assert t.passo({VK_LCONTROL, VK_LSHIFT}, 1000) is None
    assert t.passo({VK_LCONTROL, VK_LSHIFT}, 1130) == INIZIA
    assert t.passo(set(), 1500) == FERMA
