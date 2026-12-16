# ============================================================
# ETAPA 5 — BASE RÉU × PROCESSO (1 linha por réu em cada processo)
#
# Junta numa linha só tudo o que se sabe de cada réu de cada
# processo: o nome, o desfecho, a pena e o juiz que vêm da(s)
# sentença(s) (etapa 4b) e a vara, a distribuição e as marcas
# da página do processo (CPOPG). Não precisa do CadÚnico: tudo
# vem do mesmo processo.
#
# De onde vêm os réus:
#   - da sentença (cabeçalho, relatório, dispositivo), via etapa 4b;
#   - da página do processo, quando ela mostra o réu (34% dos casos:
#     nos extintos o TJSP esconde o réu e o nome só está na sentença).
#   O mesmo réu achado nos dois lugares (ou em duas sentenças) vira
#   uma linha só: nome igual ou com no máximo uma letra diferente
#   em cada palavra (SOUZA × SOUSA). Prevalece a grafia da página.
#
# Processo com várias sentenças (5% dos casos): a linha guarda a
# PRIMEIRA sentença em que o resultado do réu foi achado (o
# julgamento) e, à parte, o resultado da ÚLTIMA (ex.: extinção da
# pena anos depois).
#
# RG, filiação e nascimento lidos no texto da sentença só entram
# quando a sentença tem UM réu (com vários, não se sabe de quem é).
# Mesmo assim, o nascimento pode ser de vítima: conferir.
#
# Lê (não acessa a internet; rode DEPOIS das etapas 4 e 4b):
#   PASTA_EXPORTACAO/reu_sentenca.parquet  (etapa 4b)
#   PASTA_EXPORTACAO/decisoes.parquet      (etapa 4)
#   PASTA_TRABALHO/tabelas/processos, partes
# Grava em PASTA_EXPORTACAO:
#   reu_processo.dta / .parquet   1 linha por (processo, réu). Processo
#                                 sem nenhum réu achado: 1 linha com
#                                 nome vazio (para medir a cobertura)
#
# ATENÇÃO: tem NOMES de pessoas (dados públicos, mas pessoais, LGPD).
#
# Uso:  python -X utf8 etapa5_reu_processo.py
# ============================================================

import re

import pandas as pd

import config
import regras as R
from base import log
from etapa4_exportar import ler, para_stata
from reu_sentenca import _dist1

OUT = config.PASTA_EXPORTACAO

# colunas do réu tiradas da sentença principal (a primeira com resultado)
DA_SENTENCA = ["desfecho", "absolvicao_parcial", "resultado_reu", "artigos", "pena_anos", "pena_meses", "pena_total_anos", "pena_total_meses",
               "pena_total_origem", "pena_por_crime", "dias_multa", "regime", "substituicao", "sursis",
               "pena_detracao", "preso_sentenca", "processo_segue", "juiz_sentenca", "juiz_origem", "juiz_texto",
               "juiz_cjpg", "juiz_pagina",
               "situacao_nome", "achado_no_dispositivo", "alertas"]
# colunas do processo (página do CPOPG)
DO_PROCESSO = ["id_processo", "situacao", "classe", "assunto", "foro", "vara", "juiz_atual", "distribuicao_data",
               "distribuicao_tipo", "classe_inicial", "dt_flagrante", "reu_oculto", "tem_execucao",
               "algum_reu_preso_hoje"]
# colunas do réu na página do processo
DA_PAGINA = ["tipo", "marca_reu_preso", "defensoria", "tem_advogado", "feminino_pelo_rotulo"]


def mesmo_nome(a, b):
    """Mesmo réu: nome igual; ou mesmo nº de palavras e no máximo uma
    letra diferente em cada uma (SOUZA x SOUSA, LUIZ x LUIS); ou o
    nome mais curto (2+ palavras) contido no mais longo, com o mesmo
    primeiro nome (A SILVA x A DA SILVA SANTOS)."""
    if a == b:
        return True
    pa, pb = a.split(), b.split()
    if len(pa) == len(pb) and all(_dist1(x, y) for x, y in zip(pa, pb)):
        return True
    curto, longo = sorted((pa, pb), key=len)
    sem_de = [p for p in curto if p not in ("DA", "DE", "DO", "DAS", "DOS", "E")]
    return len(sem_de) >= 2 and curto[0] == longo[0] and set(sem_de) <= set(longo)


def limpar_nome_pagina(nome):
    return R.normalizar(re.split(r"\s*[-–]\s*OUTROS? DOC|,", str(nome), flags=re.I)[0])


def main():
    rs = pd.read_parquet(OUT / "reu_sentenca.parquet")
    dec = pd.read_parquet(OUT / "decisoes.parquet", columns=["hash", "data_janela", "comarca", "rg_texto",
                                                             "filiacao_texto", "nascimento_texto", "cpf_texto"])
    # juiz dos processos sem réu achado: o da 1ª sentença (texto > CJPG > página,
    # como na etapa 4b); sentença sem texto (não entra na 4b): o "Magistrado" do CJPG
    jz = pd.read_parquet(OUT / "decisoes.parquet", columns=["hash", "cd_processo", "magistrado", "data_disponibilizacao"])
    jz = jz.merge(rs.loc[rs["ordem_reu"].fillna(0) == 0, ["hash", "juiz_sentenca", "juiz_origem"]], on="hash", how="left")
    cj = jz["magistrado"].map(lambda s: R.normalizar(s) if isinstance(s, str) and s.strip() else None)
    sem_j = jz["juiz_sentenca"].isna() & cj.notna()
    jz.loc[sem_j, "juiz_sentenca"], jz.loc[sem_j, "juiz_origem"] = cj[sem_j], "cjpg"
    juiz_sem_reu = (jz.dropna(subset=["juiz_sentenca"]).sort_values("data_disponibilizacao")
                    .drop_duplicates("cd_processo").set_index("cd_processo")[["juiz_sentenca", "juiz_origem"]])
    proc = ler("processos")
    partes = ler("partes")
    log.info(f"ETAPA 5: {len(rs)} linhas da etapa 4b, {len(proc)} processos, {len(partes)} partes")

    # ---- 1. réus da sentença, com a qualificação da sentença de réu único ----
    rs = rs[rs["ordem_reu"].fillna(0) > 0].merge(dec, on="hash", how="left")
    unico = rs["n_reus_sentenca"] == 1
    for c in ["rg_texto", "filiacao_texto", "nascimento_texto", "cpf_texto"]:
        rs.loc[~unico, c] = None
    rs["nome_base"] = rs["nome_pagina"].fillna(rs["nome"])
    rs = rs.sort_values(["cd_processo", "data_decisao", "hash", "ordem_reu"])

    # ---- 2. réus da página do processo ----
    pag = partes[partes["eh_reu"] == 1].copy()
    pag["nome_base"] = pag["nome"].map(limpar_nome_pagina)
    pag = pag[pag["nome_base"] != ""].drop_duplicates(["cd_processo", "nome_base"])
    pag_por_proc = {cd: g for cd, g in pag.groupby("cd_processo")}

    # ---- 3. uma linha por réu em cada processo ----
    linhas = []
    for cd, g in rs.groupby("cd_processo", sort=False):
        reus = []   # cada réu: {"nome":..., "sent": [linhas da 4b], "pag": linha da página}
        gp = pag_por_proc.get(cd)
        if gp is not None:
            for p in gp.itertuples(index=False):
                reus.append({"nome": p.nome_base, "sent": [], "pag": p})
        for s in g.itertuples(index=False):
            alvo = next((r for r in reus if mesmo_nome(r["nome"], s.nome_base)), None)
            if alvo is None:
                alvo = {"nome": s.nome_base, "sent": [], "pag": None}
                reus.append(alvo)
            alvo["sent"].append(s)
        linhas += [montar(cd, r) for r in reus]

    # processos que só têm réu na página (nenhuma sentença com réu achado)
    ja = set(rs["cd_processo"])
    for cd, gp in pag_por_proc.items():
        if cd not in ja:
            linhas += [montar(cd, {"nome": p.nome_base, "sent": [], "pag": p}) for p in gp.itertuples(index=False)]
    df = pd.DataFrame(linhas)
    df["ordem_reu"] = df.groupby("cd_processo").cumcount() + 1

    # processos sem nenhum réu achado: 1 linha com nome vazio
    sem = proc.loc[~proc["cd_processo"].isin(df["cd_processo"]), ["cd_processo"]]
    sem = sem.merge(juiz_sem_reu, left_on="cd_processo", right_index=True, how="left")
    df = pd.concat([df, sem.assign(ordem_reu=0)], ignore_index=True)

    # ---- 4. dados do processo, comarca e anos ----
    df = df.merge(proc[["cd_processo"] + DO_PROCESSO], on="cd_processo", how="left")
    jan = (pd.read_parquet(OUT / "decisoes.parquet", columns=["cd_processo", "data_janela", "comarca"])
           .sort_values("data_janela").drop_duplicates("cd_processo")
           .rename(columns={"data_janela": "data_janela_1a"}))
    df = df.merge(jan, on="cd_processo", how="left")
    df["ano_distribuicao"] = pd.to_datetime(df["distribuicao_data"], errors="coerce").dt.year
    df["ano_sentenca"] = pd.to_datetime(df["data_sentenca"], errors="coerce").dt.year
    df["ano_janela"] = pd.to_datetime(df["data_janela_1a"], errors="coerce").dt.year   # ano da coleta
    df["n_reus_processo"] = df.groupby("cd_processo")["ordem_reu"].transform(lambda s: int((s > 0).sum()))
    df["id_reu_processo"] = df["cd_processo"] + "_" + df["ordem_reu"].astype(int).astype(str)
    df["piloto"] = 1

    primeiras = ["id_reu_processo", "cd_processo", "id_processo", "ordem_reu", "nome", "fonte_nome",
                 "na_pagina", "na_sentenca", "n_reus_processo", "comarca", "foro", "vara",
                 "ano_distribuicao", "ano_sentenca", "ano_janela", "data_sentenca", "desfecho", "resultado_reu",
                 "juiz_sentenca", "juiz_origem"]
    df = df[primeiras + [c for c in df.columns if c not in primeiras]]
    for c in ["ordem_reu", "na_pagina", "na_sentenca", "n_sentencas_reu", "pena_anos", "pena_meses",
              "pena_total_anos", "pena_total_meses", "dias_multa", "substituicao", "sursis", "processo_segue",
              "ano_distribuicao", "ano_sentenca", "ano_janela", "absolvicao_parcial"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df.to_parquet(OUT / "reu_processo.parquet", index=False)
    para_stata(df, "reu_processo", "TJSP robo: 1 linha por reu em cada processo (PILOTO)")

    # ---- 5. resumo no log (só contagens) ----
    r = df[df["ordem_reu"] > 0]
    log.info(f"ETAPA 5 concluída: {len(r)} réus em {r['cd_processo'].nunique()} processos; "
             f"{int((df['ordem_reu'] == 0).sum())} processos sem nenhum réu")
    log.info(f"  de onde veio o réu: só sentença {int(((r.na_sentenca == 1) & (r.na_pagina == 0)).sum())}, "
             f"só página {int(((r.na_sentenca == 0) & (r.na_pagina == 1)).sum())}, "
             f"as duas {int(((r.na_sentenca == 1) & (r.na_pagina == 1)).sum())}")
    log.info(f"  resultado achado: {int(r['resultado_reu'].notna().sum())} | "
             f"com RG/filiação/nascimento do texto: {int(r['rg_texto'].notna().sum())}/"
             f"{int(r['filiacao_texto'].notna().sum())}/{int(r['nascimento_texto'].notna().sum())}")
    log.info(f"  ano da sentença: {r['ano_sentenca'].value_counts().sort_index().to_dict()}")
    log.info(f"  desfecho: {r['desfecho'].value_counts(dropna=False).to_dict()}")
    log.info(f"  origem do juiz (todas as linhas): {df['juiz_origem'].value_counts(dropna=False).to_dict()}")


def montar(cd, reu):
    """Uma linha da base: o réu, a sentença principal e a página."""
    sent, p = reu["sent"], reu["pag"]
    linha = {"cd_processo": cd, "nome": reu["nome"], "na_pagina": int(p is not None),
             "na_sentenca": int(bool(sent)), "n_sentencas_reu": len({s.hash for s in sent})}
    fontes = [f for s in sent for f in str(s.fonte_nome or "").split("; ") if f]
    if p is not None:
        fontes.append("pagina_processo")
    linha["fonte_nome"] = "; ".join(dict.fromkeys(fontes)) or None
    linha["grafias_sentenca"] = "; ".join(dict.fromkeys(s.nome for s in sent if s.nome != reu["nome"])) or None
    if sent:
        com_res = [s for s in sent if pd.notna(s.resultado_reu)]
        principal = com_res[0] if com_res else sent[0]
        linha["hash_sentenca"] = principal.hash
        linha["data_sentenca"] = principal.data_decisao
        linha["resultado_sentenca"] = principal.resultado_sentenca   # resultado da sentença inteira
        for c in DA_SENTENCA:
            linha[c] = getattr(principal, c)
        if com_res and com_res[-1].hash != principal.hash:
            linha["resultado_ultima"] = com_res[-1].resultado_reu
            linha["desfecho_ultima"] = com_res[-1].desfecho
            linha["data_ultima"] = com_res[-1].data_decisao
        # qualificação: a primeira sentença (de réu único) que trouxer
        for c in ["rg_texto", "filiacao_texto", "nascimento_texto", "cpf_texto"]:
            linha[c] = next((getattr(s, c) for s in sent if pd.notna(getattr(s, c))), None)
    for c in DA_PAGINA:
        linha[f"pag_{c}"] = getattr(p, c) if p is not None else None
    return linha


if __name__ == "__main__":
    main()
