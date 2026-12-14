@echo off
rem Entry point Windows per la build della ROM appliance-hotspot lilac.
rem Verifica le dipendenze e passa tutto a rom_build.py (logica condivisa con
rem macOS). Equivalente macOS: bash TOOLS/build-rom.sh
rem
rem Uso:
rem   TOOLS\build-rom.cmd <sorgente: zip OTA o cartella estratta> [opzioni di rom_build.py]
rem   TOOLS\build-rom.cmd --repack-only
rem   TOOLS\build-rom.cmd <sorgente> --twrp twrp-3.7.1_12-0-20250728-lilac.img --fbe-variant
rem
rem Prerequisiti: Python 3, il bundle e2fsprogs in TOOLS\e2fsprogs, brotli.exe
rem (Git for Windows, mingw64\bin o ucrt64\bin). Niente 7-Zip: zip e unzip li fa Python.
rem
rem ATTENZIONE: NON lanciarlo da un drive `subst` (es. A:). I processi figli non
rem lo vedono. La directory di lavoro sta nel TEMP di sistema, quindi il progetto
rem va tenuto su un percorso reale (C:\..., D:\...).
rem
rem @since 26/07/26 Mattia Alesi
setlocal
set "TOOLS=%~dp0"
set "TOOLS=%TOOLS:~0,-1%"

set "PY="
for %%P in (python.exe py.exe) do if not defined PY (
  for /f "delims=" %%I in ('where %%P 2^>nul') do if not defined PY set "PY=%%I"
)
if not defined PY (
  echo ERRORE: Python 3 non trovato nel PATH. >&2
  exit /b 1
)

if not exist "%TOOLS%\e2fsprogs\debugfs.exe" (
  echo ERRORE: manca il bundle e2fsprogs in %TOOLS%\e2fsprogs ^(serve debugfs.exe^). >&2
  exit /b 1
)

rem brotli.exe sta in mingw64 o in ucrt64 secondo la versione di Git for Windows.
set "BROTLI_FOUND="
if exist "%ProgramFiles%\Git\mingw64\bin\brotli.exe" set "BROTLI_FOUND=1"
if exist "%ProgramFiles%\Git\ucrt64\bin\brotli.exe" set "BROTLI_FOUND=1"
if not defined BROTLI_FOUND (
  where brotli.exe >nul 2>nul || (
    echo ERRORE: brotli.exe non trovato ^(installa Git for Windows oppure mettilo nel PATH^). >&2
    exit /b 1
  )
)

"%PY%" "%TOOLS%\rom_build.py" %*
exit /b %ERRORLEVEL%
