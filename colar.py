"""Cola texto no programa em foco e devolve o conteúdo anterior da área de transferência."""
import ctypes
import threading
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

for _f, _args, _ret in [
    (kernel32.GlobalAlloc, [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL),
    (kernel32.GlobalLock, [wintypes.HGLOBAL], ctypes.c_void_p),
    (kernel32.GlobalUnlock, [wintypes.HGLOBAL], wintypes.BOOL),
    (kernel32.GlobalSize, [wintypes.HGLOBAL], ctypes.c_size_t),
    (kernel32.GlobalFree, [wintypes.HGLOBAL], wintypes.HGLOBAL),
    (user32.OpenClipboard, [wintypes.HWND], wintypes.BOOL),
    (user32.GetClipboardData, [wintypes.UINT], wintypes.HANDLE),
    (user32.SetClipboardData, [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE),
    (user32.EnumClipboardFormats, [wintypes.UINT], wintypes.UINT),
    (user32.GetForegroundWindow, [], wintypes.HWND),
]:
    _f.argtypes, _f.restype = _args, _ret

CF_UNICODETEXT = 13
VK_CONTROL, VK_INSERT = 0x11, 0x2D
_uso = threading.Lock()      # colar e ler a seleção mexem na mesma área de transferência
# formatos cujo identificador não é um bloco de memória (bitmap, metarquivo, paleta...).
# Imagens continuam preservadas pelo CF_DIB, que o Windows oferece junto.
SEM_MEMORIA = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}


class _Area:
    def __enter__(self):
        for _ in range(40):
            if user32.OpenClipboard(None):
                return self
            time.sleep(0.025)
        raise OSError("a área de transferência está em uso por outro programa")

    def __exit__(self, *_):
        user32.CloseClipboard()


def _gravar(formato, dados: bytes):
    bloco = kernel32.GlobalAlloc(0x0002, max(len(dados), 1))
    destino = kernel32.GlobalLock(bloco)
    ctypes.memmove(destino, dados, len(dados))
    kernel32.GlobalUnlock(bloco)
    if not user32.SetClipboardData(formato, bloco):
        kernel32.GlobalFree(bloco)


def guardar() -> list:
    itens, formato = [], 0
    with _Area():
        while formato := user32.EnumClipboardFormats(formato):
            if formato in SEM_MEMORIA or 0x200 <= formato <= 0x3FF:
                continue
            bloco = user32.GetClipboardData(formato)
            origem = kernel32.GlobalLock(bloco) if bloco else None
            if origem:
                itens.append((formato, ctypes.string_at(origem, kernel32.GlobalSize(bloco))))
                kernel32.GlobalUnlock(bloco)
    return itens


def restaurar(itens: list):
    with _Area():
        user32.EmptyClipboard()
        for formato, dados in itens:
            _gravar(formato, dados)


def copiar(texto: str):
    with _Area():
        user32.EmptyClipboard()
        _gravar(CF_UNICODETEXT, (texto.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le"))


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("_tamanho", ctypes.c_byte * 32)]
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def teclar(*eventos):
    """Cada evento é (vk, desce)."""
    lista = (_INPUT * len(eventos))()
    for item, (vk, desce) in zip(lista, eventos):
        item.type = 1
        item.u.ki = _KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0),
                                (0 if desce else 0x0002) | (0x0001 if vk in (0xA3, 0xA5, VK_INSERT) else 0), 0, 0)
    if user32.SendInput(len(lista), lista, ctypes.sizeof(_INPUT)) != len(lista):
        raise OSError("o Windows bloqueou a colagem (o programa em foco roda como administrador?)")


def _esperar_soltar_modificadoras(prazo=3.0):
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
            return
        time.sleep(0.02)


def janela_em_foco():
    return user32.GetForegroundWindow()


def ler_selecao(prazo_teclas=3.0) -> str:
    """Texto selecionado no programa em foco, ou "" se não houver.

    Usa Ctrl+Insert, e não Ctrl+C: num terminal sem seleção, o Ctrl+C interromperia o programa que está rodando.
    """
    _esperar_soltar_modificadoras(prazo_teclas)
    with _uso:
        anterior = guardar()
        versao = user32.GetClipboardSequenceNumber()
        teclar((VK_CONTROL, True), (VK_INSERT, True), (VK_INSERT, False), (VK_CONTROL, False))
        fim = time.monotonic() + 0.4
        while user32.GetClipboardSequenceNumber() == versao:
            if time.monotonic() > fim:
                return ""
            time.sleep(0.02)
        time.sleep(0.05)         # alguns programas gravam um formato de cada vez
        copiado = guardar()
        restaurar(anterior)
    # sem seleção, o VS Code copia a linha inteira do cursor e avisa isso num formato próprio
    if any('"isFromEmptySelection":true'.encode("utf-16-le") in d for _, d in copiado):
        return ""
    return dict(copiado).get(CF_UNICODETEXT, b"").decode("utf-16-le", "ignore").split("\0")[0].replace("\r\n", "\n")


def colar(texto: str):
    _esperar_soltar_modificadoras()
    with _uso:
        _colar(texto)


def _colar(texto):
    anterior = guardar()
    copiar(texto)
    versao = user32.GetClipboardSequenceNumber()
    time.sleep(0.05)
    teclar((VK_CONTROL, True), (0x56, True), (0x56, False), (VK_CONTROL, False))
    time.sleep(0.6)      # o programa de destino lê a área de transferência depois do Ctrl+V
    if user32.GetClipboardSequenceNumber() == versao:   # não sobrescreve algo copiado nesse meio-tempo
        restaurar(anterior)
