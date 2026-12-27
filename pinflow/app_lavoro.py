"""il lavoratore unico: dall'audio al testo scritto, senza testi nei log. Metà di AppDettatura."""
import logging
import time

from pinflow import (
    comandi_voce,
    estensione,
    frasi,
    impara,
    impostazioni,
    parole,
    parole_vista,
    pulizia,
    rifai,
    ritratto,
    scrivi_esatto,
    silenzi,
    snippet,
    statistiche,
    stile_app,
    uscite,
)

__all__ = ["ATTESA_MAX_S", "LavoroMixin", "MESSAGGI_CPU", "senza_silenzi", "tieni_secondi"]

log = logging.getLogger("pinflow")
MESSAGGI_CPU = {"prova": "Prova in corso, uso il processore", "piena": "GPU piena, più lento"}
ATTESA_MAX_S = 20.0  # in coda da più di così, la finestra di allora non è più quella giusta ➜ appunti


def senza_silenzi(wav: bytes, imp: dict) -> bytes:
    """W9: audio senza i silenzi lunghi, se `taglia_silenzi` è acceso. Default SPENTO: nel banco non migliora (vedi registro)."""
    return silenzi.taglia(wav) if imp.get("taglia_silenzi", False) else wav


def tieni_secondi(imp: dict) -> int:
    return {10: 600, 60: 3600, "sempre": 86_400}.get(imp.get("tieni_pronto"), 3600)


class LavoroMixin:
    def _loop_coda(self) -> None:
        while not self._ferma_worker.is_set():
            lavoro = self._coda.get()
            try:
                if lavoro is None:
                    break
                self._in_lavoro = True  # una dettatura in mano: le corsie non le mandano «off» sopra (app_agente)
                self._elabora(lavoro)
            except Exception:
                log.warning("dettatura: errore imprevisto", exc_info=True)
                self._stato_lavoro("fallita", "Non riuscita")
            finally:
                self._in_lavoro = False
                self._coda.task_done()

    def _dimentica_audio(self, wav: object) -> None:
        """L'audio per «Riprova» si toglie solo se è ancora quello di questo lavoro: una dettatura più nuova tiene il suo."""
        with self._lock:
            if wav is not None and self.ultimo_audio is not None and self.ultimo_audio.get("wav") is wav:
                self.ultimo_audio = None

    def _stato_attesa(self) -> None:
        if self._motivo_cpu in MESSAGGI_CPU:
            self._stato_lavoro("gpu", MESSAGGI_CPU[self._motivo_cpu])
            return
        if not self._motore_caldo:
            st = self._fn_stato_motore()
            if not st.get("caldo") and not st.get("dorme"):  # chi dorme si sveglia in 0,3 s: niente avviso
                self._stato_lavoro("freddo", "Avvio")
                return
        self._stato_lavoro("attesa")

    def prepara_motore(self, tentativi: int = 10, attesa_s: float = 30.0) -> None:
        """All'avvio, in sottofondo: carica Whisper prima della prima dettatura, così non si aspetta."""
        for _ in range(tentativi):
            if self._ferma_worker.is_set() or not self.impostazioni.get("acceso", True):
                return
            if self._fn_prepara(tieni_secondi(self.impostazioni)) != "spento":
                return
            self._ferma_worker.wait(attesa_s)

    def _elabora(self, lavoro: dict) -> None:
        sec, imp = float(lavoro.get("secondi") or 0.0), dict(self.impostazioni)
        t_coda = lavoro.get("t_coda")  # time.monotonic() alla messa in coda (app._registra; mai in «Riprova»)
        in_coda_s = time.monotonic() - t_coda if isinstance(t_coda, (int, float)) else 0.0
        self._stato_attesa()
        t0 = time.monotonic()
        privato = estensione.riservato(lavoro.get("agente"))  # motore locale: niente esce dal PC
        nuvola = getattr(self, "_nuvola", None)
        # audio a Groq sotto sforzo; per le domande riservate solo se la persona l'ha scelto (uscite.py).
        # Anche subito se il Whisper locale partirebbe sul processore o da freddo (6,4 s e 2,8 s misurati)
        lento = bool(self._motivo_cpu) or not self._motore_caldo
        pezzi = lavoro.get("pezzi")
        grezzo = pezzi.chiudi() if pezzi is not None else None  # a pezzi: resta solo la coda; None = tutto come prima
        if grezzo is not None:
            log.info("dettatura: %s pezzi già pronti al rilascio", pezzi.n_pezzi)
        elif nuvola:
            grezzo = nuvola.audio(senza_silenzi(lavoro["wav"], imp), str(imp.get("lingua") or "it"), imp, not uscite.audio(imp, privato), lento)
        if grezzo is None:
            grezzo = self._fn_trascrivi(senza_silenzi(lavoro["wav"], imp), str(imp.get("lingua") or "it"),
                                        impostazioni.parole_calde(imp), tieni_secondi(imp))
            if nuvola and grezzo is not None:
                nuvola.nota_locale(int((time.monotonic() - t0) * 1000), sec)
        ms = int((time.monotonic() - t0) * 1000)
        self._motore_caldo = grezzo is not None

        if grezzo is None:
            log.info("dettatura fallita: %.1fs di audio conservati in RAM (%sms)", sec, ms)
            self._suona("errore")
            self._stato_lavoro("fallita", "Non riuscita")
            return
        invio = False  # «premi invio» a fine frase, tolto sul grezzo prima della correzione AI
        speciale = lavoro.get("agente") or lavoro.get("cerca") or lavoro.get("riscrivi")  # il testo non va scritto com'è
        if imp.get("invio_a_voce", comandi_voce.INVIO_A_VOCE) and not speciale:
            grezzo, invio = comandi_voce.estrai_invio(grezzo)
        testo = pulizia.pulisci(grezzo, imp.get("dizionario") or (), bool(imp.get("pulizia", True)), str(imp.get("lingua") or "it"))
        self.ultima_correzione = None
        hwnd = int(lavoro.get("hwnd") or 0)
        testo_snippet, stile, exe, frase_snippet = None, "appunti", "", None
        if testo and not speciale:  # la dettatura intera è una frase salvata ➜ al suo posto il testo lungo; W6: stile dall'app
            voci = imp.get("snippet")  # anche sul grezzo: il dizionario può aver cambiato una parola della frase
            testo_snippet = (snippet.trova(testo, voci) or snippet.trova(grezzo, voci)) if voci else None
            if testo_snippet is None:
                stile, exe = stile_app.per_lavoro(hwnd, imp)
            else:
                frase_snippet = testo
        t_corr = time.monotonic()
        # (prima, dopo) in ultima_correzione se il testo cambia. Mai in modo agente (): l'agente capisce lo
        # stesso, la pulizia locale ha già tolto gli ehm e si risparmiano 0,4-2 s a domanda
        if testo_snippet is not None:
            pass  # lo snippet si scrive com'è: niente correzione AI
        elif testo and nuvola and len(testo.split()) >= 3 and not lavoro.get("agente") and not lavoro.get("riscrivi"):
            testo, self.ultima_correzione = (nuvola.correggi(testo, imp, privato) if stile == "appunti"
                                             else nuvola.correggi(testo, imp, privato, stile=stile))
        if testo and not speciale and testo_snippet is None:
            testo = stile_app.rifinisci(testo, stile)  # regola fissa, vale anche con la correzione AI spenta
        ms_corr = int((time.monotonic() - t_corr) * 1000)
        if not testo and invio:  # detto solo «premi invio»: nessun testo, solo il tasto
            self._stato_lavoro("scritto" if comandi_voce.premi_invio(int(lavoro.get("hwnd") or 0)) else "fallita", "")
            return
        if not testo:  # c'era rumore ma nessuna parola: non è un guasto
            self._dimentica_audio(lavoro.get("wav"))
            self._stato_lavoro("vuoto", "Nessuna parola")
            return

        if lavoro.get("riscrivi"):  # R premuta, `testo` è l'istruzione; la riscrittura va nella sua corsia
            self._in_lavoro = False
            self._passa_riscrittura(testo, lavoro)
            return

        if lavoro.get("agente"):  # P premuta durante la dettatura, il testo va all'agente (corsia sua, una domanda alla volta)
            self._in_lavoro = False
            self._passa_all_agente(testo, lavoro)
            return

        if lavoro.get("cerca"):
            self._dimentica_audio(lavoro.get("wav"))
            self._stato_lavoro("off" if self._fn_cerca(testo) else "fallita", "")
            return

        t_scrivi = time.monotonic()
        testo = testo_snippet if testo_snippet is not None else testo  # da qui in poi «il testo scritto» è quello lungo
        with self._lock_scrivi:  # appunti e tastiera: mai a metà con una riscrittura o una domanda che va negli appunti
            if in_coda_s > ATTESA_MAX_S:  # mai riportare il fuoco su una finestra di tanti secondi fa
                log.info("dettatura: in coda da %ss, testo negli appunti", int(in_coda_s))
                esito = "appunti" if self._fn_copia(testo) else "fallita"
            elif testo_snippet is not None:
                esito = getattr(self, "_fn_incolla_esatto", scrivi_esatto.incolla_esatto)(testo, hwnd)
            else:
                esito = self._fn_scrivi(testo, hwnd)
            if invio and esito == "scritto":
                comandi_voce.premi_invio(int(lavoro.get("hwnd") or 0))
        if esito not in ("scritto", "appunti"):
            log.info("dettatura non scritta: %.1fs di audio conservati in RAM", sec)
            self._suona("errore")
            self._stato_lavoro("fallita", "Non riuscita")
            return

        ms_scrivi = int((time.monotonic() - t_scrivi) * 1000)
        # Il testo è già nella finestra: la spunta arriva subito, prima di cronologia e statistiche (che non la fanno fallire)
        self._stato_lavoro("appunti" if esito == "appunti" else "scritto", "Testo negli appunti" if esito == "appunti" else "")
        pre = self.ultima_correzione[0] if self.ultima_correzione else None  # il grezzo (pre-correzione AI)
        comandi_voce.nota_ultima(self, pre, testo, esito, int(lavoro.get("hwnd") or 0), invio)
        n_parole = len((frase_snippet or testo).split())  # uno snippet conta le parole dette, non quelle incollate
        voce = {"testo": testo, "quando": time.time(), "secondi": round(sec, 1), "esito": esito, "grezzo": pre}
        if frase_snippet is not None:
            voce["snippet"] = frase_snippet
        elif not speciale:
            voce.update(stile=stile, app=exe)
            rifai.ricorda(self, voce["quando"], lavoro.get("wav"), privato)  # audio in RAM per «Rifai» dal pannello
        self._dimentica_audio(lavoro.get("wav"))
        with self._lock:
            self.dettature.appendleft(voce)
        try:
            statistiche.registra(parole=n_parole, secondi=sec, latenza_ms=ms, percorso=self.file_statistiche)
        except Exception:  # noqa: BLE001
            log.warning("statistiche non salvate")
        if imp.get("statistiche_parole", True) and frase_snippet is None:  # niente parole né frasi: l'utente non le ha dette
            try:  # solo conteggi, mai nei log; non deve rompere la dettatura
                f_parole = self.file_statistiche.with_name("parole.json") if self.file_statistiche else None
                parole.registra_parole(testo, f_parole)
                if self.ultima_correzione:
                    parole.registra_correzione(*self.ultima_correzione, f_parole)
                base = parole_vista.base(self)
                frasi.registra(testo, "d", base / "frasi")  # ritratto: 7 giorni sul PC, poi via da sole
                ritratto.forse_automatico(base)  # costa un confronto in RAM; al massimo un controllo l'ora
            except Exception:  # noqa: BLE001
                log.warning("statistiche parole non aggiornate")
        totale = f", totale {int((time.monotonic() - t_coda) * 1000)}ms" if isinstance(t_coda, (int, float)) else ""
        log.info("dettatura: %s parole, %.1fs audio, %sms, esito=%s (trascrizione %sms, correzione %sms, scrittura %sms%s)",
                 n_parole, sec, ms, esito, ms, ms_corr, ms_scrivi, totale)

    def _trascrivi_pezzo(self, wav: bytes) -> str | None:
        """Un pezzo durante la dettatura (pezzi.py, fumetto): stessa scelta locale/Groq del lavoro intero."""
        imp, nuvola = dict(self.impostazioni), getattr(self, "_nuvola", None)
        lingua = str(imp.get("lingua") or "it")
        wav = senza_silenzi(wav, imp)
        testo = nuvola.audio(wav, lingua, imp, not uscite.pezzi(imp, self.agente_attivo()), bool(self._motivo_cpu)) if nuvola else None
        if testo is None:
            testo = self._fn_trascrivi(wav, lingua, impostazioni.parole_calde(imp), tieni_secondi(imp))
        return testo

    def riprova(self, da_pannello: bool = False) -> bool:
        """Ritenta l'ultimo audio. Dal pannello il testo va negli appunti: la finestra attiva è il pannello stesso."""
        with self._lock:
            if not self.ultimo_audio or not self.ultimo_audio.get("wav"):
                return False
            lavoro = dict(self.ultimo_audio)
        lavoro["hwnd"] = 0 if da_pannello else int(self._fn_finestra() or lavoro.get("hwnd") or 0)
        self._coda.put(lavoro)
        return True

    def copia(self, indice: int, grezzo: bool = False) -> bool:
        """grezzo=True: il testo prima della correzione AI (se c'è), per il pannello."""
        with self._lock:
            elenco = list(self.dettature)
        if not 0 <= indice < len(elenco):
            return False
        return bool(self._fn_copia((grezzo and elenco[indice].get("grezzo")) or elenco[indice]["testo"]))

    def annulla_correzione(self) -> str:
        """W1: rimette il testo grezzo dell'ultima dettatura corretta. 'sostituito' | 'appunti' | 'niente'."""
        u = getattr(self, "ultima_dettatura", None)
        grezzo, finale = (u or {}).get("grezzo"), (u or {}).get("finale")
        esito = comandi_voce.annulla(self)
        if esito != "niente" and grezzo and finale:  # l'AI ha sbagliato ➜ proposte «non toccare» (mai nel dizionario da sole)
            impara.aggiungi(impara.da_annulla(grezzo, finale), self.impostazioni.get("dizionario") or ())
        return esito
