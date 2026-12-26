"""Typeless Alternative: fale, e o texto sai limpo, formatado ou traduzido no programa em foco. Ou pergunte, e leia a resposta."""
import ctypes
import logging
import os
import queue
import threading
import time
import tkinter as tk
from logging.handlers import RotatingFileHandler

import pystray
from PIL import Image, ImageDraw

import colar
import configuracao
import provedores
import tom
from atalho import TECLAS, GanchoTeclado, GestoTecla
from indicador import Indicador
from janela_provedores import JanelaProvedores
from nuvem import TranscritorNuvem
from painel import Painel
from provedores import ErroLLM
from texto import Editor
from voz import TAXA, Gravador, Transcritor, microfones

IDIOMAS = ["inglês", "inglês britânico", "espanhol", "português do Brasil", "francês", "alemão", "italiano",
           "japonês", "chinês simplificado"]
NOMES_TECLA = {"ALT_DIREITA": "Alt direito", "CTRL_DIREITA": "Ctrl direito", "F8": "F8", "F9": "F9", "PAUSE": "Pause"}

INTERVALO_MANTER_S = 600     # menor que o tempo ocioso usual dos servidores (llama-server configurado para 15 min)

log = logging.getLogger("typeless-alternative")      # só erros e tempos: o que foi falado nunca vai para o log


class Selecao:
    """Lê o texto selecionado assim que o usuário solta as teclas, enquanto ele ainda está falando."""

    def __init__(self, prazo):
        self._texto, self._janela = "", colar.janela_em_foco()
        self._fio = threading.Thread(target=self._ler, args=(prazo,), daemon=True)
        self._fio.start()

    def _ler(self, prazo):
        try:
            self._texto = colar.ler_selecao(prazo)
        except OSError as e:
            log.warning("não foi possível ler a seleção: %s", e)

    def esperar(self):
        self._fio.join(5)
        return self._texto, self._janela


class App:
    def __init__(self):
        self.cfg = configuracao.carregar()
        self.raiz = tk.Tk()
        self.raiz.withdraw()
        self.gravador = Gravador(self.cfg["microfone"])
        self.transcritor = self.editor = None
        self.preparo = threading.Lock()
        self.ligado = False                # o atalho e as threads começam uma vez só, quando há provedores
        self.provedores = None             # a janela, se estiver aberta
        self.pendente = None               # gravação que não pôde ser transcrita, para tentar de novo
        self.indicador = Indicador(self.raiz, lambda: self.gravador.nivel)
        self.painel = Painel(self.raiz, colar.copiar, self._inserir)
        self.interface = queue.Queue()     # o Tk só pode ser usado na thread principal
        self.comandos = queue.Queue()      # iniciar/encerrar/cancelar, fora do gancho do teclado
        self.trabalhos = queue.Queue()
        self.ultimo_texto = self.ultima_transcricao = self.ultima_com_tom = ""
        self.manter_agora = threading.Event()
        self.sessao = 0
        self.gravando = False
        self.gesto = GestoTecla(TECLAS[self.cfg["tecla"]],
                                lambda modo: self.comandos.put(("iniciar", modo)),
                                lambda: self.comandos.put(("encerrar", None)),
                                lambda: self.comandos.put(("cancelar", None)),
                                lambda modo: self.comandos.put(("mudar", modo)),
                                self._esc)
        self.gancho = GanchoTeclado(self.gesto)
        self.bandeja = pystray.Icon("typeless-alternative", self._icone(), "Typeless Alternative", self._menu())

    # ---------- interface ----------
    def mostrar(self, modo, rotulo, sumir_ms=None):
        self.interface.put(lambda: self.indicador.mostrar(modo, rotulo, sumir_ms))

    def _esc(self):
        """Esc fora de uma gravação fecha a resposta, se houver uma aberta."""
        if not self.painel.aberto:
            return False
        self.painel.aberto = False
        self.interface.put(self.painel.fechar)
        return True

    def _inserir(self, texto):
        threading.Thread(target=colar.colar, args=(texto,), daemon=True).start()

    def _bombear(self):
        while True:
            try:
                self.interface.get_nowait()()
            except queue.Empty:
                break
        self.raiz.after(30, self._bombear)

    @staticmethod
    def _icone():
        img = Image.new("RGBA", (64, 64))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((22, 6, 42, 38), 10, fill="#ff5c5c")
        d.arc((14, 18, 50, 48), 0, 180, fill="#f2f3f5", width=5)
        d.line((32, 48, 32, 58), fill="#f2f3f5", width=5)
        return img

    def _menu(self):
        def opcao(chave, valor, rotulo, depois=None):
            def escolher(*_):
                self.cfg[chave] = valor
                configuracao.salvar(self.cfg)
                if depois:
                    depois()
            return pystray.MenuItem(rotulo, escolher, checked=lambda _: self.cfg[chave] == valor, radio=True)

        def trocar_tecla():
            self.gesto.vk = TECLAS[self.cfg["tecla"]]

        def trocar_microfone():
            self.gravador.microfone = self.cfg["microfone"]

        def alternar_manter(*_):
            self.cfg["manter_llm_carregado"] = not self.cfg["manter_llm_carregado"]
            configuracao.salvar(self.cfg)
            self.manter_agora.set()

        def alternar_tom(*_):
            self.cfg["perceber_tom"] = not self.cfg["perceber_tom"]
            configuracao.salvar(self.cfg)

        S, M = pystray.Menu.SEPARATOR, pystray.MenuItem
        return pystray.Menu(
            M("Traduzir para", pystray.Menu(*[opcao("idioma_destino", i, i.capitalize()) for i in IDIOMAS])),
            M("Eu falo em", pystray.Menu(opcao("idioma_fala", "pt", "Português"), opcao("idioma_fala", "en", "Inglês"),
                                         opcao("idioma_fala", "es", "Espanhol"),
                                         opcao("idioma_fala", None, "Detectar automaticamente"))),
            M("Microfone", pystray.Menu(opcao("microfone", None, "Padrão do Windows", trocar_microfone),
                                        *[opcao("microfone", n, n, trocar_microfone) for n in microfones()])),
            M("Tecla de atalho", pystray.Menu(*[opcao("tecla", k, n, trocar_tecla) for k, n in NOMES_TECLA.items()])),
            M("Perceber o tom da fala", alternar_tom, checked=lambda _: self.cfg["perceber_tom"]),
            M("Manter o modelo carregado", alternar_manter, checked=lambda _: self.cfg["manter_llm_carregado"],
              visible=lambda _: self.cfg["texto"] == "local"),
            M("Provedores...", lambda *_: self.interface.put(self.abrir_provedores)),
            S,
            M("Tentar de novo a gravação que falhou", lambda *_: self._tentar_de_novo()),
            M("Copiar último texto", lambda *_: self.ultimo_texto and colar.copiar(self.ultimo_texto)),
            M("Copiar última transcrição bruta",
              lambda *_: self.ultima_transcricao and colar.copiar(self.ultima_transcricao)),
            M("Copiar última transcrição com as marcas de tom",
              lambda *_: self.ultima_com_tom and colar.copiar(self.ultima_com_tom)),
            M("Abrir config.json", lambda *_: os.startfile(configuracao.ARQUIVO)),
            S,
            M("Sair", lambda *_: self.interface.put(self.sair)))

    # ---------- provedores ----------
    def abrir_provedores(self):
        if self.provedores and self.provedores.aberta:
            self.provedores.janela.lift()
        else:
            self.provedores = JanelaProvedores(self.raiz, self.cfg, self._usar_provedores)

    def _usar_provedores(self):
        """Aplica as escolhas do config.json, sem precisar reabrir o programa."""
        if self.cfg["transcricao"] == "local":
            modelo = self.cfg["whisper_local"] or "large-v3-turbo"
            if not isinstance(self.transcritor, Transcritor) or self.transcritor.nome != modelo:
                self.transcritor = Transcritor(modelo)
                self.mostrar("processando", "Carregando o Whisper")
        else:
            self.transcritor = TranscritorNuvem(self.cfg["transcricao"])
        self.editor = Editor(provedores.criar(self.cfg))
        self.bandeja.update_menu()
        self.manter_agora.set()
        threading.Thread(target=self._preparar, daemon=True).start()

    def _tentar_de_novo(self):
        if self.pendente and not self.gravando:
            self.mostrar("processando", "Transcrevendo")
            self.trabalhos.put((*self.pendente, True))

    # ---------- gravação ----------
    def _controlar(self):
        while True:
            acao, valor = self.comandos.get()
            try:
                if acao == "iniciar" and not self.gravando:
                    self._iniciar(valor)
                elif acao == "mudar" and self.gravando:
                    self._usar_modo(valor)
                elif acao == "limite" and self.gravando and valor == self.sessao:
                    self.gesto.reiniciar()
                    self._encerrar()
                elif acao == "encerrar" and self.gravando:
                    self._encerrar()
                elif acao == "cancelar" and self.gravando:
                    self.gravando = False
                    self.gravador.parar()
                    self.mostrar("erro", "Cancelado", 900)
            except Exception as e:
                log.exception("falha na gravação")
                self.gravando = False
                self.gesto.reiniciar()
                self.mostrar("erro", f"Microfone: {e}"[:42], 4000)

    def _iniciar(self, modo):
        self.gravador.iniciar()
        self.gravando = True
        self.sessao += 1
        self._usar_modo(modo)
        limite = threading.Timer(self.cfg["limite_gravacao_s"], self.comandos.put, [("limite", self.sessao)])
        limite.daemon = True
        limite.start()

    def _usar_modo(self, modo):
        self.modo = modo
        self.destino = self.cfg["idioma_destino"] if modo == "traducao" else None
        self.selecao = None
        self.mostrar(modo, {"fala": "Ouvindo", "traducao": f"→ {self.destino}", "pergunta": "Pergunte ou peça"}[modo])
        if modo == "pergunta":
            self.selecao = Selecao(self.cfg["limite_gravacao_s"])
        threading.Thread(target=self._aquecer, args=(self.destino, modo == "pergunta"), daemon=True).start()

    def _aquecer(self, destino, pergunta=False):
        if not self.editor:
            return
        try:
            self.editor.aquecer(destino, self.cfg["vocabulario"], pergunta)
        except ErroLLM as e:
            log.warning("aquecimento do modelo falhou: %s", e.para_log)

    def _manter_carregado(self):
        """Pedidos mínimos a cada 10 min impedem o servidor de descarregar o modelo. Só roda com o app aberto."""
        while True:
            self.manter_agora.clear()
            if self.cfg["manter_llm_carregado"] and self.cfg["texto"] == "local":      # um por modo, para as instruções de todos ficarem prontas
                for destino, pergunta in ((None, False), (self.cfg["idioma_destino"], False), (None, True)):
                    self._aquecer(destino, pergunta)
            self.manter_agora.wait(INTERVALO_MANTER_S)

    def _encerrar(self):
        self.gravando = False
        audio = self.gravador.parar()
        if len(audio) < TAXA * 0.4:
            self.mostrar("erro", "Muito curto", 1200)
            return
        self.mostrar("processando", "Transcrevendo")
        self.trabalhos.put((audio, self.modo, self.destino, self.selecao))

    # ---------- processamento ----------
    def _trabalhar(self):
        while True:
            trabalho = self.trabalhos.get()
            try:
                self.processar(*trabalho)
            except Exception as e:
                log.exception("falha no processamento")
                self.mostrar("erro", str(e)[:42] or "Erro (veja typeless-alternative.log)", 4000)

    def processar(self, audio, modo, destino, selecao, copiar=False):
        """Com copiar, o texto vai só para a área de transferência: numa nova tentativa o cursor já está em outro lugar."""
        t0 = time.perf_counter()
        vocabulario = self.cfg["vocabulario"]
        try:
            bruto, palavras = self.transcritor.transcrever(audio, self.cfg["idioma_fala"], vocabulario)
        except ErroLLM as e:         # sem isto, uma queda da internet jogaria fora o que foi dito
            log.error("transcrição falhou: %s", e.para_log)
            self.pendente = (audio, modo, destino, selecao)
            self.mostrar("erro", f"{e.curto}: gravação guardada"[:44], 6000)
            return
        self.pendente = None
        t1 = time.perf_counter()
        if not bruto:
            self.mostrar("erro", "Não ouvi nada", 1800)
            return
        self.ultima_transcricao = self.ultima_com_tom = bruto
        if modo == "pergunta":
            self._responder(bruto, selecao)
            log.info("pergunta %.1fs | transcrição %.1fs | resposta %.1fs", len(audio) / TAXA, t1 - t0,
                     time.perf_counter() - t1)
            return
        marcas = self._marcar_tom(audio, palavras)
        self.mostrar("processando", "Traduzindo" if destino else "Formatando")
        aviso = None
        try:
            final = self.editor.editar(self.ultima_com_tom, destino, vocabulario)
        except ErroLLM as e:
            log.error("modelo de texto falhou: %s", e.para_log)
            if destino:      # colar em português no lugar da tradução seria pior do que não colar
                self.mostrar("erro", f"{e.curto}: não traduzi"[:44], 4000)
                return
            final, aviso = bruto, f"{e.curto}: não formatei"[:44]
        t2 = time.perf_counter()
        self.ultimo_texto = final
        if copiar:
            colar.copiar(final)
        else:
            colar.colar(final)
        log.info("áudio %.1fs | transcrição %.1fs (%s) | texto %.1fs%s", len(audio) / TAXA, t1 - t0,
                 self.transcritor.onde, t2 - t1, marcas)
        if not self.gravando:
            self.mostrar("erro", aviso, 4000) if aviso else self.mostrar(
                "ok", "Copiado: cole com Ctrl+V" if copiar else "Pronto", 4000 if copiar else 700)

    def _marcar_tom(self, audio, palavras):
        """Atualiza ultima_com_tom e devolve um resumo para o log."""
        if not self.cfg["perceber_tom"]:
            return ""
        try:
            trechos = tom.analisar(audio, palavras)
            self.ultima_com_tom = tom.marcar(trechos) or self.ultima_com_tom
            return f" | tom: {sum(t.aparte > 0 for t in trechos)} apartes, {sum(t.enfase > 0 for t in trechos)} ênfases"
        except Exception:      # o tom é só uma ajuda: sem ele, o texto sai normalmente
            log.exception("falha ao medir o tom")
            return ""

    def _responder(self, pedido, selecao):
        self.mostrar("processando", "Pensando")
        texto_sel, janela = selecao.esperar()
        aberto, ultima = False, 0.0

        def abrir():
            nonlocal aberto
            aberto = self.painel.aberto = True
            self.interface.put(lambda: self.painel.abrir(pedido))
            if not self.gravando:
                self.mostrar("ok", "Pronto", 700)

        def ao_escrever(texto):
            nonlocal ultima
            if not aberto:
                abrir()
            if not self.painel.aberto:       # fechou a janela: não precisa terminar a resposta
                return False
            if time.monotonic() - ultima > 0.08:
                ultima = time.monotonic()
                self.interface.put(lambda: self.painel.escrever(texto))

        try:
            tipo, final = self.editor.perguntar(pedido, texto_sel, ao_escrever)
        except ErroLLM as e:
            log.error("pergunta falhou: %s", e.para_log)
            self.mostrar("erro", e.curto, 4000)
            return
        self.ultimo_texto = final
        if tipo == "COLAR" and colar.janela_em_foco() == janela:
            colar.colar(final)
            if not self.gravando:
                self.mostrar("ok", "Pronto", 700)
            return
        if not aberto:                       # o usuário trocou de janela: não cola no lugar errado
            abrir()
        self.interface.put(lambda: self.painel.escrever(final))

    # ---------- ciclo de vida ----------
    def executar(self):
        self.bandeja.run_detached()
        if self.cfg["transcricao"] and self.cfg["texto"]:
            self._usar_provedores()
        else:
            self.abrir_provedores()
        self._bombear()
        self.raiz.mainloop()

    def _preparar(self):
        with self.preparo:
            self._carregar_e_ligar()

    def _carregar_e_ligar(self):
        try:
            self.transcritor.carregar()
        except Exception as e:
            log.exception("não foi possível carregar o Whisper")
            self.mostrar("erro", f"Whisper: {e}"[:42], 8000)
            return
        if self.ligado:
            self.mostrar("ok", "Provedores atualizados", 2000)
            return
        self.ligado = True
        threading.Thread(target=self._controlar, daemon=True).start()
        threading.Thread(target=self._trabalhar, daemon=True).start()
        threading.Thread(target=self._manter_carregado, daemon=True).start()
        self.gancho.start()
        self.gancho.pronto.wait()
        if self.gancho.erro:
            log.error(self.gancho.erro)
            self.mostrar("erro", "Atalho não funcionou", 8000)
            return
        log.info("pronto; transcrição em %s, texto em %s", self.transcritor.onde, self.cfg["texto"])
        nome = NOMES_TECLA.get(self.cfg["tecla"], self.cfg["tecla"])
        self.mostrar("ok", f"Pronto: toque {nome} e fale", 3000)

    def sair(self):
        self.gancho.parar()
        if self.gravando:
            self.gravador.parar()
        self.bandeja.stop()
        self.raiz.destroy()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[
        RotatingFileHandler(configuracao.PASTA / "typeless-alternative.log", maxBytes=500_000, backupCount=1, encoding="utf-8")])
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    trava = kernel32.CreateMutexW(None, False, "Local\\TypelessAlternative")   # noqa: F841 (vive até o processo acabar)
    if ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(None, "O Typeless Alternative já está aberto. Veja o ícone perto do relógio.", "Typeless Alternative", 0x40)
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass
    App().executar()


if __name__ == "__main__":
    main()
