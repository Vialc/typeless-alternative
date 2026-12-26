"""Refaz docs/tela.png: a janela de resposta e a pílula, sobre um fundo liso."""
import ctypes, sys, time, tkinter as tk
from pathlib import Path
RAIZ = Path(__file__).parents[1]; sys.path.insert(0, str(RAIZ))
ctypes.windll.shcore.SetProcessDpiAwareness(1)
from PIL import ImageGrab
from indicador import Indicador
from painel import Painel
raiz = tk.Tk(); raiz.withdraw()
fundo = tk.Toplevel(raiz, bg="#dfe3ea"); fundo.overrideredirect(True); fundo.attributes("-topmost", True)
fundo.geometry(f"{raiz.winfo_screenwidth()}x{raiz.winfo_screenheight()}+0+0"); raiz.update()
p, i = Painel(raiz, None, None), Indicador(raiz, lambda: .03 + .03 * (time.time() * 7 % 1))
p.abrir("Qual é a diferença entre juros simples e compostos?")
p.escrever("Os juros simples incidem sempre sobre o valor inicial. Os compostos incidem sobre o valor inicial mais os juros já acumulados, por isso crescem cada vez mais rápido.")
i.mostrar("pergunta", "Pergunte ou peça"); p.janela.lift(); i.janela.lift()
fim = time.time() + 1.5
while time.time() < fim: raiz.update(); time.sleep(.01)
j, k, m = p.janela, i.janela, 24
ImageGrab.grab((j.winfo_rootx() - m, j.winfo_rooty() - m, j.winfo_rootx() + j.winfo_width() + m, k.winfo_rooty() + k.winfo_height() + m)).save(RAIZ / "docs" / "tela.png")
