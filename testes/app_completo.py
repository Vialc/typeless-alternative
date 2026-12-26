"""Sobe o App real (atalho F13, ou o passado como argumento, ex.: ALT_DIREITA) e áudio de teste no lugar do microfone; confere o que foi colado."""
import json, os, sys, tempfile, threading, time, tkinter as tk
from pathlib import Path
RAIZ = Path(__file__).parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "testes")]
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
from configuracao import PADRAO
cfg = dict(PADRAO); cfg["tecla"] = sys.argv[1] if len(sys.argv) > 1 else "F13"
cfg |= {"transcricao": "local", "whisper_local": "large-v3-turbo", "texto": "local"}
arq = Path(tempfile.mkdtemp()) / "config.json"; arq.write_text(json.dumps(cfg), encoding="utf-8")
os.environ["TYPELESS_ALTERNATIVE_CONFIG"] = str(arq); import configuracao; configuracao.ARQUIVO = arq
import ctypes, logging
ctypes.windll.shcore.SetProcessDpiAwareness(1)      # como no app
from PIL import ImageGrab
import app as modulo, colar
from ponta_a_ponta_audio import ler
logging.basicConfig(level=logging.INFO, format="   log: %(message)s", stream=sys.stdout)
logging.getLogger("faster_whisper").setLevel(logging.WARNING)

class MicFalso:
    nivel, nome = .03, "fala"
    def iniciar(self): pass
    def parar(self): return ler(MicFalso.nome)

a = modulo.App(); a.gravador = MicFalso()
raiz = a.raiz; jan = tk.Toplevel(raiz); jan.geometry("620x200+80+80"); jan.attributes("-topmost", True)
caixa = tk.Text(jan); caixa.pack()
u = ctypes.windll.user32; u.GetForegroundWindow.restype = u.GetAncestor.restype = ctypes.c_void_p
minha = lambda: u.GetForegroundWindow() == u.GetAncestor(ctypes.c_void_p(jan.winfo_id()), 2)
original = colar.colar
def protegido(texto):      # nunca cola em outra janela durante o teste
    if minha(): original(texto)
    else: print("   (janela de teste sem foco; colaria:", texto, ")")
colar.colar = protegido
TECLA = modulo.TECLAS[cfg["tecla"]]

def cenario(nome, audio, shift=False, espera=25, pergunta=False, texto="", foto=None):
    MicFalso.nome = audio
    raiz.after(0, lambda: (caixa.delete("1.0", "end"), caixa.insert("1.0", texto), caixa.tag_add("sel", "1.0", "end-1c"), jan.focus_force(), caixa.focus_force())); time.sleep(.4)
    toque = [(TECLA, 1), (TECLA, 0)]
    if TECLA == 0xA5: toque = [(0xA2, 1), (0xA5, 1), (0xA2, 0), (0xA5, 0)]      # AltGr do ABNT2 manda Ctrl junto
    if pergunta: toque = [*toque[:len(toque) // 2], (0x20, 1), (0x20, 0), *toque[len(toque) // 2:]]
    colar.teclar(*([(0xA0, 1)] + toque + [(0xA0, 0)] if shift else toque)); time.sleep(1.2)
    t = time.time(); colar.teclar(*toque); a.ultimo_texto = ""
    while time.time() - t < espera and not a.ultimo_texto and a.indicador.modo != "erro": time.sleep(.05)
    dt = time.time() - t; time.sleep(.9); q = []; raiz.after(0, lambda: q.append(caixa.get("1.0", "end-1c"))); time.sleep(.2)
    print(f"\n[{nome}] {dt:.1f}s | indicador: {a.indicador.rotulo!r}\ncolado: {q[0] if q else None}")
    if pergunta:
        print(f"janela aberta: {a.painel.aberto} | foco continua no texto: {minha()} | resposta: {a.painel.texto!r}")
        if foto and a.painel.aberto:
            j = a.painel.janela; x, y = j.winfo_rootx(), j.winfo_rooty(); ImageGrab.grab((x, y, x + j.winfo_width(), y + j.winfo_height())).save(foto)
            colar.teclar((0x1B, 1), (0x1B, 0)); time.sleep(.3); print("Esc fechou:", not a.painel.aberto and not j.winfo_viewable())

def roteiro():
    try:
        while not a.gancho.pronto.is_set(): time.sleep(.1)
        time.sleep(.5)
        cenario("aparte", "tons/Daniel-trecho-tom")
        cenario("pergunta", "pergunta", pergunta=True, foto=os.environ.get("FOTO"))
        cenario("pedido sobre a seleção", "pergunta_edicao", pergunta=True, texto="Oi João, a reunião de quinta foi cancelada, tá? A gente remarca.")
        if "rapido" in sys.argv: return
        cenario("fala", "fala"); cenario("tradução", "traducao", shift=True)
        a.editor.provedor.servidor = "http://127.0.0.1:9/v1"
        cenario("modelo fora, fala", "fala"); cenario("modelo fora, tradução", "traducao", shift=True)
        cenario("modelo fora, pergunta", "pergunta", pergunta=True)
    finally: a.interface.put(a.sair)
threading.Thread(target=roteiro, daemon=True).start()
threading.Timer(80, lambda: os._exit(9)).start()
a.executar(); print("\nencerrou limpo"); os._exit(0)
