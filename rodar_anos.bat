@echo off
REM ============================================================
REM ROBO TJSP - varios anos em sequencia (para rodar dias seguidos)
REM
REM Para cada ano, de ANO_INICIO a ANO_FIM:
REM   1. sentencas do ano (CJPG) e paginas dos processos (CPOPG);
REM   2. espera 15 min e repete o passo 1: se o TJSP derrubou a
REM      coleta no meio (erros 500 seguidos), a segunda volta pega
REM      o que faltou; se nada faltou, ela termina em segundos;
REM   3. le tudo e exporta os .dta, o reu_sentenca.dta (4b) e o
REM      reu_processo.dta (5), para que cada ano concluido ja fique
REM      disponivel. A leitura rele TODOS os anos ja coletados:
REM      ~3,5 h por ano em dez/2026, e cresce com a base.
REM
REM ANO_INICIO = 2015 porque 2012-2014 ja estao completos (comecar
REM em 2012 refaria tres leituras sem necessidade).
REM Pode fechar a janela a qualquer momento: na proxima vez o
REM robo recomeca de onde parou. Para so atualizar a base sem
REM coletar, use ler_e_exportar.bat.
REM Enquanto o robo roda, o Windows nao entra em suspensao.
REM ============================================================
chcp 65001 > nul
set PY=%USERPROFILE%\.venvs\tjsp\Scripts\python.exe
set ANO_INICIO=2015
set ANO_FIM=2025
set TJSP_ROBO_TRABALHO=%USERPROFILE%\TJSP_ROBO
if "%TJSP_ROBO_EXPORTACAO%"=="" set TJSP_ROBO_EXPORTACAO=%TJSP_ROBO_TRABALHO%\exportacao
cd /d "%~dp0"

for /L %%A in (%ANO_INICIO%,1,%ANO_FIM%) do (
    for /L %%V in (1,1,2) do (
        echo.
        echo ==== %%A - volta %%V: sentencas [CJPG] ====
        "%PY%" -X utf8 etapa1_cjpg.py --inicio %%A-01-01 --fim %%A-12-31
        echo ==== %%A - volta %%V: paginas dos processos [CPOPG] ====
        "%PY%" -X utf8 etapa2_cpopg.py --aleatorio
        if %%V==1 (
            echo Pausa de 15 min antes da volta de conferencia...
            timeout /t 900 /nobreak > nul
        )
    )
    echo ==== %%A: leitura, exportacao e base reu x processo ====
    "%PY%" -X utf8 etapa3_ler.py
    "%PY%" -X utf8 etapa4_exportar.py
    "%PY%" -X utf8 etapa4b_reu_sentenca.py
    "%PY%" -X utf8 etapa5_reu_processo.py
    "%PY%" -X utf8 status.py
)
echo.
echo ==== FIM: %ANO_INICIO% a %ANO_FIM% ====
pause
