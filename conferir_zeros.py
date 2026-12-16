# ============================================================
# CONFERÊNCIA DAS JANELAS COM ZERO (correção de 14/12/2026)
#
# Até a versão 0.3.0, a contagem do CJPG (cjpg_n_results, do
# juscraper) dava ZERO sempre que o texto de alguma sentença da
# primeira página trazia "nenhum resultado", "não foram encontrados"
# ou "sem resultados". A janela (dia × classe) era gravada como
# concluída, com 0 decisões, e as sentenças daquele dia e classe não
# eram baixadas. Exemplo: Ação Penal Ordinária, 26/03/2014: 0 no
# robô, 216 no site. A contagem foi corrigida em base.n_resultados.
#
# Refazer uma a uma as janelas com zero custaria milhares de
# consultas (a maioria é zero de verdade: classes raras, feriados).
# Este programa confere por MÊS: para cada classe e mês que tenha
# janela com zero gravada antes da correção, consulta o total do mês
# no CJPG e compara com a soma das janelas do mês. Se o mês tiver
# mais sentenças do que as janelas somam, as janelas com zero daquele
# mês voltam a "incompleta" e a etapa 1 as refaz.
#
# Também apaga do mapa das classes (cjpg_contagem) os totais zero
# contados antes da correção, para o mapear_classes_cjpg.py contá-los
# de novo.
#
# Cada classe × mês é conferida uma só vez (tabela cjpg_zero_mes).
#
# Desde a 0.4.0 confere também os meses que a etapa 1 gravou com zero
# pelo total do mês (linhas de cjpg_zero_mes sem conferido_em): o zero
# do mês só fica valendo depois de uma segunda consulta, em outro
# momento. A contagem é a da etapa 1 (total_mes), com o mesmo filtro
# de varas.
#
# Roda dentro do robo.bat, antes do mapa e depois da etapa 1 de cada
# ano. Não rode junto com as etapas 1 ou 2.
# ============================================================

from datetime import date

from base import Esaj, RoboParado, agora, conectar, log
from etapa1_cjpg import total_mes

# Contagens gravadas antes deste momento usaram a leitura antiga.
CORRECAO = "2026-12-14T14:00:00"

OK = "('ok','ok_repetidas','ok_quase')"


def main():
    con = conectar()

    # mapa das classes: zeros antigos serão contados de novo
    apagados = 0
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'cjpg_contagem'").fetchone():
        with con:
            apagados = con.execute("DELETE FROM cjpg_contagem WHERE n_anunciado = 0 AND consultado_em < ?",
                                   (CORRECAO,)).rowcount
    if apagados:
        log.info(f"CONFERÊNCIA DOS ZEROS: {apagados} totais zero do mapa das classes serão contados de novo.")

    # classe × mês com janela zero gravada antes da correção, ou com zero no total do mês (etapa 1)
    conferidos = {(r[0], r[1]) for r in con.execute("SELECT classe, mes FROM cjpg_zero_mes WHERE conferido_em IS NOT NULL")}
    grupos = sorted(({(r[0], r[1]) for r in con.execute(
        f"SELECT classe, substr(data, 1, 7) FROM cjpg_janela "
        f"WHERE n_anunciado = 0 AND status IN {OK} AND atualizado_em < ?", (CORRECAO,))}
        | set(con.execute("SELECT classe, mes FROM cjpg_zero_mes WHERE conferido_em IS NULL").fetchall())) - conferidos)
    log.info(f"CONFERÊNCIA DOS ZEROS: {len(grupos)} meses (classe × mês) a conferir.")
    if not grupos:
        con.close()
        return

    esaj = Esaj()
    n_refazer = 0
    try:
        for i, (classe, mes) in enumerate(grupos, 1):
            total = total_mes(esaj, date.fromisoformat(f"{mes}-01"), classe)
            if total is None:
                continue  # fica para a próxima rodada
            soma = con.execute(f"SELECT COALESCE(SUM(n_anunciado), 0) FROM cjpg_janela "
                               f"WHERE classe = ? AND data LIKE ? AND status IN {OK}",
                               (classe, f"{mes}-%")).fetchone()[0]
            with con:
                k = 0
                if total > soma:
                    k = con.execute(f"UPDATE cjpg_janela SET status = 'incompleta', atualizado_em = ? "
                                    f"WHERE classe = ? AND data LIKE ? AND n_anunciado = 0 AND status IN {OK}",
                                    (agora(), classe, f"{mes}-%")).rowcount
                    log.info(f"  {classe} {mes}: site {total}, janelas {soma}; {k} dias com zero serão refeitos")
                con.execute("INSERT OR REPLACE INTO cjpg_zero_mes VALUES (?,?,?,?,?,?)",
                            (classe, mes, total, soma, k, agora()))
            n_refazer += k
            if i % 50 == 0 or i == len(grupos):
                log.info(f"  {i}/{len(grupos)} meses conferidos | {n_refazer} janelas a refazer")
    except RoboParado as e:
        log.error(f"PAROU: {e} Rode de novo mais tarde; ele recomeça de onde parou.")
    except KeyboardInterrupt:
        log.info("Interrompido pelo usuário. O que já foi conferido continua no banco.")
    finally:
        con.close()


if __name__ == "__main__":
    main()
