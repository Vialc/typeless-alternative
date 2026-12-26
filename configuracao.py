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
    "servidor_llm": "http://127.0.0.1:8080/v1",
    "modelo_llm": None,             # null = o que estiver carregado, ou o primeiro que o servidor oferecer
    "manter_llm_carregado": True,   # evita a espera de quase 1 min após uma pausa, mas ocupa VRAM e RAM
    "limite_gravacao_s": 600,
}


def carregar() -> dict:
    cfg = dict(PADRAO)
    if ARQUIVO.exists():
        cfg.update(json.loads(ARQUIVO.read_text(encoding="utf-8-sig")))
    else:
        salvar(cfg)
    return cfg


def salvar(cfg: dict) -> None:
    ARQUIVO.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
