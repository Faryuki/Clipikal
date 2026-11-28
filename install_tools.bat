@echo off
chcp 65001 >nul
echo Memasang Python dan ffmpeg lewat winget...
where winget >nul 2>nul || (echo winget tidak ditemukan. Perbarui "App Installer" dari Microsoft Store, atau pasang manual. ^& pause ^& exit /b 1)
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
echo.
echo Selesai. TUTUP jendela ini, lalu jalankan start.bat.
echo ^(yt-dlp akan dipasang otomatis oleh start.bat lewat Python.^)
pause
