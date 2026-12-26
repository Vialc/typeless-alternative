# Typeless Alternative

Fale, e o texto sai limpo, formatado ou traduzido no programa em que você está. Ou pergunte, e leia a resposta. Tudo roda no seu computador: a voz é transcrita pelo Whisper e o texto passa por um modelo local que você escolhe.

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
- Cerca de 4 GB de disco, sem contar o modelo de texto.
- Um servidor de modelos local, compatível com a API da OpenAI.
- De preferência, uma placa NVIDIA. Sem ela, o Whisper roda no processador, bem mais devagar.

## Instalação

1. **Suba um modelo de texto.** Com o [Ollama](https://ollama.com), por exemplo:

   ```powershell
   ollama pull qwen3:8b
   ```

2. **Baixe este projeto** (Code > Download ZIP, ou `git clone`) e, na pasta dele, rode:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalar.ps1
   ```

   Para abrir junto com o Windows, acrescente `-IniciarComWindows`. O instalador baixa as bibliotecas e o Whisper (cerca de 1,6 GB) para `%USERPROFILE%\.typeless-alternative`.

3. **Abra "Typeless Alternative" no menu Iniciar.** Um ícone de microfone aparece perto do relógio. Clique nele, escolha **Abrir config.json** e ajuste o servidor:

   | Servidor | `servidor_llm` |
   |---|---|
   | llama.cpp (`llama-server`), já é o padrão | `http://127.0.0.1:8080/v1` |
   | Ollama | `http://127.0.0.1:11434/v1` |
   | LM Studio | `http://127.0.0.1:1234/v1` |

   Em `modelo_llm`, ponha o nome do modelo (ex.: `"qwen3:8b"`) ou deixe `null` para usar o que estiver disponível. Feche o Typeless Alternative pelo ícone e abra de novo.

**O que foi testado de verdade:** Windows 11, RTX 3080 Ti Laptop de 16 GB, `llama-server` com um Qwen de 35B. Ollama e LM Studio seguem a mesma API, mas só foram simulados nos testes automáticos. Modelos menores são mais rápidos e erram mais. Relatos são bem-vindos nas issues.

No Ollama, as instruções do Typeless Alternative ocupam perto de 2 mil tokens. Se textos longos saírem cortados, aumente o contexto do modelo com `PARAMETER num_ctx` num Modelfile.

## Ajustes

Os principais estão no menu do ícone: idioma de destino, idioma falado, microfone, tecla de atalho, tom da fala. O resto fica em `%USERPROFILE%\.typeless-alternative\app\config.json`:

| Chave | Para que serve |
|---|---|
| `vocabulario` | nomes e siglas que saem errados, ex.: `["Kubernetes", "Marina Sá"]` |
| `perceber_tom` | usa altura, volume e pausas da voz para pontuar |
| `manter_llm_carregado` | evita a espera de recarregar o modelo, mas ocupa a memória de vídeo |
| `limite_gravacao_s` | duração máxima de uma gravação |

- **Regras de limpeza, tradução e resposta:** `texto.py`.
- **Sensibilidade ao tom:** `APARTE_CLARO` e os `LIMIAR_...` em `tom.py` (menor = mais sensível). Para ver o que ele percebeu, use **Copiar última transcrição com as marcas de tom**, no menu.

## Privacidade

- O áudio fica só na memória e é descartado depois de transcrito.
- O texto vai apenas para o endereço em `servidor_llm`. Se você apontar para um servidor na internet, ele sai do seu computador.
- `typeless-alternative.log` guarda horários, durações e erros, nunca o que foi falado.
- Para o atalho funcionar em qualquer programa, o Typeless Alternative recebe do Windows os eventos do teclado. Ele só reage às teclas de atalho, não grava as outras (veja `atalho.py`). Um antivírus pode estranhar isso.
- Para colar, e para ler a seleção quando você pergunta, ele usa a área de transferência e depois devolve o que estava nela. O histórico do Windows (Win+V), se ligado, pode guardar esses textos.

## Limites conhecidos

- O modelo não tem internet e pode errar, principalmente em contas e datas. Cada pergunta é independente da anterior.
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
| `texto.py` | instruções e conversa com o modelo |
| `colar.py` | colagem e leitura da seleção |
| `indicador.py`, `painel.py` | pílula e janela de resposta |

## Licença

[MIT](LICENSE). As bibliotecas e os modelos baixados na instalação têm licenças próprias; o pystray, por exemplo, é LGPLv3.
