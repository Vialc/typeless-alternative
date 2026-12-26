"""Lê os áudios de teste."""
import wave
from pathlib import Path
import numpy as np


def ler(nome):
    with wave.open(str(Path(__file__).parent / f"{nome}.wav")) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
