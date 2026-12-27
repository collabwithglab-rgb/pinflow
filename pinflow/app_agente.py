"""metà di AppDettatura che manda la domanda dettata a un agente.

P durante la dettatura segna la sessione col cervello scelto; Shift+frecce lo cambiano (solo con la barra attiva).
Il testo trascritto non va nel campo aperto: va a `fn_agente(testo, cervello, su_evento)`
(agente.py: motore locale, Pi o Claude Code). La barra riceve gli aggiornamenti da `su_agente(dict)` (A2/A3). Mai testi nei log: solo fasi e cervello.
Se l'agente non risponde la domanda finisce negli appunti, così non si perde.
Audit coda (): la domanda gira nella sua corsia (`corsia.py`), una alla volta e in ordine; il lavoratore resta libero.
alla P l'agente si prepara subito (`fn_prepara_agente`); la maniglia viaggia con la sua dettatura
(sessione ➜ lavoro ➜ corsia ➜ `fn_agente(pronto=...)`) e ogni uscita che non la usa la chiude (`_lascia_anticipo`).
"""
import logging
from collections.abc import Callable

from pinflow import cattura_selezione, domande, estensione, frasi, impostazioni, parole_vista, sforzo
from pinflow.corsia import Corsia
from pinflow.fumetto import Fumetto
from pinflow.lingua import t
from pinflow.tasto_agente import AGENTE, CERVELLO, CHIUDI, INVIA, RISPONDI, VK_LEFT, VK_P, VK_RETURN, VK_RIGHT, GancioAgente, prossimo
from pinflow.voce_risposta import VoceRisposta

__all__ = ["AgenteMixin", "NOMI"]

log = logging.getLogger("pinflow")
NOMI = {"g": "Locale", "p": "Pi", "c": "Claude", "m": "Domanda"}
_PRENDI = object()  # `_chiedi_agente` senza cattura: prende quella di self._selezione (chiamata diretta, test)


class AgenteMixin:
    def _init_agente(self, fn_agente: Callable[..., dict | None] | None, fn_gancio: Callable[..., object] | None,
                     fn_prepara_agente: Callable[[], object] | None = None) -> None:
        self._fn_agente = fn_agente  # None = estensione spenta: niente gancio, P resta un tasto qualsiasi
        self._fn_prepara_agente = fn_prepara_agente  # agente.prepara in produzione; None = niente collegamento anticipato (test)
        self._anticipi: set = set()  # maniglie non ancora chiuse: alla chiusura dell'app si chiudono tutte
        self.su_agente: Callable[[dict], None] | None = None
        self.scheda_aperta = False
        self._scheda_da_chiudere = False  # scheda aperta all'inizio di una dettatura, da chiudere se non arriva la P
        self._risposta = ""  # l'ultima risposta, per l'icona copia della scheda
        self.cervello = self._imp_agente()["predefinito"]  # poi resta l'ultimo scelto con le frecce
        self.gancio = (fn_gancio or GancioAgente)(self._evento_gancio, lambda: self._imp_agente()["modificatore"])
        self._fumetto = Fumetto(self._trascrivi_pezzo, lambda t: self._notifica_agente({"fase": "fumetto", "testo": t}),
                                lambda: bool(self._motivo_cpu) or sforzo.sotto_sforzo())  # parole mentre parli
        self.dal_pannello = False  # True (avvia.py) = P vale solo con «Domande all'agente» acceso, subito, senza riavvio
        self.fn_conferma: Callable[[str, str], dict] | None = None  # ✅/❌ della scheda (agente.conferma)
        self.fn_comando: Callable[[str, str], dict] | None = None  # menu «/» della scheda (agente.comando)
        self._conferme: list[str] = []
        self.fn_selezione = cattura_selezione.cattura  # sostituibile nei test (mai gli appunti veri)
        self._selezione: cattura_selezione.Cattura | None = None
        self.voce = VoceRisposta(lambda: self.impostazioni)  # lettura ad alta voce, solo con `voce_risposta` acceso
        self._corsia_agente = Corsia("pinflow-agente")  # le domande fuori dal lavoratore, una alla volta
        self.domanda_aperta: Callable[[], bool] = lambda: False  # un agente aspetta una risposta a voce (domande_agenti.py)
        self._riapplica_agente()

    def _imp_agente(self) -> dict:
        return self.impostazioni.get("agente") or impostazioni.predefiniti()["agente"]

    def agente_attivo(self) -> bool:
        return self._fn_agente is not None and (
            not self.dal_pannello or bool(self._imp_agente().get("acceso")) or self.domanda_aperta())

    def _riapplica_agente(self) -> None:
        # P subito dopo Ctrl+Alt non deve annullare la dettatura come una scorciatoia (solo con l'agente acceso)
        self.tasto.ignora = frozenset({VK_P, VK_LEFT, VK_RIGHT, VK_RETURN, 0xA0, 0xA1, 0xA3}) if self.agente_attivo() else frozenset()
        if self.cervello not in self._imp_agente()["attivi"]:
            self.cervello = self._imp_agente()["predefinito"]

    def _notifica_agente(self, dati: dict) -> None:
        if self.su_agente is not None:
            try:
                self.su_agente(dict(dati))
            except Exception:
                log.warning("barra: aggiornamento agente fallito", exc_info=True)

    # ---- Gancio ----
    def _agente_inizio(self, sessione: dict) -> None:
        # Ctrl+Alt a scheda aperta NON la chiude. Con P la domanda continua nella stessa conversazione e la risposta
        # torna nella scheda; senza P o annullando, la scheda si chiude a fine registrazione (_agente_fine_registrazione)
        self._scheda_da_chiudere = self.scheda_aperta
        self.voce.ferma()  # una nuova dettatura interrompe la lettura
        if self.agente_attivo() and not sessione.get("cerca"):
            self.gancio.accendi("registra")

    def _agente_fine_registrazione(self) -> None:
        self._fumetto.ferma()
        with self._lock_gancio:  # la risposta può arrivare ora dalla corsia dell'agente: scheda e gancio restano d'accordo
            if self._scheda_da_chiudere and self.scheda_aperta:
                self._scheda_da_chiudere = False
                self.chiudi_scheda()
            if self.scheda_aperta:
                self.gancio.accendi("scheda")
            else:
                self.gancio.spegni()

    def _registra_protetto(self, sessione: dict) -> None:
        """Thread del microfono (`app._registra`). un errore imprevisto non lascia mai la sessione appesa (barra su
        «ascolto», Ctrl+Alt «bloccato», P e R fermate dal gancio fino alla dettatura dopo). Una registrazione nuova resta sua."""
        try:
            self._registra(sessione)
        except Exception:  # noqa: BLE001
            log.warning("microfono: errore imprevisto", exc_info=True)
            sessione["stato"] = "annulla"
            if self._sessione is sessione:
                self.rms = 0.0
                self._sessione = None
            elif self._sessione is not None:
                return
            self.tasto.ferma_esterno()
            self.tasto_cerca.ferma_esterno()
            try:
                self._agente_fine_registrazione()
            except Exception:  # noqa: BLE001
                self.gancio.spegni()
            self._suona("errore")
            self._imposta_stato("fallita", "Niente microfono")
        finally:  # annullata, scartata, muta, microfono rotto: il lavoro non è partito e il collegamento della P si chiude
            self._lascia_anticipo(sessione.pop("anticipo", None))

    # ---- G1: collegamento aperto alla P ----
    def _prepara_agente(self, s: dict) -> None:
        """Alla P (o «Rispondi»): il collegamento parte ora, così a testo pronto c'è già (~0,8 s in meno). Non blocca: Popen è nel
        thread della maniglia. Se la registrazione è finita proprio adesso il suo lavoro non la porta: si chiude qui."""
        if self._fn_prepara_agente is None or s.get("anticipo") is not None:
            return
        try:
            m = self._fn_prepara_agente()
        except Exception:  # noqa: BLE001  senza anticipo la domanda apre il collegamento come prima
            log.warning("agente: collegamento anticipato non preparato", exc_info=True)
            return
        self._anticipi.add(m)
        s["anticipo"] = m
        if self._sessione is not s:
            self._lascia_anticipo(s.pop("anticipo", None))

    def _lascia_anticipo(self, m: object) -> None:
        """Chiude una maniglia (idempotente: già usata da `chiedi` = niente). Mai un collegamento orfano."""
        if m is None:
            return
        self._anticipi.discard(m)
        try:
            m.annulla()
        except Exception:  # noqa: BLE001
            log.warning("agente: collegamento anticipato non chiuso", exc_info=True)

    def chiudi_anticipi(self) -> None:
        """Chiusura dell'app: anche le maniglie delle domande in fila che non partiranno mai."""
        for m in list(self._anticipi):
            self._lascia_anticipo(m)

    def _agente_selezione(self, sessione: dict) -> None:
        # la selezione si cattura solo se la P c'è stata e la registrazione non è annullata; in parallelo alla trascrizione.
        # Parte dopo il rilascio di Ctrl+Alt (lo aspetta lei), si ferma se ne parte un'altra registrazione.
        if sessione.get("agente") and sessione.get("stato") != "annulla" and self._selezione is None:
            hwnd, fn = int(sessione.get("hwnd") or 0), self.fn_selezione
            self._selezione = cattura_selezione.Cattura(lambda: fn(hwnd, lambda: self._sessione is None))

    def _evento_gancio(self, evento: str, verso: int) -> None:
        s = self._sessione
        if evento == AGENTE and s is not None and not s.get("cerca") and not s.get("agente"):
            self._riapplica_agente()
            s["agente"] = "m" if self.domanda_aperta() else self.cervello  # si sta rispondendo a un agente: non è una domanda nuova
            self._prepara_agente(s)  # il cervello sta nella riga JSON, il collegamento è lo stesso: Shift+frecce dopo non cambiano nulla
            self._scheda_da_chiudere = False  # la scheda in corso resta, la risposta nuova prenderà il suo posto
            self._selezione = None
            self.scheda_aperta = False
            log.info("agente: domanda per %s", s["agente"])
            self._notifica_agente({"fase": "agente", "cervello": s["agente"]})
            self.gancio.accendi("agente")  # da qui Invio manda la domanda invece di arrivare all'app aperta
            self._fumetto.avvia(s)
        elif evento == INVIA and s is not None and s.get("agente"):
            log.info("agente: invio da tastiera")
            self.ferma_da_barra()
        elif evento == RISPONDI and s is None and self.scheda_aperta:
            self.rispondi_scheda()
        elif evento == CERVELLO and not self.domanda_aperta() and ((s is not None and s.get("agente")) or self.scheda_aperta):
            self.cervello = prossimo(self.cervello, self._imp_agente()["attivi"], verso)
            if s is not None and s.get("agente"):
                s["agente"] = self.cervello
            self._notifica_agente({"fase": "cervello", "cervello": self.cervello, "verso": verso})
        elif evento == CHIUDI and self.scheda_aperta:
            self.chiudi_scheda()

    def rispondi_scheda(self) -> None:
        """Shift+P o icona microfono della scheda: si riparla subito all'agente, stessa conversazione e stesso cervello.
        Registrazione bloccata: Invio (o Ctrl+Alt) manda, Esc annulla."""
        if self._sessione is not None or not self.agente_attivo() or self.pausa_tasti or not self.impostazioni.get("acceso", True):
            return
        self.tasto.blocca_esterno()
        self._inizia("bloccato", cerca=False, agente=True)

    def chiudi_scheda(self) -> None:
        """X, Esc o 60 s senza mouse sopra (F2: quella automatica aspetta la fine della lettura, `barra_sopra`)."""
        self.voce.ferma()  # chiudere la scheda (anche Esc) interrompe la lettura
        self.scheda_aperta = False
        if self._sessione is None:
            self.gancio.spegni()
        self._notifica_agente({"fase": "chiusa"})

    def copia_risposta(self) -> None:
        """Icona copia della scheda: la risposta intera, anche la parte che non ci stava."""
        if self._risposta:
            self._fn_copia(self._risposta)

    def mostra_domanda(self, testo: str, chi: str) -> None:
        """La domanda di un agente nella scheda. Il microfono non si apre: si risponde tenendo il tasto e premendo P, o col microfono."""
        self._risposta, self._conferme = testo, []
        with self._lock_gancio:
            self.scheda_aperta, self._scheda_da_chiudere = True, False
            self._riapplica_agente()
            if self._sessione is None:
                self.gancio.accendi("scheda")
        self._notifica_agente({"ok": True, "testo": testo, "piede": {}, "fase": "risposta", "cervello": "m", "domanda": t(f"{chi} ti chiede")})
        if self.impostazioni.get("voce_risposta") and self._sessione is None:
            self.voce.parla(testo)

    def comando_scheda(self, nome: str) -> None:
        """«k:nuova» / «k:stop» dal menu «/» della scheda (thread del clic). L'esito prende il posto della risposta."""
        cervello, comando = self.cervello, nome.removeprefix("k:")
        if self.fn_comando is None or not self.scheda_aperta:
            return
        self.voce.ferma()
        self._notifica_agente({"fase": "pensa", "cervello": cervello, "domanda": "/" + comando})
        try:
            r = self.fn_comando(comando, cervello) or {}
        except Exception:
            log.warning("agente: comando non riuscito", exc_info=True)
            r = {"ok": False, "errore": "Non riuscito"}
        if not r.get("ok"):
            self.scheda_aperta = False  # come una domanda fallita: la barra mostra l'errore e si chiude
            if self._sessione is None:
                self.gancio.spegni()
            self._notifica_agente({"fase": "errore", "cervello": cervello, "errore": t(r.get("errore") or "Non riuscito"),
                                   "appunti": False})
            return
        self.scheda_aperta, self._risposta, self._conferme = True, str(r.get("testo") or ""), []
        if self._sessione is None:
            self.gancio.accendi("scheda")
        self._notifica_agente({"ok": True, "testo": self._risposta, "piede": {}, "fase": "risposta", "cervello": cervello,
                               "domanda": "/" + comando})

    def tocca_conferma(self, nome: str) -> None:
        """A7: «cs0»/«cn0» dalla scheda (thread del clic). Una volta sola per chiave; l'esito torna alla scheda."""
        i = int(nome[2:]) if nome[2:].isdigit() else -1
        chiave = self._conferme[i] if 0 <= i < len(self._conferme) else ""
        if not chiave or self.fn_conferma is None:
            return
        self._conferme[i] = ""  # doppio clic: il secondo non parte
        self._notifica_agente({"fase": "conferma", "chiave": chiave, "stato": "faccio"})
        try:
            r = self.fn_conferma(chiave, "s" if nome[1] == "s" else "n") or {}
        except Exception:
            log.warning("agente: conferma non riuscita", exc_info=True)
            r = {"ok": False, "errore": "Non riuscita"}
        self._notifica_agente({"fase": "conferma", "chiave": chiave, "stato": "fatto", "ok": bool(r.get("ok")),
                               "testo": r.get("testo") if r.get("ok") else r.get("errore")})

    # ---- Dal lavoratore alla corsia dell'agente ----
    def _passa_all_agente(self, testo: str, lavoro: dict) -> None:
        """Nel lavoratore, in ordine coi lavori: audio e selezione si sistemano qui, poi la domanda va in fila nella corsia
        (una alla volta) e il lavoratore torna subito libero per le dettature normali."""
        self._dimentica_audio(lavoro.get("wav"))  # la domanda c'è: da qui in poi si salva il testo, non l'audio
        cattura, self._selezione = self._selezione, None  # quella di questa domanda: la prossima P la sostituisce
        anticipo = lavoro.pop("anticipo", None)  # viaggia come argomento, mai da un attributo condiviso
        if not self._corsia_agente.metti(self._chiedi_in_corsia, testo, lavoro["agente"], cattura, anticipo):
            self._lascia_anticipo(anticipo)  # app in chiusura

    def _chiedi_in_corsia(self, testo: str, cervello: str, cattura: object, anticipo: object = None) -> None:
        try:
            self._chiedi_agente(testo, cervello, cattura, anticipo)
        except Exception:  # noqa: BLE001  mai una barra ferma su «Penso»
            log.warning("agente: errore imprevisto", exc_info=True)
            self._notifica_agente({"fase": "errore", "cervello": cervello, "errore": t("Non riuscita"), "appunti": False})
            self._stato_lavoro("fallita", "Non riuscita")
        finally:
            self._lascia_anticipo(anticipo)

    def aspetta_domande(self, timeout: float | None = None) -> bool:
        """Fino alla fine delle domande in fila (test, `aspetta_coda`)."""
        return self._corsia_agente.aspetta(timeout)

    # ---- Nella corsia dell'agente ----
    def _chiedi_agente(self, testo: str, cervello: str, cattura: object = _PRENDI, anticipo: object = None) -> None:
        if cattura is _PRENDI:
            cattura, self._selezione = self._selezione, None
        sel = cattura.risultato() if cattura is not None else None  # già pronta (parallela alla trascrizione)
        if sel is not None and sel.testo:
            log.info("agente: selezione allegata (%s caratteri, cattura %s ms)", len(sel.testo), sel.ms)
        testo = domande.metti_punti(testo, str(self.impostazioni.get("lingua") or "it"))  # la correzione AI qui non passa, il «?» lo mette una regola fissa
        invio, testo = cattura_selezione.componi_domanda(testo, sel)  # `testo` = quel che si vede nella scheda
        self._notifica_agente({"fase": "pensa", "cervello": cervello, "domanda": testo})
        if self.impostazioni.get("voce_risposta"):
            self.voce.prepara(estensione.riservato(cervello))  # player e connessione pronti mentre l'agente pensa: la voce parte ~0,3 s dopo il testo
        if self.impostazioni.get("statistiche_parole", True):  # anche le domande all'agente servono al ritratto
            frasi.registra(testo, "a", parole_vista.base(self) / "frasi")
        try:
            pronto = {"pronto": anticipo} if anticipo is not None else {}  # senza maniglia la firma resta quella di prima
            esito = self._fn_agente(invio, cervello, self._notifica_agente, **pronto) if self._fn_agente else None
        except Exception:
            log.warning("agente: errore imprevisto", exc_info=True)
            esito = None
        if not esito or not esito.get("ok"):
            log.info("agente: nessuna risposta da %s", cervello)
            self._suona("errore")
            with self._lock_scrivi:  # mai negli appunti a metà di una dettatura che il lavoratore sta incollando
                copiata = self._fn_copia(invio)
            self._notifica_agente({"fase": "errore", "cervello": cervello,
                                   "errore": t((esito or {}).get("errore") or "Agente non raggiungibile"),
                                   "appunti": bool(copiata)})
            self._stato_lavoro("fallita", "Domanda negli appunti" if copiata else "Agente non raggiungibile")
            self.voce.lascia()
            return
        self._risposta = str(esito.get("testo") or "")
        self._conferme = [str(c.get("chiave")) for c in esito.get("conferme") or []]
        with self._lock_gancio:  # una registrazione che parte o finisce ora vede scheda e gancio d'accordo
            self.scheda_aperta, self._scheda_da_chiudere = True, False
            if self._sessione is None:
                self.gancio.accendi("scheda")
        log.info("agente: risposta da %s", cervello)
        self._notifica_agente({**esito, "fase": "risposta", "cervello": cervello, "domanda": testo})
        if not self._in_lavoro:  # una dettatura che il lavoratore sta scrivendo adesso tiene la sua barra
            self._stato_lavoro("off")
        if self.impostazioni.get("voce_risposta") and self._sessione is None:  # mai mentre registri
            self.voce.parla(self._risposta, estensione.riservato(cervello))
            if self._sessione is not None:  # partita una dettatura mentre la voce si avviava
                self.voce.ferma()
        else:
            self.voce.lascia()
