"""Janela para escolher quem transcreve e quem escreve. Aberta pelo instalador e pelo menu do ícone.

Também roda sozinha: python janela_provedores.py
"""
import ctypes
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

import numpy as np

import chatgpt
import configuracao
import openrouter
import segredos
from nuvem import TranscritorNuvem
from provedores import ErroLLM, criar, listar
from texto import Editor

# opção -> (título, explicação, chave usada)
TRANSCRICAO = {
    "local": ("Whisper neste computador", "De graça, e o áudio não sai daqui.", None),
    "groq": ("Groq", "Whisper na nuvem. Tem uso grátis com limite diário.", "groq"),
    "openrouter": ("OpenRouter", "Whisper na nuvem, pago com os créditos da sua conta.", "openrouter"),
    "gemini": ("Gemini (Google)", "Tem uso grátis, mas nele o Google pode ler e usar o que você envia.", "gemini"),
    "grok": ("Grok (xAI)", "Cobrado por hora de áudio.", "grok"),
    "openai": ("OpenAI", "Cobrado por minuto. Não percebe o tom da voz (parênteses e ênfase).", "openai"),
}
TEXTO = {
    "chatgpt": ("ChatGPT, com a sua assinatura", "Usa o seu plano Plus ou Pro. Não precisa de chave.", None),
    "openrouter": ("OpenRouter", "Uma conta para modelos de várias empresas, paga com créditos.", "openrouter"),
    "gemini": ("Gemini, com chave", "Uso grátis (o Google pode ler e usar o que você envia) ou pago.", "gemini"),
    "openai": ("OpenAI, com chave", "Cobrado pelo uso, separado da assinatura do ChatGPT.", "openai"),
    "claude": ("Claude, com chave", "Cobrado pelo uso, separado da assinatura do Claude.", "anthropic"),
    "grok": ("Grok, com chave", "Cobrado pelo uso, separado da assinatura do Grok.", "grok"),
    "local": ("Modelo no seu computador", "Avançado: Ollama, LM Studio ou llama.cpp já instalado.", None),
}
CRIAR_CHAVE = {"groq": "https://console.groq.com/keys", "grok": "https://console.x.ai/team/default/api-keys",
               "openai": "https://platform.openai.com/api-keys", "anthropic": "https://platform.claude.com/settings/keys",
               "openrouter": "https://openrouter.ai/settings/keys", "gemini": "https://aistudio.google.com/apikey"}
MODELOS = {      # sugestões: aparecem antes da lista do provedor, e a primeira é o padrão
    "openai": [("gpt-6-luna", "rápido e barato"), ("gpt-6.1-terra", "mais capaz")],
    "claude": [("claude-opus-5-6", "melhor texto"), ("claude-sonnet-5-6", "intermediário"), ("claude-haiku-5-5", "rápido e barato")],
    "grok": [("grok-4.3", "rápido e barato")],
    "openrouter": [("openai/gpt-6-luna", "rápido e barato"), ("anthropic/claude-haiku-5.5", "rápido e barato"), ("google/gemini-3.5-flash", "mais capaz")],
    "gemini": [("gemini-3.5-flash-lite", "rápido e barato"), ("gemini-3.8-flash", "mais capaz")],
}
AUTOMATICO = {"chatgpt": "Automático (o mais leve do seu plano)", "local": "Automático (o que estiver carregado)"}
USO_CHATGPT = "https://chatgpt.com/settings/usage"
CERTO, ERRO, NEUTRO = "#1a7f43", "#b3261e", "#5f6673"


class _Bloco:
    """Uma das duas metades da janela: as opções e, embaixo, os campos da opção marcada."""

    def __init__(self, janela, titulo, opcoes, atual, bloqueadas=()):
        self.janela, self.opcoes, self.transcreve = janela, opcoes, opcoes is TRANSCRICAO
        self.escolha = tk.StringVar(value=atual or "")
        self.quadro = ttk.LabelFrame(janela.corpo, text=titulo, padding=(14, 8))
        self.quadro.pack(fill="x", pady=(0, 12))
        for nome, (rotulo, explicacao, _) in opcoes.items():
            linha = ttk.Frame(self.quadro)
            linha.pack(fill="x", pady=1)
            b = ttk.Radiobutton(linha, text=rotulo, value=nome, variable=self.escolha, command=self.montar)
            b.pack(side="left")
            if nome in bloqueadas:
                b.state(["disabled"])
                explicacao = bloqueadas[nome]
            ttk.Label(linha, text=explicacao, foreground=NEUTRO).pack(side="left", padx=(8, 0))
        self.campos = ttk.Frame(self.quadro)
        self.campos.pack(fill="x", pady=(8, 0))
        self.montar()

    def montar(self):
        for f in self.campos.winfo_children():
            f.destroy()
        self.chave = self.modelo = self.servidor = None
        nome = self.escolha.get()
        if nome:
            self._linhas(nome, self.opcoes[nome][2])
        rodape = ttk.Frame(self.campos)
        rodape.pack(fill="x", pady=(6, 0))
        self.botao = ttk.Button(rodape, text="Testar", command=self.janela.ao_testar(self))
        if nome and not (self.transcreve and nome == "local"):
            self.botao.pack(side="left")
        self.aviso = ttk.Label(rodape, wraplength=self.janela.px(520), justify="left")
        self.aviso.pack(side="left", padx=(10, 0), fill="x")

    def _linha(self, rotulo):
        linha = ttk.Frame(self.campos)
        linha.pack(fill="x", pady=2)
        ttk.Label(linha, text=rotulo, width=9).pack(side="left")
        return linha

    def _link(self, pai, rotulo, acao):
        w = ttk.Label(pai, text=rotulo, foreground="#1a5fb4", cursor="hand2")
        w.bind("<Button-1>", lambda _: acao())
        w.pack(side="left", padx=(10, 0))

    def _linhas(self, nome, chave):
        cfg = self.janela.cfg
        if nome == "openrouter":
            linha = ttk.Frame(self.campos)
            linha.pack(fill="x", pady=2)
            ttk.Button(linha, text="Entrar com o OpenRouter", command=lambda: self.janela.entrar(self, openrouter.entrar)).pack(side="left")
            ttk.Label(linha, text="Abre o navegador e cria a chave sozinho. Ou cole uma:", foreground=NEUTRO).pack(side="left", padx=10)
        if chave:
            linha = self._linha("Chave")
            self.chave = ttk.Entry(linha, show="•", width=44)
            self.chave.pack(side="left")
            self._link(linha, "Criar chave", lambda: webbrowser.open(CRIAR_CHAVE[chave]))
            if segredos.ler(chave):
                self._link(linha, "Apagar a que está salva", lambda: (segredos.gravar(chave, None), self.montar()))
                ttk.Label(self.campos, foreground=NEUTRO,
                          text="Já existe uma chave salva. Deixe o campo vazio para continuar com ela.").pack(anchor="w")
        if self.transcreve:
            return
        if nome == "local":
            linha = self._linha("Endereço")
            self.servidor = ttk.Entry(linha, width=44)
            self.servidor.insert(0, cfg["servidor_llm"])
            self.servidor.pack(side="left")
            self.servidor.bind("<FocusOut>", lambda _: self.listar())
        elif nome == "chatgpt":
            linha = ttk.Frame(self.campos)
            linha.pack(fill="x", pady=2)
            if chatgpt.conectado():
                ttk.Label(linha, text="Conectado: usando o seu plano do ChatGPT.", foreground=CERTO).pack(side="left")
                self._link(linha, "Ver o uso", lambda: webbrowser.open(USO_CHATGPT))
                self._link(linha, "Desconectar", self.janela.sair_do_chatgpt)
            else:
                tk.Button(linha, text="Continue with ChatGPT", bg="#000000", fg="#ffffff", activebackground="#2b2b2b",
                          activeforeground="#ffffff", relief="flat", padx=14, pady=5, cursor="hand2",
                          command=lambda: self.janela.entrar(self, chatgpt.entrar)).pack(side="left")
                ttk.Label(linha, text="Abre o navegador para você entrar na sua conta.", foreground=NEUTRO).pack(side="left", padx=10)
                return
        self._seletor(nome, cfg["modelo_llm"] if nome == "local" else cfg["modelos"].get(nome))

    # ---------- modelo ----------
    def _seletor(self, nome, salvo):
        linha = self._linha("Modelo")
        self.modelo = ttk.Combobox(linha, width=52, height=16)
        self.modelo.pack(side="left")
        self.nota = ttk.Label(linha, foreground=NEUTRO)
        self.nota.pack(side="left", padx=(10, 0))
        self._oferecer(nome, [])
        self.modelo.set(self._rotulo(salvo))
        if nome == "chatgpt":
            self.modelo.state(["readonly"])         # só valem os do plano
        else:                                       # nos outros dá para digitar: filtra a lista, ou usa o nome digitado
            self.modelo.bind("<KeyRelease>", lambda _: self._filtrar())
            self.modelo.bind("<<ComboboxSelected>>", lambda _: self.modelo.config(values=list(self.modelos)))
        self.servidor_listado = None
        self.listar()

    def _oferecer(self, nome, lista):
        """Monta self.modelos: o que aparece -> nome do modelo (None = automático)."""
        notas = dict(MODELOS.get(nome, ()))
        existentes = {m for m, _ in lista}
        self.modelos = {AUTOMATICO[nome]: None} if nome in AUTOMATICO else {}
        self.modelos |= {f"{m}  ({nota})": m for m, nota in notas.items() if not lista or m in existentes}
        self.modelos |= {rotulo: m for m, rotulo in lista if m not in notas}
        self.modelo.config(values=list(self.modelos))

    def _rotulo(self, modelo):
        return next((r for r, m in self.modelos.items() if m == modelo), modelo) or next(iter(self.modelos))

    def _modelo_escolhido(self):
        texto = self.modelo.get().strip()
        return self.modelos[texto] if texto in self.modelos else (texto.split() or [None])[0]

    def _filtrar(self):
        busca = self.modelo.get().strip().lower()
        self.modelo.config(values=[r for r in self.modelos if busca in r.lower()] or list(self.modelos))

    def listar(self):
        """Busca no provedor os modelos que esta pessoa pode usar. Sem chave ou sem rede, ficam as sugestões."""
        nome, caixa, nota = self.escolha.get(), self.modelo, getattr(self, "nota", None)
        if not caixa or (nome not in ("chatgpt", "local", "openrouter") and not segredos.ler(self.opcoes[nome][2])):
            return
        servidor = self.servidor.get().strip() if self.servidor else None
        if servidor is not None:
            if servidor == self.servidor_listado or not servidor.startswith(("http://", "https://")):
                return
            self.servidor_listado = servidor
        nota.config(text="Buscando a lista...")

        def depois(r):
            if self.modelo is not caixa:        # já trocou de opção
                return
            if isinstance(r, Exception) or not r:
                nota.config(text="Lista indisponível agora." if nome == "chatgpt" else "Lista indisponível: digite o nome.")
                return
            escolhido = self._modelo_escolhido()
            self._oferecer(nome, r)
            caixa.set(self._rotulo(escolhido))
            nota.config(text="Digite para filtrar." if len(r) > 30 else "")
        self.janela.buscar(lambda: listar(nome, servidor), depois)

    def dizer(self, texto, cor=NEUTRO):
        self.aviso.config(text=texto, foreground=cor)

    def falta(self):
        """O que ainda não foi preenchido, ou None."""
        nome = self.escolha.get()
        if not nome:
            return "Escolha uma opção."
        chave = self.opcoes[nome][2]
        if chave and not segredos.ler(chave) and not any(        # a mesma chave serve às duas metades
                b.chave and b.chave.get().strip() and b.opcoes[b.escolha.get()][2] == chave for b in self.janela.blocos()):
            return "Cole a sua chave no campo acima."
        if nome == "chatgpt" and not chatgpt.conectado():
            return "Entre com a sua conta do ChatGPT primeiro."
        if nome == "local" and self.servidor and not self.servidor.get().strip().startswith(("http://", "https://")):
            return "O endereço precisa começar com http://"
        return None

    def guardar(self, cfg):
        """Passa a escolha para cfg. A chave vai para o cofre, nunca para o config.json."""
        nome = self.escolha.get()
        if self.chave and self.chave.get().strip():
            segredos.gravar(self.opcoes[nome][2], self.chave.get().strip())
        if self.transcreve:
            cfg["transcricao"] = nome
            return
        cfg["texto"] = nome
        if nome == "local":
            cfg["servidor_llm"], cfg["modelo_llm"] = self.servidor.get().strip(), self._modelo_escolhido()
        elif self.modelo:
            cfg["modelos"] = {**cfg["modelos"], nome: self._modelo_escolhido()}


class JanelaProvedores:
    def __init__(self, raiz, cfg, ao_salvar=lambda: None, ao_fechar=lambda: None):
        self.cfg, self.ao_salvar, self.ao_fechar = cfg, ao_salvar, ao_fechar
        self.aberta, self._ocupada, self._insistir = True, False, False
        self._fila = queue.Queue()          # o Tk só pode ser usado na thread principal
        self.escala = raiz.winfo_fpixels("1i") / 96
        j = self.janela = tk.Toplevel(raiz)
        j.title("Typeless Alternative: provedores")
        j.resizable(False, False)
        j.protocol("WM_DELETE_WINDOW", self.fechar)
        self.corpo = ttk.Frame(j, padding=18)
        self.corpo.pack()
        bloqueio = {} if cfg["whisper_local"] else {"local": "Não disponível: este PC não passou no teste do instalador."}
        self.transcricao = _Bloco(self, "1. Transcrição: a sua voz vira texto", TRANSCRICAO, cfg["transcricao"], bloqueio)
        self.texto = _Bloco(self, "2. Texto: limpar, formatar, traduzir e responder", TEXTO, cfg["texto"])
        ttk.Label(self.corpo, foreground=NEUTRO, justify="left", wraplength=self.px(640), text=(
            "Fora das opções “neste computador”, o que você fala é enviado ao provedor escolhido. As chaves ficam cifradas "
            "neste PC. A Anthropic, a xAI e o Google não deixam programas como este usarem as assinaturas do Claude, do Grok e "
            "do Antigravity: com eles, só por chave. O Google AI Pro e o Ultra dão créditos mensais para a chave do Gemini.")).pack(anchor="w")
        rodape = ttk.Frame(self.corpo)
        rodape.pack(fill="x", pady=(12, 0))
        self.botao_salvar = ttk.Button(rodape, text="Salvar", command=self.salvar)
        self.botao_salvar.pack(side="right")
        ttk.Button(rodape, text="Cancelar", command=self.fechar).pack(side="right", padx=8)
        j.update_idletasks()
        x, y = (j.winfo_screenwidth() - j.winfo_reqwidth()) // 2, (j.winfo_screenheight() - j.winfo_reqheight()) // 3
        j.geometry(f"+{x}+{max(0, y)}")
        j.lift()
        j.focus_force()
        self._bombear()

    def px(self, n):
        return round(n * self.escala)

    def _bombear(self):
        while self.aberta:
            try:
                self._fila.get_nowait()()
            except queue.Empty:
                self._proximo = self.janela.after(60, self._bombear)
                return

    def _em_segundo_plano(self, trabalho, depois):
        """Como buscar, mas com os botões travados até terminar."""
        self._ocupar(True)
        self.buscar(trabalho, lambda r: (self._ocupar(False), depois(r)))

    def buscar(self, trabalho, depois):
        """trabalho() fora da interface; depois(resultado ou exceção) de volta nela."""
        def rodar():
            try:
                r = trabalho()
            except Exception as e:
                r = e
            self._fila.put(lambda: depois(r))
        threading.Thread(target=rodar, daemon=True).start()

    def _ocupar(self, sim):
        self._ocupada = sim
        for b in (self.botao_salvar, self.transcricao.botao, self.texto.botao):
            if b.winfo_exists():
                b.state(["disabled" if sim else "!disabled"])

    def blocos(self):
        return self.transcricao, self.texto

    # ---------- login no navegador ----------
    def entrar(self, bloco, login):
        if self._ocupada:
            return
        bloco.dizer("Esperando você entrar no navegador...")

        def depois(r):
            for b in self.blocos():
                if b.escolha.get() == bloco.escolha.get():      # o login do OpenRouter vale para as duas metades
                    b.montar()
            bloco.dizer(f"Não deu certo: {r}." if isinstance(r, Exception) else "Conectado.", ERRO if isinstance(r, Exception) else CERTO)
            self.janela.lift()
        self._em_segundo_plano(lambda: login(cancelado=lambda: not self.aberta), depois)

    def sair_do_chatgpt(self):
        if not self._ocupada:
            self._em_segundo_plano(chatgpt.sair, lambda _: self.texto.montar())

    # ---------- testar e salvar ----------
    def _teste(self, bloco):
        """Função que confere o provedor com um pedido de verdade e devolve a frase de sucesso."""
        cfg = {**self.cfg}
        bloco.guardar(cfg)
        inicio = time.perf_counter()

        def transcrever():
            if cfg["transcricao"] != "local":
                ruido = np.random.default_rng(0).normal(0, .01, 16000).astype(np.float32)
                TranscritorNuvem(cfg["transcricao"]).transcrever(ruido, "pt")
            return "Funcionou."

        def escrever():
            texto = Editor(criar(cfg)).editar("é então tipo assim a reunião foi pra terça né")
            return f"Funcionou em {time.perf_counter() - inicio:.1f} s: “{texto}”".replace(".", ",", 1)
        return transcrever if bloco.transcreve else escrever

    @staticmethod
    def _explicar(erro):
        return f"{erro.curto}. {erro}" if isinstance(erro, ErroLLM) else str(erro)

    def ao_testar(self, bloco):
        def testar():
            if falta := bloco.falta():
                bloco.dizer(falta, ERRO)
                return
            bloco.dizer("Testando...")

            def depois(r):
                ruim = isinstance(r, Exception)
                bloco.dizer(self._explicar(r)[:300] if ruim else r, ERRO if ruim else CERTO)
                if not ruim:
                    bloco.listar()          # a chave pode ter acabado de ser guardada
            self._em_segundo_plano(self._teste(bloco), depois)
        return testar

    def salvar(self):
        blocos = self.blocos()
        faltas = [b.falta() for b in blocos]
        for b, falta in zip(blocos, faltas):
            b.dizer(falta or "", ERRO)
        if any(faltas):
            return
        if self._insistir:
            self._concluir()
            return
        testes = [self._teste(b) for b in blocos]
        for b in blocos:
            b.dizer("Testando...")

        def rodar():
            resultados = []
            for t in testes:
                try:
                    resultados.append(t())
                except Exception as e:
                    resultados.append(e)
            return resultados

        def depois(resultados):
            if isinstance(resultados, Exception):
                resultados = [resultados] * 2
            for b, r in zip(blocos, resultados):
                ruim = isinstance(r, Exception)
                b.dizer(self._explicar(r)[:300] if ruim else r, ERRO if ruim else CERTO)
            if any(isinstance(r, Exception) for r in resultados):
                self._insistir = True
                self.botao_salvar.config(text="Salvar mesmo assim")
            else:
                self._concluir()
        self._em_segundo_plano(rodar, depois)

    def _concluir(self):
        self.transcricao.guardar(self.cfg)
        self.texto.guardar(self.cfg)
        configuracao.salvar(self.cfg)
        self.ao_salvar()
        self.fechar()

    def fechar(self):
        if not self.aberta:
            return
        self.aberta = False
        self.janela.after_cancel(self._proximo)
        self.janela.destroy()
        self.ao_fechar()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass
    cfg = configuracao.carregar()
    if "--se-faltar" in sys.argv and cfg["transcricao"] and cfg["texto"]:
        print("  Já escolhidos. Para mudar, use Provedores..., no menu do programa.")
        return 0
    print("  Escolha na janela que abriu. Se fechar sem salvar, ela volta quando você iniciar o programa.", flush=True)
    raiz = tk.Tk()
    raiz.withdraw()
    salvo = []
    JanelaProvedores(raiz, cfg, lambda: salvo.append(1), raiz.quit)
    raiz.mainloop()
    return 0 if salvo else 1


if __name__ == "__main__":
    sys.exit(main())
