"""Login oficial "Sign in with ChatGPT", para usar o plano Plus ou Pro da própria pessoa.

Segue https://developers.openai.com/siwc/token-sharing-open-source/ : o navegador faz o login, o aplicativo recebe um
código em 127.0.0.1 e o troca por tokens. A senha nunca passa por aqui, e os tokens ficam cifrados neste computador.
"""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import segredos

EMISSOR = "https://auth.openai.com"
RECURSO = "https://api.openai.com/v1"
NOME = "Typeless Alternative"
ESCOPO_PLANO = "chatgpt.tokens.use.direct"
ESCOPOS = f"openid profile email offline_access resource.invoke {ESCOPO_PLANO}"
PORTA = 1455                 # exigida no primeiro login; depois só a porta pode mudar
PRECISA_ENTRAR = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
                  "refresh_token_invalidated", "refresh_token_reused"}
_trava = threading.Lock()    # duas renovações ao mesmo tempo invalidariam o login


class ErroLogin(Exception):
    pass


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _postar(rota, campos):
    req = urllib.request.Request(f"{EMISSOR}/api/accounts/oauth/{rota}", urllib.parse.urlencode(campos).encode(),
                                 {"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            corpo = r.read()
            return json.loads(corpo) if corpo.strip() else {}
    except urllib.error.HTTPError as e:
        try:
            corpo = json.loads(e.read())
            erro = corpo.get("error", corpo)
            codigo = erro.get("code") or erro.get("type") if isinstance(erro, dict) else erro
        except (ValueError, AttributeError):
            codigo = None
        raise ErroLogin(str(codigo or f"HTTP {e.code}")) from e
    except (OSError, ValueError) as e:
        raise ErroLogin("sem conexão com a OpenAI") from e


def _validar_id(token, client_id, nonce):
    """Confere a assinatura RS256 e os campos do ID token."""
    try:
        cabecalho, corpo, assinatura = token.split(".")
        cab, dados = json.loads(_de_b64(cabecalho)), json.loads(_de_b64(corpo))
        with urllib.request.urlopen(f"{EMISSOR}/.well-known/jwks.json", timeout=30) as r:
            chave = next(k for k in json.load(r)["keys"] if k["kid"] == cab["kid"] and k["kty"] == "RSA")
        n, e = (int.from_bytes(_de_b64(chave[c]), "big") for c in ("n", "e"))
        tamanho = (n.bit_length() + 7) // 8
        aberto = pow(int.from_bytes(_de_b64(assinatura), "big"), e, n).to_bytes(tamanho, "big")
        resumo = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(f"{cabecalho}.{corpo}".encode()).digest()
        esperado = b"\x00\x01" + b"\xff" * (tamanho - len(resumo) - 3) + b"\x00" + resumo
        publico = dados["aud"] if isinstance(dados["aud"], list) else [dados["aud"]]
        valido = (cab["alg"] == "RS256" and hmac.compare_digest(aberto, esperado) and dados["iss"].rstrip("/") == EMISSOR
                  and client_id in publico and dados["exp"] > time.time() - 60 and dados["nonce"] == nonce)
    except (OSError, ValueError, KeyError, StopIteration, OverflowError) as e:
        raise ErroLogin("não foi possível conferir a resposta da OpenAI") from e
    if not valido:
        raise ErroLogin("a resposta da OpenAI não passou na conferência")


def _guardar(client_id, resposta, refresh=None):
    segredos.gravar("chatgpt", {
        "client_id": client_id, "access_token": resposta["access_token"],
        "refresh_token": resposta.get("refresh_token") or refresh,
        "vence": time.time() + int(resposta.get("expires_in") or 3600)})


def _servidor(porta, estado, resultado, recusa_sem_estado=False):
    """Recebe o retorno do navegador. Só aceita o estado que saiu daqui, para outro site não injetar um código."""
    class Retorno(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, *_):
            pass

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            campos = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            meu = hmac.compare_digest(campos.get("state", "").encode(), estado.encode())
            if recusa_sem_estado and not meu and "error" in campos:
                campos = {"error": campos["error"]}
                meu = True
            if url.path != "/auth/callback" or not meu:
                self.send_error(404)
                return
            resultado.update(campos)
            certo = "code" in campos
            pagina = ("<!doctype html><meta charset=utf-8><title>Typeless Alternative</title><body style='font:18px sans-serif;"
                      "margin:20vh auto;max-width:30em;text-align:center'>"
                      + ("Tudo certo. Pode fechar esta aba e voltar ao Typeless Alternative." if certo
                         else "O login não foi concluído. Pode fechar esta aba.")).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(pagina)))
            self.end_headers()
            self.wfile.write(pagina)

    class Servidor(HTTPServer):
        allow_reuse_address = False      # no Windows, reusar deixaria outro programa dividir a porta e ver o código

    return Servidor(("127.0.0.1", porta), Retorno)


def esperar_retorno(servidor, resultado, cancelado, prazo):
    servidor.timeout = 0.5
    fim = time.monotonic() + prazo
    while not resultado:
        if cancelado():
            raise ErroLogin("login cancelado")
        if time.monotonic() > fim:
            raise ErroLogin("o login demorou demais; tente de novo")
        servidor.handle_request()
    if "code" not in resultado:
        raise ErroLogin("login recusado" if resultado.get("error") == "access_denied" else resultado.get("error", "login falhou"))


def entrar(cancelado=lambda: False, abrir=webbrowser.open, prazo=300):
    """Abre o navegador e espera o login. Bloqueia: chame fora da thread da interface."""
    antigo = segredos.ler("chatgpt_registro") or {}
    aparelho = antigo.get("aparelho") or f"urn:uuid:{uuid.uuid4()}"
    client_id = antigo.get("client_id")
    estado, nonce, verificador = (secrets.token_urlsafe(48) for _ in range(3))
    resultado = {}
    try:
        servidor = _servidor(PORTA, estado, resultado)
    except OSError as e:
        if not client_id:
            raise ErroLogin(f"a porta {PORTA} está em uso por outro programa (feche o Codex, se estiver aberto)") from e
        servidor = _servidor(0, estado, resultado)
    with servidor:
        retorno = f"http://127.0.0.1:{servidor.server_port}/auth/callback"
        campos = {"client_id": client_id or "dynamic_agent_client", "ext_agent_host_id": aparelho, "response_type": "code",
                  "redirect_uri": retorno, "scope": ESCOPOS, "resource": RECURSO, "state": estado, "nonce": nonce,
                  "code_challenge_method": "S256", "code_challenge": _b64(hashlib.sha256(verificador.encode()).digest())}
        if not client_id:
            campos["agent_name_hint"] = NOME
        abrir(f"{EMISSOR}/api/accounts/authorize?{urllib.parse.urlencode(campos)}")
        esperar_retorno(servidor, resultado, cancelado, prazo)
    client_id = resultado.get("client_id") or client_id
    if not client_id:
        raise ErroLogin("a OpenAI não devolveu o registro do aplicativo")
    resposta = _postar("token", {"grant_type": "authorization_code", "client_id": client_id, "code": resultado["code"],
                                 "code_verifier": verificador, "redirect_uri": retorno, "resource": RECURSO})
    segredos.gravar("chatgpt_registro", {"client_id": client_id, "aparelho": aparelho})
    if ESCOPO_PLANO not in (resposta.get("scope") or "").split():
        raise ErroLogin("esta conta não liberou o uso do plano (é preciso ter Plus ou Pro)")
    _validar_id(resposta.get("id_token", ""), client_id, nonce)
    with _trava:
        _guardar(client_id, resposta)


def conectado() -> bool:
    return bool(segredos.ler("chatgpt"))


def token(renovar=False) -> str:
    """Token de acesso válido. Dura 1 hora e é renovado sozinho."""
    with _trava:
        atual = segredos.ler("chatgpt")
        if not atual:
            raise ErroLogin("entre com o ChatGPT de novo")
        if not renovar and atual["vence"] - time.time() > 300:
            return atual["access_token"]
        try:
            resposta = _postar("token", {"grant_type": "refresh_token", "client_id": atual["client_id"],
                                         "refresh_token": atual["refresh_token"], "resource": RECURSO})
        except ErroLogin as e:
            if str(e) in PRECISA_ENTRAR:
                segredos.gravar("chatgpt", None)
                raise ErroLogin("entre com o ChatGPT de novo") from e
            raise
        _guardar(atual["client_id"], resposta, atual["refresh_token"])
        return resposta["access_token"]


def sair():
    """Apaga o login daqui e avisa a OpenAI, para o token deixar de valer."""
    with _trava:
        atual = segredos.ler("chatgpt")
        segredos.gravar("chatgpt", None)
    if atual:
        _postar("revoke", {"token": atual["refresh_token"], "token_type_hint": "refresh_token", "client_id": atual["client_id"]})
