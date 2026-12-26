"""Gravação do microfone e transcrição com o Whisper neste computador."""
import os
import sys
import threading
from pathlib import Path

import numpy as np
import sounddevice as sd

from tom import Palavra

TAXA = 16000
PASTA_MODELOS = Path.home() / ".typeless-alternative" / "modelos"


def microfones() -> dict:
    """Nome -> índice. Só a API de áudio padrão, porque cada aparelho se repete em todas as outras."""
    api = sd.query_hostapis(sd.default.hostapi)
    itens = [(i, sd.query_devices(i)) for i in api["devices"]]
    return {d["name"]: i for i, d in itens if d["max_input_channels"] > 0 and "Mapeador" not in d["name"]
            and "Mapper" not in d["name"]}


def _achar_microfone(nome):
    """Aceita parte do nome. Se o aparelho não estiver conectado, usa o padrão do Windows."""
    return next((i for n, i in microfones().items() if nome.lower() in n.lower()), None) if nome else None


class Gravador:
    def __init__(self, microfone=None):
        self.microfone = microfone
        self.dispositivo = None
        self.nivel = 0.0
        self._blocos = []
        self._fluxo = None

    def iniciar(self):
        self._blocos = []
        self.nivel = 0.0
        self.dispositivo = _achar_microfone(self.microfone)
        try:
            self._abrir(TAXA)
        except sd.PortAudioError:   # alguns microfones não aceitam 16 kHz direto
            self._abrir(int(sd.query_devices(self.dispositivo, "input")["default_samplerate"]))

    def _abrir(self, taxa):
        self._taxa = taxa
        self._fluxo = sd.InputStream(samplerate=taxa, channels=1, dtype="float32",
                                     device=self.dispositivo, callback=self._receber)
        self._fluxo.start()

    def _receber(self, dados, _quadros, _tempo, _status):
        self._blocos.append(dados[:, 0].copy())
        self.nivel = float(np.sqrt(np.mean(dados ** 2)))

    def parar(self) -> np.ndarray:
        fluxo, self._fluxo = self._fluxo, None
        if fluxo:
            fluxo.stop()
            fluxo.close()
        self.nivel = 0.0
        audio = np.concatenate(self._blocos) if self._blocos else np.zeros(0, np.float32)
        self._blocos = []
        if len(audio) and self._taxa != TAXA:
            n = int(len(audio) * TAXA / self._taxa)
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
        return audio


def _liberar_dlls_nvidia():
    base = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    for pasta in base.glob("*/bin"):
        os.add_dll_directory(str(pasta))
        os.environ["PATH"] = f"{pasta}{os.pathsep}{os.environ['PATH']}"


class Transcritor:
    def __init__(self, nome="large-v3-turbo"):
        self.nome = nome
        self._modelo = None
        self._trava = threading.Lock()
        self.onde = None

    def carregar(self, onde=None):
        """Com onde ("cuda" ou "cpu"), não tenta o outro se falhar."""
        with self._trava:
            if self._modelo is None:
                _liberar_dlls_nvidia()
                if onde:
                    self._usar(onde, "int8" if onde == "cpu" else "int8_float16")
                    return
                try:
                    self._usar("cuda", "int8_float16")
                except Exception:
                    self._usar("cpu", "int8")

    def _usar(self, onde, tipo):
        from faster_whisper import WhisperModel
        modelo = WhisperModel(str(PASTA_MODELOS / f"whisper-{self.nome}"), device=onde, compute_type=tipo, local_files_only=True)
        list(modelo.transcribe(np.zeros(TAXA, np.float32), language="pt")[0])   # falha já aqui se faltar DLL ou VRAM
        self._modelo, self.onde = modelo, onde

    def transcrever(self, audio: np.ndarray, idioma=None, vocabulario=()) -> tuple:
        """Devolve o texto e a lista de palavras com seus tempos."""
        self.carregar()
        with self._trava:
            try:
                return self._rodar(audio, idioma, vocabulario)
            except RuntimeError:            # ex.: VRAM ocupada pelo modelo de texto ou por um jogo
                if self.onde == "cpu":
                    raise
                self._modelo = None
                self._usar("cpu", "int8")
                return self._rodar(audio, idioma, vocabulario)

    def _rodar(self, audio, idioma, vocabulario):
        trechos, _ = self._modelo.transcribe(
            audio, language=idioma, beam_size=5, vad_filter=True, condition_on_previous_text=False,
            word_timestamps=True, hotwords=", ".join(vocabulario) or None)
        trechos = list(trechos)
        return (" ".join(t.text.strip() for t in trechos).strip(),
                [Palavra(p.start, p.end, p.word) for t in trechos for p in t.words or ()])
