@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYCMD=
where py >nul 2>nul && set PYCMD=py
if not defined PYCMD where python >nul 2>nul && set PYCMD=python
if not defined PYCMD (
  echo Python belum terpasang. Jalankan install_tools.bat atau pasang dari https://www.python.org/downloads/ ^(centang "Add python.exe to PATH"^).
  pause
  exit /b 1
)
%PYCMD% -c "import yt_dlp" >nul 2>nul || (
  echo Memasang yt-dlp versi pip, tunggu sebentar...
  %PYCMD% -m pip install -U "yt-dlp[default]"
)
%PYCMD% app.py
pause
