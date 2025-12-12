@echo off
title MF Financier Launcher
color 0A

:: 1. Define o diretório do projeto (Garante que ache config_api.json e icons)
cd /d "C:\PlannerFinanceiro"

echo ==========================================
echo      INICIANDO MF FINANCIER PRO
echo ==========================================
echo.

:: 2. Executa o script usando o Python da VENV
:: O comando abaixo chama o python.exe de dentro da .venv
".venv\Scripts\python.exe" "planner_finaceiro.py"

:: 3. Se o programa fechar por erro, pausa para você ler o Traceback
if %errorlevel% neq 0 (
    echo.
    echo ==========================================
    echo OCORREU UM ERRO! O programa fechou.
    echo Veja a mensagem acima.
    echo ==========================================
    pause
)