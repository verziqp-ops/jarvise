@echo off
setlocal
cd /d "%~dp0"
if not exist VoiceLab mkdir VoiceLab
set "TEMP=%CD%\VoiceLab"
set "TMP=%TEMP%"
set "PIP_CACHE_DIR=%TEMP%\Pip"
echo Optional voice conversion. Requires Python 3.11 x64 and several GB of free space.
choice /C YN /M "Install to this folder"
if errorlevel 2 exit /b 1
py -3.11 -m venv VoiceLab || goto fail
VoiceLab\Scripts\python.exe -m pip install chatterbox-tts==0.1.7 || goto fail
VoiceLab\Scripts\python.exe voices.py || goto fail
echo Done.
pause
exit /b 0
:fail
echo Installation failed. See the error above.
pause
exit /b 1
