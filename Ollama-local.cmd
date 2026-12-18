@echo off
setlocal
cd /d "%~dp0"
where ollama.exe >nul 2>nul || (echo Install Ollama first. & pause & exit /b 1)
set "OLLAMA_MODELS=%~dp0Models"
set "OLLAMA_HOST=127.0.0.1:11434"
set "OLLAMA_NO_CLOUD=1"
set "TEMP=%~dp0Temp"
set "TMP=%TEMP%"
if not exist "%TEMP%" mkdir "%TEMP%"
if not exist "%OLLAMA_MODELS%" mkdir "%OLLAMA_MODELS%"
echo Model storage: %OLLAMA_MODELS%
echo Quit the Ollama tray app before starting this server.
ollama.exe serve
pause
