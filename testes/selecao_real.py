"""Lê a seleção num navegador (Edge) e confere que, num terminal sem seleção, o programa em execução não é interrompido."""
import ctypes, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1])); sys.stdout.reconfigure(encoding="utf-8")
import colar
u = colar.user32; dir_ = Path(tempfile.mkdtemp())

def achar(titulo, prazo=12):
    alvo = []; tipo = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def ver(h, _):
        b = ctypes.create_unicode_buffer(200); u.GetWindowTextW(ctypes.c_void_p(h), b, 200)
        if titulo in b.value and u.IsWindowVisible(ctypes.c_void_p(h)): alvo.append(h)
        return True
    fim = time.time() + prazo
    while not alvo and time.time() < fim: u.EnumWindows(tipo(ver), None); time.sleep(.2)
    return alvo[0] if alvo else None

def testar(nome, titulo):
    h = achar(titulo); time.sleep(1.5)
    if h:
        colar.teclar((0x12, 1), (0x12, 0)); u.SetForegroundWindow(ctypes.c_void_p(h)); time.sleep(.5)     # o Alt libera a troca de foco
    if not h or u.GetForegroundWindow() != h: return print(nome, "NÃO TESTADO: a janela não ficou em foco")
    antes = colar.guardar(); t = time.time(); s = colar.ler_selecao()
    print(f"{nome}: {s!r} em {time.time() - t:.2f}s | área de transferência igual: {dict(colar.guardar()) == dict(antes)}")

pag = dir_ / "p.html"
pag.write_text("<meta charset=utf-8><title>TA-TESTE-NAV</title><textarea id=t rows=4 cols=50>Seleção no navegador, ação!\nlinha 2</textarea><script>t.focus();t.select();onfocus=()=>{t.focus();t.select()}</script>", encoding="utf-8")
edge = next((p for p in (Path(r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"), Path(r"C:/Program Files/Microsoft/Edge/Application/msedge.exe")) if p.exists()), None)
if edge:
    nav = subprocess.Popen([str(edge), f"--app={pag.as_uri()}", f"--user-data-dir={dir_ / 'perfil'}", "--no-first-run", "--window-size=600,300"])
    testar("navegador", "TA-TESTE-NAV"); subprocess.run(["taskkill", "/PID", str(nav.pid), "/T", "/F"], capture_output=True)
laco = dir_ / "laco.py"; laco.write_text("import ctypes,time\nctypes.windll.kernel32.SetConsoleTitleW('TA-TESTE-TERM')\nfor _ in range(200): time.sleep(.1)\n")
term = subprocess.Popen([sys.executable, str(laco)], creationflags=subprocess.CREATE_NEW_CONSOLE)
testar("terminal sem seleção", "TA-TESTE-TERM"); time.sleep(.5)
print("programa no terminal continua rodando:", term.poll() is None); term.kill()
