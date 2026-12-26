"""Confere, no App real, que os pedidos periódicos acontecem com a opção ligada e param com ela desligada."""
import json, os, sys, tempfile, threading, time
from pathlib import Path
RAIZ = Path(__file__).parents[1]; sys.path.insert(0, str(RAIZ))
from configuracao import PADRAO
cfg = dict(PADRAO); cfg["tecla"] = "F13"
cfg |= {"transcricao": "local", "whisper_local": "large-v3-turbo", "texto": "local"}
arq = Path(tempfile.mkdtemp()) / "config.json"; arq.write_text(json.dumps(cfg), encoding="utf-8")
os.environ["TYPELESS_ALTERNATIVE_CONFIG"] = str(arq); import configuracao; configuracao.ARQUIVO = arq
import app as modulo
modulo.INTERVALO_MANTER_S = .5
a = modulo.App(); n = []; a.editor.aquecer = lambda *_: n.append(1)
item = next(i for i in a.bandeja.menu.items if i.text == "Manter o modelo carregado")
def roteiro():
    a.gancho.pronto.wait(); time.sleep(2); ligado = len(n)
    item(a.bandeja); time.sleep(.3); base = len(n); time.sleep(1.5); desligado = len(n) - base
    salvo = json.loads(arq.read_text(encoding="utf-8"))["manter_llm_carregado"]
    item(a.bandeja); time.sleep(.2); religado = len(n) - base - desligado
    ok = ligado >= 3 and desligado == 0 and religado >= 1 and salvo is False
    print("OK" if ok else "FALHOU", dict(ligado=ligado, desligado=desligado, religado=religado, salvo=salvo), flush=True)
    a.interface.put(a.sair)
threading.Thread(target=roteiro, daemon=True).start()
threading.Timer(50, lambda: os._exit(9)).start()
a.executar(); os._exit(0)
