"""Mostra a janela de resposta curta e longa, aciona rolagem e botões, e salva uma foto (argumento: arquivo .png)."""
import ctypes, sys, time, tkinter as tk
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1])); sys.stdout.reconfigure(encoding="utf-8")
ctypes.windll.shcore.SetProcessDpiAwareness(1)
from PIL import Image, ImageGrab
from painel import Painel
u = ctypes.windll.user32; u.GetForegroundWindow.restype = ctypes.c_void_p
raiz = tk.Tk(); raiz.withdraw(); acoes = []
p = Painel(raiz, lambda t: acoes.append(("copiar", t[:8])), lambda t: acoes.append(("inserir", t[:8])))
antes, fotos = u.GetForegroundWindow(), []
def girar(s):
    fim = time.time() + s
    while time.time() < fim: raiz.update(); time.sleep(.01)
def foto():
    girar(.4); j = p.janela; x, y = j.winfo_rootx(), j.winfo_rooty(); fotos.append(ImageGrab.grab((x, y, x + j.winfo_width(), y + j.winfo_height())))
p.abrir("Qual é a capital da Austrália, e quantas pessoas moram lá?"); p.escrever("A capital da Austrália é Camberra. A cidade tem cerca de 470 mil habitantes."); foto()
p.abrir("Me explica a diferença entre juros simples e compostos?")
longo = "\n".join(f"{i}. Os juros simples incidem só sobre o valor inicial; os compostos, sobre o total acumulado até ali." for i in range(1, 16))
for n in range(0, len(longo), 90): p.escrever(longo[:n]); raiz.update()
p.escrever(longo); foto()
p.caixa.event_generate("<MouseWheel>", delta=-360); girar(.1); print("rolou:", p.caixa.yview()[0] > 0)
print("foco mantido:", u.GetForegroundWindow() == antes)
bs = [b for q in p.janela.winfo_children() if isinstance(q, tk.Frame) for b in q.winfo_children()]
bs[0].event_generate("<Button-1>"); foto(); bs[1].event_generate("<Button-1>"); girar(.1)
print("botões:", acoes, "| fechou:", not p.janela.winfo_viewable())
folha = Image.new("RGB", (max(f.width for f in fotos), sum(f.height + 10 for f in fotos[:2])), "white"); y = 0
for f in fotos[:2]: folha.paste(f, (0, y)); y += f.height + 10
folha.save(sys.argv[1])
