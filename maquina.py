"""Verifica se este computador roda o Whisper, em duas etapas usadas pelo instalador.

  python maquina.py checar   olha as peças, sem baixar nada; imprime GPU, CPU, NAO, PRONTO-GPU ou PRONTO-CPU na última linha
  python maquina.py medir    baixa o modelo certo, cronometra uma frase de verdade e anota o resultado no config.json
"""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import configuracao

VRAM_MIN_MB = 3800          # placas "de 4 GB" informam um pouco menos
RAM_MIN_GB, NUCLEOS_MIN, DISCO_MIN_GB = 7, 4, 4      # "de 8 GB" idem
LIMITE_S = 8                # espera aceitável para uma frase de uns 10 s
REPOSITORIOS = {"large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "small": "Systran/faster-whisper-small"}
FRASE = ("Bom dia, tudo bem? A reunião de quarta-feira foi confirmada para as três da tarde, na sala doze. "
         "Por favor, leve o contrato assinado e a planilha com os custos do projeto.")


def placa_nvidia():
    """(nome, memória em MB) da maior placa NVIDIA, ou None."""
    try:
        saida = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        placas = [linha.rsplit(",", 1) for linha in saida.stdout.splitlines() if "," in linha]
        return max(((nome.strip(), int(mb)) for nome, mb in placas), key=lambda p: p[1], default=None)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _ram_gb():
    class Memoria(ctypes.Structure):
        _fields_ = [("tamanho", ctypes.c_ulong), ("uso", ctypes.c_ulong)] + [(f"v{i}", ctypes.c_ulonglong) for i in range(7)]
    m = Memoria(tamanho=ctypes.sizeof(Memoria))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.v0 / 2 ** 30


def faltas(ram=None, nucleos=None, avx2=None, disco=None):
    """O que impede o Whisper de rodar bem aqui, em frases curtas. Lista vazia = pode tentar."""
    ram = _ram_gb() if ram is None else ram
    nucleos = os.cpu_count() or 1 if nucleos is None else nucleos
    avx2 = bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40)) if avx2 is None else avx2
    disco = shutil.disk_usage(Path.home()).free / 2 ** 30 if disco is None else disco
    return [texto for falta, texto in (
        (ram < RAM_MIN_GB, f"{ram:.0f} GB de memória (o mínimo é 8 GB)"),
        (nucleos < NUCLEOS_MIN, f"processador com {nucleos} núcleos (o mínimo é {NUCLEOS_MIN})"),
        (not avx2, "processador antigo, sem AVX2"),
        (disco < DISCO_MIN_GB, f"{disco:.0f} GB livres no disco (o mínimo é {DISCO_MIN_GB} GB)")) if falta]


def checar():
    if modelo := configuracao.carregar()["whisper_local"]:
        print("  O Whisper já foi aprovado neste computador.")
        return "PRONTO-GPU" if "turbo" in modelo else "PRONTO-CPU"
    problemas, placa = faltas(), placa_nvidia()
    if problemas:
        print("  Não dá para rodar o Whisper aqui: " + "; ".join(problemas) + ".")
        return "NAO"
    if placa and placa[1] >= VRAM_MIN_MB:
        print(f"  Placa encontrada: {placa[0]}, {placa[1] / 1024:.0f} GB. O Whisper vai usar a placa.")
        return "GPU"
    print("  Sem placa NVIDIA com 4 GB ou mais: o Whisper vai usar o processador, num modelo menor.")
    return "CPU"


def _amostra():
    """Uma frase lida pela voz do Windows. None se não houver voz instalada."""
    arq = Path(tempfile.gettempdir()) / f"typeless-alternative-{os.getpid()}.wav"
    comando = ("Add-Type -AssemblyName System.Speech; $v = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
               "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono'); "
               "$v.SetOutputToWaveFile($env:AMOSTRA, $f); $v.Speak($env:FRASE); $v.Dispose()")
    try:
        import numpy as np
        subprocess.run(["powershell", "-NoProfile", "-Command", comando], timeout=60, check=True, capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW, env={**os.environ, "AMOSTRA": str(arq), "FRASE": FRASE})
        with wave.open(str(arq)) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        return audio if len(audio) > 16000 * 3 else None
    except (OSError, subprocess.SubprocessError, wave.Error, EOFError):
        return None
    finally:
        arq.unlink(missing_ok=True)


def _cronometrar(modelo, onde, audio):
    from voz import Transcritor
    t = Transcritor(modelo)
    t.carregar(onde)
    tempos = []
    for _ in range(2):          # a primeira vez inclui preparativos que não se repetem
        inicio = time.perf_counter()
        t.transcrever(audio, "pt")
        tempos.append(time.perf_counter() - inicio)
    if t.onde != onde:
        raise RuntimeError("a placa ficou sem memória")
    return min(tempos)


def medir(onde):
    """Instala e testa. Devolve o nome do modelo aprovado, ou None."""
    from huggingface_hub import snapshot_download

    from voz import PASTA_MODELOS
    audio = _amostra()
    for modelo, lugar in ([("large-v3-turbo", "cuda")] if onde == "GPU" else []) + [("small", "cpu")]:
        pasta = PASTA_MODELOS / f"whisper-{modelo}"
        if not (pasta / "model.bin").exists():
            print(f"  Baixando o Whisper {modelo} ({'1,6 GB' if 'turbo' in modelo else '0,5 GB'})...", flush=True)
            snapshot_download(REPOSITORIOS[modelo], local_dir=pasta)
        if audio is None:
            print("  Não há voz do Windows para o teste de velocidade: aprovado só pelas peças.")
            return modelo
        try:
            segundos = _cronometrar(modelo, lugar, audio)
        except Exception as e:      # DLL ou driver da placa: vale tentar no processador
            print(f"  O teste em {lugar} falhou: {str(e)[:200]}")
            continue
        print(f"  Teste: {len(audio) / 16000:.0f} s de fala viraram texto em {segundos:.1f} s ({modelo}, {lugar}).")
        if segundos <= LIMITE_S:
            return modelo
        print(f"  Lento demais para usar no dia a dia (o limite é {LIMITE_S} s).")
    return None


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == ["checar"]:
        print(checar())
        return 0
    modelo = medir(sys.argv[2])
    cfg = configuracao.carregar()
    cfg["whisper_local"] = modelo
    if modelo and not cfg["transcricao"]:
        cfg["transcricao"] = "local"
    configuracao.salvar(cfg)
    print("  Whisper aprovado neste computador." if modelo else "  Este computador não roda o Whisper bem.")
    return 0 if modelo else 3


if __name__ == "__main__":
    sys.exit(main())
