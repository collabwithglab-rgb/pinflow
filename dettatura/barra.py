"""La pillola in basso allo schermo: si vede solo mentre detti. Tkinter, che arriva con Python: niente da installare."""
import collections
import ctypes
import queue
import sys

__all__ = ["TESTI", "Barra"]

TESTI = {
    "it": {"lavoro": "Scrivo…", "scritto": "Fatto", "appunti": "Pronto: premi Ctrl+V", "vuoto": "Non ho sentito parole", "muto": "Non sento il microfono",
           "senza_modello": "Scegli prima un modello nel pannello", "errore": "Non riuscita", "pannello": "Pannello", "esci": "Esci"},
    "en": {"lavoro": "Writing…", "scritto": "Done", "appunti": "Ready: press Ctrl+V", "vuoto": "No words heard", "muto": "Can't hear the microphone",
           "senza_modello": "Pick a model in the panel first", "errore": "Didn't work", "pannello": "Panel", "esci": "Quit"},
}
RESTA_MS = {"scritto": 700, "appunti": 3500, "vuoto": 1800, "senza_modello": 3500, "errore": 3000, "muto": 2500}
LARGA, ALTA, FONDO, CHIAVE = 260, 44, "#14161c", "#010203"


class Barra:
    def __init__(self, lingua="it") -> None:
        import tkinter
        self.testi = TESTI.get(lingua, TESTI["en"])
        self.r = tkinter.Tk()
        self.r.withdraw()
        self.r.overrideredirect(True)
        self.r.attributes("-topmost", True)
        if sys.platform == "win32":
            self.r.attributes("-transparentcolor", CHIAVE)
        self.tela = tkinter.Canvas(self.r, width=LARGA, height=ALTA, bg=CHIAVE, highlightthickness=0)
        self.tela.pack()
        self.coda: queue.Queue = queue.Queue()
        self.onda = collections.deque([0.0] * 28, maxlen=28)
        self.stato, self._via = "riposo", None
        self.r.after(40, self._giro)

    def stato_nuovo(self, nome: str, livello: float = 0.0) -> None:
        """Da qualunque filo: Tkinter si tocca solo dal suo."""
        self.coda.put((nome, livello))

    def _senza_fuoco(self) -> None:
        """La pillola non deve mai rubare la finestra dove stai scrivendo."""
        if sys.platform == "win32":
            u = ctypes.windll.user32
            h = u.GetParent(self.r.winfo_id()) or self.r.winfo_id()
            u.SetWindowLongW(h, -20, u.GetWindowLongW(h, -20) | 0x08000000 | 0x80 | 0x20)  # NOACTIVATE, TOOLWINDOW, TRANSPARENT

    def _mostra(self) -> None:
        x, y = (self.r.winfo_screenwidth() - LARGA) // 2, self.r.winfo_screenheight() - ALTA - 72
        self.r.geometry(f"{LARGA}x{ALTA}+{x}+{y}")
        if not self.r.winfo_viewable():
            self.r.deiconify()
            self.r.update_idletasks()
            self._senza_fuoco()

    def _giro(self) -> None:
        cambiato = False
        while True:
            try:
                nome, livello = self.coda.get_nowait()
            except queue.Empty:
                break
            if nome == "esci":
                self.r.destroy()
                return
            cambiato = True
            if nome in ("ascolto", "bloccato"):
                if self.stato not in ("ascolto", "bloccato"):
                    self.onda.extend([0.0] * 28)
                self.onda.append(min(1.0, livello * 9))
            self.stato = nome
            if self._via:
                self.r.after_cancel(self._via)
                self._via = None
            if nome in RESTA_MS:
                self._via = self.r.after(RESTA_MS[nome], self._nascondi)
        if cambiato:
            self._disegna() if self.stato != "riposo" else self._nascondi()
        self.r.after(40 if self.stato != "riposo" else 80, self._giro)

    def _nascondi(self) -> None:
        self.stato, self._via = "riposo", None
        self.r.withdraw()

    def _disegna(self) -> None:
        t = self.tela
        t.delete("all")
        for x in (0, LARGA - ALTA):
            t.create_oval(x, 0, x + ALTA - 1, ALTA - 1, fill=FONDO, outline=FONDO)
        t.create_rectangle(ALTA // 2, 0, LARGA - ALTA // 2, ALTA, fill=FONDO, outline=FONDO)
        if self.stato in ("ascolto", "bloccato"):
            t.create_oval(18, 17, 28, 27, fill="#ff8a1f" if self.stato == "bloccato" else "#ff4d4d", outline="")
            for i, v in enumerate(self.onda):
                h = 2 + v * 14
                t.create_line(44 + i * 7, ALTA / 2 - h, 44 + i * 7, ALTA / 2 + h, fill="#e8ecf5", width=3, capstyle="round")
        else:
            t.create_text(LARGA // 2, ALTA // 2, text=self.testi.get(self.stato, ""), fill="#e8ecf5", font=("Segoe UI", 10))
        self._mostra()

    def gira(self) -> None:
        self.r.mainloop()
