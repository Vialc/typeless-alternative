"""Transcrição num provedor, para quem não consegue rodar o Whisper no próprio computador."""
import base64
import io
import json
import secrets
import wave

import numpy as np

from provedores import OpenRouter, _chave, pedir
from tom import Palavra

TAXA = 16000
SILENCIO = 0.003        # abaixo disso não houve fala, e o Whisper inventaria uma frase


def _wav(audio) -> bytes:
    saida = io.BytesIO()
    with wave.open(saida, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return saida.getvalue()


def _formulario(campos, audio):
    """multipart/form-data com o arquivo por último, como a xAI exige."""
    limite = secrets.token_hex(16)
    partes = [f'--{limite}\r\nContent-Disposition: form-data; name="{nome}"\r\n\r\n{valor}\r\n'.encode() for nome, valor in campos]
    partes += [f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="fala.wav"\r\n'
               "Content-Type: audio/wav\r\n\r\n".encode(), _wav(audio), f"\r\n--{limite}--\r\n".encode()]
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def alinhar(texto, palavras):
    """Devolve a pontuação às palavras com tempo, que alguns provedores mandam sem ela.

    Se alguma não for achada no texto, devolve [] e o tom da voz não é usado: melhor que marcar o trecho errado.
    """
    saida, cursor = [], 0
    for inicio, fim, palavra in palavras:
        palavra = palavra.strip()
        if not any(c.isalnum() for c in palavra):      # pontuação solta: já vai junto com a palavra anterior
            continue
        i = texto.lower().find(palavra.lower(), cursor)
        if i < 0 or texto[cursor:i].strip(" \n\"'“”‘’([¿¡—–-"):
            return []
        j = i + len(palavra)
        while j < len(texto) and not texto[j].isspace() and not texto[j].isalnum():
            j += 1
        saida.append(Palavra(inicio, fim, texto[cursor:j].replace("\n", " ")))
        cursor = j
    return [] if texto[cursor:].strip() else saida


class TranscritorNuvem:
    def __init__(self, provedor):
        self.onde = provedor
        self._usar = {"groq": self._groq, "openai": self._openai, "grok": self._grok, "openrouter": self._openrouter}.get(provedor)

    def carregar(self):
        pass

    def transcrever(self, audio, idioma=None, vocabulario=()) -> tuple:
        """Devolve o texto e a lista de palavras com seus tempos (vazia se o provedor não os informar)."""
        blocos = audio[:len(audio) // 800 * 800].reshape(-1, 800)
        if not len(blocos) or np.sqrt((blocos ** 2).mean(1)).max() < SILENCIO:
            return "", []
        if self.onde == "gemini":
            return self._gemini(audio, idioma, list(vocabulario))
        url, campos = self._usar(idioma, list(vocabulario))
        corpo, tipo = _formulario(campos, audio)
        r = pedir(url, corpo, {"Authorization": f"Bearer {_chave(self.onde)}", "Content-Type": tipo}, prazo=120, ler=json.load)
        texto = (r.get("text") or "").strip()
        palavras = [(p.get("start") or 0, p.get("end") or 0, p.get("word") or p.get("text") or "") for p in r.get("words") or []]
        return texto, alinhar(texto, palavras)

    @staticmethod
    def _gemini(audio, idioma, vocabulario):
        """O Google não segue o formato dos outros: https://aistudio.google.com/docs/transcribe"""
        ajustes = {"mode": {"type": "verbatim", "timestamp_granularities": ["word"]}}
        if idioma:
            ajustes["language_codes"] = ["pt-BR" if idioma == "pt" else idioma]
        if vocabulario:
            ajustes["custom_vocabulary"] = vocabulario[:1000]
        r = pedir("https://generativelanguage.googleapis.com/v1beta/interactions", {
            "model": "gemini-transcribe-1", "store": False, "generation_config": {"transcription_config": ajustes},
            "input": [{"type": "audio", "data": base64.b64encode(_wav(audio)).decode(), "mime_type": "audio/wav"}],
        }, {"x-goog-api-key": _chave("gemini"), "Api-Revision": "2026-05-20"}, prazo=120)
        partes = [c for passo in r.get("steps") or [] if passo.get("type") == "model_output"
                  for c in passo.get("content") or [] if c.get("type") == "text"]
        texto = " ".join(c.get("text", "").strip() for c in partes).strip()
        segundos = lambda t: float(str(t or 0).rstrip("s"))         # vem como "0.400s"
        return texto, alinhar(texto, [(segundos(a.get("start_offset")), segundos(a.get("end_offset")), a.get("text") or "")
                                      for c in partes for a in c.get("annotations") or [] if a.get("type") == "word_info"])

    @classmethod
    def _openrouter(cls, idioma, vocabulario):
        campos = cls._groq(idioma, vocabulario, "openai/whisper-large-v3-turbo")[1]
        return "https://openrouter.ai/api/v1/audio/transcriptions", [*campos, ("provider", json.dumps(OpenRouter.SEM_COLETA))]

    @staticmethod
    def _groq(idioma, vocabulario, modelo="whisper-large-v3-turbo"):
        campos = [("model", modelo), ("response_format", "verbose_json"), ("timestamp_granularities[]", "word")]
        campos += [("language", idioma)] if idioma else []
        campos += [("prompt", ", ".join(vocabulario))] if vocabulario else []
        return "https://api.groq.com/openai/v1/audio/transcriptions", campos

    @staticmethod
    def _openai(idioma, vocabulario):
        campos = [("model", "gpt-transcribe"), ("response_format", "json")]
        campos += [("languages[]", idioma)] if idioma else []
        campos += [("keywords[]", v) for v in vocabulario]
        return "https://api.openai.com/v1/audio/transcriptions", campos

    @staticmethod
    def _grok(idioma, vocabulario):
        campos = [("model", "grok-voice-transcribe-2.0")]
        campos += [("language", idioma), ("format", "true")] if idioma else []
        campos += [("keyterm", v[:50]) for v in vocabulario[:100]]
        return "https://api.x.ai/v1/stt", campos
