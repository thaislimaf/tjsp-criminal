# ============================================================
# VALIDAÇÃO CRUZADA: ROBÔ x PACOTE tjsp (R)  — coletas 2012–2013
#
# Compara, numa amostra aleatória, o que o robô guardou com o que
# o pacote tjsp (José de Jesus Filho) baixa e lê do mesmo site:
#   1. CJPG: 10 janelas (dia × classe). Para cada uma, quantas
#      sentenças cada um encontrou e quantas coincidem (pelo código
#      do documento, cdDocumento).
#   2. CPOPG: 50 páginas de processo. Compara situação, classe,
#      tipo de distribuição, juiz e número de réus visíveis.
#
# A amostra foi sorteada por SCRAP TJSP/relatorio/amostra_conferencia.py
# (semente 20261124) e está em dois .csv na pasta indicada abaixo.
# Os .csv e a saída não têm nomes de réus.
#
# Rode no RStudio com "Source" (sem login). Leva uns 10–15 minutos.
# Pode rodar com o robô ligado: são ~400 acessos ao site.
# No fim, copie no chat o bloco "RESUMO".
# ============================================================

suppressMessages({library(tjsp); library(dplyr); library(httr)})

PASTA <- "G:/Meu Drive/Doutorado USP - 2025-2028/Tese/SCRAP TJSP/robo/validacao"
tmp <- file.path(tempdir(), "validacao_cruzada")
unlink(tmp, recursive = TRUE); dir.create(tmp)

col <- function(d, nome) if (nome %in% names(d)) as.character(d[[nome]][1]) else NA_character_
norm <- function(x) toupper(trimws(iconv(x, to = "ASCII//TRANSLIT")))
padrao_reu <- "R[ée]u|^R[ée]s?$|Indiciad|Denunciad|Acusad|Averiguad|Querelad|Sentenciad|Autor do Fato"

# ---- 1. CJPG ------------------------------------------------
jan <- read.csv(file.path(PASTA, "amostra_validacao_cruzada_cjpg.csv"), colClasses = "character")
res_cjpg <- data.frame()
for (i in seq_len(nrow(jan))) {
  dia <- format(as.Date(jan$data[i]), "%d/%m/%Y")
  dir_i <- file.path(tmp, paste0("cjpg_", i)); dir.create(dir_i)
  # com 1 resultado, tjsp_baixar_cjpg dá erro depois de salvar a página; o try segue e lê o que foi salvo
  try(tjsp_baixar_cjpg(classe = jan$classe[i], inicio = dia, fim = dia, diretorio = dir_i), silent = TRUE)
  cj <- try(tjsp_ler_cjpg(diretorio = dir_i), silent = TRUE)
  docs_r <- if (inherits(cj, "try-error") || is.null(cj)) character() else unique(sub(".*-", "", as.character(cj$cd_doc)))  # tjsp guarda cdProcesso-cdForo-alias-cdDocumento
  docs_robo <- strsplit(jan$cd_docs_robo[i], ";")[[1]]
  res_cjpg <- rbind(res_cjpg, data.frame(
    data = jan$data[i], classe = jan$classe[i], anunciado = as.integer(jan$n_anunciado[i]),
    robo = length(docs_robo), tjsp = length(docs_r),
    em_ambos = length(intersect(docs_robo, docs_r)),
    so_robo = length(setdiff(docs_robo, docs_r)), so_tjsp = length(setdiff(docs_r, docs_robo))))
  cat("CJPG", i, "/", nrow(jan), "\n")
}

# ---- 2. CPOPG -----------------------------------------------
pr <- read.csv(file.path(PASTA, "amostra_validacao_cruzada_cpopg.csv"), colClasses = "character")
res_cpopg <- data.frame()
for (i in seq_len(nrow(pr))) {
  cd <- pr$cd_processo[i]
  dir_i <- file.path(tmp, paste0("cpopg_", i)); dir.create(dir_i)
  GET(paste0("https://esaj.tjsp.jus.br/cpopg/show.do?processo.codigo=", cd),
      write_disk(file.path(dir_i, paste0("cpopg_", cd, ".html")), overwrite = TRUE))
  Sys.sleep(1.5)
  d <- try(tjsp_ler_dados_cpopg(diretorio = dir_i), silent = TRUE)
  p <- try(tjsp_ler_partes(diretorio = dir_i), silent = TRUE)
  if (inherits(d, "try-error") || is.null(d) || nrow(d) == 0) d <- data.frame()
  n_reus_r <- if (inherits(p, "try-error") || is.null(p)) NA else
    sum(grepl(padrao_reu, p$tipo_parte, ignore.case = TRUE))
  dist_r <- sub(".*(Livre|Preven[çc][ãa]o|Direcionada|Depend[êe]ncia).*", "\\1", col(d, "distribuicao"))
  res_cpopg <- rbind(res_cpopg, data.frame(
    cd_processo = cd, reu_oculto = pr$reu_oculto[i],
    situacao = norm(pr$situacao[i]) == norm(col(d, "situacao")),
    classe = norm(pr$classe[i]) == norm(col(d, "classe")),
    distribuicao = norm(pr$distribuicao_tipo[i]) == norm(dist_r),
    juiz = norm(pr$juiz_atual[i]) == norm(col(d, "juiz")),
    n_reus = as.integer(pr$n_reus[i]) == n_reus_r))
  cat("CPOPG", i, "/", nrow(pr), "\n")
}
write.csv(res_cjpg, file.path(PASTA, "resultado_validacao_cruzada_cjpg.csv"), row.names = FALSE)
write.csv(res_cpopg, file.path(PASTA, "resultado_validacao_cruzada_cpopg.csv"), row.names = FALSE)

# ---- RESUMO (copie este bloco no chat) ------------------------
cat("\n==================== RESUMO ====================\n")
cat("CJPG (10 janelas):\n"); print(res_cjpg, row.names = FALSE)
cat("Totais: anunciado", sum(res_cjpg$anunciado), "| robô", sum(res_cjpg$robo), "| tjsp", sum(res_cjpg$tjsp),
    "| em ambos", sum(res_cjpg$em_ambos), "\n\n")
cat("CPOPG (50 processos) - campos iguais entre robô e tjsp (TRUE/FALSE/NA):\n")
for (v in c("situacao", "classe", "distribuicao", "juiz", "n_reus")) {
  t <- table(factor(res_cpopg[[v]], levels = c(TRUE, FALSE)), useNA = "always")
  cat(sprintf("  %-13s iguais %2d | diferentes %2d | sem leitura %2d\n", v, t[1], t[2], t[3]))
}
cat("Colunas lidas pelo tjsp_ler_dados_cpopg:", paste(names(d), collapse = ", "), "\n")
cat("================================================\n")
