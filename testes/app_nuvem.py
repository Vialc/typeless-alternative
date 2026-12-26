"""Sobe o App real, sem nada configurado, e usa provedores de mentira. Não precisa de Whisper, placa nem chave."""
import ctypes, json, logging, os, sys, tempfile, threading, time, tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1])); sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
import configuracao; configuracao.ARQUIVO = Path(tempfile.mkdtemp()) / "config.json"
configuracao.ARQUIVO.write_text('{"tecla": "F13"}', encoding="utf-8")
import numpy as np
import app as modulo, colar, nuvem, provedores
logging.basicConfig(level=logging.INFO, format="   log: %(message)s", stream=sys.stdout)
estado = {"voz": 200, "texto": 200}

class Falso(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"])); tipo = "voz" if self.path == "/voz" else "texto"
        r = json.dumps({"text": "é a reunião foi pra terça", "words": []}).encode() if tipo == "voz" else b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in (
            {"type": "response.output_text.delta", "delta": "A reunião foi para terça."}, {"type": "response.completed", "response": {}}))
        self.send_response(estado[tipo]); self.send_header("Content-Length", str(len(r))); self.end_headers(); self.wfile.write(r)
web = ThreadingHTTPServer(("127.0.0.1", 0), Falso); threading.Thread(target=web.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{web.server_port}"; provedores.OpenAI.URL = url; pedir = provedores.pedir
nuvem.pedir = lambda _, *a, **k: pedir(url + "/voz", *a, **k)

class MicFalso:
    nivel = .03
    def iniciar(self): pass
    def parar(self): return np.random.default_rng(0).normal(0, .05, 32000).astype(np.float32)
a = modulo.App(); a.gravador = MicFalso(); saida = []; copiado = []
colar.colar = saida.append; colar.copiar = copiado.append

def na_interface(f):
    r = []; pronto = threading.Event(); a.interface.put(lambda: (r.append(f()), pronto.set())); pronto.wait(10); return r[0]
def esperar(cond, s=10):
    fim = time.time() + s
    while time.time() < fim and not cond(): time.sleep(.03)
    return bool(cond())
def falar():
    for _ in range(2): colar.teclar((modulo.TECLAS["F13"], 1), (modulo.TECLAS["F13"], 0)); time.sleep(.7)
def conferir(nome, ok): print(("ok    " if ok else "FALHA ") + nome, flush=True); falhas.append(nome) if not ok else None
falhas = []

def roteiro():
    try:
        conferir("sem provedores, abre a janela", esperar(lambda: a.provedores and a.provedores.aberta)); conferir("e o atalho ainda não liga", not a.ligado)
        j = a.provedores
        def preencher():
            j.transcricao.escolha.set("groq"); j.transcricao.montar(); j.transcricao.chave.insert(0, "x"); j.texto.escolha.set("openai"); j.texto.montar(); j.texto.chave.insert(0, "y"); j.salvar()
        na_interface(preencher)
        conferir("testa, salva e liga sozinho", esperar(lambda: a.ligado and not j.aberta and a.gancho.pronto.is_set())); time.sleep(.5)
        falar(); conferir("ditado colado", esperar(lambda: saida == ["A reunião foi para terça."]))
        estado["voz"] = 500; falar(); conferir("queda da transcrição avisa: " + a.indicador.rotulo, esperar(lambda: "gravação guardada" in a.indicador.rotulo) and len(saida) == 1)
        estado["voz"] = 200; a._tentar_de_novo(); conferir("nova tentativa copia", esperar(lambda: copiado == ["A reunião foi para terça."]) and len(saida) == 1 and a.pendente is None)
        estado["texto"] = 401; falar(); conferir("queda do texto cola sem formatar", esperar(lambda: saida[1:] == ["é a reunião foi pra terça"])); time.sleep(.2); conferir("e avisa: " + a.indicador.rotulo, "Chave recusada" in a.indicador.rotulo)
        estado["texto"] = 200; na_interface(a.abrir_provedores); k = a.provedores; na_interface(k.salvar)
        conferir("trocar de provedor não duplica o atalho", esperar(lambda: not k.aberta)); time.sleep(.8); n = len(saida); falar(); time.sleep(1); conferir("um ditado, uma colagem", len(saida) == n + 1)
    finally: a.interface.put(a.sair)
threading.Thread(target=roteiro, daemon=True).start(); threading.Timer(70, lambda: os._exit(9)).start()
a.executar(); print("encerrou limpo;", "falhas: " + "; ".join(falhas) if falhas else "tudo certo"); os._exit(bool(falhas))
