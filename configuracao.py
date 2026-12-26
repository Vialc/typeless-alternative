"""Leitura e gravação do config.json."""
import json
import os
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQUIVO = Path(os.environ.get("TYPELESS_ALTERNATIVE_CONFIG", PASTA / "config.json"))

PADRAO = {
    "tecla": "ALT_DIREITA",
    "idioma_fala": "pt",            # código do idioma, ou null para detectar sozinho
    "idioma_destino": "inglês",
    "vocabulario": [],              # nomes e siglas que o Whisper costuma errar
    "microfone": None,              # null = microfone padrão do Windows
    "perceber_tom": True,           # usa pausas, altura e volume da voz para pontuar (parênteses, exclamação)
    "transcricao": None,            # "local", "groq", "openrouter", "gemini", "grok" ou "openai"; null = ainda não escolhida
    "whisper_local": None,          # modelo aprovado pelo instalador neste PC: "large-v3-turbo" ou "small"
    "texto": None,                  # "chatgpt", "openrouter", "gemini", "openai", "claude", "grok" ou "local"; null = ainda não escolhido
    "modelos": {},                  # modelo de cada provedor de texto, se não for o padrão, ex.: {"openai": "gpt-6.1-terra"}
    "servidor_llm": "http://127.0.0.1:8080/v1",      # só para "texto": "local"
    "modelo_llm": None,             # null = o que estiver carregado, ou o primeiro que o servidor oferecer
    "manter_llm_carregado": True,   # evita a espera de quase 1 min após uma pausa, mas ocupa VRAM e RAM
    "limite_gravacao_s": 600,
}


def carregar() -> dict:
    cfg = dict(PADRAO)
    if ARQUIVO.exists():
        lido = json.loads(ARQUIVO.read_text(encoding="utf-8-sig"))
        if "texto" not in lido and "servidor_llm" in lido:      # de antes de haver provedores: era tudo no computador
            lido |= {"transcricao": "local", "whisper_local": "large-v3-turbo", "texto": "local"}
        cfg.update(lido)
    else:
        salvar(cfg)
    return cfg


def salvar(cfg: dict) -> None:
    ARQUIVO.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
