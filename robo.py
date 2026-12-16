# ============================================================
# ROBÔ TJSP: UM ÚNICO COMANDO PARA TUDO
#
# Substitui coletar_ano.bat, rodar_anos.bat, rodar_robo.bat e
# ler_e_exportar.bat (versão 0.3.0). Use sempre o robo.bat, que
# chama este arquivo.
#
# O que faz, nesta ordem:
#   0. CONFERÊNCIA DOS ZEROS (conferir_zeros.py): confere, por mês,
#      as janelas gravadas com zero antes da correção da contagem de
#      14/12/2026 e manda refazer as que tinham sentenças. Depois da
#      primeira vez, leva segundos. Roda de novo depois da etapa 1 de
#      cada ano, para os meses que ela gravou com zero (0.4.0).
#   1. MAPA DAS CLASSES (mapear_classes_cjpg.py): conta, sem baixar,
#      o total anunciado de cada classe criminal em cada ano. Só faz
#      as contagens que ainda faltam; depois da primeira vez, leva
#      segundos.
#   2. COLETA, ano a ano, de ANO_INICIO a ANO_FIM (config.py):
#      etapa 1 (sentenças no CJPG) e etapa 2 (páginas dos processos
#      no CPOPG). Janelas e processos já baixados são pulados, então
#      um ano completo passa em segundos e um ano com classes novas
#      baixa só o que falta. Se sobrar janela incompleta ou processo
#      pendente (o TJSP derrubou a coleta), espera 15 min e repete,
#      até 3 voltas.
#   3. LEITURA E EXPORTAÇÃO (etapas 3, 4, 4b e 5): lê o que é novo
#      (o resto vem do cache_leitura.sqlite, desde a 0.4.0) e grava os
#      .dta. A primeira leitura, ou a primeira depois de mudar
#      regras.py ou reu_sentenca.py, lê a base inteira (~3,5 h em
#      dez/2026, antes da leitura em paralelo). Roda quando houve
#      coleta nova e já se passaram HORAS_ENTRE_LEITURAS desde a última
#      leitura, e sempre no fim, se houve coleta nova.
#
# Pode fechar a janela a qualquer momento: na próxima vez o robô
# recomeça de onde parou.
#
# Uso (pelo robo.bat):
#   robo.bat            faz tudo (passos 1, 2 e 3)
#   robo.bat ler        só o passo 3 (relê e exporta, sem acessar o TJSP)
#   robo.bat status     só mostra quanto já foi coletado
# ============================================================

import subprocess
import sys
import time
from datetime import datetime

import config
from base import conectar, log

PY = [sys.executable, "-X", "utf8"]
MAX_VOLTAS = 3
PAUSA_ENTRE_VOLTAS = 15 * 60          # segundos
HORAS_ENTRE_LEITURAS = 24
MARCA_LEITURA = config.PASTA_TRABALHO / "ultima_leitura.txt"


def rodar(*args):
    """Roda uma etapa como programa separado; devolve True se terminou bem."""
    print(f"\n==== {' '.join(args)} ====", flush=True)
    r = subprocess.run(PY + list(args))
    if r.returncode != 0:
        log.warning(f"{args[0]} terminou com código {r.returncode}.")
    return r.returncode == 0


def tamanho_da_base():
    """Decisões e páginas de processo guardadas: muda quando há coleta nova."""
    con = conectar()
    n_dec = con.execute("SELECT COUNT(*) FROM cjpg_decisao").fetchone()[0]
    n_proc = con.execute("SELECT COUNT(*) FROM cpopg_processo WHERE status = 'ok'").fetchone()[0]
    con.close()
    return n_dec, n_proc


def falta_no_ano(ano):
    """Janelas incompletas no ano e processos ainda pendentes na fila."""
    con = conectar()
    inc = con.execute("SELECT COUNT(*) FROM cjpg_janela WHERE status = 'incompleta' AND data LIKE ?",
                      (f"{ano}-%",)).fetchone()[0]
    pend = con.execute("SELECT COUNT(*) FROM cpopg_processo WHERE status = 'pendente'").fetchone()[0]
    con.close()
    return inc, pend


def ultima_leitura():
    """(data/hora, tamanho da base) da última leitura completa; None se não houver.

    A marca guarda o tamanho da base no momento da leitura, para que uma
    rodada interrompida não esqueça que há coleta ainda não lida.
    """
    if not MARCA_LEITURA.exists():
        return None
    quando, n_dec, n_proc = MARCA_LEITURA.read_text().strip().split(";")
    return datetime.fromisoformat(quando), (int(n_dec), int(n_proc))


def marcar_leitura(quando, tamanho):
    MARCA_LEITURA.write_text(f"{quando.isoformat(timespec='seconds')};{tamanho[0]};{tamanho[1]}")


def ler_e_exportar():
    tamanho = tamanho_da_base()   # o que esta leitura vai cobrir
    ok = all(rodar(e) for e in ("etapa3_ler.py", "etapa4_exportar.py",
                                "etapa4b_reu_sentenca.py", "etapa5_reu_processo.py"))
    if ok:
        marcar_leitura(datetime.now(), tamanho)
    rodar("status.py")
    return ok


def coletar_ano(ano):
    for volta in range(1, MAX_VOLTAS + 1):
        print(f"\n######## {ano}: volta {volta} ########", flush=True)
        rodar("etapa1_cjpg.py", "--inicio", f"{ano}-01-01", "--fim", f"{ano}-12-31")
        rodar("conferir_zeros.py")   # meses com zero no total: segunda consulta
        rodar("etapa2_cpopg.py", "--aleatorio", "--refazer-erros")
        inc, pend = falta_no_ano(ano)
        if inc == 0 and pend == 0:
            return
        if volta < MAX_VOLTAS:
            log.info(f"{ano}: {inc} janelas incompletas e {pend} processos pendentes; "
                     f"nova volta em {PAUSA_ENTRE_VOLTAS // 60} min.")
            time.sleep(PAUSA_ENTRE_VOLTAS)
    log.warning(f"{ano}: ainda faltam {inc} janelas e {pend} processos; ficam para a próxima rodada.")


def main():
    modo = sys.argv[1] if len(sys.argv) > 1 else "tudo"
    if modo == "status":
        rodar("status.py")
        return
    if modo == "ler":
        ler_e_exportar()
        return

    anos = range(config.ANO_INICIO, config.ANO_FIM + 1)
    print(f"ROBÔ TJSP: classes em config.CLASSES_CJPG ({len(config.CLASSES_CJPG)}), "
          f"anos {config.ANO_INICIO} a {config.ANO_FIM}.", flush=True)

    rodar("conferir_zeros.py")
    rodar("mapear_classes_cjpg.py", "--anos", str(config.ANO_INICIO), str(config.ANO_FIM))

    marca = ultima_leitura()
    if marca is None:
        # primeira vez com este comando: não se sabe o que a última leitura
        # cobriu, então lê no fim; as 24 h contam a partir de agora
        marca = (datetime.now(), (-1, -1))
        marcar_leitura(*marca)
    for ano in anos:
        coletar_ano(ano)
        quando, lido = ultima_leitura()
        horas = (datetime.now() - quando).total_seconds() / 3600
        if tamanho_da_base() != lido and horas >= HORAS_ENTRE_LEITURAS:
            print(f"\n######## depois de {ano}: leitura e exportação ########", flush=True)
            ler_e_exportar()
    if tamanho_da_base() != ultima_leitura()[1]:
        print("\n######## FIM: leitura e exportação ########", flush=True)
        ler_e_exportar()
    print(f"\n==== FIM: {config.ANO_INICIO} a {config.ANO_FIM} ====", flush=True)


if __name__ == "__main__":
    main()
