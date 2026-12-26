"""Provedores do modelo de texto: ChatGPT (assinatura), OpenAI, Claude, Grok, OpenRouter, Gemini ou um servidor próprio.

Todos têm gerar(mensagens, max_tokens, ao_receber) -> (texto, motivo). mensagens começa pela de sistema;
ao_receber(texto_até_agora) pode devolver False para parar; motivo é "stop" quando a resposta veio inteira.
"""
import http.client
import json
import urllib.error
import urllib.request

import chatgpt
import segredos

SEM_RESPOSTA = "Modelo fora do ar"
POR_CODIGO = {401: "Chave recusada", 403: "Chave sem permissão", 404: "Modelo não encontrado",
              429: "Limite de uso atingido", 402: "Sem crédito no provedor", 529: "Provedor sobrecarregado"}


class ErroLLM(Exception):
    """curto cabe na pílula; a mensagem completa só aparece na janela de provedores."""

    def __init__(self, mensagem, curto=None, codigo=None):
        super().__init__(mensagem)
        self.codigo, self.nome = codigo, None        # código HTTP e nome do erro, quando o servidor respondeu
        self.curto = curto or POR_CODIGO.get(codigo, SEM_RESPOSTA)

    @property
    def para_log(self):
        """Sem a mensagem do provedor, que pode repetir o que a pessoa falou."""
        if self.codigo or not self.__cause__:
            return f"{self.curto} (HTTP {self.codigo or '-'}, {self.nome or '-'})"
        causa = getattr(self.__cause__, "reason", None) or self.__cause__      # falha de rede
        return f"{self.curto} ({type(causa).__name__})"


def _detalhe(corpo: bytes):
    """(código, mensagem) de um erro, nos formatos que os provedores usam."""
    try:
        erro = json.loads(corpo)
        erro = erro[0] if isinstance(erro, list) else erro      # o Google manda uma lista
        erro = erro.get("error") or erro.get("detail") or erro
        if isinstance(erro, dict):
            return erro.get("code"), str(erro.get("message") or erro)[:300]
        return None, str(erro)[:300]
    except (ValueError, AttributeError, IndexError):
        return None, corpo[:300].decode(errors="replace")


def pedir(url, corpo=None, cabecalhos=(), prazo=60, ler=json.load, proxy=True):
    """GET, ou POST se houver corpo (dict vira JSON). Erros viram ErroLLM."""
    dados = json.dumps(corpo).encode() if isinstance(corpo, dict) else corpo
    req = urllib.request.Request(url, dados, {"Content-Type": "application/json", "User-Agent": "typeless-alternative",
                                              **dict(cabecalhos)})
    # sem proxy só no servidor local, porque um proxy corporativo quebraria a chamada
    abridor = urllib.request.build_opener(*([] if proxy else [urllib.request.ProxyHandler({})]))
    try:
        with abridor.open(req, timeout=prazo) as r:
            return ler(r)
    except urllib.error.HTTPError as e:
        codigo, mensagem = _detalhe(e.read())
        # a xAI e o Google usam 400 para chave errada, e a OpenAI repete parte da chave na mensagem, que apareceria na tela
        chave_ruim = e.code == 401 or (e.code == 400 and "api key" in mensagem.lower())
        erro = ErroLLM(f"HTTP {e.code}: {'credencial recusada' if chave_ruim else mensagem}", codigo=401 if chave_ruim else e.code)
        erro.nome = codigo
        raise erro from e
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise ErroLLM(str(e), "Sem conexão com o provedor" if proxy else None) from e


def _eventos(resposta):
    for linha in resposta:
        if linha.startswith(b"data:"):
            dado = linha[5:].strip()
            if dado == b"[DONE]":
                yield None
            elif dado:
                yield json.loads(dado)


class _HTTP:
    aquece = False          # pedidos de aquecimento só fazem sentido (e só são de graça) no próprio computador
    TENTATIVAS = ({},)      # campos opcionais, do melhor para o que qualquer servidor aceita

    def __init__(self, modelo=None):
        self.modelo = modelo
        self._aceita = 0

    def _enviar(self, corpo, ler):
        """Se o servidor recusar os campos opcionais, tenta a combinação seguinte e se lembra da que funcionou."""
        for i in range(self._aceita, len(self.TENTATIVAS)):
            try:
                resultado = self._pedir(corpo | self.TENTATIVAS[i], ler)
            except ErroLLM as e:
                if e.codigo not in (400, 422) or i == len(self.TENTATIVAS) - 1:
                    raise
            else:
                self._aceita = i
                return resultado


class ChatCompletions(_HTTP):
    """API de conversa que quase todos os servidores imitam."""
    AMOSTRAGEM = {"temperature": 0.2, "top_p": 0.8}
    FOLGA = 0               # tokens a mais, quando o modelo gasta parte do limite raciocinando

    def gerar(self, mensagens, max_tokens, ao_receber=lambda _: True):
        partes, motivo = [], None

        def ler(resposta):
            nonlocal motivo
            for evento in _eventos(resposta):
                if evento is None:
                    motivo = motivo or "stop"
                    return
                if evento.get("error"):
                    codigo, mensagem = _detalhe(json.dumps(evento).encode())
                    raise ErroLLM(mensagem, codigo=codigo if isinstance(codigo, int) else None)
                for escolha in evento.get("choices") or []:
                    parte = (escolha.get("delta") or {}).get("content")
                    motivo = escolha.get("finish_reason") or motivo
                    if parte:
                        partes.append(parte)
                        if ao_receber("".join(partes)) is False:
                            motivo = "stop"
                            return

        self._enviar({"model": self._modelo_em_uso(), "messages": mensagens, "max_tokens": max_tokens + self.FOLGA,
                      "stream": True, **self.AMOSTRAGEM}, ler)
        return "".join(partes), motivo


class Local(ChatCompletions):
    """llama.cpp (llama-server), Ollama, LM Studio ou outro servidor compatível."""
    aquece = True
    # sem raciocínio, para responder rápido: o primeiro campo é do Ollama, o segundo do llama-server
    TENTATIVAS = ({"reasoning_effort": "none", "chat_template_kwargs": {"enable_thinking": False}, "top_k": 20,
                   "cache_prompt": True}, {})

    def __init__(self, servidor, modelo=None):
        super().__init__(modelo)
        self.servidor = servidor.rstrip("/")

    def _pedir(self, corpo, ler):
        return pedir(self.servidor + "/chat/completions", corpo, prazo=120, ler=ler, proxy=False)

    def _modelo_em_uso(self):
        """Aproveita o modelo que o servidor diz já ter carregado (llama-server), para não derrubar outro cliente."""
        lista = pedir(self.servidor + "/models", prazo=5, proxy=False).get("data") or []
        modelos = [m for m in lista if "embed" not in m["id"].lower()]
        for m in modelos:
            if (m.get("status") or {}).get("value") in ("loaded", "loading"):
                return m["id"]
        if self.modelo:
            return self.modelo
        if not modelos:
            raise ErroLLM("o servidor não tem nenhum modelo")
        return modelos[0]["id"]


def _chave(nome):
    chave = segredos.ler(nome)
    if not chave:
        raise ErroLLM(f"falta a chave: {nome}", "Falta a chave do provedor")
    return chave


class _ComChave(ChatCompletions):
    def _modelo_em_uso(self):
        return self.modelo or self.PADRAO

    def _pedir(self, corpo, ler):
        return pedir(self.URL, corpo, {"Authorization": f"Bearer {_chave(self.CHAVE)}"}, ler=ler)


class Grok(_ComChave):
    URL, CHAVE, PADRAO = "https://api.x.ai/v1/chat/completions", "grok", "grok-4.3"
    TENTATIVAS = ({"reasoning_effort": "none"}, {"reasoning_effort": "low"}, {})


class OpenRouter(_ComChave):
    """Um intermediário para modelos de várias empresas."""
    URL, CHAVE, PADRAO = "https://openrouter.ai/api/v1/chat/completions", "openrouter", "openai/gpt-6-luna"
    SEM_COLETA = {"data_collection": "deny"}        # só empresas que não guardam nem treinam com o que é enviado
    TENTATIVAS = ({"provider": SEM_COLETA, "reasoning": {"effort": "none"}},
                  {"provider": SEM_COLETA, "reasoning": {"effort": "low"}}, {"provider": SEM_COLETA})
    FOLGA = 2000


class Gemini(_ComChave):
    URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    CHAVE, PADRAO = "gemini", "gemini-3.5-flash-lite"
    TENTATIVAS = ({"reasoning_effort": "minimal"}, {"reasoning_effort": "low"}, {})
    AMOSTRAGEM, FOLGA = {}, 2000         # o Google pede para não mandar temperature nem top_p


class OpenAI(_HTTP):
    """Responses API, com chave."""
    URL = "https://api.openai.com/v1"
    TENTATIVAS = ({"reasoning": {"effort": "none"}}, {"reasoning": {"effort": "low"}}, {})

    def _autorizacao(self):
        return {"Authorization": f"Bearer {_chave('openai')}"}

    def _pedir(self, corpo, ler):
        return pedir(self.URL + "/responses", corpo, self._autorizacao(), ler=ler)

    def _corpo(self, mensagens, max_tokens):
        return {"model": self.modelo or "gpt-6-luna", "instructions": mensagens[0]["content"], "input": mensagens[1:],
                "max_output_tokens": max_tokens + 2000, "store": False, "stream": True}       # a folga é para o raciocínio

    def gerar(self, mensagens, max_tokens, ao_receber=lambda _: True):
        partes, motivo = [], None

        def ler(resposta):
            nonlocal motivo
            for evento in _eventos(resposta):
                tipo = (evento or {}).get("type")
                if tipo == "response.output_text.delta":
                    partes.append(evento["delta"])
                    if ao_receber("".join(partes)) is False:
                        motivo = "stop"
                        return
                elif tipo == "response.completed":
                    motivo = "stop"
                    return
                elif tipo == "response.incomplete":
                    motivo = "length"
                    return
                elif tipo in ("response.failed", "error"):
                    erro = (evento.get("response") or evento).get("error") or evento
                    raise self._erro(erro.get("code"), str(erro.get("message") or erro)[:300])

        self._enviar(self._corpo(mensagens, max_tokens), ler)
        return "".join(partes), motivo

    @staticmethod
    def _erro(nome, mensagem, codigo=None):
        curto = {"insufficient_quota": "Sem crédito na OpenAI", "rate_limit_exceeded": POR_CODIGO[429]}.get(nome)
        return ErroLLM(f"{nome}: {mensagem}", curto, codigo)


class ChatGPT(OpenAI):
    """A mesma API, paga pelo plano Plus ou Pro de quem entrou. O plano recusa alguns campos (ex.: max_output_tokens)."""
    TENTATIVAS = ({"reasoning": {"effort": "low"}}, {})
    CURTOS = {"subscription_sharing_usage_limit_exceeded": "Limite do seu plano atingido",
              "subscription_sharing_user_not_eligible": "Seu plano não dá acesso",
              "subscription_sharing_invalid_user": "Entre de novo no ChatGPT"}

    @staticmethod
    def _token(renovar=False):
        try:
            return chatgpt.token(renovar)
        except chatgpt.ErroLogin as e:
            raise ErroLLM(str(e), "Entre de novo no ChatGPT" if "de novo" in str(e) else "Sem conexão com a OpenAI") from e

    def _pedir(self, corpo, ler, rota="/responses"):
        for renovar in (False, True):
            try:
                return pedir(self.URL + rota, corpo, {"Authorization": f"Bearer {self._token(renovar)}"}, ler=ler)
            except ErroLLM as e:
                if e.codigo == 401 and not renovar:
                    continue
                if curto := self.CURTOS.get(e.nome):
                    e.curto = curto
                elif e.codigo == 401:
                    e.curto = "Entre de novo no ChatGPT"
                raise

    @classmethod
    def _erro(cls, nome, mensagem, codigo=None):
        return ErroLLM(f"{nome}: {mensagem}", cls.CURTOS.get(nome), codigo)

    def _modelo_em_uso(self):
        """O plano decide os modelos. Para limpar texto, o mais leve basta e gasta menos do limite."""
        if not self.modelo:
            nomes = [m["slug"] for m in self._pedir(None, json.load, "/models").get("models") or [] if m.get("visibility") == "list"]
            if not nomes:
                raise ErroLLM("o plano não oferece nenhum modelo", "Seu plano não dá acesso")
            self.modelo = next((n for leve in ("luna", "mini", "terra") for n in nomes if leve in n), nomes[0])
        return self.modelo

    def _corpo(self, mensagens, max_tokens):
        sistema, *exemplos, pedido = mensagens
        instrucoes = sistema["content"]
        if exemplos:            # o plano só garante mensagens do usuário, então os exemplos vão nas instruções
            instrucoes += "\n\nExemplos de entrada e saída:" + "".join(
                f"\n\n<entrada>\n{e['content']}\n</entrada>\n<saida>\n{s['content']}\n</saida>"
                for e, s in zip(exemplos[::2], exemplos[1::2]))
        return {"model": self._modelo_em_uso(), "instructions": instrucoes, "store": False, "stream": True,
                "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": pedido["content"]}]}]}


class Claude:
    aquece = False
    URL = "https://api.anthropic.com"       # explícito, para uma variável de ambiente não desviar os pedidos

    def __init__(self, modelo=None):
        self.modelo = modelo or "claude-opus-5-6"
        self._cliente = None

    def _usar(self):
        import anthropic        # demora a carregar: só quando é usado
        chave = _chave("anthropic")
        if self._cliente is None or self._cliente.api_key != chave:
            self._cliente = anthropic.Anthropic(api_key=chave, base_url=self.URL, timeout=60, max_retries=1)
        return anthropic, self._cliente

    def gerar(self, mensagens, max_tokens, ao_receber=lambda _: True):
        anthropic, cliente = self._usar()
        sistema, *meio, pedido = mensagens
        # tudo menos o último pedido se repete: fica em cache no provedor e sai mais barato e mais rápido
        cache = {"cache_control": {"type": "ephemeral"}}
        blocos = [{"type": "text", "text": sistema["content"], **({} if meio else cache)}]
        if meio:
            meio = [*meio[:-1], {"role": meio[-1]["role"], "content": [{"type": "text", "text": meio[-1]["content"], **cache}]}]
        # se o filtro de segurança recusar por engano, a própria Anthropic refaz o pedido com outro modelo
        reserva = {} if "haiku" in self.modelo else {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        texto = ""
        try:
            with cliente.beta.messages.stream(
                    model=self.modelo, max_tokens=max_tokens + 8000, system=blocos, messages=[*meio, pedido],
                    output_config={"effort": "low"}, **reserva) as fluxo:       # a folga em max_tokens é para o raciocínio
                for parte in fluxo.text_stream:
                    texto += parte
                    if ao_receber(texto) is False:
                        return texto, "stop"
                motivo = fluxo.get_final_message().stop_reason
        except anthropic.APIStatusError as e:
            sem_credito = "credit balance" in str(e.message)
            raise ErroLLM(f"HTTP {e.status_code}: {str(e.message)[:300]}", "Sem crédito na Anthropic" if sem_credito else None,
                          e.status_code) from e
        except anthropic.APIConnectionError as e:
            raise ErroLLM(str(e), "Sem conexão com o provedor") from e
        except anthropic.AnthropicError as e:
            raise ErroLLM(str(e)[:300]) from e
        if motivo == "refusal":
            raise ErroLLM("o Claude recusou o pedido", "O Claude recusou este texto")
        return texto, {"end_turn": "stop", "max_tokens": "length"}.get(motivo, motivo)


def criar(cfg):
    """O provedor de texto escolhido no config.json."""
    escolha = cfg["texto"]
    if escolha == "local":
        return Local(cfg["servidor_llm"], cfg["modelo_llm"])
    if escolha not in TIPOS:
        raise ErroLLM("nenhum provedor de texto escolhido", "Escolha um provedor de texto")
    return TIPOS[escolha](cfg["modelos"].get(escolha))


TIPOS = {"chatgpt": ChatGPT, "openai": OpenAI, "claude": Claude, "grok": Grok, "openrouter": OpenRouter, "gemini": Gemini}
