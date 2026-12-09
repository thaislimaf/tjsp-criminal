# ============================================================
# TESTE: COM LOGIN, O e-SAJ MOSTRA O RÉU OCULTO?
#
# Em ~60% dos processos de 2012 a página pública não mostra o réu
# (processo extinto ou suspenso). O robô, o juscraper e o pacote
# tjsp (R) leem a mesma página e, sem login, nenhum dos três vê o
# réu nesses 16 processos de teste (verificado em 19/11/2026).
# Este script repete o teste LOGADO.
#
# Rode no RStudio com "Source". O login é o mesmo de
# teste_login_esaj.R: CPF e senha numa janela (não aparecem na tela)
# e o código de 6 dígitos do e-mail. Nada é gravado em arquivo.
#
# A saída mostra só CONTAGENS (quantas linhas de réu cada página
# tem), sem nomes, para poder ser copiada no chat com segurança.
# ============================================================

library(tjsp)
library(httr)

base <- "https://esaj.tjsp.jus.br/"
servico <- paste0(base, "sajcas/login?service=",
                  utils::URLencode(paste0(base, "esaj/j_spring_cas_security_check"), reserved = TRUE))

# ---- 1. LOGIN ------------------------------------------------
login <- getPass::getPass("CPF (só números): ")
senha <- getPass::getPass("Senha do e-SAJ: ")

GET(paste0(base, "esaj/portal.do?servico=740000"))
pagina <- xml2::read_html(content(GET(servico), "text"))
lt <- xml2::xml_attr(xml2::xml_find_first(pagina, "//input[@name='lt']"), "value")
execution <- xml2::xml_attr(xml2::xml_find_first(pagina, "//input[@name='execution']"), "value")
POST(servico, encode = "form",
     body = list(username = login, password = senha, lt = lt, execution = execution,
                 `_eventId` = "submit", pbEntrar = "Entrar", signature = "",
                 certificadoSelecionado = "", certificado = ""))
token <- readline("Digite o código de 6 dígitos que chegou no seu e-mail: ")
POST(servico, encode = "form",
     body = list(username = login, password = senha, lt = lt, execution = execution,
                 token = token, `_eventId` = "submit", signature = "",
                 certificadoSelecionado = "", certificado = ""))
rm(login, senha, token)
logado <- get("check_login", envir = asNamespace("tjsp"))()
cat("Logado:", logado, "\n")
stopifnot(logado)

# ---- 2. OS 16 PROCESSOS DE TESTE (todos com réu oculto) --------
cds <- c("G100024HW0000", "6600001DY0000", "G10002JLP0000", "1E001JVLK0000",
         "1E001BJCP0000", "G10002JYH0000", "E2Z00274I0000", "1E001FJCW0000",
         "1E001CNEH0000", "0700111DA0000", "0500055Z10000", "1E001EVNT0000",
         "1E001CYPH0000", "1E001A5620000", "1E001C2580000", "1E001L1XV0000")
padrao_reu <- "R[ée]u|^R[ée]s?$|Indiciad|Denunciad|Acusad|Averiguad|Querelad|Sentenciad"

resultado <- data.frame()
for (modo in c("publico", "gateway")) {
  pasta <- file.path(tempdir(), paste0("reu_oculto_", modo))
  dir.create(pasta, showWarnings = FALSE)
  for (cd in cds) {
    url <- paste0(base, "cpopg/show.do?processo.codigo=", cd, if (modo == "gateway") "&gateway=true" else "")
    arq <- file.path(pasta, paste0("0_", cd, ".html"))
    GET(url, write_disk(arq, overwrite = TRUE))
    Sys.sleep(1.5)
    pp <- tryCatch(as.data.frame(suppressWarnings(tjsp_ler_partes(arquivos = arq))), error = function(e) data.frame())
    resultado <- rbind(resultado, data.frame(
      modo = modo, cd_processo = cd, linhas_partes = nrow(pp),
      linhas_reu = if (nrow(pp)) sum(grepl(padrao_reu, pp$tipo_parte)) else 0,
      tela_login = any(grepl("sajcas/login", readLines(arq, warn = FALSE, encoding = "UTF-8")))))
  }
}
print(resultado)
cat("\nProcessos com réu visível, por modo:\n")
print(tapply(resultado$linhas_reu > 0, resultado$modo, sum))
# Copie e cole no chat só a saída acima (não há nomes nela).
