# ============================================================
# ETAPA 4 — EXPORTAÇÃO PARA O STATA
#
# Lê as tabelas da etapa 3 e grava, em PASTA_EXPORTACAO:
#   reus.dta           1 linha por (processo, réu): a base de
#                      partida para o pareamento com o CadÚnico
#   processos.dta, eventos.dta, decisoes.dta, partes.dta,
#   movimentacoes.dta, audiencias.dta, historico_classes.dta,
#   incidentes.dta, delegacia.dta
#   nomes_reus.dta     1 linha por (processo, nome de réu), juntando o
#                      CPOPG e o texto da sentença (onde o CPOPG oculta)
#   decisoes_texto.parquet  (texto integral das sentenças)
#
# ATENÇÃO: reus.dta, partes.dta e nomes_reus.dta têm NOMES de pessoas. São dados
# públicos, mas pessoais (LGPD): não compartilhe esses arquivos.
#
# Uso:  python etapa4_exportar.py
# ============================================================

import re

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import config
import regras as R
from base import conectar, descomprimir, log

PASTA_TAB = config.PASTA_TRABALHO / "tabelas"
OUT = config.PASTA_EXPORTACAO


def gravar_textos():
    """Texto integral das sentenças, lido do banco em lotes (a base inteira não cabe na memória)."""
    esquema = pa.schema([(c, pa.string()) for c in ("hash", "cd_processo", "id_processo", "texto")])
    con = conectar()
    cur = con.execute("SELECT hash, cd_processo, id_processo, texto FROM cjpg_decisao")
    with pq.ParquetWriter(OUT / "decisoes_texto.parquet", esquema) as w:
        while lote := cur.fetchmany(5000):
            h, cd, idp, t = zip(*lote)
            w.write_table(pa.table([list(h), list(cd), list(idp), [descomprimir(x) for x in t]], schema=esquema))
    con.close()


def ler(nome):
    p = PASTA_TAB / nome
    if p.is_dir():
        partes = sorted(p.glob("*.parquet"))
        return pd.concat([pd.read_parquet(f) for f in partes], ignore_index=True) if partes else pd.DataFrame()
    if p.with_suffix(".parquet").exists():
        return pd.read_parquet(p.with_suffix(".parquet"))
    return pd.DataFrame()


def para_stata(df, nome, rotulo):
    if df.empty:
        log.info(f"  {nome}: vazio, não exportado")
        return
    df = df.copy()
    datas = {}
    for c in df.columns:
        if c.startswith("dt_") or c in ("data", "distribuicao_data", "data_disponibilizacao", "data_janela", "data_decisao"):
            df[c] = pd.to_datetime(df[c], errors="coerce")
            datas[c] = "td"
        elif not (pd.api.types.is_numeric_dtype(df[c]) or pd.api.types.is_bool_dtype(df[c])):
            # texto (inclusive colunas inteiramente vazias): o Stata exige strings
            df[c] = df[c].map(lambda v: "" if v is None or (isinstance(v, float) and v != v) else str(v)[:2000]).astype(object)
        elif pd.api.types.is_bool_dtype(df[c]):
            df[c] = df[c].astype("int8")
    df.columns = [c[:32] for c in df.columns]
    df.to_stata(OUT / f"{nome}.dta", write_index=False, version=118, convert_dates=datas, data_label=rotulo[:80])
    log.info(f"  {nome}.dta: {len(df)} linhas, {df.shape[1]} variáveis")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    proc = ler("processos")
    partes = ler("partes")
    dec = ler("decisoes")

    # decisão principal de cada processo: a primeira com resultado identificado
    if not dec.empty:
        dec.drop(columns=["nomes_texto_fontes"]).to_parquet(OUT / "decisoes.parquet", index=False)
        gravar_textos()
        principal = (dec[dec["resultado"].notna() & (dec["resultado"] != "sem_texto")].sort_values("data_disponibilizacao")
                     .drop_duplicates("cd_processo"))
        principal = principal.drop(columns=["nomes_texto_fontes", "hash", "id_processo", "classe", "assunto", "comarca",
                                            "foro", "vara"])
        principal = principal.rename(columns={c: f"sent_{c}" for c in principal.columns if c != "cd_processo"})
        principal = principal.rename(columns={"sent_data_disponibilizacao": "data_decisao"})
    else:
        principal = pd.DataFrame(columns=["cd_processo"])

    # nomes de réus: 1 linha por processo x nome, juntando o que o CPOPG
    # mostra (fonte "cpopg") com o que sai do texto das sentenças
    # (fonte "cabecalho", "qualificado", "verbo" ou "punibilidade")
    nomes = []
    if not partes.empty:
        for cd, nome in partes.loc[partes["eh_reu"] == 1, ["cd_processo", "nome"]].itertuples(index=False):
            n = R.normalizar(re.split(r"\s*[-–]\s*OUTROS? DOC|,", str(nome), flags=re.I)[0])
            if n:
                nomes.append({"cd_processo": cd, "nome": n, "fonte": "cpopg"})
    if not dec.empty:   # nomes lidos na etapa 3 ("fonte<TAB>nome" por linha)
        for cd, lista in dec[["cd_processo", "nomes_texto_fontes"]].itertuples(index=False):
            nomes += [{"cd_processo": cd, "nome": n, "fonte": f} for f, n in (x.split("\t", 1) for x in (lista or "").split("\n") if x)]
    nomes = pd.DataFrame(nomes, columns=["cd_processo", "nome", "fonte"])
    if not nomes.empty:
        fontes = nomes.groupby(["cd_processo", "nome"])["fonte"].agg(lambda s: ";".join(dict.fromkeys(s)))
        nomes = fontes.reset_index()
        # a busca de nomes de alguma sentença do processo passou do limite de tempo: a lista pode estar incompleta
        estourou = dec.groupby("cd_processo")["nome_timeout"].max()
        nomes["nome_timeout"] = nomes["cd_processo"].map(estourou).fillna(0).astype("int8")
        # só "verbo"/"punibilidade" -> descartado (63-81% eram outra pessoa)
        nomes = nomes[nomes["fonte"].str.contains("cpopg|cabecalho|qualificado")]
        nomes["no_cpopg"] = nomes["fonte"].str.contains("cpopg").astype("int8")
        # confiança: alta = página do processo ou cabeçalho da sentença
        # (86% idênticos ao CPOPG no teste); baixa = só o 1º parágrafo
        # ("NOME, qualificado..."), que também pega vítimas/testemunhas
        nomes["confianca"] = nomes["fonte"].str.contains("cpopg|cabecalho").map({True: "alta", False: "baixa"})

    if not proc.empty:
        proc = proc.merge(principal, on="cd_processo", how="left")
        proc["ano_distribuicao"] = pd.to_datetime(proc["distribuicao_data"], errors="coerce").dt.year
        proc["ano_sentenca"] = pd.to_datetime(proc["data_decisao"], errors="coerce").dt.year
        com_nome = set(nomes["cd_processo"]) if not nomes.empty else set()
        proc["tem_nome_reu"] = proc["cd_processo"].isin(com_nome).astype("int8")
        com_nome_alta = set(nomes.loc[nomes["confianca"] == "alta", "cd_processo"]) if not nomes.empty else set()
        proc["tem_nome_reu_alta"] = proc["cd_processo"].isin(com_nome_alta).astype("int8")
        reus = (partes[partes["eh_reu"] == 1].drop(columns=["eh_reu"]).rename(columns={"defensoria": "defensoria_reu"})
                .merge(proc, on="cd_processo", how="left"))
    else:
        reus = pd.DataFrame()

    log.info(f"ETAPA 4: exportando para {OUT}")
    para_stata(reus, "reus", "TJSP robo: 1 linha por processo x reu (CPOPG + sentenca CJPG)")
    para_stata(proc, "processos", "TJSP robo: 1 linha por processo")
    para_stata(ler("eventos"), "eventos", "TJSP robo: eventos (prisao, soltura, denuncia, sentenca)")
    if not dec.empty:
        dec["ano_janela"] = pd.to_datetime(dec["data_janela"], errors="coerce").dt.year
    para_stata(dec.drop(columns=["nomes_texto_fontes"]) if not dec.empty else dec, "decisoes", "TJSP robo: decisoes do CJPG")
    para_stata(partes, "partes", "TJSP robo: partes do processo")
    para_stata(nomes, "nomes_reus", "TJSP robo: nomes de reus (CPOPG + texto da sentenca)")
    for nome in ["movimentacoes", "audiencias", "historico_classes", "incidentes", "delegacia"]:
        para_stata(ler(nome), nome, f"TJSP robo: {nome}")
    log.info("ETAPA 4 concluída.")


if __name__ == "__main__":
    main()
