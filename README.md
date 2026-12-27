# Typeless Alternative

Fale, e o texto sai limpo, formatado ou traduzido no programa em que você está. Ou pergunte, e leia a resposta. A voz é transcrita pelo Whisper no seu computador, se ele aguentar, ou por um provedor. O texto é tratado pelo provedor que você escolher, inclusive com a sua assinatura do ChatGPT.

É uma alternativa aberta a aplicativos pagos de escrita por voz, como o Typeless. Projeto independente, sem ligação com o Typeless nem com a empresa que o faz.

*[English version](README.en.md)*

![Pergunta respondida numa janela pequena, sem tirar o foco do programa em uso](docs/tela.png)

## O que ele faz

| Ação | Tecla |
|---|---|
| Escrever por voz | toque no Alt direito, fale, toque de novo (ou segure enquanto fala) |
| Traduzir | segure o Alt direito e aperte Shift |
| Perguntar ou pedir um texto | segure o Alt direito e aperte Espaço |
| Cancelar, ou fechar a resposta | Esc |

- **Limpa a fala.** Tira muletas e repetições, aceita correções ("na terça, não, na quarta") e monta parágrafos, listas e passos.
- **Usa o tom da voz.** Um comentário dito mais baixo e mais grave vai entre parênteses. Um trecho dito com força pode ganhar exclamação.
- **Traduz pelo sentido**, para o idioma escolhido no menu.
- **Responde perguntas** numa janela que não tira o cursor do lugar.
- **Edita a seleção.** Selecione um texto e diga "deixa mais formal" ou "traduz para inglês": o resultado entra no lugar.

A interface e as instruções estão em português do Brasil. O Whisper também entende outros idiomas, mas só o português foi testado como idioma falado.

## O que você precisa

- Windows 11 (deve funcionar no 10, mas não foi testado).
- Python 3.12 ou mais novo.
- De 1 a 4 GB de disco, conforme o Whisper usado.
- Uma conta em um dos provedores de texto abaixo (ou um modelo no seu computador).
- Para o Whisper local: 8 GB de memória e um processador de 4 núcleos com AVX2. Com uma placa NVIDIA de 4 GB ou mais, ele usa um modelo melhor e mais rápido. O instalador testa e avisa.

## Instalação

Baixe este projeto (Code > Download ZIP, ou `git clone`) e, na pasta dele, rode:

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

O instalador:

1. prepara o Python e as bibliotecas em `%USERPROFILE%\.typeless-alternative`;
2. verifica se o computador roda o Whisper: olha as peças, baixa o modelo e cronometra uma frase de verdade;
3. abre a janela de provedores, para você escolher quem transcreve e quem escreve;
4. cria o atalho "Typeless Alternative" no menu Iniciar.

| Opção | Efeito |
|---|---|
| `-IniciarComWindows` | abre junto com o Windows |
| `-SemWhisperLocal` | nem testa o computador: a transcrição será num provedor |
| `-SemPlacaDeVideo` | ignora a placa NVIDIA |
| `-SemConfigurar` | deixa a escolha dos provedores para quando o programa abrir |

## Provedores

São duas escolhas independentes. Para mudar depois, clique no ícone de microfone perto do relógio e abra **Provedores...**

**Transcrição** (a voz vira texto):

| Provedor | Custo | Observação |
|---|---|---|
| Whisper neste computador | nenhum | só aparece se passou no teste do instalador |
| [Groq](https://console.groq.com/keys) | grátis até um limite diário, depois US$ 0,04 por hora | Whisper large-v3-turbo |
| [OpenRouter](https://openrouter.ai) | créditos da conta: até US$ 0,04 por hora | Whisper large-v3-turbo; entra pelo navegador ou com chave |
| [Gemini](https://aistudio.google.com/apikey) | grátis até um limite diário, ou cerca de US$ 0,19 por hora | veja o aviso sobre o uso grátis abaixo |
| [Grok (xAI)](https://console.x.ai/team/default/api-keys) | US$ 0,10 por hora | |
| [OpenAI](https://platform.openai.com/api-keys) | US$ 0,0045 por minuto | não percebe o tom da voz |

**Texto** (limpar, formatar, traduzir e responder):

| Provedor | Como paga | Modelo padrão |
|---|---|---|
| ChatGPT | **com a sua assinatura** Plus ou Pro, sem chave | escolhido entre os do seu plano |
| [OpenRouter](https://openrouter.ai) | créditos da conta, por uso; entra pelo navegador ou com chave | `openai/gpt-6-luna` |
| [Gemini](https://aistudio.google.com/apikey) | chave: grátis com limite, ou por uso | `gemini-3.5-flash-lite` |
| [OpenAI](https://platform.openai.com/api-keys) | chave, por uso | `gpt-6-luna` |
| [Claude](https://platform.claude.com/settings/keys) | chave, por uso | `claude-opus-5-6` |
| [Grok](https://console.x.ai/team/default/api-keys) | chave, por uso | `grok-4.3` |
| Modelo no seu computador | nenhum | o que estiver carregado no servidor |

Preços consultados em dezembro de 2026; confira no site de cada um.

**Escolher o modelo:** em **Provedores...**, a lista **Modelo** mostra os que a sua conta, ou o seu servidor, oferece naquele momento. No ChatGPT e no modelo do seu computador, **Automático** deixa o programa escolher. Em provedores com muitos modelos, digite uma parte do nome para filtrar.

**Por que só o ChatGPT aceita a assinatura?** A OpenAI tem um [login oficial](https://developers.openai.com/siwc/token-sharing-open-source/) para programas abertos usarem o plano da própria pessoa. A Anthropic [não permite](https://code.claude.com/docs/en/legal-and-compliance) que outros programas usem o login do Claude, e a xAI só libera o do Grok para [parceiros](https://docs.grok.com/build/agents-window/security/oauth-applications.md). Nesses dois, a chave é cobrada à parte da assinatura. A assinatura do ChatGPT também não cobre a transcrição.

**E a do Antigravity?** Os [termos](https://antigravity.google/terms) proíbem usar o login dele em outros programas, e o Google já suspendeu contas por isso. O caminho oficial é a chave do Gemini. Quem assina o Google AI Pro ou Ultra pode resgatar [créditos mensais](https://aistudio.google.com/docs/google-ai-plans) (a partir de US$ 10) e usá-los nessa chave, com a cobrança ativada no AI Studio.

**Gemini grátis:** no uso grátis, o Google pode usar o que você envia para melhorar os produtos dele, e pessoas podem ler. No uso pago, não. Na Europa, os [termos](https://aistudio.google.com/docs/terms) exigem o uso pago.

**OpenRouter:** não tem assinatura; você compra créditos. O Typeless Alternative só aceita empresas que declaram não guardar nem treinar com os seus dados. Um modelo grátis (`:free`) pode ser recusado por isso. Para cancelar o acesso, apague a chave "Typeless Alternative" em [openrouter.ai/settings/keys](https://openrouter.ai/settings/keys).

**Claude:** o Opus 5.6 dá o melhor texto e exige que a Anthropic guarde os dados por 30 dias. O Haiku 5.5 é bem mais barato. Quando um modelo recusa um pedido, a API pode responder com outro modelo Claude.

**Modelo no seu computador:** qualquer servidor compatível com a API da OpenAI. Endereços comuns: `http://127.0.0.1:8080/v1` (llama.cpp), `http://127.0.0.1:11434/v1` (Ollama) e `http://127.0.0.1:1234/v1` (LM Studio). As instruções ocupam perto de 2 mil tokens: no Ollama, se textos longos saírem cortados, aumente `num_ctx` num Modelfile.

### O que foi testado de verdade

- Windows 11, RTX 3080 Ti Laptop, Whisper na placa e no processador, `llama-server` com um Qwen de 35B.
- O login do ChatGPT, com uma conta real. Nos outros provedores da internet, só os endereços e a recusa de uma chave inválida; o resto, inclusive o login do OpenRouter, foi testado com servidores simulados, a partir da documentação. Relatos são bem-vindos nas issues.

## Ajustes

Os principais estão no menu do ícone: idioma de destino, idioma falado, microfone, tecla de atalho, tom da fala. O resto fica em `%USERPROFILE%\.typeless-alternative\app\config.json`:

| Chave | Para que serve |
|---|---|
| `vocabulario` | nomes e siglas que saem errados, ex.: `["Kubernetes", "Marina Sá"]` |
| `perceber_tom` | usa altura, volume e pausas da voz para pontuar |
| `manter_llm_carregado` | só para modelo no seu computador: evita a espera de recarregar, mas ocupa a memória de vídeo |
| `modelos` | modelo de cada provedor de texto, ex.: `{"openai": "gpt-6.1-terra"}`. É mais fácil escolher em **Provedores...** |
| `limite_gravacao_s` | duração máxima de uma gravação |

- **Regras de limpeza, tradução e resposta:** `texto.py`.
- **Sensibilidade ao tom:** `APARTE_CLARO` e os `LIMIAR_...` em `tom.py` (menor = mais sensível). Para ver o que ele percebeu, use **Copiar última transcrição com as marcas de tom**, no menu.

## Privacidade

- Com o Whisper local, o áudio não sai do computador. Com um provedor de transcrição, a gravação é enviada a ele.
- O texto, e a seleção quando você pergunta, vão para o provedor de texto escolhido. Só ficam no computador se o modelo estiver nele. Cada provedor tem as suas regras de guarda de dados.
- O áudio fica só na memória. Se a transcrição na internet falhar, a última gravação continua lá até dar certo, falhar outra ou você fechar o programa. Use **Tentar de novo a gravação que falhou**, no menu.
- As chaves e os logins ficam em `chaves.dat`, cifrados pelo Windows para o seu usuário. Outros programas abertos com o seu usuário ainda conseguiriam lê-los.
- `typeless-alternative.log` guarda horários, durações e erros, nunca o que foi falado.
- Para o atalho funcionar em qualquer programa, o Typeless Alternative recebe do Windows os eventos do teclado. Ele só reage às teclas de atalho, não grava as outras (veja `atalho.py`). Um antivírus pode estranhar isso.
- Para colar, e para ler a seleção quando você pergunta, ele usa a área de transferência e depois devolve o que estava nela. O histórico do Windows (Win+V), se ligado, pode guardar esses textos.

## Limites conhecidos

- O modelo não consulta a internet e pode errar, principalmente em contas e datas. Cada pergunta é independente da anterior.
- O tom foi calibrado com vozes sintéticas. Com a sua voz, pode ser preciso ajustar a sensibilidade.
- Não cola em programas abertos como administrador, a menos que o Typeless Alternative também esteja.
- Em teclados com AltGr, acentos e símbolos (AltGr+Q etc.) continuam funcionando.

## Desinstalar

Feche pelo ícone, apague a pasta `%USERPROFILE%\.typeless-alternative` e os atalhos "Typeless Alternative" do menu Iniciar e da pasta de inicialização (`shell:startup`).

## Desenvolvimento

```powershell
python -m unittest discover -s testes -p "test_*.py"
```

Esses testes não precisam de placa de vídeo, modelo nem microfone. Os outros scripts de `testes\` usam o Whisper e o modelo de verdade: gere os áudios com `testes\gerar_tons.ps1` (precisa das vozes Maria e Daniel do Windows) e feche o Typeless Alternative antes, porque dois Whisper podem não caber na placa.

| Arquivo | Papel |
|---|---|
| `app.py` | menu, gravação e fluxo |
| `atalho.py` | atalho global |
| `voz.py`, `tom.py` | transcrição e tom da fala |
| `nuvem.py` | transcrição por provedor |
| `texto.py` | instruções dadas ao modelo |
| `provedores.py` | conversa com cada provedor de texto |
| `chatgpt.py`, `openrouter.py` | login pelo navegador |
| `segredos.py` | cofre das chaves |
| `janela_provedores.py` | janela de provedores |
| `maquina.py` | teste do computador, usado na instalação |
| `colar.py` | colagem e leitura da seleção |
| `indicador.py`, `painel.py` | pílula e janela de resposta |

## Licença

[MIT](LICENSE). As bibliotecas e os modelos baixados na instalação têm licenças próprias; o pystray, por exemplo, é LGPLv3.
