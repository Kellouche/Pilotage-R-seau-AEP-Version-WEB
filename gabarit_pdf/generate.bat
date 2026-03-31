@echo off
REM ============================================================
REM Script de generation PDF — Gabarit documents francais
REM Usage : generate.bat document.md [output.pdf]
REM ============================================================

setlocal

set INPUT=%1
set OUTPUT=%2
set SCRIPT_DIR=%~dp0

if "%INPUT%"=="" (
    echo Usage : generate.bat document.md [output.pdf]
    echo.
    echo Exemples :
    echo   generate.bat mon_document.md
    echo   generate.bat mon_document.md sortie.pdf
    echo   generate.bat --example
    echo.
    goto :eof
)

if "%INPUT%"=="--example" (
    python "%SCRIPT_DIR%generate_pdf.py" "%SCRIPT_DIR%examples\EXEMPLE_GUIDE_EXPLOITATION.md" "%SCRIPT_DIR%examples\EXEMPLE_GUIDE_EXPLOITATION.pdf"
    goto :eof
)

if "%OUTPUT%"=="" (
    set OUTPUT=%~n1.pdf
)

python "%SCRIPT_DIR%generate_pdf.py" "%INPUT%" "%OUTPUT%"

if %ERRORLEVEL% EQU 0 (
    echo.
    echo PDF genere avec succes : %OUTPUT%
) else (
    echo.
    echo Erreur lors de la generation du PDF.
)

endlocal
