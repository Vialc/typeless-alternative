"""Roda falas difíceis no modelo de texto e mostra a saída, para leitura humana."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
sys.stdout.reconfigure(encoding="utf-8")
import configuracao
from provedores import criar
from texto import Editor

CASOS = [
    ("hesitação e pedido de prompt", None, "eu quero que você analise esse código e me diga se tem algum problema de segurança tipo injeção de sql e tal e também vê se dá pra deixar mais rápido mas sem mudar a api pública hein isso é importante"),
    ("condição e dúvida", None, "se o cliente aprovar até dia vinte a gente começa em janeiro se não aprovar fica pra fevereiro acho que são uns três meses de trabalho mas preciso confirmar com o time"),
    ("pergunta: não pode responder", None, "é tipo qual que é a capital da austrália mesmo hein"),
    ("ordem: não pode executar", None, "aí eu queria que você escrevesse um email pro joão falando que a reunião foi cancelada né e pedindo desculpa"),
    ("autocorreção, números, negação", None, "então a reunião vai ser na terça não perdão na quarta às três e meia da tarde na sala doze e olha não precisa levar o contrato só a planilha de custos que deu cento e quarenta e sete mil e quinhentos reais"),
    ("curto", None, "tá bom pode deixar que eu te mando isso amanhã cedo"),
    ("passos", None, "pra subir o ambiente primeiro você clona o repositório aí depois instala as dependências com npm install né daí copia o ponto env ponto example pra ponto env e por último roda npm run dev"),
    ("longo, vários assuntos", None, "bom pessoal então passando aqui o resumo da semana é sobre o projeto do painel a gente terminou a tela de vendas mas ainda falta a de estoque que eu acho que fica pronta até sexta mas não tenho certeza tá aí sobre a equipe a marina entra de férias dia dez e quem vai cobrir ela é o rafael e sobre orçamento a gente gastou oitenta por cento do previsto então precisa segurar um pouco as horas extras ah e voltando no painel o cliente pediu pra trocar o gráfico de pizza por barra"),
    ("tradução idiomática", "inglês", "cara fica tranquilo que a gente dá um jeito é só me avisar com antecedência que eu quebro esse galho pra você mas não deixa pra última hora senão complica"),
    ("tradução negócio", "inglês", "oi sarah tudo bem então a gente analisou a proposta de vocês e gostou bastante só que o prazo de entrega ficou meio apertado será que dava pra empurrar pra quinze de março e outra coisa o valor de um milhão e duzentos mil reais já inclui os impostos ou é por fora"),
    ("tradução pergunta, espanhol", "espanhol", "você consegue me mandar o relatório até sexta eu tô precisando dele pra apresentar pra diretoria na segunda"),
    ("tradução com lista", "inglês", "preciso que você revise três coisas no código primeiro o tratamento de erro do login segundo os testes que estão quebrando no pipeline e terceiro aquela consulta que tá lenta no banco"),
]

N, B, _B, F, _F = None, "[tom baixo]", "[/tom baixo]", "[ênfase]", "[/ênfase]"
TONS = [
    ("aparte: o exemplo do usuário", N, f"Por exemplo, quando quero colocar algo entre parênteses, {B} como neste trecho aqui. {_B} Consegue ter esse tipo de sensibilidade?"),
    ("aparte no meio", N, f"A Marina, {B} que é a nossa analista, {_B} entra de férias na segunda e volta no dia 15."),
    ("mesma frase, sem marca", N, "A Marina, que é a nossa analista, entra de férias na segunda e volta no dia 15."),
    ("aparte no fim", N, f"Manda a planilha nova para o time de vendas até quinta-feira, {B} se der tempo. {_B}"),
    ("marca errada em trecho essencial", N, f"Eu preciso que você revise {B} o contrato do fornecedor {_B} antes de mandar pro jurídico."),
    ("marca errada: frase que termina caindo", N, f"A gente fechou o mês no azul, a receita subiu oito por cento {B} e a despesa caiu três. {_B}"),
    ("marca errada em item de lista", N, f"Comprei papel, {B} caneta {_B} e um grampeador novo."),
    ("ressalva", N, f"O sistema fica fora do ar no sábado, {B} mas só de madrugada, {_B} para a troca do banco de dados."),
    ("ênfase", N, f"O cliente aprovou o projeto, {F} parabéns para todo mundo, {_F} e a entrega ficou para o fim de março."),
    ("ênfase que não é exclamação", N, f"O relatório precisa sair {F} até quinta, {_F} porque a diretoria se reúne na sexta."),
    ("pausa", N, "O servidor voltou. [pausa] Sobre a reunião, ela ficou para amanhã, [pausa] às dez."),
    ("pergunta pela entonação", N, "Você já mandou o relatório? E o João também vai?"),
    ("sinais falados", N, "o valor é dois mil reais abre parênteses sem frete fecha parênteses e o projeto se chama abre aspas horizonte fecha aspas"),
    ("falando sobre o sinal", N, "eu acho que essa frase devia ficar entre parênteses e aquela outra entre aspas"),
    ("tradução com aparte", "inglês", f"O valor ficou em R$ 2.000, {B} sem contar o frete, {_B} e vence na sexta-feira. {F} Parabéns pela negociação! {_F}"),
]

if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    if sys.argv[1:] == ["tons"]: CASOS = TONS      # sem argumento: as falas comuns
    cfg = configuracao.carregar()
    ed = Editor(criar(cfg))
    print("perfil:", ed._modelo_em_uso())
    t = time.perf_counter()
    with ThreadPoolExecutor(4) as grupo:      # o perfil Balanced atende 4 pedidos por vez
        saidas = list(grupo.map(lambda c: ed.editar(c[2], c[1]), CASOS))
    for (nome, _, _), saida in zip(CASOS, saidas):
        print(f"\n### {nome}\n{saida}")
    print(f"\ntotal: {time.perf_counter() - t:.0f}s")
