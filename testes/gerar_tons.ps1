# Gera as mesmas frases sem e com mudanca de tom, nas vozes Maria e Daniel do Windows.
# {A|...} = aparte (mais grave, baixo e rapido, com pausas curtas); {E|...} = enfase (mais agudo, alto e lento).
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $tipo) { $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(); $t.Result }
$frases = Get-Content (Join-Path $PSScriptRoot 'tons.txt') -Encoding UTF8 | ? { $_ }
$null = New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot 'tons')
$s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
foreach ($nome in 'Maria', 'Daniel') {
    $s.Voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | ? { $_.DisplayName -match $nome } | select -First 1
    foreach ($l in $frases) {
        $id, $texto = $l -split '\s*:\s*', 2
        foreach ($modo in 'neutro', 'tom') {
            if ($id -match '^(pergunta|fala|traducao)' -and ($modo -eq 'tom' -or $nome -eq 'Maria')) { continue }
            if ($modo -eq 'neutro') { $x = $texto -replace '\{[AE]\|([^}]*)\}', '$1' }
            else {
                $x = $texto -replace '\{A\|([^}]*)\}', '<break time="280ms"/><prosody pitch="-14%" volume="50" rate="+15%">$1</prosody><break time="280ms"/>'
                $x = $x -replace '\{E\|([^}]*)\}', '<prosody pitch="+25%" volume="100" rate="-20%">$1</prosody>'
            }
            $ssml = "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='pt-BR'><prosody volume='75'>$x</prosody></speak>"
            $r = Wait-Op ($s.SynthesizeSsmlToStreamAsync($ssml)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
            $leitor = New-Object Windows.Storage.Streams.DataReader($r.GetInputStreamAt(0))
            $null = Wait-Op ($leitor.LoadAsync([uint32]$r.Size)) ([uint32])
            $b = New-Object byte[] $r.Size; $leitor.ReadBytes($b)
            [IO.File]::WriteAllBytes($(if ($id -match '^(pergunta|fala|traducao)') { Join-Path $PSScriptRoot "$id.wav" } else { Join-Path $PSScriptRoot "tons\$nome-$id-$modo.wav" }), $b)
        }
    }
}
(Get-ChildItem (Join-Path $PSScriptRoot 'tons')).Count
