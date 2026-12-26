"""Verifica gancho do teclado (com F13, que ninguém usa), colagem, área de transferência, microfone e indicador."""
import ctypes, sys, time, threading, tkinter as tk
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
sys.stdout.reconfigure(encoding="utf-8")
import colar
from atalho import GanchoTeclado, GestoTecla, TECLAS
from indicador import Indicador
from voz import Gravador
from PIL import ImageGrab
import sounddevice as sd

user32 = ctypes.windll.user32
ctypes.windll.shcore.SetProcessDpiAwareness(1)      # como no app
user32.GetForegroundWindow.restype = ctypes.c_void_p
F13 = TECLAS["F13"]

r = []
g = GanchoTeclado(GestoTecla(F13, lambda t: r.append("trad" if t else "dita"), lambda: r.append("fim"), lambda: r.append("cancela")))
g.start(); g.pronto.wait(); print("gancho:", g.erro or "instalado")
for evs in ([(F13, 1), (F13, 0)], [(F13, 1), (F13, 0)], [(0xA0, 1), (F13, 1), (F13, 0), (0xA0, 0)], [(F13, 1), (F13, 0)]):
    colar.teclar(*evs); time.sleep(.15)
g.parar(); print("gestos:", r, "OK" if r == ["dita", "fim", "trad", "fim"] else "FALHOU")

grav = Gravador(); grav.iniciar(); time.sleep(1); nivel = grav.nivel; a = grav.parar()
print("microfone:", sd.query_devices(kind="input")["name"], f"| {len(a)/16000:.2f}s | nível {nivel:.5f}")

raiz = tk.Tk(); raiz.title("teste do Typeless Alternative"); raiz.geometry("520x200+80+80"); raiz.attributes("-topmost", True)
caixa = tk.Text(raiz); caixa.pack(); raiz.update()
ind = Indicador(raiz, lambda: .03)
raiz.focus_force(); caixa.focus_force(); raiz.update()
user32.GetAncestor.restype = ctypes.c_void_p
minha = user32.GetAncestor(ctypes.c_void_p(raiz.winfo_id()), 2)
TEXTO = "Olá, ação!\n• item um\n• item dois\n日本語 — ok 🙂"
estado = {}
def girar(s):
    fim = time.time() + s
    while time.time() < fim: raiz.update(); time.sleep(.01)
girar(.4)
import math
from PIL import Image
j, fotos = ind.janela, []
ind.nivel = lambda: abs(math.sin(time.time() * 6)) * .06
for modo, rotulo in (("fala", "Ouvindo"), ("traducao", "→ português do Brasil"), ("processando", "Formatando"), ("ok", "Pronto"),
                     ("erro", "Modelo fora do ar: colei sem formatar")):
    ind.mostrar(modo, rotulo); girar(1.3)
    x, y = j.winfo_rootx(), j.winfo_rooty()
    fotos.append(ImageGrab.grab((x, y, x + j.winfo_width(), y + j.winfo_height())))
print("escala da tela:", ind.e, "| pílula:", fotos[0].size)
folha = Image.new("RGB", (fotos[0].width, sum(f.height + 6 for f in fotos)), "white")
for i, f in enumerate(fotos): folha.paste(f, (0, i * (f.height + 6)))
folha.save(sys.argv[1])
print("foco continua na caixa com o indicador aberto:", user32.GetForegroundWindow() == minha)
if user32.GetForegroundWindow() == minha:
    antes = colar.guardar()
    t = threading.Thread(target=colar.colar, args=(TEXTO,)); t.start()
    while t.is_alive(): raiz.update(); time.sleep(.01)
    girar(.2)
    obtido = caixa.get("1.0", "end-1c")
    print("colagem:", "OK" if obtido == TEXTO else f"DIFERENTE {obtido!r}")
    print("área de transferência restaurada:", dict(colar.guardar()) == dict(antes), f"({len(antes)} formatos)")
else:
    print("colagem: NÃO TESTADA (a janela de teste não recebeu o foco)")
raiz.destroy()
