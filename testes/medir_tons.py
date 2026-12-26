"""Mostra o que o tom.py mede em cada frase de testes/tons (e nos áudios de fala comuns)."""
import sys, time, wave
from pathlib import Path
RAIZ = Path(__file__).parents[1]; sys.path.insert(0, str(RAIZ)); sys.stdout.reconfigure(encoding="utf-8")
import numpy as np
import tom, voz

tr = voz.Transcritor(); tr.carregar(); print("Whisper em", tr.onde)
for arq in sorted((RAIZ / "testes" / "tons").glob("*.wav")) + [RAIZ / "testes" / "fala.wav", RAIZ / "testes" / "traducao.wav"]:
    with wave.open(str(arq)) as w: a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    t0 = time.perf_counter(); segs = list(tr._modelo.transcribe(a, language="pt", beam_size=5, vad_filter=True, condition_on_previous_text=False, word_timestamps=True)[0]); t1 = time.perf_counter()
    ts = tom.analisar(a, [tom.Palavra(p.start, p.end, p.word) for s in segs for p in s.words]); t2 = time.perf_counter()
    print(f"\n## {arq.stem}  (whisper {t1-t0:.2f}s, tom {t2-t1:.2f}s)\n   {tom.marcar(ts)}")
    if arq.parent.name == "tons": print("   " + " | ".join(f"{t.palavras[0].texto.strip()}..{t.palavras[-1].texto.strip()} p{t.pausa_antes:.2f} h{t.altura:.1f} v{t.volume:.0f} r{t.ritmo:.0f} A{t.aparte:.1f} E{t.enfase:.1f}" for t in ts))
    if arq.parent.name == "tons":
        espera = "" if arq.stem.endswith("neutro") or "simples" in arq.stem else ("enfase" if "enfase" in arq.stem else "aparte")
        achou = " ".join("aparte" if t.aparte else "enfase" for t in ts if t.aparte or t.enfase)
        erros = globals().setdefault("erros", []); erros += [arq.stem] if achou != espera else []
print("\nERROS:", erros or "nenhum")
