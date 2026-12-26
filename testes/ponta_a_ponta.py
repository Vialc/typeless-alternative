"""Áudio de teste -> Whisper na GPU -> modelo de texto, com tempos."""
import sys, time, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
sys.stdout.reconfigure(encoding="utf-8")
import numpy as np
import configuracao
from provedores import criar
from texto import Editor
from voz import Transcritor

from ponta_a_ponta_audio import ler

cfg = configuracao.carregar(); tr = Transcritor(); ed = Editor(criar(cfg))
t = time.perf_counter(); tr.carregar(); print(f"Whisper em {tr.onde}, carregado em {time.perf_counter()-t:.1f}s")
for nome, destino in (("fala", None), ("traducao", "inglês")):
    audio = ler(nome)
    t = time.perf_counter(); ed.aquecer(destino); t0 = time.perf_counter()
    bruto, _ = tr.transcrever(audio, cfg["idioma_fala"]); t1 = time.perf_counter()
    final = ed.editar(bruto, destino); t2 = time.perf_counter()
    print(f"\n[{nome}] fala {len(audio)/16000:.1f}s | aquecer {t0-t:.1f}s | transcrever {t1-t0:.1f}s | texto {t2-t1:.1f}s\nbruto: {bruto}\nfinal: {final}")
print("\nsilêncio ->", repr(tr.transcrever(np.zeros(48000, np.float32), "pt")))
