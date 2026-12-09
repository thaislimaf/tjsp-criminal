# ============================================================
# TESTE: EM QUE HORÁRIO O DATAJUD (TJSP) RESPONDE?
#
# A API pública do Datajud traz as movimentações de um processo
# numa consulta só, mas o índice do TJSP vive dando erro 504
# (02/12/2026: 1 de 14 consultas respondeu, em 42 s). Este teste
# faz 5 consultas por hora, entre 22h e 8h, com processos sorteados
# da base, e grava só: hora, status, tempo, achou ou não, nº de
# movimentos. Nenhum nome.
#
# Saída: PASTA_TRABALHO/teste_datajud_noite.csv
# Uso:   python -X utf8 validacao/teste_datajud_noite.py
# ============================================================

import csv
import glob
import random
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

URL = "https://api-publica.datajud.cnj.jus.br/api_publica_tjsp/_search"
# chave pública divulgada pelo CNJ (datajud-wiki.cnj.jus.br/api-publica/acesso)
CHAVE = "cDZHYzlZa0JadVREZDJCendQbXY6SkJlTzNjLV9TRENyQk1RdnFKZGRQdw=="
POR_HORA, INICIO, FIM = 5, 22, 8
SAIDA = config.PASTA_TRABALHO / "teste_datajud_noite.csv"

ids = pd.concat([pd.read_parquet(f, columns=["id_processo"])
                 for f in glob.glob(str(config.PASTA_TRABALHO / "tabelas" / "processos" / "*.parquet"))])
ids = [re.sub(r"\D", "", i) for i in ids["id_processo"].dropna()]

agora = datetime.now()
fim = (agora + timedelta(days=1 if agora.hour >= FIM else 0)).replace(hour=FIM, minute=0, second=0)
novo = not SAIDA.exists()
with open(SAIDA, "a", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    if novo:
        w.writerow(["data_hora", "status", "segundos", "achou", "n_movimentos"])
    while datetime.now() < fim:
        if FIM <= datetime.now().hour < INICIO:          # fora da janela: espera
            time.sleep(300)
            continue
        hora = datetime.now().hour
        for _ in range(POR_HORA):
            t = time.time()
            try:
                r = requests.post(URL, timeout=180, json={"query": {"term": {"numeroProcesso": random.choice(ids)}}},
                                  headers={"Authorization": f"APIKey {CHAVE}", "Content-Type": "application/json"})
                hits = r.json()["hits"]["hits"] if r.status_code == 200 else []
                st = r.status_code
            except Exception as e:
                st, hits = type(e).__name__, []
            w.writerow([datetime.now().isoformat(timespec="seconds"), st, round(time.time() - t, 1),
                        int(bool(hits)), len(hits[0]["_source"].get("movimentos", [])) if hits else ""])
            f.flush()
            time.sleep(60)
        while datetime.now().hour == hora and datetime.now() < fim:   # próxima hora
            time.sleep(60)
