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
#   banco de trabalho (cjpg_decisao)          texto das sentenças, só as
#                                             que não estão no cache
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

import hashlib
import json
import re
import sys

import pandas as pd

import config
import regras as R
from base import abrir_cache, chaves_no_cache, conectar, descomprimir, em_paralelo, gravar_cache, ler_cache, limpar_cache, \
    log, versao
from etapa4_exportar import ler, para_stata
from reu_sentenca import _dist1, alertas, reus_da_sentenca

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


def _reus(item):
    h, blob, nomes_pag, juiz_pagina, juiz_cjpg = item
    try:
        return h, reus_da_sentenca(descomprimir(blob), nomes_pag, juiz_pagina, juiz_cjpg)
    except Exception as e:  # uma sentença com erro não para a etapa
        return h, {"erro": f"{type(e).__name__}: {str(e)[:150]}"}


def main():
    dec = pd.read_parquet(OUT / "decisoes.parquet", columns=["hash", "cd_processo", "id_processo", "data_disponibilizacao",
                                                             "resultado", "tem_texto", "magistrado"])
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

    # o resultado depende do texto e também dos réus e do juiz da página, que
    # podem chegar depois da sentença (etapa 2): os três entram na chave do cache
    ver = versao("regras.py", "reu_sentenca.py")
    entrada = {d.hash: (pagina.get(d.cd_processo, []), juiz.get(d.cd_processo), d.magistrado)
               for d in dec.itertuples(index=False)}
    chave = {h: h + "|" + hashlib.sha1(json.dumps(e, ensure_ascii=False, default=str).encode()).hexdigest()[:12]
             for h, e in entrada.items()}
    cache = abrir_cache()
    feitas = chaves_no_cache(cache, "reu_sentenca", ver)
    faltam = [h for h in entrada if chave[h] not in feitas]
    log.info(f"  {len(faltam)} lidas agora (o resto vem do cache)")
    con = conectar()

    def textos(bloco):
        return [(h, blob, *entrada[h]) for h, blob in
                con.execute(f"SELECT hash, texto FROM cjpg_decisao WHERE hash IN ({','.join('?' * len(bloco))})", bloco)]

    falhas, estouradas = {}, {}   # estouro do limite de tempo: fora do cache, relida na próxima rodada
    for res in em_paralelo(_reus, (textos(faltam[i:i + 1000]) for i in range(0, len(faltam), 1000)), len(faltam)):
        for h, x in res:
            if isinstance(x, dict):
                falhas[h] = x["erro"]
                log.warning(f"  {h}: {x['erro']}")
            elif x[1]["nome_timeout"]:
                estouradas[h] = x
        gravar_cache(cache, "reu_sentenca", ver, {chave[h]: x for h, x in res if h not in falhas and h not in estouradas})
    con.close()
    if not LIMITE:
        limpar_cache(cache, "reu_sentenca", set(chave.values()))

    linhas, lidos = [], {}
    for i, d in enumerate(dec.itertuples(index=False), 1):
        nomes_pag = pagina.get(d.cd_processo, [])
        base = {"hash": d.hash, "cd_processo": d.cd_processo, "id_processo": d.id_processo,
                "data_decisao": d.data_disponibilizacao, "resultado_sentenca": d.resultado,
                "n_reus_pagina": len(nomes_pag)}
        if d.hash in falhas:
            linhas.append({**base, "erro_leitura": 1})
            continue
        if chave[d.hash] not in lidos and d.hash not in estouradas:   # o cache é lido aos poucos
            lidos = ler_cache(cache, "reu_sentenca", ver, [chave[h] for h in dec["hash"].iloc[i - 1:i + 4999]])
        reus, info = lidos.get(chave[d.hash]) or estouradas[d.hash]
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
            linha["alertas"] = alertas(r)
            linhas.append(linha)
        if i % 5000 == 0:
            log.info(f"  {i}/{len(dec)} sentenças | {len(linhas)} linhas | {len(falhas)} com erro")
    cache.close()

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
    log.info(f"ETAPA 4b concluída: {len(dec)} sentenças, {len(falhas)} com erro de leitura")
    log.info(f"  sentenças sem nenhum réu achado: {int((df['ordem_reu'] == 0).sum())}")
    if "alertas" in com_reu:
        log.info(f"  alertas (combinação que a lei não permite; conferir): {com_reu['alertas'].value_counts().to_dict()}")
    log.info(f"  linhas de réu: {len(com_reu)} | resultado achado: {int(com_reu['resultado_reu'].notna().sum())}")
    log.info(f"  nome bate com a página: {com_reu['bate_pagina'].value_counts(dropna=False).to_dict()}")
    log.info(f"  resultado por réu: {com_reu['resultado_reu'].value_counts(dropna=False).head(12).to_dict()}")


if __name__ == "__main__":
    main()
