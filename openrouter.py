"""Login oficial do OpenRouter (https://openrouter.ai/docs/use-cases/oauth-pkce).

A pessoa autoriza no navegador e o OpenRouter cria uma chave só para este programa, que gasta os créditos da conta dela.
"""
import hashlib
import secrets
import urllib.parse
import webbrowser

import segredos
from chatgpt import ErroLogin, _b64, _servidor, esperar_retorno
from provedores import ErroLLM, pedir

SITE = "https://openrouter.ai"
NOME = "Typeless Alternative"


def entrar(cancelado=lambda: False, abrir=webbrowser.open, prazo=300):
    """Abre o navegador, espera a autorização e guarda a chave. Bloqueia: chame fora da thread da interface."""
    estado, verificador = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    resultado = {}
    with _servidor(0, estado, resultado, recusa_sem_estado=True) as servidor:
        campos = {"callback_url": f"http://localhost:{servidor.server_port}/auth/callback", "state": estado, "key_label": NOME,
                  "code_challenge": _b64(hashlib.sha256(verificador.encode()).digest()), "code_challenge_method": "S256"}
        abrir(f"{SITE}/auth?{urllib.parse.urlencode(campos)}")
        esperar_retorno(servidor, resultado, cancelado, prazo)
    try:
        resposta = pedir(f"{SITE}/api/v1/auth/keys", {"code": resultado["code"], "code_verifier": verificador,
                                                      "code_challenge_method": "S256"}, prazo=30)
    except ErroLLM as e:
        raise ErroLogin(f"o OpenRouter não concluiu o login ({e})") from e
    if not resposta.get("key"):
        raise ErroLogin("o OpenRouter não devolveu a chave")
    segredos.gravar("openrouter", resposta["key"])
