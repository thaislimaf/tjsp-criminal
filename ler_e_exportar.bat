@echo off
REM ============================================================
REM ROBO TJSP - so leitura e exportacao (nao acessa o TJSP)
REM
REM Rele tudo o que ja foi coletado e grava os .dta, o
REM reu_sentenca.dta (4b) e o reu_processo.dta (5).
REM Use quando quiser a base atualizada no meio da coleta.
REM Leva umas 3 horas (a leitura passa por todos os processos).
REM Nao rode ao mesmo tempo que outra leitura.
REM ============================================================
chcp 65001 > nul
set PY=%USERPROFILE%\.venvs\tjsp\Scripts\python.exe
set TJSP_ROBO_TRABALHO=%USERPROFILE%\TJSP_ROBO
if "%TJSP_ROBO_EXPORTACAO%"=="" set TJSP_ROBO_EXPORTACAO=%TJSP_ROBO_TRABALHO%\exportacao
cd /d "%~dp0"

echo === ETAPA 3: leitura ===
"%PY%" -X utf8 etapa3_ler.py
echo === ETAPA 4: exportacao para o Stata ===
"%PY%" -X utf8 etapa4_exportar.py
echo === ETAPA 4b: resultado por reu em cada sentenca ===
"%PY%" -X utf8 etapa4b_reu_sentenca.py
echo === ETAPA 5: base reu x processo ===
"%PY%" -X utf8 etapa5_reu_processo.py
"%PY%" -X utf8 status.py
echo.
echo ==== FIM ====
pause
