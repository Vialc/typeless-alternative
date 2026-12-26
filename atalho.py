"""Atalho global.

Toque curto na tecla: liga a gravação, e o toque seguinte encerra.
Segurar a tecla: grava enquanto ela estiver pressionada.
Com Shift: tradução. Com Espaço: pergunta. Esc durante a gravação: cancela.

No teclado ABNT2 o Alt direito é o AltGr. Por isso a tecla nunca é bloqueada, e se
outra tecla for apertada junto (AltGr+Q = "/") o gesto é ignorado. O Espaço é a exceção:
junto com a tecla de atalho ele é engolido, para não digitar nada nem apagar o texto selecionado.
"""
import ctypes
import threading
import time
from ctypes import wintypes

TECLAS = {
    "ALT_DIREITA": 0xA5, "CTRL_DIREITA": 0xA3, "PAUSE": 0x13, "SCROLL_LOCK": 0x91,
    **{f"F{n}": 0x6F + n for n in range(1, 25)},
}
VK_ESC, VK_ESPACO = 0x1B, 0x20
VK_SHIFTS = {0x10, 0xA0, 0xA1}
MODIFICADORAS = VK_SHIFTS | {0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5}
SEGURAR_S = 0.30   # a partir daqui, é "segurar para falar"

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_SYSKEYDOWN, WM_QUIT = 0x0100, 0x0104, 0x0012


class GestoTecla:
    """Transforma eventos de tecla em ações. Sem dependência do Windows, para ser testável."""

    def __init__(self, vk, iniciar, encerrar, cancelar, mudar=lambda modo: None, esc=lambda: False):
        """iniciar(modo) e mudar(modo) recebem "fala", "traducao" ou "pergunta"; esc() diz se usou a tecla."""
        self.vk = vk
        self.iniciar, self.encerrar, self.cancelar, self.mudar, self.esc = iniciar, encerrar, cancelar, mudar, esc
        self.gravando = False
        self._pressionada = False
        self._combinacao = False
        self._modo = "fala"
        self._shift = False
        self._engolindo_espaco = False
        self._iniciou_neste_toque = False
        self._timer = None
        self._trava = threading.RLock()

    def evento(self, vk: int, desce: bool) -> bool:
        """Devolve True quando a tecla deve ser engolida."""
        with self._trava:
            if vk in VK_SHIFTS:
                self._shift = desce
                if desce and self._pressionada:
                    self._escolher("traducao")
            if vk == VK_ESPACO and (self._engolindo_espaco or desce and self._pressionada and not self._combinacao):
                if desce and not self._engolindo_espaco:
                    self._escolher("pergunta")
                self._engolindo_espaco = desce       # até soltar, para a repetição do teclado não digitar espaços
                return True
            if vk == self.vk:
                self._desceu() if desce else self._subiu()
            elif desce and self._pressionada and vk not in MODIFICADORAS:
                self._combinacao = True
                self._parar_timer()
                if self._iniciou_neste_toque and self.gravando:
                    self.gravando = False
                    self.cancelar()
            elif desce and vk == VK_ESC and self.gravando:
                self.gravando = False
                self.cancelar()
                return True
            elif desce and vk == VK_ESC:
                return self.esc()
            return False

    def _escolher(self, modo):
        self._modo = modo
        if self.gravando and self._iniciou_neste_toque:     # já gravava por estar segurando a tecla
            self.mudar(modo)

    def _desceu(self):
        if self._pressionada:      # repetição automática do teclado
            return
        self._pressionada = True
        self._combinacao = False
        self._iniciou_neste_toque = False
        self._modo = "traducao" if self._shift else "fala"
        if not self.gravando:
            self._timer = threading.Timer(SEGURAR_S, self._segurou)
            self._timer.daemon = True
            self._timer.start()

    def _segurou(self):
        with self._trava:
            if self._pressionada and not self._combinacao and not self.gravando:
                self._comecar()

    def _comecar(self):
        self._iniciou_neste_toque = True
        self.gravando = True
        self.iniciar(self._modo)

    def _subiu(self):
        if not self._pressionada:
            return
        self._pressionada = False
        self._parar_timer()
        if self._combinacao:
            return
        if self.gravando:          # soltou após segurar, ou segundo toque
            self.gravando = False
            self.encerrar()
        else:                      # toque curto: grava até o próximo toque
            self._comecar()

    def _parar_timer(self):
        if self._timer:
            self._timer.cancel()
            self._timer = None

    def reiniciar(self):
        """Usado quando a gravação termina por outro motivo (limite de tempo, erro)."""
        with self._trava:
            self.gravando = False


class _KBDLL(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class GanchoTeclado(threading.Thread):
    def __init__(self, gesto: GestoTecla):
        super().__init__(daemon=True, name="gancho-teclado")
        self.gesto = gesto
        self.pronto = threading.Event()
        self.erro = None
        self._id = None

    def run(self):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        tipo = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, tipo, wintypes.HINSTANCE, wintypes.DWORD]
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        def ao_teclar(codigo, wparam, lparam):
            if codigo == 0:
                tecla = ctypes.cast(lparam, ctypes.POINTER(_KBDLL)).contents
                try:
                    if self.gesto.evento(tecla.vkCode, wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)):
                        return 1
                except Exception:   # um erro aqui não pode travar o teclado do usuário
                    pass
            return user32.CallNextHookEx(None, codigo, wparam, lparam)

        self._funcao = tipo(ao_teclar)   # referência viva: o Windows guarda só o ponteiro
        self._id = kernel32.GetCurrentThreadId()
        gancho = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._funcao, kernel32.GetModuleHandleW(None), 0)
        if not gancho:
            self.erro = f"SetWindowsHookEx falhou (código {ctypes.get_last_error()})"
        self.pronto.set()
        if not gancho:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user32.UnhookWindowsHookEx(gancho)

    def parar(self):
        if self._id:
            ctypes.windll.user32.PostThreadMessageW(self._id, WM_QUIT, 0, 0)
