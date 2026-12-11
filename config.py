# ============================================================
# CONFIGURAÇÃO DO ROBÔ TJSP (CJPG + CPOPG)
#
# Este é o único arquivo que você precisa editar no dia a dia.
# Os demais arquivos leem estas variáveis.
# ============================================================

import os
from pathlib import Path

# ----- ONDE FICAM OS DADOS ------------------------------------
# O banco de trabalho (SQLite) fica FORA do Google Drive: o Drive
# sincroniza o arquivo enquanto o robô escreve nele, o que deixa
# tudo lento e pode corromper o banco. Só as tabelas finais
# (etapa 4) vão para a pasta DADOS do Drive.
PASTA_TRABALHO = Path(os.environ.get("TJSP_ROBO_TRABALHO", Path.home() / "TJSP_ROBO"))
BANCO = PASTA_TRABALHO / "tjsp_robo.sqlite"
LOG = PASTA_TRABALHO / "robo.log"

# Defina TJSP_ROBO_EXPORTACAO para mandar os .dta para outra pasta
# (por exemplo, a pasta de dados da tese no Google Drive).
PASTA_EXPORTACAO = Path(os.environ.get("TJSP_ROBO_EXPORTACAO", PASTA_TRABALHO / "exportacao"))

# ----- O QUE BUSCAR NO CJPG -----------------------------------
# IDs internos das classes no e-SAJ (árvore de classes do CJPG,
# cjpg/classeTreeSelect.do, conferida em 11/12/2026). São IDs do
# e-SAJ, NÃO os códigos CNJ da TPU (o código CNJ vai no comentário).
#
# Critério (11/12/2026): entram as classes em que o réu é julgado,
# isto é, as ações penais. Até a versão 0.2.0 só entravam as quatro
# do ramo "Procedimento Comum". A tabela de classes e assuntos do
# TJSP (competência criminal, versões de 2012 e 2022) mostra que o
# tráfico de drogas (assunto 3608) só pode ser cadastrado, entre as
# ações penais, em "Procedimento Especial da Lei Antitóxicos". Por
# isso entram as ações penais do ramo "Processo Especial".
# Ficam fora: inquérito, flagrante e termo circunstanciado (o
# processo muda para a classe da ação penal quando há denúncia),
# medidas cautelares, incidentes, recursos, habeas corpus, execução
# penal e Infância e Juventude. O total de cada classe que fica fora
# da coleta é registrado por mapear_classes_cjpg.py.
CLASSES_CJPG = {
    # PROCESSO CRIMINAL > Procedimento Comum (desde a versão 0.1.0)
    "8657": "Ação Penal - Procedimento Ordinário",                    # CNJ 283
    "8803": "Ação Penal - Procedimento Sumário",                      # CNJ 10943
    "8804": "Ação Penal - Procedimento Sumaríssimo",                  # CNJ 10944
    "8656": "Ação Penal de Competência do Júri",                      # CNJ 282
    # PROCESSO CRIMINAL > Processo Especial > Leis Esparsas (desde 0.3.0)
    "8669": "Procedimento Especial da Lei Antitóxicos",               # CNJ 300
    "8670": "Procedimento Especial dos Crimes de Abuso de Autoridade",  # CNJ 302
    "8665": "Crimes Ambientais",                                      # CNJ 293
    "8666": "Crimes Contra a Propriedade Industrial",                 # CNJ 294
    "8667": "Crimes Contra a Propriedade Intelectual",                # CNJ 295
    "8668": "Crimes de Imprensa",                                     # CNJ 297
    # PROCESSO CRIMINAL > Processo Especial > Código de Processo Penal (desde 0.3.0)
    "8660": "Crimes de Responsabilidade dos Funcionários Públicos",   # CNJ 287
    "8661": "Crimes de Calúnia, Injúria e Difamação de Competência do Juiz Singular",  # CNJ 288
    "8662": "Crimes Contra a Propriedade Imaterial",                  # CNJ 289
}

# Além de todas as folhas do ramo PROCESSO CRIMINAL, o
# mapear_classes_cjpg.py CONTA (sem baixar) o nó "CLASSES ANTIGAS DO
# SAJ": classes por tipo de crime usadas antes da TPU. Um processo
# que não foi reclassificado pode ter a sentença registrada nelas.
CLASSES_SO_CONTAR = {
    "768": "CLASSES ANTIGAS DO SAJ",
}

# Recorte geográfico: arquivo com os códigos de vara (um por linha,
# código antes do TAB) usados como filtro no CJPG. None = estado inteiro.
# Padrão: estado inteiro (decisão de 18/11/2026). Para restringir ao
# Foro Central Criminal Barra Funda (capital), use:
#   ARQUIVO_VARAS = Path(__file__).with_name("varas_barra_funda.txt")
ARQUIVO_VARAS = None

# Uma janela (dia × classe) conta como concluída quando as decisões
# distintas chegam a esta fração do total anunciado. No piloto, a
# 1ª passada trouxe 98,5%; as passadas extras custaram o dobro para
# ganhar 2 decisões.
MAX_PASSADAS = 2
FRACAO_MINIMA = 0.97

# Período padrão das sentenças (data de disponibilização no CJPG).
# Pode ser sobrescrito na linha de comando (--inicio / --fim).
DATA_INICIO_PADRAO = "2012-01-01"
DATA_FIM_PADRAO = "2024-12-31"

# Anos que o robo.bat percorre, em ordem (ano de disponibilização).
# Anos já completos passam em segundos; com classes novas no
# CLASSES_CJPG, ele baixa só o que falta.
ANO_INICIO = 2012
ANO_FIM = 2025

# ----- RITMO DAS REQUISIÇÕES ----------------------------------
# O robô faz UMA requisição por vez (nunca em paralelo) e espera
# pelo menos este intervalo entre duas requisições ao e-SAJ.
PAUSA_MINIMA = 1.5          # segundos
PAUSA_ALEATORIA = 1.0       # soma até 1 s aleatório à pausa mínima

# Quando o servidor recusa ou falha (429, 5xx, tempo esgotado),
# o robô espera cada vez mais (30 s, 60 s, 120 s...) e PARA depois
# de MAX_FALHAS_SEGUIDAS falhas consecutivas, para não insistir
# num servidor sobrecarregado.
ESPERA_APOS_FALHA = 30
MAX_FALHAS_SEGUIDAS = 6
TEMPO_LIMITE = 60           # segundos por requisição

# Horário de funcionamento (opcional): None = roda a qualquer hora.
# Ex.: (19, 7) roda só das 19h às 7h, fora do horário de expediente.
JANELA_HORARIO = None

# Cabeçalho que identifica o robô ao servidor.
USER_AGENT = "Mozilla/5.0 (robo de pesquisa academica; coleta de dados publicos do e-SAJ)"

# ----- CPOPG ---------------------------------------------------
# Baixar TODAS as movimentações custa ~1 requisição a cada 5
# movimentações (o e-SAJ entrega em páginas de 5). Um processo
# criminal típico tem de 50 a 150 movimentações = 10 a 30
# requisições. Limite de segurança por processo:
MAX_PAGINAS_MOVIMENTACOES = 150

# Fase 1: só a página do processo (1 requisição). As movimentações
# custam ~42 requisições por processo (piloto de 18/11/2026) e ficam
# para a fase 2, com --com-movs ou --lista.
BAIXAR_MOVIMENTACOES = False
