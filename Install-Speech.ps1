$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-Location -LiteralPath $PSScriptRoot
$ProgressPreference = 'SilentlyContinue'
$root = Join-Path $PSScriptRoot 'Speech'
New-Item -ItemType Directory -Path $root -Force | Out-Null
$work = Join-Path $root ([Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $work | Out-Null
function Get-SpeechAsset($url,$name,$hash,$algorithm='SHA256'){
  Write-Host "Downloading $name"
  $dest = Join-Path $work $name
  Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $dest
  if ($hash -and (Get-FileHash -Algorithm $algorithm -LiteralPath $dest).Hash -ne $hash){ throw "Checksum mismatch: $name" }
}
try {
 Get-SpeechAsset 'https://github.com/ggml-org/whisper.cpp/releases/download/v1.7.6/whisper-bin-x64.zip' 'whisper.zip' '0d2eca299c248f965bd0341bcb219db4b433c7f0c0ce2200d4df85765e8156a9'
 Get-SpeechAsset 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.bin' 'tiny.bin' 'be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21'
 Get-SpeechAsset 'https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip' 'piper.zip' ''
 if ((Get-Item "$work/piper.zip").Length -ne 22477236) { throw 'Unexpected Piper archive size' }
 $model='https://huggingface.co/rhasspy/piper-voices/resolve/main/uk/uk_UA/ukrainian_tts/medium/uk_UA-ukrainian_tts-medium.onnx'
 Get-SpeechAsset $model 'voice.onnx' '3366c3d4f31cb77966fb14d042956b4f' 'MD5'
 Get-SpeechAsset "$model.json" 'voice.onnx.json' '3bf9b2b1fcc8e599947cdda4af130498' 'MD5'
 foreach ($id in 'piper','whisper'){
   Expand-Archive -LiteralPath "$work/$id.zip" -DestinationPath "$work/$id"
   $exe=if ($id -eq 'piper'){'piper.exe'}else{'whisper-cli.exe'}
   $match=Get-ChildItem "$work/$id" -Recurse -Filter $exe | Select-Object -First 1
   if (!$match) { throw "Missing $exe" }
   New-Item -ItemType Directory -Force -Path "$root/$id"|Out-Null
   Copy-Item -Path "$($match.DirectoryName)/*" -Destination "$root/$id" -Recurse -Force
 }
 foreach ($file in 'voice.onnx','voice.onnx.json','tiny.bin') { Copy-Item -LiteralPath "$work/$file" -Destination "$root/$file" -Force }
 Write-Host 'Speech pack installed.'
} finally { Remove-Item -Recurse -Force -LiteralPath $work }
