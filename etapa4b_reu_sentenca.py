# ============================================================
# ETAPA 4b — RESULTADO POR RÉU EM CADA SENTENÇA (PILOTO)
#
# A etapa 4 dá UM resultado por sentença. Esta etapa aplica o
# reu_sentenca.py a cada sentença e grava UMA LINHA POR RÉU citado:
# nome, resultado (condenação, absolvição, extinção...), pena,
# regime, substituição, se estava preso na sentença e o juiz.
#
# Status: PILOTO. Conferido em 15 sentenças com vários réus
# (S01-S15, 100% depois das correções 1-13); ainda sem conferência
# numa amostra aleatória. Use com a marca de piloto.
#
# Lê (não acessa a internet; rode DEPOIS da etapa 4):
#   PASTA_EXPORTACAO/decisoes_texto.parquet   texto das sentenças
#   PASTA_EXPORTACAO/decisoes.parquet         data e resultado da sentença
#   PASTA_TRABALHO/tabelas/partes, processos  réus e juiz da página
# Grava em PASTA_EXPORTACAO:
#   reu_sentenca.dta / .parquet   1 linha por (sentença, réu). Sentença
#                                 sem nenhum réu achado: 1 linha com
#                                 nome vazio (para medir a cobertura)
#
# ATENÇÃO: tem NOMES de pessoas (dados públicos, mas pessoais, LGPD).
#
# Uso:  python -X utf8 etapa4b_reu_sentenca.py        (todas as sentenças)
#       python -X utf8 etapa4b_reu_sentenca.py 500    (teste: 500 sorteadas)
# ============================================================

import re
import sys

import pandas as pd

import config
import regras as R
from base import log
from etapa4_exportar import ler, para_stata
from reu_sentenca import _dist1, reus_da_sentenca

OUT = config.PASTA_EXPORTACAO
# teste: "python etapa4b_reu_sentenca.py 500" lê só 500 sentenças sorteadas
LIMITE = int(sys.argv[1]) if len(sys.argv) > 1 else None

# colunas de cada réu que vêm do reu_sentenca.py
CAMPOS = ["nome", "fonte_nome", "achado_no_dispositivo", "situacao_nome", "resultado_reu", "desfecho",
          "absolvicao_parcial", "artigos",
          "pena_anos", "pena_meses", "pena_total_anos", "pena_total_meses", "pena_total_origem", "pena_por_crime",
          "dias_multa", "regime", "substituicao", "sursis", "pena_detracao", "preso_sentenca", "processo_segue",
          "juiz_pagina", "juiz_texto", "juiz_cjpg", "juiz_sentenca", "juiz_origem", "trecho", "trecho_prisao"]


def nome_da_pagina(nome, nomes_pagina):
    """Nome do réu na página do processo que corresponde ao nome achado na
    sentença: igual, ou com no máximo uma letra diferente em cada palavra
    (SOUZA x SOUSA). Devolve (nome da página, como bateu)."""
    if not nome:
        return None, None
    if nome in nomes_pagina:
        return nome, "igual"
    p1 = nome.split()
    for n in nomes_pagina:
        p2 = n.split()
        if len(p1) == len(p2) and all(_dist1(a, b) for a, b in zip(p1, p2)):
            return n, "uma letra por palavra"
    return None, None


def main():
    dec = pd.read_parquet(OUT / "decisoes.parquet", columns=["hash", "cd_processo", "id_processo", "data_disponibilizacao",
                                                             "resultado", "tem_texto", "magistrado"])
    txt = pd.read_parquet(OUT / "decisoes_texto.parquet", columns=["hash", "texto"])
    dec = dec.merge(txt, on="hash", how="left")
    dec = dec[dec["tem_texto"] == 1]
    if LIMITE:
        dec = dec.sample(min(LIMITE, len(dec)), random_state=20261201)   # teste rápido
    log.info(f"ETAPA 4b: {len(dec)} sentenças com texto")

    # réus e juiz da página do processo (CPOPG)
    partes = ler("partes")
    pagina = {}
    if not partes.empty:
        for cd, nome in partes.loc[partes["eh_reu"] == 1, ["cd_processo", "nome"]].itertuples(index=False):
            n = R.normalizar(re.split(r"\s*[-–]\s*OUTROS? DOC|,", str(nome), flags=re.I)[0])
            if n:
                pagina.setdefault(cd, []).append(n)
    proc = ler("processos")
    juiz = dict(zip(proc["cd_processo"], proc["juiz_atual"])) if not proc.empty else {}

    linhas, falhas = [], 0
    for i, d in enumerate(dec.itertuples(index=False), 1):
        nomes_pag = pagina.get(d.cd_processo, [])
        base = {"hash": d.hash, "cd_processo": d.cd_processo, "id_processo": d.id_processo,
                "data_decisao": d.data_disponibilizacao, "resultado_sentenca": d.resultado,
                "n_reus_pagina": len(nomes_pag)}
        try:
            reus, info = reus_da_sentenca(d.texto, nomes_pag, juiz.get(d.cd_processo), d.magistrado)
        except Exception as e:  # uma sentença com erro não para a etapa
            falhas += 1
            log.warning(f"  {d.hash}: {type(e).__name__}: {str(e)[:150]}")
            linhas.append({**base, "erro_leitura": 1})
            continue
        base.update({"n_reus_sentenca": len(reus), "n_trechos_dispositivo": info["n_trechos"],
                     "resultados_no_dispositivo": info["resultados_no_dispositivo"],
                     "reus_nao_citados": "; ".join(info["reus_nao_citados"]) or None, "erro_leitura": 0})
        if not reus:   # sentença sem réu achado: guarda ao menos o juiz
            base.update({"juiz_sentenca": info["juiz_sentenca"], "juiz_origem": info["juiz_origem"]})
        if not reus:
            linhas.append({**base, "ordem_reu": 0})
            continue
        for k, r in enumerate(reus, 1):
            linha = {**base, "ordem_reu": k}
            for c in CAMPOS:
                v = r.get(c)
                linha[c] = "; ".join(map(str, v)) if isinstance(v, (list, tuple)) else v
            linha["trecho"] = (linha["trecho"] or "")[:300] or None
            linha["nome_pagina"], linha["bate_pagina"] = nome_da_pagina(r.get("nome"), nomes_pag)
            linhas.append(linha)
        if i % 5000 == 0:
            log.info(f"  {i}/{len(dec)} sentenças | {len(linhas)} linhas | {falhas} com erro")

    df = pd.DataFrame(linhas)
    for c in ["pena_anos", "pena_meses", "pena_total_anos", "pena_total_meses", "dias_multa", "substituicao",
              "sursis", "processo_segue", "n_reus_pagina", "n_reus_sentenca", "n_trechos_dispositivo", "ordem_reu",
              "absolvicao_parcial"]:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["piloto"] = 1
    df.to_parquet(OUT / "reu_sentenca.parquet", index=False)
    para_stata(df, "reu_sentenca", "TJSP robo: resultado por reu em cada sentenca (PILOTO)")

    # resumo no log (só contagens)
    com_reu = df[df["ordem_reu"].fillna(0) > 0]
    log.info(f"ETAPA 4b concluída: {len(dec)} sentenças, {falhas} com erro de leitura")
    log.info(f"  sentenças sem nenhum réu achado: {int((df['ordem_reu'] == 0).sum())}")
    log.info(f"  linhas de réu: {len(com_reu)} | resultado achado: {int(com_reu['resultado_reu'].notna().sum())}")
    log.info(f"  nome bate com a página: {com_reu['bate_pagina'].value_counts(dropna=False).to_dict()}")
    log.info(f"  resultado por réu: {com_reu['resultado_reu'].value_counts(dropna=False).head(12).to_dict()}")


if __name__ == "__main__":
    main()
