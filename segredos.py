"""Guarda as chaves de API e os logins cifrados pelo Windows (DPAPI): só o mesmo usuário, neste PC, consegue abrir."""
import ctypes
import json
import os
import threading
from ctypes import wintypes

import configuracao

_trava = threading.RLock()


class _Bloco(ctypes.Structure):
    _fields_ = [("tamanho", wintypes.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]


_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
for _f in (_crypt32.CryptProtectData, _crypt32.CryptUnprotectData):
    _f.argtypes = [ctypes.POINTER(_Bloco), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   wintypes.DWORD, ctypes.POINTER(_Bloco)]
    _f.restype = wintypes.BOOL


def _dpapi(funcao, dados: bytes) -> bytes:
    entrada = _Bloco(len(dados), ctypes.cast(ctypes.create_string_buffer(dados, len(dados)), ctypes.POINTER(ctypes.c_char)))
    saida = _Bloco()
    if not funcao(ctypes.byref(entrada), None, None, None, None, 1, ctypes.byref(saida)):      # 1 = nunca abre janela
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        _kernel32.LocalFree(saida.dados)


def _arquivo():
    return configuracao.ARQUIVO.with_name("chaves.dat")


def _tudo() -> dict:
    try:
        return json.loads(_dpapi(_crypt32.CryptUnprotectData, _arquivo().read_bytes()))
    except (OSError, ValueError):       # não existe, ou veio de outro PC ou usuário: é preciso cadastrar de novo
        return {}


def ler(nome):
    with _trava:
        return _tudo().get(nome)


def gravar(nome, valor) -> None:
    """valor None apaga."""
    with _trava:
        itens = _tudo()
        itens.pop(nome, None)
        if valor is not None:
            itens[nome] = valor
        novo = _arquivo().with_suffix(".tmp")
        novo.write_bytes(_dpapi(_crypt32.CryptProtectData, json.dumps(itens).encode()))
        os.replace(novo, _arquivo())
