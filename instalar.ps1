# Instala ou atualiza o Typeless Alternative em %USERPROFILE%\.typeless-alternative. Pode ser rodado de novo sem problema.
# Fica nesse lugar curto porque as DLLs de audio e da NVIDIA nao carregam em caminhos com mais de 260 caracteres.
#   -IniciarComWindows   abre o Typeless Alternative quando o Windows inicia
#   -SemWhisperLocal     nem testa este computador: a transcricao sera num provedor
#   -SemPlacaDeVideo     ignora a placa NVIDIA (o Whisper roda no processador)
#   -SemConfigurar       nao abre a janela de provedores no fim (ela abre quando o programa iniciar)
#   -SemAtalhos          nao cria atalho no menu Iniciar
param([switch]$IniciarComWindows, [switch]$SemWhisperLocal, [switch]$SemPlacaDeVideo, [switch]$SemConfigurar, [switch]$SemAtalhos)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$base = Join-Path $env:USERPROFILE '.typeless-alternative'
$py = Join-Path $base 'venv\Scripts\python.exe'
$app = Join-Path $base 'app'
New-Item -ItemType Directory -Force $app | Out-Null

function Install-Lista($nomes) {
    $listas = @($nomes | ForEach-Object { '-r'; Join-Path $PSScriptRoot $_ })
    & $py -m pip install --disable-pip-version-check --quiet @listas
    if ($LASTEXITCODE) { throw 'pip falhou' }
}

'[1/4] Preparando o Python e as bibliotecas...'
if (-not (Test-Path $py)) {
    $versao = $null
    if (Get-Command python -ErrorAction SilentlyContinue) { $versao = python -c "import sys; print('%d.%d' % sys.version_info[:2])" }
    if (-not $versao -or [version]$versao -lt [version]'3.12') {
        throw "Instale o Python 3.12 ou mais novo (testado no 3.13) em https://www.python.org/downloads/, marque 'Add python.exe to PATH' e rode de novo."
    }
    python -m venv (Join-Path $base 'venv')
    if ($LASTEXITCODE) { throw 'nao foi possivel criar o ambiente do Python' }
}
Install-Lista 'requirements.txt'
# config.json e chaves.dat ficam so na pasta instalada, entao atualizar preserva os ajustes e as chaves.
if ($PSScriptRoot -ne $app) { Copy-Item (Join-Path $PSScriptRoot '*') $app -Include '*.py','*.md','*.txt','LICENSE','Typeless Alternative.cmd','instalar.ps1' -Force }

'[2/4] Vendo se este computador roda o Whisper...'
$maquina = Join-Path $app 'maquina.py'
$onde = 'NAO'
if ($SemWhisperLocal) { '  Pulado, a seu pedido.' }
else {
    $saida = @(& $py $maquina checar)
    if ($LASTEXITCODE) { throw 'a verificacao do computador falhou' }
    $onde = $saida[-1]
    $saida | Select-Object -SkipLast 1
    if ($onde -eq 'GPU' -and $SemPlacaDeVideo) { $onde = 'CPU'; '  Placa ignorada, a seu pedido.' }
}
if ($onde -ne 'NAO') {
    $listas = @('requirements-whisper.txt')
    if ($onde -like '*GPU' -and -not $SemPlacaDeVideo) { $listas += 'requirements-nvidia.txt' }
    '  Instalando o Whisper...'
    Install-Lista $listas
    if ($onde -notlike 'PRONTO*') {
        & $py $maquina medir $onde
        if ($LASTEXITCODE -eq 3) { $onde = 'NAO' }
        elseif ($LASTEXITCODE) { throw 'a instalacao do Whisper falhou. Se foi a internet, rode de novo.' }
    }
}
if ($onde -eq 'NAO') { '  Tudo bem: a transcricao pode ser feita por um provedor, que voce escolhe a seguir.' }

'[3/4] Provedores de transcricao e de texto...'
if ($SemConfigurar) { '  A janela vai abrir quando voce iniciar o programa.' }
else {
    & $py (Join-Path $app 'janela_provedores.py') --se-faltar
}

'[4/4] Atalhos...'
function New-Atalho($pasta) {
    $a = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath($pasta)) 'Typeless Alternative.lnk'))
    $a.TargetPath = Join-Path $base 'venv\Scripts\pythonw.exe'
    $a.Arguments = 'app.py'
    $a.WorkingDirectory = $app
    $a.Description = 'Escrita por voz'
    $a.Save()
}
if (-not $SemAtalhos) { New-Atalho 'Programs' }
if ($IniciarComWindows) { New-Atalho 'Startup' }
"Instalado em $app"
if (-not $SemAtalhos) { 'Abra "Typeless Alternative" no menu Iniciar.' }
exit 0
