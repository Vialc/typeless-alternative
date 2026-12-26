# Instala ou atualiza o Typeless Alternative em %USERPROFILE%\.typeless-alternative. Pode ser rodado de novo sem problema.
# Fica nesse lugar curto porque as DLLs de audio e da NVIDIA nao carregam em caminhos com mais de 260 caracteres.
#   -IniciarComWindows   abre o Typeless Alternative quando o Windows inicia
#   -SemPlacaDeVideo     nao instala as bibliotecas da NVIDIA (o Whisper roda no processador)
#   -SemAtalhos          nao cria atalho no menu Iniciar
param([switch]$IniciarComWindows, [switch]$SemPlacaDeVideo, [switch]$SemAtalhos)
$ErrorActionPreference = 'Stop'
$base = Join-Path $env:USERPROFILE '.typeless-alternative'
$py = Join-Path $base 'venv\Scripts\python.exe'
$modelo = Join-Path $base 'modelos\whisper-large-v3-turbo'
New-Item -ItemType Directory -Force $base | Out-Null

if (-not (Test-Path $py)) {
    $versao = $null
    if (Get-Command python -ErrorAction SilentlyContinue) { $versao = python -c "import sys; print('%d.%d' % sys.version_info[:2])" }
    if (-not $versao -or [version]$versao -lt [version]'3.12') {
        throw "Instale o Python 3.12 ou mais novo (testado no 3.13) em https://www.python.org/downloads/, marque 'Add python.exe to PATH' e rode de novo."
    }
    python -m venv (Join-Path $base 'venv')
    if ($LASTEXITCODE) { throw 'nao foi possivel criar o ambiente do Python' }
}
$listas = @('-r', (Join-Path $PSScriptRoot 'requirements.txt'))
if (-not $SemPlacaDeVideo -and (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
    'Placa NVIDIA encontrada: o Whisper vai usar a GPU.'
    $listas += @('-r', (Join-Path $PSScriptRoot 'requirements-nvidia.txt'))
}
'Instalando as bibliotecas...'
& $py -m pip install --disable-pip-version-check --quiet @listas
if ($LASTEXITCODE) { throw 'pip falhou' }
if (-not (Test-Path (Join-Path $modelo 'model.bin'))) {
    'Baixando o Whisper large-v3-turbo (cerca de 1,6 GB)...'
    & $py -c "import sys; from huggingface_hub import snapshot_download as s; s('mobiuslabsgmbh/faster-whisper-large-v3-turbo', local_dir=sys.argv[1])" $modelo
    if ($LASTEXITCODE) { throw 'download do Whisper falhou' }
}

# O config.json fica so na pasta instalada, entao atualizar preserva os ajustes do usuario.
$app = Join-Path $base 'app'
New-Item -ItemType Directory -Force $app | Out-Null
if ($PSScriptRoot -ne $app) { Copy-Item (Join-Path $PSScriptRoot '*') $app -Include '*.py','*.md','*.txt','LICENSE','Typeless Alternative.cmd','instalar.ps1' -Force }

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
