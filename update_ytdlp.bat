@echo off
chcp 65001 >nul
echo Memperbarui yt-dlp...
py -m pip install -U "yt-dlp[default]" || python -m pip install -U "yt-dlp[default]"
pause
