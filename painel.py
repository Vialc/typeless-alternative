"""Janela com a resposta de uma pergunta. Não rouba o foco: o cursor continua no programa em uso."""
import ctypes
import tkinter as tk
from tkinter import font as fontes

from indicador import ALTURA, FUNDO, TEXTO, sem_foco

LARGURA, LINHAS_MAX = 560, 16
APAGADO, BOTAO, BOTAO_ATIVO = "#9aa0ab", "#262a32", "#343a45"


class Painel:
    def __init__(self, raiz, copiar, inserir):
        """copiar(texto) e inserir(texto) são chamados pelos botões."""
        self.raiz, self.aberto, self.texto = raiz, False, ""
        self.e = e = raiz.winfo_fpixels("1i") / 96
        j = self.janela = tk.Toplevel(raiz, bg=FUNDO)
        j.withdraw()
        j.overrideredirect(True)
        j.attributes("-topmost", True)
        margem = round(18 * e)
        self.pergunta = tk.Label(j, bg=FUNDO, fg=APAGADO, font=("Segoe UI", 9), anchor="w", justify="left",
                                 wraplength=round(LARGURA * e) - 2 * margem)
        self.pergunta.pack(fill="x", padx=margem, pady=(round(14 * e), round(6 * e)))
        barra = tk.Frame(j, bg=FUNDO)
        barra.pack(side="bottom", fill="x", padx=margem, pady=(round(8 * e), round(12 * e)))
        self.fonte = fontes.Font(family="Segoe UI", size=11)
        self.caixa = tk.Text(j, bg=FUNDO, fg=TEXTO, font=self.fonte, wrap="word", relief="flat", bd=0, height=1,
                             highlightthickness=0, spacing3=round(3 * e), cursor="arrow", state="disabled")
        self.caixa.pack(fill="both", expand=True, padx=margem)
        for rotulo, acao in (("Copiar", self._copiar), ("Inserir no texto", self._inserir), ("Fechar (Esc)", self.fechar)):
            b = tk.Label(barra, text=rotulo, bg=BOTAO, fg=TEXTO, font=("Segoe UI", 9), padx=round(12 * e),
                         pady=round(5 * e), cursor="hand2")
            b.pack(side="left", padx=(0, round(8 * e)))
            b.bind("<Button-1>", lambda _, a=acao: a())
            b.bind("<Enter>", lambda _, b=b: b.config(bg=BOTAO_ATIVO))
            b.bind("<Leave>", lambda _, b=b: b.config(bg=BOTAO))
            if rotulo == "Copiar":
                self._botao_copiar = b
        self.copiar, self.inserir = copiar, inserir
        self._hwnd = sem_foco(j)
        canto = ctypes.c_int(2)      # cantos arredondados do Windows 11; versões antigas ignoram
        ctypes.windll.dwmapi.DwmSetWindowAttribute(self._hwnd, 33, ctypes.byref(canto), 4)

    def abrir(self, pergunta):
        self.pergunta.config(text=pergunta if len(pergunta) < 180 else pergunta[:177] + "…")
        self._botao_copiar.config(text="Copiar")
        self.aberto = True
        self.escrever("")

    def escrever(self, texto):
        if not self.aberto:
            return
        self.texto = texto
        c = self.caixa
        c.config(state="normal")
        c.delete("1.0", "end")
        c.insert("1.0", texto or "…")
        c.config(state="disabled")
        self._ajustar()

    def _ajustar(self):
        """Cresce com o texto, para cima, até o limite; depois disso, a roda do mouse rola."""
        j, e = self.janela, self.e
        larg = round(LARGURA * e)
        if not j.winfo_viewable():
            j.geometry(f"{larg}x{round(150 * e)}+{-2 * larg}+0")     # fora da tela até ter o tamanho certo
            j.deiconify()
        j.update_idletasks()
        linhas = self.caixa.count("1.0", "end-1c", "displaylines")
        linhas = (linhas[0] if isinstance(linhas, tuple) else linhas or 0) + 1
        self.caixa.config(height=min(LINHAS_MAX, linhas))
        j.update_idletasks()
        alt = j.winfo_reqheight()
        base = j.winfo_screenheight() - round((90 + ALTURA + 12) * e)      # logo acima da pílula
        j.geometry(f"{larg}x{alt}+{(j.winfo_screenwidth() - larg) // 2}+{base - alt}")
        j.update_idletasks()        # sem isto, duas chamadas seguidas mudam o tamanho e perdem a posição

    def _copiar(self):
        self.copiar(self.texto)
        self._botao_copiar.config(text="Copiado")

    def _inserir(self):
        texto = self.texto
        self.fechar()
        self.inserir(texto)

    def fechar(self):
        self.aberto = False
        self.janela.withdraw()
