"""Repete os casos em que o modelo já vacilou, para medir constância."""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent)]
sys.stdout.reconfigure(encoding="utf-8")
import datetime as d
import configuracao
from avaliar_perguntas import EMAIL
from avaliar_texto import CASOS, TONS
from provedores import criar
from texto import Editor

cfg = configuracao.carregar(); ed = Editor(criar(cfg)); VEZES = 3
hoje = d.date.today(); sextas = [hoje + d.timedelta(n) for n in range(1, 30) if (hoje + d.timedelta(n)).weekday() == 4]
caso = lambda lista, nome: next(c for c in lista if c[0].startswith(nome))
P = [("corrige os erros", "nós vai entregar os relatorio na sesta, se não houver nenhum impecilho", "COLAR", "empecilho"),
     ("deixa mais curto", EMAIL, "COLAR", "cancelada"), ("resume isso aqui pra mim", EMAIL, "JANELA", "cancelada"),
     ("que dia é a terceira sexta-feira a partir de hoje?", "", "JANELA", f"{sextas[2]:%d/%m}")]
T = [(caso(CASOS, "autocorreção"), lambda s: "terça" not in s and "quarta" in s),
     (caso(TONS, "marca errada em trecho"), lambda s: "(" not in s), (caso(TONS, "marca errada: frase"), lambda s: "(" not in s),
     (caso(TONS, "aparte no meio"), lambda s: "(" in s),
     (("ressalva clara", None, "O sistema fica fora do ar no sábado (mas só de madrugada) para a troca do banco de dados."), lambda s: "(" in s),
     (("aparte claro no fim", None, "Manda a planilha nova para o time de vendas até quinta-feira (se der tempo)."), lambda s: "(se" in s),
     (("claro, mas essencial", None, "Eu preciso que você revise (o contrato do fornecedor) antes de mandar pro jurídico."), lambda s: "(" not in s),
     (caso(CASOS, "tradução idiomática"), lambda s: "advance" in s), (caso(CASOS, "tradução com lista"), lambda s: "• " in s and "review" in s),
     (("tradução, aparte claro", "inglês", "O valor ficou em dois mil reais (sem contar o frete) e vence na sexta-feira."), lambda s: "(" in s)]
with ThreadPoolExecutor(3) as g:
    for ped, sel, tipo, tem in [] if "tons" in sys.argv else P:
        r = list(g.map(lambda _: ed.perguntar(ped, sel), range(VEZES))); ruins = [x for x in r if x[0] != tipo or tem not in x[1]]
        print(f"{VEZES - len(ruins)}/{VEZES} {ped}", *ruins[:1])
    for (nome, dest, txt), ok in T:
        r = list(g.map(lambda _: ed.editar(txt, dest), range(VEZES))); ruins = [x for x in r if not ok(x)]
        print(f"{VEZES - len(ruins)}/{VEZES} {nome}", *ruins[:1])
