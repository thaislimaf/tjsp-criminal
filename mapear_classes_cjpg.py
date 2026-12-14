# ============================================================
# MAPA DAS CLASSES DO CJPG: quantas sentenças cada classe tem
#
# Não baixa sentenças. Para cada classe criminal do e-SAJ e cada
# ano, faz UMA consulta ao CJPG (o ano inteiro, estado inteiro) e
# guarda o total que o site anuncia. Serve para documentar a
# escolha das classes coletadas (config.CLASSES_CJPG): quanto fica
# dentro e quanto fica fora da coleta, classe a classe.
#
# Classes consultadas:
#   - todas as folhas do ramo PROCESSO CRIMINAL da árvore de
#     classes do CJPG (inclui execução penal, que o e-SAJ põe
#     dentro desse ramo);
#   - config.CLASSES_SO_CONTAR (o nó "CLASSES ANTIGAS DO SAJ").
# A árvore é baixada de novo a cada rodada (cjpg/classeTreeSelect.do)
# e guardada em arvore_classes_cjpg.csv, com o caminho e o código
# CNJ de cada classe.
#
# ANO = ano da DATA DE DISPONIBILIZAÇÃO no CJPG, o único filtro de
# data que a consulta oferece (o mesmo da etapa 1).
#
# CONFERÊNCIA: um total zero só é aceito depois de uma segunda
# consulta. O total é lido por base.n_resultados: a leitura do
# juscraper dava zero quando o texto de uma sentença da página dizia
# "não foram encontrados" (ex.: Ação Penal Ordinária 2021 = 0; o site
# mostra 100.048). Os zeros contados antes da correção (14/12/2026)
# são apagados por conferir_zeros.py e contados de novo.
#
# Pode ser interrompido: na próxima rodada só faz as consultas que
# faltam. Use --refazer para consultar tudo de novo.
#
# NÃO rode ao mesmo tempo que as etapas 1 ou 2 (seriam duas sessões
# acessando o e-SAJ em paralelo). As etapas 3, 4, 4b e 5 não acessam
# a internet e podem rodar junto.
#
# Uso:
#   python -X utf8 mapear_classes_cjpg.py                     (2012-2015)
#   python -X utf8 mapear_classes_cjpg.py --anos 2012 2024
#
# Saídas (em config.PASTA_EXPORTACAO):
#   arvore_classes_cjpg.csv  uma linha por nó da árvore criminal
#   mapa_classes_cjpg.csv    uma linha por classe × ano, com o total
#                            anunciado e a situação na coleta
# ============================================================

import argparse
import csv
import time

from bs4 import BeautifulSoup

import config
from base import Esaj, RoboParado, agora, conectar, log, n_resultados

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cjpg_contagem (
    classe TEXT, ano INTEGER, n_anunciado INTEGER, consultado_em TEXT,
    PRIMARY KEY (classe, ano)
);
"""


def ler_arvore(html):
    """Devolve uma lista de dicts: id, codigo_cnj, nome, caminho, folha."""
    soup = BeautifulSoup(html, "lxml")
    nos = []
    for sp in soup.find_all("span", attrs={"searchid": True}):
        li = sp.find_parent("li")
        nomes, pai = [], li
        while pai is not None:
            x = pai.find("span", attrs={"searchid": True})
            nomes.append(x.get_text(strip=True))
            pai = pai.find_parent("li")
        # searchValue = "código-nome|código-nome..." (relativo); o último é o do nó
        ultimo = (sp.get("searchvalue") or "").split("|")[-1]
        nos.append({
            "id": sp["value"],
            "codigo_cnj": ultimo.split("-")[0] if "-" in ultimo else "",
            "nome": sp.get_text(strip=True),
            "caminho": " > ".join(reversed(nomes)),
            "folha": int(li.find("ul") is None),
        })
    return nos


def contar(esaj, classe, ano):
    """Total anunciado pelo CJPG para a classe no ano (None se ilegível)."""
    params = {
        "conversationId": "", "dadosConsulta.pesquisaLivre": "", "tipoNumero": "UNIFICADO",
        "classeTreeSelection.values": classe,
        "dadosConsulta.dtInicio": f"01/01/{ano}", "dadosConsulta.dtFim": f"31/12/{ano}",
        "dadosConsulta.ordenacao": "DESC", "varasTreeSelection.values": "",
    }
    n = None
    for tentativa in range(3):
        html = esaj.get("cjpg/pesquisar.do", params)
        try:
            n = n_resultados(html)
        except ValueError as e:
            log.warning(f"  {classe} {ano}: página ilegível ({str(e)[:80]}); repetindo")
            time.sleep(config.ESPERA_APOS_FALHA)
            continue
        if n > 0 or tentativa > 0:
            break
        time.sleep(10)  # zero: confirma com uma segunda consulta
    return n


def situacao(no):
    if no["id"] in config.CLASSES_CJPG:
        return "coletada"
    if no["id"] in config.CLASSES_SO_CONTAR:
        return "so_contada"
    return "fora"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anos", nargs=2, type=int, default=[2012, 2015], metavar=("INICIO", "FIM"))
    ap.add_argument("--refazer", action="store_true")
    a = ap.parse_args()
    anos = list(range(a.anos[0], a.anos[1] + 1))

    con = conectar()
    con.executescript(ESQUEMA)
    esaj = Esaj()
    pasta = config.PASTA_EXPORTACAO
    pasta.mkdir(parents=True, exist_ok=True)

    # 1) árvore de classes
    html = esaj.get("cjpg/classeTreeSelect.do",
                    {"campoId": "classe", "mostrarBotoesSelecaoRapida": "true", "conversationId": ""})
    arvore = [n for n in ler_arvore(html)
              if n["caminho"].startswith("PROCESSO CRIMINAL") or n["id"] in config.CLASSES_SO_CONTAR]
    if not any(n["caminho"].startswith("PROCESSO CRIMINAL") for n in arvore):
        raise SystemExit("A árvore de classes veio sem o ramo PROCESSO CRIMINAL; o site mudou?")
    for n in arvore:
        n["situacao"] = situacao(n)
    with open(pasta / "arvore_classes_cjpg.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["id", "codigo_cnj", "nome", "caminho", "folha", "situacao"])
        w.writeheader()
        w.writerows(arvore)
    faltando = set(config.CLASSES_CJPG) - {n["id"] for n in arvore}
    if faltando:
        log.warning(f"Classes do config que não estão na árvore: {sorted(faltando)}")

    # 2) uma consulta por folha × ano
    folhas = [n for n in arvore if n["folha"]]
    feitas = set() if a.refazer else {(r[0], r[1]) for r in con.execute(
        "SELECT classe, ano FROM cjpg_contagem WHERE n_anunciado IS NOT NULL")}
    tarefas = [(n, ano) for ano in anos for n in folhas if (n["id"], ano) not in feitas]
    log.info(f"MAPA DO CJPG: {len(folhas)} classes × {len(anos)} anos; {len(tarefas)} consultas a fazer.")
    try:
        for i, (n, ano) in enumerate(tarefas, 1):
            total = contar(esaj, n["id"], ano)
            with con:
                con.execute("INSERT OR REPLACE INTO cjpg_contagem VALUES (?,?,?,?)",
                            (n["id"], ano, total, agora()))
            if i % 20 == 0 or i == len(tarefas):
                log.info(f"  {i}/{len(tarefas)} | {ano} {n['nome']}: {total}")
    except RoboParado as e:
        log.error(f"PAROU: {e} Rode de novo mais tarde; ele recomeça de onde parou.")
    except KeyboardInterrupt:
        log.info("Interrompido pelo usuário. O que já foi contado continua no banco.")

    # 3) exporta o mapa (o que já estiver contado)
    contagem = {(r[0], r[1]): r[2] for r in con.execute("SELECT classe, ano, n_anunciado FROM cjpg_contagem")}
    con.close()
    with open(pasta / "mapa_classes_cjpg.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "codigo_cnj", "classe", "caminho", "situacao", "ano", "n_anunciado"])
        for n in folhas:
            for ano in anos:
                w.writerow([n["id"], n["codigo_cnj"], n["nome"], n["caminho"], n["situacao"], ano,
                            contagem.get((n["id"], ano))])
    log.info(f"Mapa gravado em {pasta / 'mapa_classes_cjpg.csv'}")


if __name__ == "__main__":
    main()
