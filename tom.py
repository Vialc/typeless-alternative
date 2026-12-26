"""Percebe o tom da fala: pausas, trechos ditos "para dentro" (apartes) e trechos enfatizados.

O Whisper devolve só as palavras. Aqui a altura (Hz), o volume (dB) e a velocidade de cada trecho são comparados
com os trechos vizinhos da mesma gravação, então o resultado não depende da voz nem do microfone.
As marcas são pistas: quem decide a pontuação é o modelo de texto, juntando o tom com o sentido da frase.
"""
from dataclasses import dataclass

import numpy as np

TAXA, PASSO, JANELA = 16000, 160, 1024     # um quadro a cada 10 ms
PAUSA_CORTE_S, PAUSA_MARCA_S = 0.16, 0.45
LIMIAR_APARTE, LIMIAR_FIM, LIMIAR_ENFASE = 1.0, 1.7, 1.5     # no fim da fala a voz já cai sozinha
APARTE_CLARO = 2.0           # daqui para cima, já vai entre parênteses; abaixo, o modelo de texto decide pelo sentido
PONTUACAO = tuple(",;:.?!…")


@dataclass
class Palavra:
    inicio: float
    fim: float
    texto: str


@dataclass
class Trecho:
    palavras: list
    pausa_antes: float
    altura: float = np.nan      # semitons
    volume: float = np.nan      # dB
    ritmo: float = np.nan       # letras por segundo
    aparte: float = 0.0          # 0 = não marcado
    enfase: float = 0.0


def _quadros(audio):
    """Volume (dB) e altura (semitons; NaN onde não há voz) a cada 10 ms."""
    n = max(1, 1 + (len(audio) - JANELA) // PASSO)
    audio = np.pad(audio, (0, max(0, JANELA + (n - 1) * PASSO - len(audio))))
    q = np.lib.stride_tricks.sliding_window_view(audio, JANELA)[::PASSO][:n]
    volume, altura = np.zeros(n), np.full(n, np.nan)
    hann = np.hanning(JANELA)
    ac_janela = np.fft.irfft(np.abs(np.fft.rfft(hann, 2048)) ** 2)
    menor, maior = TAXA // 400, TAXA // 70
    for i in range(0, n, 2000):                 # em blocos, para não pesar em gravações longas
        b = q[i:i + 2000]
        volume[i:i + 2000] = 10 * np.log10(np.mean(b[:, 256:768] ** 2, axis=1) + 1e-10)
        ac = np.fft.irfft(np.abs(np.fft.rfft((b - b.mean(1, keepdims=True)) * hann, 2048)) ** 2)[:, :maior + 1]
        ac = ac / (ac[:, :1] + 1e-9) / (ac_janela[:maior + 1] / ac_janela[0])
        faixa = ac[:, menor:]
        pico = faixa.max(1)
        # o primeiro pico quase tão alto quanto o maior evita cair uma oitava
        atraso = menor + np.argmax(faixa >= 0.92 * pico[:, None], axis=1)
        altura[i:i + 2000] = np.where(pico > 0.55, 12 * np.log2(TAXA / atraso / 100), np.nan)
    return volume, altura


def _maior_silencio(mudo, de, ate):
    """Maior sequência de quadros mudos em [de, ate): (duração em s, início, fim)."""
    melhor, inicio = (0, de, de), None
    for i in range(de, ate + 1):
        if i < ate and mudo[i]:
            inicio = i if inicio is None else inicio
        elif inicio is not None:
            melhor = max(melhor, (i - inicio, inicio, i))
            inicio = None
    return melhor[0] * PASSO / TAXA, melhor[1], melhor[2]


def analisar(audio, palavras) -> list:
    """Divide a fala em trechos nas pausas e na pontuação do Whisper, e mede o quanto cada um destoa dos vizinhos."""
    if not palavras:
        return []
    volume, altura = _quadros(audio)
    piso, fala = np.percentile(volume, 8), np.percentile(volume, 90)
    mudo = volume < piso + 0.35 * (fala - piso)
    quadro = lambda s: int(np.clip(s * TAXA / PASSO, 0, len(volume) - 1))
    trechos, limites = [Trecho([palavras[0]], 0.0)], [[quadro(palavras[0].inicio), None]]
    for a, b in zip(palavras, palavras[1:]):
        # os tempos do Whisper são aproximados: a pausa é procurada no som, entre o meio das duas palavras
        dur, ini, fim = _maior_silencio(mudo, quadro((a.inicio + a.fim) / 2), quadro((b.inicio + b.fim) / 2) + 1)
        if dur >= PAUSA_CORTE_S or a.texto.rstrip()[-1:] in PONTUACAO:     # aparte dito sem pausa costuma vir com vírgula
            if not dur:
                ini = fim = quadro((a.fim + b.inicio) / 2)
            limites[-1][1] = ini
            limites.append([fim, None])
            trechos.append(Trecho([b], dur))
        else:
            trechos[-1].palavras.append(b)
    limites[-1][1] = quadro(palavras[-1].fim) + 1
    for t, (ini, fim) in zip(trechos, limites):
        v, h = volume[ini:fim], altura[ini:fim]
        com_voz = ~mudo[ini:fim] & ~np.isnan(h)
        if com_voz.sum() >= 8:
            t.altura, t.volume = np.median(h[com_voz]), np.median(v[com_voz])
            letras = sum(c.isalnum() for p in t.palavras for c in p.texto)
            t.ritmo = letras / max(0.1, (~mudo[ini:fim]).sum() * PASSO / TAXA)
    _comparar(trechos)
    return trechos


def _comparar(trechos):
    """Marca o trecho que mais destoa, tira-o da comparação e repete.

    Sem isso, a frase normal ao lado de um aparte pareceria enfática, e a frase ao lado de uma ênfase, um aparte.
    """
    peso = np.array([sum(len(p.texto) for p in t.palavras) for t in trechos], float)
    med = np.array([(t.altura, t.volume, t.ritmo) for t in trechos])
    marcados = set()
    while True:
        melhor = (0, None, None)
        for i in range(len(trechos)):
            viz = [j for j in range(max(0, i - 3), min(len(trechos), i + 4))
                   if j != i and j not in marcados and not np.isnan(med[j, 0])]
            if i in marcados or np.isnan(med[i, 0]) or not viz or peso[i] > sum(peso[viz]):
                continue        # quem destoa é sempre a parte menor
            ref = np.average(med[viz], axis=0, weights=peso[viz])
            altura, volume, ritmo = med[i, 0] - ref[0], med[i, 1] - ref[1], med[i, 2] / ref[2] - 1
            aparte = np.clip(-altura / 2, -1, 1.5) + np.clip(-volume / 4, -1, 1.5) + np.clip(ritmo / .3, -.5, .5)
            enfase = np.clip(altura / 2.5, -1, 1.5) + np.clip(volume / 4, -1, 1.5) + np.clip(-ritmo / .3, -.5, .5)
            if i and aparte >= (LIMIAR_FIM if i == len(trechos) - 1 else LIMIAR_APARTE):       # a primeira coisa dita não é um aparte
                melhor = max(melhor, (float(aparte), i, "aparte"))
            if enfase >= LIMIAR_ENFASE:
                melhor = max(melhor, (float(enfase), i, "enfase"))
        nota, i, tipo = melhor
        if i is None:
            return
        marcados.add(i)
        setattr(trechos[i], tipo, nota)


def marcar(trechos) -> str:
    """Texto com as marcas que o modelo de texto recebe."""
    partes = []
    for i, t in enumerate(trechos):
        texto = "".join(p.texto for p in t.palavras).strip()      # o Whisper já traz os espaços ("sexta" + "-feira")
        if t.aparte >= APARTE_CLARO:
            fim = texto[-1] if texto[-1] in ".?!" else ""
            texto = f"({texto.rstrip(',;:.?!…')}{fim if fim in '?!' else ''}){fim if fim == '.' else ''}"
            if partes:
                partes[-1] = partes[-1].rstrip(",;")
        elif t.aparte:
            texto = f"[tom baixo] {texto} [/tom baixo]"
        elif t.enfase:
            texto = f"[ênfase] {texto} [/ênfase]"
        elif i and t.pausa_antes >= PAUSA_MARCA_S:
            texto = f"[pausa] {texto}"
        partes.append(texto)
    return " ".join(partes)
