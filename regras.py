# ============================================================
# REGRAS DE CLASSIFICAÇÃO (edite aqui, sem mexer no resto)
#
# Todas as regras são expressões regulares aplicadas a textos
# NORMALIZADOS: maiúsculas e sem acentos ("Prisão" -> "PRISAO").
#
# Depois de rodar a etapa 3, confira o arquivo
# titulos_movimentacao.csv: ele lista cada título de movimentação
# encontrado, quantas vezes aparece e qual evento recebeu. Títulos
# frequentes sem evento são candidatos a novas regras.
# ============================================================

import re
import unicodedata

import regex  # como o re, mas aceita limite de tempo por busca (ver seção 6)

# Tempo máximo (segundos) de cada busca de nome ou filiação numa sentença.
# Se estourar, a sentença é marcada (nome_timeout / filiacao_timeout), a
# filiação fica em branco e os nomes ficam só com o que foi achado até ali,
# em vez de a leitura inteira parar. Em 27/11/2026 a busca mais lenta das
# 155 mil sentenças de 2012-2014 levou menos de 1 s com as regras atuais.
TEMPO_MAX_REGEX = 5


def normalizar(texto):
    t = unicodedata.normalize("NFKD", str(texto or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).upper().strip()


# ----- 1. EVENTOS PELO TÍTULO DA MOVIMENTAÇÃO --------------------
# Os títulos seguem, em geral, a Tabela Processual Unificada (TPU)
# do CNJ, por isso são padronizados. Um título pode gerar mais de
# um evento.
EVENTOS_TITULO = [
    # prisão e liberdade antes da sentença
    ("flagrante",               r"FLAGRANTE"),
    ("audiencia_custodia",      r"CUSTODIA"),
    ("preventiva_decretada",    r"(DECRETAD|CONVERTID|CONVERSAO).{0,60}PREVENTIVA|PREVENTIVA.{0,30}DECRETAD"),
    ("temporaria_decretada",    r"TEMPORARIA.{0,30}DECRETAD|DECRETAD.{0,30}TEMPORARIA"),
    ("liberdade_provisoria",    r"LIBERDADE PROVISORIA"),
    ("prisao_relaxada",         r"RELAXAD.{0,30}PRISAO|RELAXAMENTO"),
    ("prisao_revogada",         r"REVOGAD.{0,30}PRIS|PRIS.{0,40}REVOGAD"),
    ("prisao_domiciliar",       r"DOMICILIAR"),
    ("cautelares_diversas",     r"CAUTELAR|MONITORAMENTO ELETRONICO|TORNOZELEIRA"),
    ("mandado_prisao_expedido", r"MANDADO DE PRISAO.{0,40}EXPEDID|EXPEDID.{0,40}MANDADO DE PRISAO|EXPEDICAO DE MANDADO DE PRISAO"),
    ("mandado_prisao_cumprido", r"MANDADO DE PRISAO.{0,40}CUMPRID|PRISAO EFETUADA|CUMPRIMENTO DE MANDADO DE PRISAO"),
    ("alvara_soltura",          r"ALVARA DE SOLTURA"),
    # andamento
    ("distribuicao_sorteio",    r"DISTRIBUIDO LIVREMENTE|REDISTRIBUIDO LIVREMENTE"),
    ("denuncia_oferecida",      r"DENUNCIA JUNTADA|OFERECIDA A DENUNCIA|OFERECIMENTO DA DENUNCIA"),
    ("denuncia_recebida",       r"RECEBIDA A DENUNCIA|DENUNCIA RECEBIDA|RECEBIMENTO DA DENUNCIA"),
    ("denuncia_rejeitada",      r"REJEITADA A DENUNCIA|DENUNCIA REJEITADA|REJEICAO DA DENUNCIA"),
    ("anpp",                    r"NAO PERSECUCAO"),
    ("transacao_penal",         r"TRANSACAO PENAL"),
    ("suspensao_processo",      r"SUSPENSAO CONDICIONAL DO PROCESSO"),
    ("suspenso_revelia",        r"ART\.? ?366|CITACAO POR EDITAL"),
    ("redistribuicao",          r"REDISTRIBU"),
    ("evolucao_classe",         r"EVOLUIDA A CLASSE"),
    # sentença
    ("condenacao_ppl",          r"CONDENACAO A PENA PRIVATIVA DE LIBERDADE(?!.{0,20}SUBSTITU)(?!.{0,40}(SURSIS|SUSPENSAO CONDICIONAL))"),
    ("condenacao_substituida",  r"CONDENACAO.{0,60}SUBSTITUIDA|SUBSTITUIDA POR RESTRITIVA"),
    ("condenacao_sursis",       r"CONDENACAO.{0,80}(SURSIS|SUSPENSAO CONDICIONAL DA PENA)"),
    ("condenacao_outra",        r"^CONDENACAO|PROCEDENCIA DA ACAO PENAL|JULGADA PROCEDENTE"),
    ("absolvicao_impropria",    r"ABSOLVICAO IMPROPRIA|MEDIDA DE SEGURANCA"),
    ("absolvicao",              r"ABSOLVI|IMPROCEDENCIA"),
    ("desclassificacao",        r"DESCLASSIFIC"),
    ("pronuncia",               r"^PRONUNCIA|PRONUNCIAD"),
    ("impronuncia",             r"IMPRONUNCIA"),
    ("condenacao_com_prisao",   r"COM DECRETACAO DA PRISAO"),   # soma-se a condenacao_ppl
    ("extincao_punibilidade",   r"EXTINTA A PUNIBILIDADE|EXTINCAO DA PUNIBILIDADE"),
    ("extincao_pena",           r"POR CUMPRIMENTO DA PENA|EXTINTA A PENA"),  # posterior à condenação
    # depois da sentença
    ("transito_julgado",        r"TRANSITO EM JULGADO|TRANSITAD"),
    ("recurso_ao_tribunal",     r"REMETIDOS OS AUTOS PARA O TRIBUNAL|RECEBIDO O RECURSO"),
    ("retorno_do_tribunal",     r"RECEBIDOS OS AUTOS DO TRIBUNAL"),
    ("execucao_cadastrada",     r"EXECUCAO DA PENA CADASTRAD|GUIA DE RECOLHIMENTO|GUIA DE EXECUCAO|GUIA ELETRONICA ENVIADA"),
    ("arquivamento",            r"ARQUIVADO DEFINITIVAMENTE"),
]
# "condenacao_outra" só vale se nenhuma condenação específica casou
CONDENACOES_ESPECIFICAS = {"condenacao_ppl", "condenacao_substituida", "condenacao_sursis"}

# ----- 2. EVENTOS DE PRISÃO NO TEXTO DA DECISÃO -------------------
# Muitas decisões sobre prisão aparecem com títulos genéricos
# ("Proferidas Outras Decisões não Especificadas"); o que decidiu
# está no texto (observação) da movimentação.
EVENTOS_TEXTO = [
    ("preventiva_decretada",    r"DECRETO A PRISAO PREVENTIVA|CONVERTO A PRISAO EM FLAGRANTE.{0,60}PREVENTIVA|CONVERTO .{0,60}EM PRISAO PREVENTIVA"),
    ("preventiva_mantida",      r"MANTENHO A (SUA )?PRISAO|MANTENHO A CUSTODIA CAUTELAR|MANTIDA A PRISAO PREVENTIVA"),
    ("liberdade_provisoria",    r"CONCEDO .{0,60}LIBERDADE PROVISORIA"),
    ("prisao_revogada",         r"REVOGO A (SUA )?PRISAO"),
    ("prisao_relaxada",         r"RELAXO A (SUA )?PRISAO"),
    ("prisao_domiciliar",       r"(CONCEDO|DEFIRO|SUBSTITUO).{0,80}PRISAO DOMICILIAR"),
    ("alvara_soltura",          r"EXPECA-SE (O )?ALVARA DE SOLTURA"),
    ("mandado_prisao_expedido", r"EXPECA-SE (O )?MANDADO DE PRISAO"),
]

# ----- 3. PARTES QUE SÃO RÉUS ------------------------------------
# Rótulo da parte (normalizado) que indica a pessoa acusada.
RE_TIPO_REU = re.compile(r"^(REU|RE|REUS|RES|ACUSAD|AVERIGUAD|INDICIAD|DENUNCIAD|QUERELAD|AUTORA? DO FATO|"
                         r"INVESTIGAD|FLAGRANTEAD|CONDUZID|SENTENCIAD|APENAD|EXECUTAD)")
# Rótulos no feminino (útil para identificar mães)
RE_TIPO_FEMININO = re.compile(r"^(RE|RES|ACUSADA|AVERIGUADA|INDICIADA|DENUNCIADA|QUERELADA|AUTORA DO FATO|"
                              r"INVESTIGADA|FLAGRANTEADA|CONDUZIDA|SENTENCIADA|APENADA|EXECUTADA)$")
RE_DEFENSORIA = re.compile(r"DEFENSORIA|DEF\.? ?PUB|DEFENSOR PUBLICO|CONVENIO")

# ----- 4. SENTENÇA (texto do CJPG) -------------------------------
# Aplicadas à parte final do texto (o dispositivo). O dispositivo
# começa na última expressão de fechamento ("ANTE O EXPOSTO", "ISTO
# POSTO"...), se ela estiver nos últimos MAX_DISPOSITIVO caracteres;
# sem ela, usam-se os últimos TAMANHO_DISPOSITIVO caracteres.
TAMANHO_DISPOSITIVO = 4000
MAX_DISPOSITIVO = 15000
# Vale também para o reu_sentenca.py. Até a versão 0.3.1 esta regra não
# reconhecia "ANTE O EXPOSTO" nem "PELO EXPOSTO" e o dispositivo começava
# num "DIANTE DO EXPOSTO" da fundamentação.
RE_INICIO_DISPOSITIVO = re.compile((
    r"\bDISPOSITIVO\b|\b(ANTE|DIANTE|PELO|EM FACE|EM VISTA|POR) (DE )?(TODO )?((D?O|DE|DO|TUDO O|TUDO) )?(QUE FOI |ACIMA )?EXPOSTO|"
    r"ISTO POSTO|POSTO ISSO|ISSO POSTO|POSTO ISTO|ISTO EXPOSTO|POR ESTES FUNDAMENTOS|POR ESSES FUNDAMENTOS|EX POSITIS"
).replace(" ", r"\s+"))
# "Condeno a Fazenda do Estado ao pagamento dos honorários do dativo",
# "CONDENO o querelante nas custas": não é a condenação de um réu
NAO_REU = r"(?! (?:O |A |OS |AS )?(?:FAZENDA|ESTADO|MUNICIPIO|UNIAO|QUERELANTES?|ASSISTENTE)\b)"
SENTENCA = {
    "parcial":      r"PARCIALMENTE PROCEDENTE|PROCEDENTE EM PARTE",
    "condena":      r"JULG(O|A-SE) (TOTALMENTE )?PROCEDENTE|\bCONDENO\b" + NAO_REU + "|PARA CONDENAR" + NAO_REU + "|"
                    r"\bCONDENAR (O|A|OS|AS) (REU|RE|ACUSAD|DENUNCIAD|SENTENCIAD)",
    "absolve":      r"\bABSOLVO\b|JULG(O|A-SE) IMPROCEDENTE|PARA ABSOLVER|"
                    r"\bABSOLVER (O|A|OS|AS) (REU|RE|ACUSAD|DENUNCIAD)",
    # pena cumprida ou multa paga (art. 66, II, da LEP): decisão
    # posterior à condenação, não um julgamento do mérito
    # (o cumprimento das CONDIÇÕES da suspensão do processo ou do ANPP
    # não entra aqui: é extinção da punibilidade sem condenação)
    "extingue_pena": r"CUMPRIMENTO (INTEGRAL |EFETIVO )?DAS? PENAS?|(INTEGRAL|EFETIVO) CUMPRIMENTO(?! DAS? (CONDICOES|PROPOSTA|ACORDO))|"
                     r"PAGAMENTO DA (PENA DE )?MULTA|PELO (INTEGRAL )?PAGAMENTO|ART(IGO|\.)? ?66,? (INCISO )?II\b|EXTINTA A PENA",
    "extingue":     r"(DECLARO|JULGO|DECLARA-SE|JULGA-SE) EXTINT|EXTINTA A (PUNIBILIDADE|PRETENSAO PUNITIVA)",
    "pronuncia":    r"\bPRONUNCIO\b",
    "impronuncia":  r"\bIMPRONUNCIO\b",
    "desclassifica": r"DESCLASSIFICO",
}
SENTENCA_EXTRA = {
    "regime_fechado":       r"REGIME (INICIAL )?FECHADO",
    "regime_semiaberto":    r"REGIME (INICIAL )?SEMI-?ABERTO",
    "regime_aberto":        r"REGIME (INICIAL )?ABERTO",
    "substituicao":         r"SUBSTITUO A PENA|SUBSTITUIDA POR (DUAS )?(PENAS? )?RESTRITIVA",
    "sursis":               r"SURSIS|SUSPENSAO CONDICIONAL DA PENA",
    "nega_recorrer_liberdade": r"NAO PODERA RECORRER EM LIBERDADE|NEGO .{0,40}RECORRER EM LIBERDADE|MANTENHO A (SUA )?PRISAO|MANTENHO A CUSTODIA",
    "pode_recorrer_liberdade": r"PODERA RECORRER EM LIBERDADE|CONCEDO .{0,40}RECORRER EM LIBERDADE",
    "manda_soltar":         r"ALVARA DE SOLTURA",
    "manda_prender":        r"MANDADO DE PRISAO",
    "detracao":             r"DETRACAO",
}
# No texto inteiro: o réu estava preso durante o processo?
SENTENCA_TEXTO_INTEIRO = {
    "menciona_reu_preso":   r"REU PRESO|RE PRESA|ENCONTRA-SE PRES[OA]|PERMANECEU PRES[OA]|PRES[OA] PREVENTIVAMENTE|PRES[OA] EM FLAGRANTE",
    "menciona_preventiva":  r"PRISAO PREVENTIVA|PREVENTIVAMENTE",
    "menciona_flagrante":   r"FLAGRANTE",
    "menciona_filhos":      r"\bFILHOS?\b.{0,40}\b(MENOR|CRIANCA|DEPENDE)|GESTANTE|LACTANTE|MAE DE",
}

compilar = lambda d: {k: re.compile(v) for k, v in d.items()}
EVENTOS_TITULO_C = [(e, re.compile(r)) for e, r in EVENTOS_TITULO]
EVENTOS_TEXTO_C = [(e, re.compile(r)) for e, r in EVENTOS_TEXTO]
SENTENCA_C = compilar(SENTENCA)
SENTENCA_EXTRA_C = compilar(SENTENCA_EXTRA)
SENTENCA_TEXTO_INTEIRO_C = compilar(SENTENCA_TEXTO_INTEIRO)


# "N anos" que não é a pena: idade ("então com 19 anos", "menor de 21
# anos"), comparação ("inferior a 4 anos"), prescrição e período de prova
_NAO_PENA_ANTES = re.compile((
    r"(\b(CONTANDO|CONTAVA|ENTAO) COM|\bMENOR(ES)? DE|\bMAIOR(ES)? DE|\bMENOS DE|\bMAIS DE|\bIDADE DE|\bTINHA|\bCONTAVA|\bCONTANDO|"
    r"\bINFERIOR(ES)? A|\bSUPERIOR(ES)? A|\bEXCEDE\w*|\bEXCEDENTE A|\bULTRAPASS\w*|\bPRESCREVE\w* EM|"
    r"\bPRESCRICIONAL DE|\bPERIODO DE PROVA DE|\bPRAZO DE PROVA DE)"
).replace(" ", r"\s+") + r"\s*$")
_NAO_PENA_DEPOIS = re.compile(r"\s*(DE\s+IDADE|INCOMPLETOS|COMPLETOS)")


def nao_e_pena(t, m):
    """m: busca de "N anos" no texto normalizado t."""
    return bool(_NAO_PENA_ANTES.search(t, max(0, m.start() - 30), m.start()) or _NAO_PENA_DEPOIS.match(t, m.end()))


def eventos_do_titulo(titulo_norm):
    achados = [e for e, r in EVENTOS_TITULO_C if r.search(titulo_norm)]
    if CONDENACOES_ESPECIFICAS & set(achados) and "condenacao_outra" in achados:
        achados.remove("condenacao_outra")
    if "absolvicao_impropria" in achados and "absolvicao" in achados:
        achados.remove("absolvicao")
    return achados


def eventos_do_texto(obs_norm):
    return [e for e, r in EVENTOS_TEXTO_C if r.search(obs_norm)]


def classificar_sentenca(texto):
    """Resultado da decisão a partir do dispositivo (fim do texto)."""
    t = normalizar(texto)
    marcas = [m.start() for m in RE_INICIO_DISPOSITIVO.finditer(t)]
    ini = marcas[-1] if marcas and 300 <= len(t) - marcas[-1] <= MAX_DISPOSITIVO else None
    disp = t[ini:] if ini is not None else t[-TAMANHO_DISPOSITIVO:]
    s = {k: bool(r.search(disp)) for k, r in SENTENCA_C.items()}
    if s["parcial"] or (s["condena"] and s["absolve"]):
        resultado = "condenacao_parcial"
    elif s["condena"]:
        resultado = "condenacao"
    elif s["absolve"]:
        resultado = "absolvicao"
    elif s["extingue_pena"]:
        resultado = "extincao_pena"
    elif s["pronuncia"]:
        resultado = "pronuncia"
    elif s["impronuncia"]:
        resultado = "impronuncia"
    elif s["extingue"]:
        resultado = "extincao_punibilidade"
    elif s["desclassifica"]:
        resultado = "desclassificacao"
    else:
        resultado = None
    out = {"resultado": resultado}
    out.update({k: int(bool(r.search(disp))) for k, r in SENTENCA_EXTRA_C.items()})
    out.update({k: int(bool(r.search(t))) for k, r in SENTENCA_TEXTO_INTEIRO_C.items()})
    # pena total aproximada: primeira menção a "X anos" (que não seja idade,
    # comparação ou prazo) e "Y meses" no dispositivo
    m = next((m for m in re.finditer(r"(\d{1,2})\s*(?:\([^)]{0,30}\)\s*)?ANOS?", disp) if not nao_e_pena(disp, m)), None)
    out["pena_anos_aprox"] = int(m.group(1)) if m else None
    m = re.search(r"(\d{1,2})\s*(?:\([^)]{0,30}\)\s*)?MES(?:ES)?", disp)
    out["pena_meses_aprox"] = int(m.group(1)) if m else None
    return out


# ----- 5. DADOS DE QUALIFICAÇÃO (para o pareamento) --------------
RE_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
# RG: aceita "RG", "R.G.", "R. G.", "RG/SP" seguidos de "nº", "n°", "n.", "no",
# "número" em qualquer caixa. Até 24/11/2026 a regra só aceitava "N°" maiúsculo
# e perdia "RG nº 12.345.678" (5.162 sentenças com RG -> 13.828 com a correção).
RE_RG = re.compile(r"\bR\.?\s?G\.?(?:\s*/\s*SP)?\s*(?:n(?:[º°o]|\.|ú?mero)?\.?\s*)?[:\-]?\s*"
                   r"(\d[\d.\-Xx]{4,14}[\dXx])\b", re.I)
RE_NASC = re.compile(r"NASCID[OA]\s+(?:EM|AOS?)\s+(\d{1,2}[/.]\d{1,2}[/.]\d{2,4})", re.I)
# Filiação: também "filho(a) de" e nomes que terminam em ")" ou antes de "RG", "e o faço".
_NOME_F = r"[A-ZÀ-Úa-zà-ú' ]{5,90}?"
RE_FILIACAO = regex.compile(r"FILH[OA](?:\s*\(A\))?\s+DE\s+(" + _NOME_F + r"(?:\s+E\s+(?:DE\s+)?" + _NOME_F + r")?)"
                            r"(?=[,;.)\n]|\s+NASCID|\s+PORTADOR|\s+RESIDENTE|\s+NATURAL|\s+R\.?\s?G\b|\s+E\s+O\s+FA[ÇC]O|\s+-)",
                            regex.I)


def _buscar(rx, t):
    """finditer com limite de tempo: devolve (lista de matches, estourou?)."""
    achados = []
    try:
        for m in rx.finditer(t, timeout=TEMPO_MAX_REGEX):
            achados.append(m)
        return achados, False
    except TimeoutError:
        return achados, True


def qualificacao(texto):
    t = str(texto or "")
    filiacao, estourou = _buscar(RE_FILIACAO, t)
    return {
        "cpf_texto": "; ".join(dict.fromkeys(RE_CPF.findall(t)))[:200] or None,
        "rg_texto": "; ".join(dict.fromkeys(RE_RG.findall(t)))[:200] or None,
        "nascimento_texto": "; ".join(dict.fromkeys(RE_NASC.findall(t)))[:200] or None,
        "filiacao_texto": None if estourou else
        ("; ".join(dict.fromkeys(m.group(1).strip() for m in filiacao))[:400] or None),
        "filiacao_timeout": int(estourou),
    }


# ----- 6. NOME DO RÉU NO TEXTO DA SENTENÇA -------------------------
# Em ~60% dos processos de 2012 a página pública do CPOPG oculta o réu
# (processo extinto ou suspenso). O nome continua no texto da sentença:
# no cabeçalho ("Réu:", "Indiciado:", "Sentenciado:"...) ou no 1º
# parágrafo ("NOME, qualificado nos autos, foi denunciado").
# Teste em jan-set/2012: nome em 94% das sentenças com texto; onde o
# CPOPG mostra o réu, 91,5% batem (diferenças são quase todas de grafia).
#
# Travamento corrigido em 27/11/2026. A etapa 3 ficou 2 dias parada
# numa sentença com uma lista de ~15 réus em maiúsculas separados por
# vírgula. Como "DA", "DE"... podiam ser lidos como partícula ou como
# palavra, e o espaço entre palavras era opcional, a busca testava um
# número exponencial de formas de dividir a lista ("catastrophic
# backtracking"). Correções:
#   (1) cada nome é um grupo atômico (?>...): lido o nome, a busca não
#       volta para tentar dividi-lo de outro jeito;
#   (2) espaço obrigatório entre as palavras do nome em maiúsculas;
#   (3) "RG" nunca é palavra do nome (nem colado por hífen,
#       "SANTOS-RG"): sem isso o grupo atômico engoliria o RG que
#       marca a qualificação, e antes ele aparecia grudado no nome
#       ("NOME RG");
#   (4) rede de segurança: toda busca de nome tem limite de tempo
#       (TEMPO_MAX_REGEX); se estourar, a sentença é marcada
#       (nome_timeout = 1) e a leitura segue.
_PART = r"(?:DA|DE|DO|DAS|DOS|E|D')"
_PAL = r"(?!RG\b)[A-ZÀ-Ý](?:[A-Za-zÀ-ÿ']|-(?!RG\b))+"
_PAL_M = r"(?!RG\b)(?:[A-ZÀ-Ý']|-(?!RG\b)){2,}"
_NOME = rf"(?>{_PAL}(?:\s+(?:{_PART}\s+)?{_PAL}){{1,8}})"
_NOME_M = rf"(?>{_PAL_M}(?:\s+(?:(?:DA|DE|DO|DAS|DOS|E)\s+)?{_PAL_M}){{1,8}})"
# \b no início: sem ele, "JORGE" virava "JO" + "RG" (o documento)
_QUALIF = (r"\b\s*,?\s*(?:j[áa]\s+)?(?:qualificad|devidamente qualificad|vulgo|nascid|RG|portador|brasileir|"
           r"foi denunciad|foram denunciad|denunciad|acusad)")
RE_NOME_CABECALHO = regex.compile(
    r"^\s*(?:R[ée]u\w*(?: ?\w+ \(Passivo\))?|R[ée]s?|Declarante \(Passivo\)|Indiciad[oa]s?|Denunciad[oa]s?|"
    r"Averiguad[oa]s?|Acusad[oa]s?|Sentenciad[oa]s?|Querelad[oa]s?|Autora? do Fato)\s*:\s*\t?(.+)$", regex.M | regex.I)
RE_NOME_QUALIF = regex.compile(rf"(?:^|\n)\s*(?:\d+\.?-?\s*)?({_NOME}(?:\s*,\s*{_NOME})*(?:\s+e\s+{_NOME})?){_QUALIF}")
RE_NOME_QUALIF_M = regex.compile(rf"({_NOME_M}(?:\s*,\s*{_NOME_M})*(?:\s+e\s+{_NOME_M})?){_QUALIF}")
RE_NOME_VERBO = regex.compile(rf"(?:denunciou|ofereceu den[úu]ncia em face de|absolver|condenar|condeno|absolvo|"
                              rf"sentenciad[oa])\s+(?:o réu |a ré |o acusado |a acusada )?({_NOME})")
RE_NOME_PUNIB = regex.compile(rf"(?:PUNIBILIDADE|punibilidade|PENA|pena)\s+(?:de|do|da|em favor de|em rela[çc][ãa]o a)\s+({_NOME})")
_NAO_NOME = ("OUTRO DOC", "MATR", "ANTERIORMENTE", "RELATORIO", "DECIDO", "MINISTERIO PUBLICO", "JUSTICA PUBLICA",
             "CODIGO PENAL", "SAO PAULO", "VISTOS", "SENTENCA", "DEFENSORIA PUBLICA", "NENHUMA INFORMACAO")


def _limpar_nome(n):
    n = re.sub(r"\s+e\s+outros?.*$", "", n, flags=re.I)
    n = re.split(r"\s*[-–(]\s*(?:RG|CPF|vulgo|OUTROS?|DOC)|\s*,|\s+-\s+", n, flags=re.I)[0]
    n = normalizar(n).rstrip(" -'")  # "SANTOS-" (hífen antes do RG) -> "SANTOS"
    # verbo de decisão colado ao nome em texto todo em maiúsculas:
    # "CONDENO A B..., qualificado" (amostra 200: C008, C023, C050, C092)
    n = re.sub(r"^(?:(?:CONDENO|CONDENANDO|CONDENAR|ABSOLVO|ABSOLVENDO|ABSOLVER|PRONUNCIO|DECLARO|JULGO|"
               r"PROCEDENTE|IMPROCEDENTE|PARA|O|A|OS|AS|REUS?|ACUSAD[OA]S?|DENUNCIAD[OA]S?)\s+)+", "", n)
    if re.match(r"(DRA?|DOUTORA?|MM|PROMOTORA?|JUIZA?|DELEGADA?)\.? ", n):
        return None  # autoridade ou advogado, não réu
    if len(n.split()) < 2 or len(n) > 70 or any(x in n for x in _NAO_NOME):
        return None
    return n


def nomes_reu_texto_info(texto):
    """(lista de (fonte, nome normalizado) na ordem em que aparecem, estourou o tempo?)."""
    # NFC: o texto às vezes vem com acento separado da letra (E + ´),
    # o que cortava nomes ao meio ("ANTONIO SE" em vez de "ANTONIO SÉRGIO")
    t = unicodedata.normalize("NFC", str(texto or ""))[:4000]
    achados, estourou = [], False
    ms, e = _buscar(RE_NOME_CABECALHO, t)
    estourou |= e
    for m in ms:
        achados += [("cabecalho", p) for p in re.split(r",\s*|\s+[eE]\s+(?=[A-Z])", m.group(1))]
    for rx, fonte in [(RE_NOME_QUALIF, "qualificado"), (RE_NOME_QUALIF_M, "qualificado"),
                      (RE_NOME_VERBO, "verbo"), (RE_NOME_PUNIB, "punibilidade")]:
        # "verbo" e "punibilidade" ficam aqui só para diagnóstico: a
        # etapa 4 não os exporta (no teste, 63-81% eram outra pessoa)
        ms, e = _buscar(rx, t)
        estourou |= e
        for m in ms:
            achados += [(fonte, p) for p in re.split(r"\s*,\s*|\s+[eE]\s+", m.group(1))]
    vistos, saida = set(), []
    for fonte, bruto in achados:
        n = _limpar_nome(bruto)
        if n and n not in vistos:
            vistos.add(n)
            saida.append((fonte, n))
    return saida, estourou


def nomes_reu_texto(texto):
    """Lista de (fonte, nome normalizado) do(s) réu(s), na ordem em que aparecem."""
    return nomes_reu_texto_info(texto)[0]
