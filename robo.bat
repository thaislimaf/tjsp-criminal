@echo off
REM ============================================================
REM ROBO TJSP - o unico comando (desde a versao 0.3.0)
REM
REM Clique duas vezes para rodar tudo:
REM   1. mapa das classes do CJPG (so as contagens que faltam);
REM   2. coleta de ANO_INICIO a ANO_FIM (config.py), pulando o que
REM      ja foi baixado;
REM   3. leitura e exportacao dos .dta: no maximo uma vez a cada
REM      24 h durante a coleta e sempre no fim.
REM
REM Na linha de comando:
REM   robo.bat          tudo
REM   robo.bat ler      so rele e exporta (nao acessa o TJSP)
REM   robo.bat status   so mostra quanto ja foi coletado
REM
REM Para mudar anos ou classes, edite o config.py (nao este arquivo).
REM Pode fechar a janela a qualquer momento: o robo recomeca de
REM onde parou. Enquanto ele roda, o Windows nao entra em suspensao.
REM ============================================================
chcp 65001 > nul
set PY=%USERPROFILE%\.venvs\tjsp\Scripts\python.exe
set TJSP_ROBO_TRABALHO=%USERPROFILE%\TJSP_ROBO
if "%TJSP_ROBO_EXPORTACAO%"=="" set TJSP_ROBO_EXPORTACAO=%TJSP_ROBO_TRABALHO%\exportacao
cd /d "%~dp0"

"%PY%" -X utf8 robo.py %1
echo.
pause
