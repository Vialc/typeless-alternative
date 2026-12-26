"""Pílula flutuante que mostra o estado, sem roubar o foco do programa em uso."""
import ctypes
import tkinter as tk
from collections import deque

LARGURA, ALTURA = 300, 46
FUNDO, TEXTO = "#17191e", "#f2f3f5"
CORES = {"fala": "#ff5c5c", "traducao": "#5aa9ff", "pergunta": "#3ecfa8", "processando": "#f4b740", "ok": "#4ccb7f", "erro": "#ff8a5c"}


def sem_foco(janela, atravessar=False):
    """A janela não rouba o foco nem aparece no Alt+Tab. Com atravessar, o clique passa para o que está atrás."""
    janela.update_idletasks()
    user32 = ctypes.windll.user32
    user32.GetParent.restype = ctypes.c_void_p
    hwnd = ctypes.c_void_p(user32.GetParent(janela.winfo_id()) or janela.winfo_id())
    estilo = user32.GetWindowLongW(hwnd, -20)
    user32.SetWindowLongW(hwnd, -20, estilo | 0x08000000 | 0x00000080 | (0x00000020 if atravessar else 0))
    return hwnd


class Indicador:
    def __init__(self, raiz: tk.Tk, nivel):
        self.raiz, self.nivel = raiz, nivel
        self.modo, self.rotulo, self._sumir, self._quadro = None, "", None, 0
        self.barras = deque([0.0] * 22, maxlen=22)
        self.e = e = raiz.winfo_fpixels("1i") / 96     # escala da tela (1.0 = 100%, 1.5 = 150%)
        larg, alt = round(LARGURA * e), round(ALTURA * e)
        j = self.janela = tk.Toplevel(raiz)
        j.withdraw()
        j.overrideredirect(True)
        j.attributes("-topmost", True, "-alpha", 0.95)
        self.tela = tk.Canvas(j, width=larg, height=alt, bg=FUNDO, highlightthickness=0)
        self.tela.pack()
        x = (j.winfo_screenwidth() - larg) // 2
        j.geometry(f"{larg}x{alt}+{x}+{j.winfo_screenheight() - alt - round(90 * e)}")
        sem_foco(j, atravessar=True)

    def mostrar(self, modo, rotulo, sumir_ms=None):
        self.modo, self.rotulo = modo, rotulo
        if self._sumir:
            self.raiz.after_cancel(self._sumir)
            self._sumir = None
        if not self.janela.winfo_viewable():
            self.janela.deiconify()
            self._animar()
        if sumir_ms:
            self._sumir = self.raiz.after(sumir_ms, self.esconder)

    def esconder(self):
        self.modo = None
        self.janela.withdraw()

    def _animar(self):
        if self.modo is None:
            return
        c, e, cor, meio = self.tela, self.e, CORES[self.modo], ALTURA * self.e / 2
        c.delete("all")
        c.create_oval(16 * e, meio - 5 * e, 26 * e, meio + 5 * e, fill=cor, outline="")
        if self.modo in ("fala", "traducao", "pergunta"):
            self.barras.append(min(1.0, self.nivel() * 14))
            c.create_text(38 * e, meio, text=self.rotulo, fill=TEXTO, anchor="w", font=("Segoe UI", 10))
            for i, v in enumerate(self.barras):
                x, h = (LARGURA - 126 + i * 5) * e, (2 + v * 14) * e
                c.create_line(x, meio - h, x, meio + h, fill=cor, width=2 * e)
        else:
            self._quadro += 1
            pontos = "." * (self._quadro // 6 % 4) if self.modo == "processando" else ""
            c.create_text(38 * e, meio, text=self.rotulo + pontos, fill=TEXTO, anchor="w", font=("Segoe UI", 10))
        self.raiz.after(55, self._animar)
