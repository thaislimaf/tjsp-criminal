@echo off
REM ============================================================
REM ROBO TJSP - so a COLETA de um ano (etapas 1 e 2), sem leitura
REM
REM Uso: clique duas vezes e digite o ano, ou na linha de comando:
REM      coletar_ano.bat 2014
REM
REM Faz duas voltas (a segunda pega o que o TJSP derrubou na
REM primeira). NAO roda a etapa 3 (leitura) nem a 4 (exportacao):
REM elas rodam depois, uma vez so, com todos os anos.
REM Pode fechar a janela a qualquer momento: o robo recomeca de
REM onde parou.
REM ============================================================
chcp 65001 > nul
set PY=%USERPROFILE%\.venvs\tjsp\Scripts\python.exe
set TJSP_ROBO_TRABALHO=%USERPROFILE%\TJSP_ROBO
cd /d "%~dp0"

set ANO=%1
if "%ANO%"=="" set /p ANO=Ano a coletar:

for /L %%V in (1,1,2) do (
    echo.
    echo ==== %ANO% - volta %%V: sentencas [CJPG] ====
    "%PY%" -X utf8 etapa1_cjpg.py --inicio %ANO%-01-01 --fim %ANO%-12-31
    echo ==== %ANO% - volta %%V: paginas dos processos [CPOPG] ====
    "%PY%" -X utf8 etapa2_cpopg.py --aleatorio
    if %%V==1 (
        echo Pausa de 15 min antes da volta de conferencia...
        timeout /t 900 /nobreak > nul
    )
)
echo.
echo ==== FIM da coleta de %ANO% ====
pause
