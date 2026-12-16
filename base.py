# ============================================================
# FUNÇÕES COMUNS: banco de dados, registro (log) e acesso ao e-SAJ
#
# Tudo o que o robô baixa vai para um único banco SQLite. O HTML
# bruto é guardado comprimido, para que a leitura (etapa 3) possa
# ser refeita e corrigida sem baixar nada de novo.
# ============================================================

import hashlib
import json
import logging
import os
import random
import sqlite3
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

import config

config.PASTA_TRABALHO.mkdir(parents=True, exist_ok=True)

# Enquanto o robô roda, o Windows não entra em suspensão (vale só
# enquanto este processo estiver aberto; não muda a configuração).
try:
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # CONTINUOUS | SYSTEM_REQUIRED
except Exception:
    pass

# ----- REGISTRO (LOG) -----------------------------------------
log = logging.getLogger("robo")
if not log.handlers:
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    for h in (logging.FileHandler(config.LOG, encoding="utf-8"), logging.StreamHandler()):
        h.setFormatter(fmt)
        log.addHandler(h)


# ----- BANCO DE DADOS -----------------------------------------
ESQUEMA = """
-- Controle da etapa 1: cada (dia, classe) do CJPG já coletado
CREATE TABLE IF NOT EXISTS cjpg_janela (
    data TEXT, classe TEXT, n_decisoes INTEGER, status TEXT, atualizado_em TEXT,
    n_anunciado INTEGER,             -- total que o site disse ter
    PRIMARY KEY (data, classe)
);
-- Etapa 1: uma linha por decisão publicada no CJPG
CREATE TABLE IF NOT EXISTS cjpg_decisao (
    hash TEXT PRIMARY KEY,           -- impressão digital da decisão (evita duplicar)
    cd_processo TEXT, id_processo TEXT, classe TEXT, assunto TEXT,
    magistrado TEXT, comarca TEXT, foro TEXT, vara TEXT,
    data_disponibilizacao TEXT, janela_data TEXT, janela_classe TEXT,
    texto BLOB,                       -- texto da decisão, comprimido
    doc_ref TEXT                      -- cdProcesso-cdForo-?-cdDocumento (abre o PDF)
);
CREATE INDEX IF NOT EXISTS ix_dec_cd ON cjpg_decisao (cd_processo);

-- Etapa 2: fila e situação de cada processo no CPOPG
CREATE TABLE IF NOT EXISTS cpopg_processo (
    cd_processo TEXT PRIMARY KEY, id_processo TEXT,
    status TEXT,                      -- pendente | ok | erro | sem_acesso
    n_paginas_movs INTEGER, completo INTEGER, erro TEXT, baixado_em TEXT
);
-- Etapa 2: HTML bruto (página do processo e páginas de movimentações)
CREATE TABLE IF NOT EXISTS cpopg_bruto (
    cd_processo TEXT, tipo TEXT, pagina INTEGER, html BLOB,
    PRIMARY KEY (cd_processo, tipo, pagina)
);
-- Meses conferidos: total do mês no site x soma das janelas (conferir_zeros.py).
-- Sem conferido_em: mês que a etapa 1 gravou com zero, a conferir de novo.
CREATE TABLE IF NOT EXISTS cjpg_zero_mes (
    classe TEXT, mes TEXT, total_site INTEGER, soma_janelas INTEGER,
    n_janelas_refazer INTEGER, conferido_em TEXT,
    PRIMARY KEY (classe, mes)
);
"""


def conectar():
    con = sqlite3.connect(config.BANCO, timeout=60)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(ESQUEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(cjpg_decisao)")}
    if "doc_ref" not in cols:  # banco criado antes de 18/11/2026
        con.execute("ALTER TABLE cjpg_decisao ADD COLUMN doc_ref TEXT")
    return con


def comprimir(texto):
    return zlib.compress((texto or "").encode("utf-8"), 6)


def descomprimir(blob):
    return zlib.decompress(blob).decode("utf-8") if blob else ""


def agora():
    return datetime.now().isoformat(timespec="seconds")


# ----- CACHE DA LEITURA (etapas 3 e 4b) -------------------------
# O resultado da leitura de cada sentença e de cada processo fica num
# banco à parte, com a impressão digital do código que o gerou. Na rodada
# seguinte só se lê o que é novo, o que foi baixado de novo ou o que uma
# regra alterada invalida. Para reler tudo, apague cache_leitura.sqlite.
def versao(*arquivos):
    h = hashlib.sha1()
    for a in arquivos:
        h.update((Path(__file__).parent / a).read_bytes())
    return h.hexdigest()[:12]


def abrir_cache():
    con = sqlite3.connect(config.PASTA_TRABALHO / "cache_leitura.sqlite", timeout=60)
    con.execute("CREATE TABLE IF NOT EXISTS cache (tipo TEXT, chave TEXT, versao TEXT, dados BLOB, PRIMARY KEY (tipo, chave))")
    return con


def chaves_no_cache(con, tipo, versao):
    return {r[0] for r in con.execute("SELECT chave FROM cache WHERE tipo=? AND versao=?", (tipo, versao))}


def ler_cache(con, tipo, versao, chaves):
    out = {}
    for i in range(0, len(chaves), 900):
        bloco = chaves[i:i + 900]
        for k, blob in con.execute(f"SELECT chave, dados FROM cache WHERE tipo=? AND versao=? AND chave IN "
                                   f"({','.join('?' * len(bloco))})", [tipo, versao, *bloco]):
            out[k] = json.loads(descomprimir(blob))
    return out


def gravar_cache(con, tipo, versao, itens):
    with con:
        con.executemany("INSERT OR REPLACE INTO cache VALUES (?,?,?,?)",
                        [(tipo, k, versao, comprimir(json.dumps(v, ensure_ascii=False))) for k, v in itens.items()])


def limpar_cache(con, tipo, chaves_validas):
    """Apaga o que não vale mais (processo baixado de novo, sentença que saiu da base)."""
    velhas = [(tipo, k) for (k,) in con.execute("SELECT chave FROM cache WHERE tipo=?", (tipo,)) if k not in chaves_validas]
    with con:
        con.executemany("DELETE FROM cache WHERE tipo=? AND chave=?", velhas)


def em_paralelo(f, lotes, n):
    """f em cada item de cada lote. Com muitos itens (n), usa os núcleos do
    computador: a leitura não depende da rede."""
    if n < 300:
        for lote in lotes:
            yield [f(x) for x in lote]
        return
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as ex:
        for lote in lotes:
            yield list(ex.map(f, lote, chunksize=16))


def n_resultados(html):
    """Total de decisões que o CJPG anuncia na primeira página da busca.

    O cjpg_n_results do juscraper decide que a busca veio vazia quando
    acha "nenhum resultado", "não foram encontrados" ou "sem resultados"
    em QUALQUER lugar da página, inclusive no texto das sentenças que a
    página mostra. Uma sentença que diz "os réus não foram encontrados
    juntos" fazia a busca inteira valer 0 (descoberto em 14/12/2026:
    Ação Penal Ordinária, 2021, dava 0 no robô e 100.048 no navegador).
    Aqui o texto das sentenças é apagado antes de ler a contagem; as
    linhas de resultado continuam lá, para a contagem pelas linhas.
    """
    from bs4 import BeautifulSoup
    from juscraper.courts.tjsp.cjpg_parse import cjpg_n_results

    soup = BeautifulSoup(html, "lxml")
    div = soup.find("div", {"id": "divDadosResultado"})
    if div is not None:
        for tr in div.find_all("tr", class_="fundocinza1"):
            tr.clear()
    return cjpg_n_results(str(soup))


# ----- ACESSO AO e-SAJ ----------------------------------------
class RoboParado(Exception):
    """Levantada quando o robô deve parar (falhas seguidas, bloqueio)."""


class PaginaComErro(Exception):
    """Uma página específica falhou várias vezes (erro do próprio TJSP)."""


class Esaj:
    """Sessão HTTP educada: uma requisição por vez, com pausa e recuo."""

    BASE = "https://esaj.tjsp.jus.br/"

    def __init__(self):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = config.USER_AGENT
        self._ultima = 0.0
        self.falhas_seguidas = 0
        self.n_requisicoes = 0

    def _esperar_vez(self):
        if config.JANELA_HORARIO:
            ini, fim = config.JANELA_HORARIO
            while True:
                h = datetime.now().hour
                dentro = (ini <= h or h < fim) if ini > fim else (ini <= h < fim)
                if dentro:
                    break
                log.info("Fora da janela de horário; aguardando 10 min.")
                time.sleep(600)
        pausa = config.PAUSA_MINIMA + random.random() * config.PAUSA_ALEATORIA
        falta = self._ultima + pausa - time.time()
        if falta > 0:
            time.sleep(falta)

    def get(self, caminho, params, max_tentativas=None):
        """GET com pausa e recuo. Devolve o texto da resposta.

        Com max_tentativas, desiste da página depois de tantas falhas
        (PaginaComErro) em vez de parar o robô: serve para páginas que o
        TJSP devolve sempre com erro 500 (ex.: CJPG 28/09/2012).
        """
        tentativas = 0
        while True:
            self._esperar_vez()
            self._ultima = time.time()
            self.n_requisicoes += 1
            try:
                r = self.s.get(self.BASE + caminho, params=params, timeout=config.TEMPO_LIMITE)
                if r.status_code == 200:
                    self.falhas_seguidas = 0
                    return r.text
                motivo = f"HTTP {r.status_code}"
            except requests.RequestException as e:
                motivo = f"{type(e).__name__}: {e}"
            self.falhas_seguidas += 1
            tentativas += 1
            if max_tentativas and tentativas >= max_tentativas and self.falhas_seguidas < config.MAX_FALHAS_SEGUIDAS:
                log.warning(f"Página com erro persistente ({motivo}) em {caminho} {params}; seguindo sem ela.")
                raise PaginaComErro(motivo)
            if self.falhas_seguidas >= config.MAX_FALHAS_SEGUIDAS:
                raise RoboParado(f"{self.falhas_seguidas} falhas seguidas (última: {motivo}).")
            espera = config.ESPERA_APOS_FALHA * 2 ** (self.falhas_seguidas - 1)
            log.warning(f"Falha ({motivo}) em {caminho}; nova tentativa em {espera} s.")
            time.sleep(espera)
