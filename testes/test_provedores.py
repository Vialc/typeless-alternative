"""Servidores de mentira que imitam cada provedor: conferem o que é enviado e como os erros aparecem."""
import base64, gc, hashlib, json, random, re, sys, tempfile, threading, time, unittest, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parents[1]))
import numpy as np
import chatgpt, configuracao, maquina, nuvem, openrouter, provedores, segredos
from provedores import ErroLLM
from texto import Editor

b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def sse(*eventos, nome=False):
    return b"".join((f"event: {e['type']}\n" if nome else "").encode() + b"data: " + json.dumps(e).encode() + b"\n\n" for e in eventos)


def responses(texto, fim="response.completed"):
    return sse(*[{"type": "response.output_text.delta", "delta": p} for p in re.findall(".{1,4}", texto, re.S)], {"type": fim, "response": {}})


class Base(unittest.TestCase):
    def setUp(self):
        teste = self
        self.pedidos, self.respostas = [], []

        class S(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self): self.tratar(b"")
            def do_POST(self): self.tratar(self.rfile.read(int(self.headers["Content-Length"])))
            def tratar(self, corpo):
                teste.pedidos.append((self.path, dict(self.headers), corpo))
                r = teste.respostas.pop(0) if isinstance(teste.respostas, list) else teste.respostas(self.path, corpo)
                codigo, dados = r if isinstance(r, tuple) else (200, r)
                self.send_response(codigo)
                self.send_header("Content-Type", "text/event-stream" if dados[:5] in (b"data:", b"event") else "application/json")
                self.send_header("Content-Length", str(len(dados))); self.end_headers(); self.wfile.write(dados)
        self.http = HTTPServer(("127.0.0.1", 0), S); self.url = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(self.http.server_close); self.addCleanup(self.http.shutdown)
        p = mock.patch.object(configuracao, "ARQUIVO", Path(tempfile.mkdtemp()) / "config.json"); p.start(); self.addCleanup(p.stop)
        for c in ("openai", "anthropic", "grok", "groq", "openrouter", "gemini"): segredos.gravar(c, f"chave-{c}")

    def corpo(self, i=-1): return json.loads(self.pedidos[i][2])
    def erro(self, provedor):
        with self.assertRaises(ErroLLM) as c: Editor(provedor).editar("oi")
        return c.exception.curto


class Cofre(Base):
    def test_chave_nao_fica_legivel_no_disco(self):
        dados = segredos._arquivo().read_bytes()
        self.assertNotIn(b"chave-", dados); self.assertEqual(segredos.ler("groq"), "chave-groq")
        segredos.gravar("groq", None); self.assertIsNone(segredos.ler("groq")); self.assertEqual(segredos.ler("grok"), "chave-grok")

    def test_cofre_de_outro_pc_pede_cadastro_de_novo(self):
        segredos._arquivo().write_bytes(b"lixo"); self.assertIsNone(segredos.ler("groq"))
        segredos.gravar("groq", "nova"); self.assertEqual(segredos.ler("groq"), "nova")

    def test_config_antigo_continua_todo_local(self):
        configuracao.ARQUIVO.write_text('{"servidor_llm": "http://x/v1", "modelo_llm": "m"}', encoding="utf-8")
        c = configuracao.carregar(); self.assertEqual((c["transcricao"], c["whisper_local"], c["texto"]), ("local", "large-v3-turbo", "local"))
        configuracao.ARQUIVO.unlink(); c = configuracao.carregar(); self.assertIsNone(c["texto"]); self.assertIsNone(configuracao.carregar()["texto"])


class Texto(Base):
    def test_openai(self):
        self.respostas = [responses("Olá.")]
        with mock.patch.object(provedores.OpenAI, "URL", self.url):
            self.assertEqual(Editor(provedores.OpenAI()).editar("oi"), "Olá.")
        c = self.corpo(); self.assertEqual((c["model"], c["store"], c["stream"], c["reasoning"]), ("gpt-6-luna", False, True, {"effort": "none"}))
        self.assertNotIn("system", [m["role"] for m in c["input"]]); self.assertEqual(self.pedidos[0][1]["Authorization"], "Bearer chave-openai")

    def test_openai_modelo_que_nao_aceita_ficar_sem_raciocinar(self):
        self.respostas = [(400, b'{"error":{"code":"unsupported_value","message":"reasoning.effort"}}'), responses("A."), responses("B.")]
        with mock.patch.object(provedores.OpenAI, "URL", self.url):
            e = Editor(provedores.OpenAI("gpt-6.2-sol")); self.assertEqual([e.editar("oi"), e.editar("oi")], ["A.", "B."])
        self.assertEqual([self.corpo(i)["reasoning"]["effort"] for i in range(3)], ["none", "low", "low"])

    def test_openai_erros(self):
        P = provedores.OpenAI
        with mock.patch.object(P, "URL", self.url):
            self.respostas = [(401, b'{"error":{"message":"x"}}')]; self.assertEqual(self.erro(P()), "Chave recusada")
            self.respostas = [responses("Pela met", "response.incomplete")]; self.assertEqual(self.erro(P()), "Modelo fora do ar")
            self.respostas = [sse({"type": "response.failed", "response": {"error": {"code": "insufficient_quota", "message": "x"}}})]
            self.assertEqual(self.erro(P()), "Sem crédito na OpenAI")
            self.respostas = [sse({"type": "response.output_text.delta", "delta": "Caiu no me"})]; self.erro(P())      # conexão cortada nunca é colada
            segredos.gravar("openai", None); self.assertEqual(self.erro(P()), "Falta a chave do provedor")

    def test_grok(self):
        self.respostas = [sse({"choices": [{"delta": {"content": "Olá."}}]}, {"choices": [{"delta": {}, "finish_reason": "stop"}]}) + b"data: [DONE]\n\n"]
        with mock.patch.object(provedores.Grok, "URL", self.url + "/chat/completions"):
            self.assertEqual(Editor(provedores.Grok()).editar("oi"), "Olá.")
            self.respostas = [(400, b'{"code":"invalid-argument","error":"Incorrect API key provided: xy***z."}')]; n = len(self.pedidos)
            with self.assertRaises(ErroLLM) as c: Editor(provedores.Grok()).editar("oi")
            self.assertEqual((c.exception.curto, len(self.pedidos) - n), ("Chave recusada", 1)); self.assertNotIn("xy", str(c.exception)); self.assertNotIn("argument Inc", c.exception.para_log)
        c = json.loads(self.pedidos[0][2]); self.assertEqual((c["model"], c["reasoning_effort"]), ("grok-4.3", "none"))

    def conversa(self, texto): return sse({"choices": [{"delta": {"content": texto}}]}, {"choices": [{"delta": {}, "finish_reason": "stop"}]}) + b"data: [DONE]\n\n"

    def test_openrouter(self):
        P = provedores.OpenRouter
        with mock.patch.object(P, "URL", self.url):
            self.respostas = [b": OPENROUTER PROCESSING\n\n" + self.conversa("Olá.")]; self.assertEqual(Editor(P()).editar("oi"), "Olá.")
            c = self.corpo(); self.assertEqual((c["model"], c["reasoning"], c["provider"]), ("openai/gpt-6-luna", {"effort": "none"}, {"data_collection": "deny"}))
            self.respostas = [sse({"choices": [{"delta": {"content": "Caiu no"}}]}, {"error": {"code": 402, "message": "x"}, "choices": [{"delta": {"content": ""}, "finish_reason": "error"}]})]
            self.assertEqual(self.erro(P()), "Sem crédito no provedor")
            self.respostas = [(400, b'{"error":{"code":400,"message":"reasoning is mandatory"}}')] * 2 + [self.conversa("Olá.")]; Editor(P("x/y")).editar("oi")
            self.assertEqual(self.corpo()["provider"], {"data_collection": "deny"}); self.assertNotIn("reasoning", self.corpo())       # a privacidade nunca é a parte que cai

    def test_gemini(self):
        P = provedores.Gemini
        with mock.patch.object(P, "URL", self.url):
            self.respostas = [self.conversa("Olá.")]; self.assertEqual(Editor(P()).editar("oi"), "Olá.")
            c = self.corpo(); self.assertEqual((c["model"], c["reasoning_effort"]), ("gemini-3.5-flash-lite", "minimal")); self.assertFalse({"temperature", "top_p"} & c.keys())
            self.respostas = [(400, b'[{"error":{"code":400,"message":"Please pass a valid API key","status":"INVALID_ARGUMENT"}}]')]; self.assertEqual(self.erro(P()), "Chave recusada")

    def claude(self, texto, fim="end_turn"):
        return sse({"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [], "stop_reason": None,
                    "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
                   {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}}, {"type": "content_block_stop", "index": 0},
                   {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
                   {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": texto}}, {"type": "content_block_stop", "index": 1},
                   {"type": "message_delta", "delta": {"stop_reason": fim, "stop_sequence": None}, "usage": {"output_tokens": 5}}, {"type": "message_stop"}, nome=True)

    def test_claude(self):
        with mock.patch.object(provedores.Claude, "URL", self.url):
            self.respostas = [self.claude("Olá.")]; self.assertEqual(Editor(provedores.Claude()).editar("oi"), "Olá.")
            c = self.corpo(); cab = {k.lower(): v for k, v in self.pedidos[0][1].items()}
            self.assertEqual((c["model"], c["output_config"], c["fallbacks"], cab["authorization"]), ("claude-opus-5-6", {"effort": "low"}, "default", "Bearer chave-anthropic"))
            self.assertFalse({"temperature", "top_p", "thinking"} & c.keys())
            self.assertIn("cache_control", c["messages"][-2]["content"][0]); self.assertIsInstance(c["messages"][-1]["content"], str)
            self.respostas = [self.claude("Hi.")]; Editor(provedores.Claude("claude-haiku-5-5")).editar("oi", "inglês")
            self.assertNotIn("fallbacks", self.corpo()); self.assertIn("cache_control", self.corpo()["system"][0])
            self.respostas = [self.claude("Não", "refusal")]; self.assertEqual(self.erro(provedores.Claude()), "O Claude recusou este texto")
            self.respostas = [(401, b'{"type":"error","error":{"type":"authentication_error","message":"x"}}')]; self.assertEqual(self.erro(provedores.Claude()), "Chave recusada")

    def test_claude_para_quando_a_janela_fecha(self):
        with mock.patch.object(provedores.Claude, "URL", self.url):
            self.respostas = [self.claude("JANELA\nCamberra.")]
            self.assertEqual(Editor(provedores.Claude()).perguntar("?", "", lambda _: False), ("JANELA", "Camberra."))

    def test_escolha_no_config(self):
        cfg = {**configuracao.PADRAO, "texto": "claude", "modelos": {"claude": "claude-haiku-5-5"}}
        self.assertEqual(provedores.criar(cfg).modelo, "claude-haiku-5-5")
        self.assertRaises(ErroLLM, provedores.criar, configuracao.PADRAO)
        self.assertFalse(any(p.aquece for p in provedores.TIPOS.values()))       # nunca gastar créditos sem a pessoa falar


class Listas(Base):
    """Cada provedor lista de um jeito; só interessam os modelos que escrevem texto."""
    def listar(self, classe, resposta, atributo="LISTA"):
        self.respostas = [json.dumps(resposta).encode()]
        with mock.patch.object(classe, atributo, self.url + "/v1/models" if atributo == "LISTA" else self.url): return provedores.listar(next(n for n, c in provedores.TIPOS.items() if c is classe))
    ids = lambda self, *nomes: [{"id": n} for n in nomes]

    def test_openai(self):
        r = self.listar(provedores.OpenAI, {"data": [{"id": "gpt-6-luna", "created": 1}, {"id": "gpt-6.3-astra", "created": 9}, *self.ids("gpt-6-luna-2026-05-01", "gpt-4-0613", "gpt-image-2", "gpt-4o-transcribe", "gpt-realtime", "text-embedding-3-small")]}, "URL")
        self.assertEqual([m for m, _ in r], ["gpt-6.3-astra", "gpt-6-luna"]); self.assertEqual((self.pedidos[0][0], self.pedidos[0][1]["Authorization"]), ("/models", "Bearer chave-openai"))

    def test_grok(self):
        r = self.listar(provedores.Grok, {"models": [{"id": "grok-4.7", "output_modalities": ["text"]}, {"id": "grok-imagine", "output_modalities": ["image"]}]})
        self.assertEqual(r, [("grok-4.7", "grok-4.7")])

    def test_gemini_sem_a_chave_no_endereco(self):
        m = lambda n, *u: {"name": "models/" + n, "supportedGenerationMethods": u}
        r = self.listar(provedores.Gemini, {"models": [m("gemini-3.5-flash-lite", "generateContent"), m("gemini-3.8-flash", "generateContent"), m("gemini-3-flash-image", "generateContent"), m("gemini-embedding-2", "embedContent"), m("gemma-4", "generateContent")]})
        self.assertEqual([m for m, _ in r], ["gemini-3.8-flash", "gemini-3.5-flash-lite"]); self.assertNotIn("chave-gemini", self.pedidos[0][0])

    def test_openrouter_com_preco_e_sem_chave(self):
        m = lambda n, entra, sai, saida=("text",): {"id": n, "architecture": {"output_modalities": list(saida)}, "pricing": {"prompt": entra, "completion": sai}}
        r = dict(self.listar(provedores.OpenRouter, {"data": [m("z/b", "0.0000003", "0.0000012"), m("a/b:free", "0", "0"), m("a/b:batch", "1", "1"), m("a/auto", "-1", "-1"), m("a/foto", "1", "1", ("image", "text"))]}))
        self.assertEqual(r, {"a/auto": "a/auto  (preço varia)", "a/b:free": "a/b:free  (grátis)", "z/b": "z/b  (US$ 0,30 + 1,20 por milhão)"}); self.assertNotIn("Authorization", self.pedidos[0][1])

    def test_claude_so_com_os_que_aceitam_effort(self):
        m = lambda n, sim: {"type": "model", "id": n, "display_name": n, "created_at": "2026-01-01T00:00:00Z", "capabilities": {"effort": {"supported": sim, **{k: {"supported": sim} for k in ("low", "medium", "high", "xhigh", "max")}}}}
        r = self.listar(provedores.Claude, {"data": [m("claude-opus-5-6", True), m("claude-haiku-4-5", False)], "has_more": False, "first_id": None, "last_id": None}, "URL")
        self.assertEqual([m for m, _ in r], ["claude-opus-5-6"])
        with mock.patch.object(provedores.Claude, "URL", self.url):
            self.respostas = [(401, b'{"type":"error","error":{"type":"authentication_error","message":"x"}}')]
            with self.assertRaises(ErroLLM) as c: provedores.listar("claude")
        self.assertEqual(c.exception.curto, "Chave recusada")
        com = lambda n: bool(provedores.Claude.COM_RESERVA.match(n))
        self.assertEqual([com(n) for n in ("claude-opus-5-6", "claude-opus-5", "claude-sonnet-5-6", "claude-fable-5-2", "claude-sonnet-5", "claude-opus-4-8", "claude-haiku-5-5")], [True] * 4 + [False] * 3)

    def test_local_respeita_a_escolha_e_no_automatico_usa_o_carregado(self):
        lista = json.dumps({"data": [{"id": "a", "status": {"value": "unloaded"}}, {"id": "b", "status": {"value": "loaded"}}, {"id": "nomic-embed"}]}).encode()
        self.respostas = lambda rota, _: lista if rota == "/models" else sse({"choices": [{"delta": {"content": "Oi."}, "finish_reason": "stop"}]})
        self.assertEqual([m for m, _ in provedores.listar("local", self.url)], ["a", "b"])
        for escolha, usado in (("a", "a"), (None, "b")):
            Editor(provedores.Local(self.url, escolha)).editar("oi"); self.assertEqual(self.corpo()["model"], usado)


class Plano(Base):
    PROIBIDOS = {"background", "conversation", "max_output_tokens", "max_tool_calls", "metadata", "temperature", "top_p", "truncation", "user", "previous_response_id"}

    def setUp(self):
        super().setUp()
        for alvo, nome, valor in ((provedores.OpenAI, "URL", self.url), (chatgpt, "EMISSOR", self.url), (chatgpt, "PORTA", 0)):
            p = mock.patch.object(alvo, nome, valor); p.start(); self.addCleanup(p.stop)
        self.escopo, self.negar, self.adulterar, self.renovacoes = chatgpt.ESCOPOS, False, False, 0
        self.respostas = self.openai

    @classmethod
    def setUpClass(cls):        # chave RSA só para este teste
        def primo():
            while True:
                n = random.getrandbits(512) | (3 << 510) | 1
                if n % 65537 != 1 and all(pow(a, n - 1, n) == 1 for a in (2, 3, 5, 7, 11)): return n
        p, q = primo(), primo(); cls.n, cls.d = p * q, pow(65537, -1, (p - 1) * (q - 1))

    def id_token(self):
        meio = ".".join(b64(json.dumps(x).encode()) for x in ({"alg": "RS256", "kid": "k"}, {"iss": self.url, "aud": "oaiapp_1", "exp": time.time() + 600, "nonce": self.nonce, "sub": "u"}))
        t = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(meio.encode()).digest(); k = (self.n.bit_length() + 7) // 8
        s = pow(int.from_bytes(b"\0\1" + b"\xff" * (k - len(t) - 3) + b"\0" + t, "big"), self.d, self.n).to_bytes(k, "big")
        return f"{meio}.{b64(s[:-1] + bytes([s[-1] ^ 1]) if self.adulterar else s)}"

    def openai(self, rota, corpo):
        if rota == "/.well-known/jwks.json":
            return json.dumps({"keys": [{"kty": "RSA", "kid": "k", "n": b64(self.n.to_bytes(128, "big")), "e": "AQAB"}]}).encode()
        if rota == "/api/accounts/oauth/token":
            c = dict(urllib.parse.parse_qsl(corpo.decode())); self.troca = c
            if c["grant_type"] == "refresh_token":
                self.renovacoes += 1
                if c["refresh_token"] == "velho": return 400, b'{"error": "invalid_grant"}'
            else:
                self.assertEqual(b64(hashlib.sha256(c["code_verifier"].encode()).digest()), self.aut["code_challenge"])
            return json.dumps({"access_token": f"acesso{self.renovacoes}", "refresh_token": f"renova{self.renovacoes}", "expires_in": 3600,
                               "scope": self.escopo, "id_token": self.id_token() if "code" in c else ""}).encode()
        if rota.endswith("/revoke"): return b""
        if rota == "/models": return b'{"models":[{"slug":"gpt-6.2-sol","display_name":"GPT-6.2 Sol","visibility":"list"},{"slug":"gpt-6-luna","visibility":"list"},{"slug":"gpt-6-mini","visibility":"hide"}]}'
        return responses("Olá.")

    def navegador(self, url):
        self.aut = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)); self.nonce = self.aut["nonce"]
        def voltar():
            base = self.aut["redirect_uri"]
            with self.assertRaises(urllib.error.HTTPError): urllib.request.urlopen(f"{base}?code=falso&state=outro")       # outro site não consegue se passar
            q = {"error": "access_denied"} if self.negar else {"code": "c1", "client_id": "oaiapp_1"}
            urllib.request.urlopen(f"{base}?{urllib.parse.urlencode({**q, 'state': self.aut['state']})}").read()
        threading.Thread(target=voltar, daemon=True).start()

    def entrar(self): chatgpt.entrar(abrir=self.navegador, prazo=20)

    def test_login_e_uso(self):
        self.entrar(); self.assertTrue(chatgpt.conectado())
        self.assertEqual((self.aut["client_id"], self.aut["agent_name_hint"]), ("dynamic_agent_client", "Typeless Alternative")); self.assertIn("127.0.0.1", self.aut["redirect_uri"])
        self.assertEqual(self.troca["client_id"], "oaiapp_1")
        self.assertEqual(Editor(provedores.ChatGPT()).editar("oi"), "Olá.")
        c = self.corpo(); self.assertFalse(self.PROIBIDOS & c.keys()); self.assertEqual((c["model"], c["store"], c["stream"], len(c["input"])), ("gpt-6-luna", False, True, 1))
        self.assertIn("<saida>", c["instructions"]); aparelho = self.aut["ext_agent_host_id"]
        self.entrar(); self.assertEqual((self.aut["client_id"], self.aut["ext_agent_host_id"]), ("oaiapp_1", aparelho)); self.assertNotIn("agent_name_hint", self.aut)
        self.assertEqual(provedores.listar("chatgpt"), [("gpt-6.2-sol", "GPT-6.2 Sol"), ("gpt-6-luna", "gpt-6-luna")])
        Editor(provedores.ChatGPT("gpt-6.2-sol")).editar("oi"); self.assertEqual(self.corpo()["model"], "gpt-6.2-sol")
        chatgpt.sair(); self.assertFalse(chatgpt.conectado()); self.assertEqual(self.pedidos[-1][0], "/api/accounts/oauth/revoke")

    def test_login_que_nao_vale(self):
        for campo, valor in (("negar", True), ("adulterar", True), ("escopo", "openid")):
            antes = getattr(self, campo); setattr(self, campo, valor)
            with self.subTest(campo): self.assertRaises(chatgpt.ErroLogin, self.entrar); self.assertFalse(chatgpt.conectado())
            setattr(self, campo, antes)
        self.assertRaises(chatgpt.ErroLogin, chatgpt.entrar, lambda: True, lambda _: None)

    def test_renova_sozinho_e_pede_login_quando_acaba(self):
        guardar = lambda vence, r="bom": segredos.gravar("chatgpt", {"client_id": "oaiapp_1", "access_token": "a", "refresh_token": r, "vence": vence})
        guardar(time.time() + 3000); self.assertEqual(chatgpt.token(), "a")
        guardar(time.time() + 10); self.assertEqual((chatgpt.token(), chatgpt.token(), self.renovacoes), ("acesso1", "acesso1", 1))
        self.assertEqual(segredos.ler("chatgpt")["refresh_token"], "renova1")       # cada um só vale uma vez
        guardar(0, "velho"); self.assertEqual(self.erro(provedores.ChatGPT()), "Entre de novo no ChatGPT"); self.assertFalse(chatgpt.conectado())

    def test_token_recusado_e_limite_do_plano(self):
        segredos.gravar("chatgpt", {"client_id": "oaiapp_1", "access_token": "a", "refresh_token": "bom", "vence": time.time() + 3000}); normal = self.openai
        self.respostas = lambda r, c: (401, b"{}") if r == "/responses" and self.pedidos[-1][1]["Authorization"] == "Bearer a" else normal(r, c)
        self.assertEqual(Editor(provedores.ChatGPT()).editar("oi"), "Olá."); self.assertEqual(self.renovacoes, 1)
        self.respostas = lambda r, c: (429, b'{"error":{"code":"subscription_sharing_usage_limit_exceeded","message":"x"}}') if r == "/responses" else normal(r, c)
        self.assertEqual(self.erro(provedores.ChatGPT()), "Limite do seu plano atingido")


class LoginOpenRouter(Base):
    def entrar(self, negar=False):
        def navegador(url):
            self.aut = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            local = self.aut["callback_url"].replace("localhost", "127.0.0.1")       # o urllib perde 2 s tentando IPv6
            def voltar():
                q = {"error": "access_denied"} if negar else {"code": "c1", "state": self.aut["state"]}
                if not negar:
                    with self.assertRaises(urllib.error.HTTPError): urllib.request.urlopen(local + "?code=falso&state=outro")
                urllib.request.urlopen(f"{local}?{urllib.parse.urlencode(q)}").read()
            threading.Thread(target=voltar, daemon=True).start()
        with mock.patch.object(openrouter, "SITE", self.url): openrouter.entrar(abrir=navegador, prazo=20)

    def test_guarda_a_chave_criada(self):
        self.respostas = [b'{"key": "sk-or-v1-nova", "user_id": "u"}']; self.entrar(); self.assertEqual(segredos.ler("openrouter"), "sk-or-v1-nova")
        c = self.corpo(); self.assertEqual((self.pedidos[0][0], c["code"]), ("/api/v1/auth/keys", "c1")); self.assertTrue(self.aut["callback_url"].startswith("http://localhost:"))
        self.assertEqual(b64(hashlib.sha256(c["code_verifier"].encode()).digest()), self.aut["code_challenge"])

    def test_falhas_nao_mexem_na_chave_antiga(self):
        self.respostas = [(403, b'{"error":{"code":403,"message":"Invalid code or code_verifier"}}')]; self.assertRaises(chatgpt.ErroLogin, self.entrar)
        self.assertRaises(chatgpt.ErroLogin, self.entrar, True); self.assertEqual(segredos.ler("openrouter"), "chave-openrouter")


class Transcricao(Base):
    SOM = np.sin(np.arange(16000) / 20).astype(np.float32) * .2

    def usar(self, provedor, resposta, *args):
        self.respostas = [json.dumps(resposta).encode()]
        pedir = provedores.pedir
        with mock.patch.object(nuvem, "pedir", lambda url, *a, **k: pedir(self.url + urllib.parse.urlsplit(url).path, *a, **k)):
            r = nuvem.TranscritorNuvem(provedor).transcrever(self.SOM, *args)
        self.campos = re.findall(rb'name="([^"]+)"(?:; filename="[^"]+")?\r\n(?:Content-Type: [^\r]+\r\n)?\r\n([^\r]*)', self.pedidos[-1][2])
        return r

    def test_groq(self):
        texto, palavras = self.usar("groq", {"text": " Olá, mundo (de novo).", "words": [{"word": "Olá", "start": 0, "end": .3}, {"word": "mundo", "start": .3, "end": .6},
                                    {"word": "de", "start": .7, "end": .8}, {"word": "novo", "start": .8, "end": 1}]}, "pt", ["Marina Sá"])
        self.assertEqual(texto, "Olá, mundo (de novo)."); self.assertEqual("".join(p.texto for p in palavras), texto)
        self.assertEqual([p.texto for p in palavras], ["Olá,", " mundo", " (de", " novo)."])
        c = dict(self.campos); self.assertEqual((c[b"model"], c[b"language"], c[b"prompt"]), (b"whisper-large-v3-turbo", b"pt", "Marina Sá".encode()))
        self.assertEqual(self.pedidos[-1][1]["Authorization"], "Bearer chave-groq")

    def test_grok_com_o_arquivo_por_ultimo(self):
        _, palavras = self.usar("grok", {"text": "São 3% só.", "words": [{"text": "São", "start": 0, "end": 1}, {"text": "3%", "start": 1, "end": 2}, {"text": "só.", "start": 2, "end": 3}]}, "pt", ["A", "B"])
        self.assertEqual(len(palavras), 3); self.assertEqual([n for n, _ in self.campos], [b"model", b"language", b"format", b"keyterm", b"keyterm", b"file"])

    def test_openrouter(self):
        texto, palavras = self.usar("openrouter", {"text": "Oi, Ana.", "words": [{"word": "Oi", "start": 0, "end": 1}, {"word": "Ana", "start": 1, "end": 2}]}, "pt", ["Ana"])
        c = dict(self.campos); self.assertEqual((len(palavras), self.pedidos[-1][0]), (2, "/api/v1/audio/transcriptions"))
        self.assertEqual((c[b"model"], json.loads(c[b"provider"])), (b"openai/whisper-large-v3-turbo", {"data_collection": "deny"})); self.assertEqual(self.campos[-1][0], b"file")

    def test_gemini(self):
        info = lambda t, a, b: {"type": "word_info", "text": t, "speaker": "spk:0", "start_offset": a, "end_offset": b}
        texto, palavras = self.usar("gemini", {"steps": [{"type": "model_output", "content": [{"type": "text", "text": "Oi, Ana.", "annotations": [info("Oi", "0.100s", "0.400s"), info("Ana", "0.5s", "1s")]}]}]}, "pt", ["Ana"])
        self.assertEqual((texto, [(p.inicio, p.fim, p.texto) for p in palavras]), ("Oi, Ana.", [(.1, .4, "Oi,"), (.5, 1, " Ana.")]))
        c = self.corpo(); self.assertEqual((c["model"], c["store"]), ("gemini-transcribe-1", False)); self.assertEqual(c["generation_config"]["transcription_config"]["language_codes"], ["pt-BR"])
        self.assertEqual(base64.b64decode(c["input"][0]["data"])[:4], b"RIFF"); self.assertNotIn("chave-gemini", self.pedidos[-1][0])

    def test_openai_sem_tempos(self):
        self.assertEqual(self.usar("openai", {"text": "Olá."}, None, []), ("Olá.", [])); self.assertEqual([n for n, _ in self.campos], [b"model", b"response_format", b"file"])

    def test_alinhar_desiste_se_nao_bater(self):
        self.assertEqual(nuvem.alinhar("Dois mil reais.", [(0, 1, "2.000"), (1, 2, "reais")]), [])
        self.assertEqual(nuvem.alinhar("Oi. Tudo bem?", [(0, 1, "Oi"), (1, 2, "bem")]), [])

    def test_silencio_nao_e_enviado(self):
        self.assertEqual(nuvem.TranscritorNuvem("groq").transcrever(np.zeros(16000, np.float32)), ("", [])); self.assertEqual(self.pedidos, [])


class Janela(Base):
    def test_seletor_de_modelos(self):
        import tkinter as tk
        import janela_provedores as jp
        raiz = tk.Tk(); raiz.withdraw(); self.addCleanup(raiz.destroy)
        listas = {"chatgpt": [("gpt-6.2-sol", "GPT-6.2 Sol"), ("gpt-6-luna", "GPT-6 Luna")], "local": [("a", "a"), ("b", "b")],
                  "openai": [("gpt-9", "gpt-9"), ("gpt-6-luna", "gpt-6-luna")], "grok": ErroLLM("x")}
        def listar(nome, _=None):
            if isinstance(listas[nome], Exception): raise listas[nome]
            return listas[nome]
        with mock.patch.object(jp, "listar", listar), mock.patch.object(chatgpt, "conectado", lambda: True):
            cfg = {**configuracao.PADRAO, "texto": "chatgpt", "modelos": {"chatgpt": "gpt-6.2-sol"}}
            j = jp.JanelaProvedores(raiz, cfg); t = j.texto
            def esperar():
                fim = time.time() + 10
                while t.nota["text"].startswith("Buscando") and time.time() < fim: raiz.update(); time.sleep(.01)
            def ir(nome): t.escolha.set(nome); t.montar(); esperar()
            def guardado(): c = {**cfg}; t.guardar(c); return c
            esperar(); self.assertEqual(t.modelo.get(), "GPT-6.2 Sol"); self.assertEqual(t.modelo["values"][1:], ("GPT-6.2 Sol", "GPT-6 Luna")); self.assertEqual(guardado()["modelos"]["chatgpt"], "gpt-6.2-sol")
            t.modelo.set(t.modelo["values"][0]); self.assertIsNone(guardado()["modelos"]["chatgpt"])
            ir("local"); self.assertIsNone(guardado()["modelo_llm"]); t.modelo.set("b"); self.assertEqual(guardado()["modelo_llm"], "b")
            ir("openai"); self.assertEqual(t.modelo["values"], ("gpt-6-luna  (rápido e barato)", "gpt-9")); self.assertEqual(guardado()["modelos"]["openai"], "gpt-6-luna")
            t.modelo.set("9"); t._filtrar(); self.assertEqual(t.modelo["values"], ("gpt-9",)); t.modelo.set("meu-modelo"); self.assertEqual(guardado()["modelos"]["openai"], "meu-modelo")
            ir("grok"); self.assertIn("indisponível", t.nota["text"]); self.assertEqual(guardado()["modelos"]["grok"], "grok-4.3")
            j.fechar()
        del j, t; gc.collect()

    def test_testa_avisa_e_so_salva_se_a_pessoa_insistir(self):
        import tkinter as tk
        import janela_provedores as jp
        raiz = tk.Tk(); raiz.withdraw(); self.addCleanup(raiz.destroy); salvo = []
        p = mock.patch.object(jp, "listar", lambda *_: []); p.start(); self.addCleanup(p.stop)
        cfg = configuracao.carregar(); j = jp.JanelaProvedores(raiz, cfg, lambda: salvo.append(1))
        def esperar():
            fim = time.time() + 15
            while j.aberta and j._ocupada and time.time() < fim: raiz.update(); time.sleep(.01)
        j.salvar(); self.assertIn("Escolha", j.texto.aviso["text"]); self.assertTrue(j.aberta)
        segredos.gravar("groq", None); j.transcricao.escolha.set("groq"); j.transcricao.montar(); j.texto.escolha.set("openai"); j.texto.montar()
        j.salvar(); self.assertIn("Cole", j.transcricao.aviso["text"]); self.assertEqual(self.pedidos, [])
        segredos.gravar("openrouter", None)          # uma chave colada numa metade serve à outra
        for b in j.blocos(): b.escolha.set("openrouter"); b.montar()
        self.assertTrue(all(b.falta() for b in j.blocos())); j.texto.chave.insert(0, "k"); self.assertFalse(any(b.falta() for b in j.blocos()))
        j.transcricao.escolha.set("groq"); j.transcricao.montar(); j.texto.escolha.set("openai"); j.texto.montar()
        j.transcricao.chave.insert(0, " nova-groq "); j.texto.modelo.set("gpt-6.1-terra  (mais capaz)"); pedir = provedores.pedir
        self.respostas = lambda rota, c: responses("A reunião foi para terça.") if rota == "/responses" else (401, b'{"error":{"message":"x"}}')
        with mock.patch.object(provedores.OpenAI, "URL", self.url), mock.patch.object(nuvem, "pedir", lambda url, *a, **k: pedir(self.url + "/voz", *a, **k)):
            j.salvar(); esperar()
        self.assertIn("Chave recusada", j.transcricao.aviso["text"]); self.assertIn("Funcionou", j.texto.aviso["text"]); self.assertEqual((j.aberta, salvo), (True, []))
        j.salvar(); self.assertEqual((j.aberta, salvo), (False, [1]))
        c = configuracao.carregar(); self.assertEqual((c["transcricao"], c["texto"], c["modelos"]), ("groq", "openai", {"openai": "gpt-6.1-terra"}))
        del j; gc.collect()      # as variáveis do Tk têm de sumir nesta thread
        self.assertEqual(segredos.ler("groq"), "nova-groq"); self.assertNotIn("nova-groq", configuracao.ARQUIVO.read_text(encoding="utf-8"))


class Maquina(unittest.TestCase):
    def test_faltas(self):
        bom = dict(ram=7.8, nucleos=8, avx2=True, disco=50); self.assertEqual(maquina.faltas(**bom), [])
        for ruim in ({"ram": 3.9}, {"nucleos": 2}, {"avx2": False}, {"disco": 1}):
            with self.subTest(ruim): self.assertEqual(len(maquina.faltas(**{**bom, **ruim})), 1)

    def test_escolha_do_lugar(self):
        with mock.patch.object(maquina, "faltas", lambda: []), mock.patch.object(configuracao, "carregar", lambda: {"whisper_local": None}), mock.patch("builtins.print"):
            for placa, onde in ((("RTX 3060", 12288), "GPU"), (("MX150", 2048), "CPU"), (None, "CPU")):
                with mock.patch.object(maquina, "placa_nvidia", lambda: placa): self.assertEqual(maquina.checar(), onde)


if __name__ == "__main__":
    unittest.main()
