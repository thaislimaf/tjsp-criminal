# ============================================================
# PILOTO: RESULTADO POR RÉU EM CADA SENTENÇA
#
# A etapa 3 dá UM resultado por sentença. Em processos com vários
# réus (ou vários crimes), o juiz pode condenar um, absolver outro,
# extinguir a punibilidade de um terceiro e mandar o processo seguir
# para um quarto. Este módulo lê o DISPOSITIVO (a parte final, onde
# o juiz decide) e devolve uma linha por réu CITADO NA SENTENÇA:
#   nome, resultado(s), artigos citados, pena, regime, substituição,
#   pena depois da detração, se estava preso na sentença, se o
#   processo segue para ele, e o trecho em que a decisão aparece.
# Os réus da página do processo que a sentença não cita saem da lista
# e ficam em info["reus_nao_citados"].
#
# Status: PILOTO. Só entra na base depois da conferência manual
# (validacao_manual/conferencia_reu_sentenca_50*.xlsx). Toda mudança
# passa pelo teste de regressão (SCRAP TJSP/relatorio/teste_reu_sentenca.py).
#
# Como funciona:
#  1. o dispositivo é dividido em trechos, cada um começando num verbo
#     de decisão (CONDENO, ABSOLVO, DECLARO EXTINTA A PUNIBILIDADE,
#     PRONUNCIO, SUSPENDO O PROCESSO, DESMEMBRAMENTO...);
#  2. os nomes de réus vêm de três fontes: os que aparecem logo depois
#     desses verbos (listas com RG e qualificação no meio inclusive),
#     o cabeçalho da sentença e a página do processo;
#  3. cada réu recebe o resultado do trecho em que o nome aparece;
#     "ABSOLVO os três réus" vale para todos;
#  4. pena, regime e substituição vêm do pedaço do trecho que vai do
#     nome do réu até o nome do réu seguinte (o "segmento" do réu).
# ============================================================
import re
import unicodedata

import regras as R


def _norm_mesmo_tamanho(t):
    """Maiúsculas e sem acento, com o MESMO comprimento do original
    (para recortar nomes e trechos do texto original pelas posições)."""
    out = []
    for c in t:
        n = "".join(x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x))
        out.append(n.upper() if len(n) == 1 else c.upper() if len(c.upper()) == 1 else "?")
    return "".join(out)


def _rx(p):
    return re.compile(p.replace(" ", r"\s+"))


RE_INICIO_DISPOSITIVO = R.RE_INICIO_DISPOSITIVO

VERBOS = [
    ("condenacao", _rx(r"\bCONDENO\b" + R.NAO_REU + r"|\bCONDENAR\b" + R.NAO_REU + r"|\bCONDENANDO\b" + R.NAO_REU +
                       r"|\bCONDENA-L[OA]S?\b|JULGO (TOTALMENTE |PARCIALMENTE )?PROCEDENTE|PROCEDENTE EM PARTE|"
                       r"\bDECLARAR (O|A|OS|AS) (CO-?)?(REUS?|RES?|ACUSAD[OA]S?|DENUNCIAD[OA]S?|SENTENCIAD[OA]S?)\b")),
    ("absolvicao", _rx(r"\bABSOLVO\b|\bABSOLVER\b|\bABSOLVENDO\b|\bABSOLVE-L[OA]S?\b|JULGO IMPROCEDENTE")),
    ("extincao_punibilidade", _rx(r"(DECLARO|JULGO|DECRETO|RECONHECO|DECLARAR|JULGAR|DECRETAR)( \w+){0,2} (EXTINT[AO]S?( AS? (PUNIBILIDADES?|PRETENSAO PUNITIVA))?|A EXTINCAO DA (PUNIBILIDADE|PRETENSAO PUNITIVA))|EXTINTA A PUNIBILIDADE")),
    ("pronuncia", _rx(r"\bPRONUNCIO\b|\bPRONUNCIAR\b")),
    ("impronuncia", _rx(r"\bIMPRONUNCIO\b|\bIMPRONUNCIAR\b")),
    ("desclassificacao", _rx(r"\bDESCLASSIFICO\b")),
    ("suspensao_processo", _rx(r"SUSPENDO O (CURSO DO )?PROCESSO|DETERMINO A SUSPENSAO DO PROCESSO|SUSPENSAO CONDICIONAL DO PROCESSO|ART(IGO|\.)?\s*366")),
    # "desmembramento dos autos com relação ao réu NOME": o processo segue
    # (ou fica suspenso) só para ele; o nome vem logo depois
    ("desmembrado", _rx(r"DESMEMBRA(MENTO|-SE|R)( D[OE]S? (PRESENTES )?(AUTOS|PROCESSO|FEITO))? (COM|EM) RELACAO A[OS]? (CO-?)?(REUS?|RES?|ACUSAD[OA]S?|DENUNCIAD[OA]S?)\b")),
    # "rejeito a denúncia ... (art. 395 do CPP)" (conferência réu × processo, P11)
    ("rejeicao_denuncia", _rx(r"\bREJEITO (A |DE PLANO A )?(PRESENTE )?(DENUNCIA|QUEIXA)|\bREJEITAR A (DENUNCIA|QUEIXA)")),
    # "Homologo a transação penal" (Lei 9.099/95, art. 76; P47)
    ("transacao_penal", _rx(r"\bHOMOLOGO (A |O ACORDO DE |A PROPOSTA DE )?TRANSACAO PENAL")),
]
# desfecho principal do réu quando a sentença tem mais de um resultado para ele
# (ex.: condenado por um crime e absolvido por outro = condenação; P42)
PRIORIDADE = ["condenacao", "absolvicao", "extincao_punibilidade", "extincao_pena", "pronuncia", "impronuncia",
              "desclassificacao", "transacao_penal", "rejeicao_denuncia", "suspensao_processo", "desmembrado"]


def desfecho_principal(resultado):
    """'absolvicao; condenacao' -> ('condenacao', 1). Devolve (desfecho, absolvição parcial 0/1)."""
    res = [r.strip() for r in str(resultado or "").split(";") if r.strip()]
    if not res:
        return None, None
    princ = min(res, key=lambda r: PRIORIDADE.index(r) if r in PRIORIDADE else len(PRIORIDADE))
    return princ, int("condenacao" in res and "absolvicao" in res)


def alertas(linha):
    """Combinações que o Código Penal não permite (art. 33, § 2º; art. 77), salvo
    detração (art. 387, § 2º, do CPP), ou raras (substituição acima de 4 anos, só em
    crime culposo): linhas para conferir, não erros certos."""
    if linha["pena_total_anos"] is not None:
        meses = linha["pena_total_anos"] * 12 + (linha["pena_total_meses"] or 0)
    elif linha["pena_anos"] is not None or linha["pena_meses"] is not None:
        meses = (linha["pena_anos"] or 0) * 12 + (linha["pena_meses"] or 0)
    else:
        return None
    reg = linha["regime"] or ""
    achados = [("regime_aberto_pena_acima_4", reg == "aberto" and meses > 48),
               ("regime_nao_fechado_pena_acima_8", reg and "fechado" not in reg and meses > 96),
               ("sursis_pena_acima_4", linha["sursis"] and meses > 48),
               ("substituicao_pena_acima_4", linha["substituicao"] and meses > 48)]
    return "; ".join(k for k, v in achados if v) or None


# "CONDENAR o primeiro ... ABSOLVER o segundo": réu indicado pela posição (P28)
RE_POSICAO = _rx(r"[\s,:]*(O|A) (PRIMEIR|SEGUND|TERCEIR|QUART|QUINT)[OA]\b")
_ORDEM = {"PRIMEIR": 1, "SEGUND": 2, "TERCEIR": 3, "QUART": 4, "QUINT": 5}
# decisão citada fora do dispositivo ou de decisão anterior: "A e B,
# ocorrendo suas respectivas absolvições (fls. 180/183)" (P31); "com relação à
# mesma fez-se proposta de transação penal aceita" (P38). Só para réu sem decisão.
# Só formas que dizem que a decisão HOUVE: "pugnando pela absolvição" (pedido
# da defesa) não vale (regressão v3, R197).
RE_DECISAO_CITADA = [
    ("transacao_penal", _rx(r"TRANSACAO PENAL( \w+){0,3} (ACEITA|HOMOLOGADA|CUMPRIDA|REALIZADA|EFETIVADA)|"
                            r"(ACEITOU|ACEITARAM|HOMOLOGAD[OA]|BENEFICIAD[OA]S?|CUMPRIU|CUMPRIRAM)( \w+){0,4} TRANSACAO PENAL")),
    ("absolvicao", _rx(r"\b(OCORRENDO|HOUVE|COM) (A |AS |SUAS? )?(RESPECTIVAS? )?ABSOLVI(CAO|COES)\b|"
                       r"\bFO(I|RAM) (SUMARIAMENTE )?ABSOLVID|\b(RESTOU|RESTARAM|JA) ABSOLVID|SENTENCA ABSOLUTORIA"))]
RE_OUTRA_PARTE = re.compile(r"(?:^|\s)(?:Requerente|Autora?|V[ií]tima|Querelante|Assistente|Representante)\s*:\s*\t?([^\r\n]+?)\s*"
                            r"(?=R[ée]u\w*\s*:|Indiciad|Denunciad|Averiguad|Acusad|Querelad|Juiz|$)", re.M | re.I)
RE_NAO_PESSOA = re.compile(r"\b(DOCUMENTO|ASSINADO|DIGITALMENTE|IMPRESSAO|MARGEM|CONFORME|LEI|CODIGO|ARTIGO|PROCESSO|"
                           r"SENTENCA|AUTOS|COMARCA|FORO|VARA|DELEGACIA|POLICIA|FAZENDA|ESTADO|MUNICIPIO|PREFEITURA|"
                           r"MINISTERIO|QUERELANTE)\b")
RE_SENT_ANTERIOR = _rx(r"(FOI|FORA|HAVIA SIDO) PROFERIDA (A )?SENTENCA|SENTENCA (CONDENATORIA )?(PROFERIDA|QUE|DE FLS)|SOBREVEIO SENTENCA")
RE_EXTINGUE_PENA =_rx(r"CUMPRIMENTO (INTEGRAL |EFETIVO )?DAS? PENAS?|EXTINTA A PENA|PAGAMENTO DA (PENA DE )?MULTA")
RE_PROSSEGUE = _rx(r"SUBSISTE|PROSSEG|PROSSIGA|DESMEMBR|AGUARDE-SE|AGUARDANDO")
# "ABSOLVO os três réus", "CONDENO ambos os acusados": vale para todos os réus da sentença
RE_TODOS = _rx(r"[\s,:]*((OS|AMBOS OS|TODOS OS|OS DOIS|OS TRES|OS QUATRO|OS CINCO) (CO-?)?(REUS|ACUSADOS|DENUNCIADOS|SENTENCIADOS)|AMBOS)\b")
# "ABSOLVER o réu" sem nome: vale para o réu, se a sentença tiver um só
RE_UM_GENERICO = _rx(r"[\s,:]*(A PUNIBILIDADE |A PRETENSAO PUNITIVA )?(D?O|D?A) (REU|RE|ACUSAD[OA]|DENUNCIAD[OA]|SENTENCIAD[OA]|QUERELAD[OA]|AUTOR DO FATO)\b")

# depois do verbo: "o réu", "os acusados", "as punibilidades dos corréus"...
# "JULGO EXTINTA a punibilidade do fato atribuído a NOME" (amostra 200, C140)
RE_DEPOIS_VERBO = _rx(r"[\s,:]*(AS? PUNIBILIDADES? |A PRETENSAO PUNITIVA )?(D[OE]S? FATOS? (ATRIBUIDOS?|IMPUTADOS?) A[OS]? )?"
                      r"(DE |D?(O|A|OS|AS) |EM FAVOR D[OA]S? |EM RELACAO A[OS]* |QUANTO A[OS]* )?"
                      r"(CO-?R?REUS?|REUS?|RES?|ACUSAD[OA]S?|DENUNCIAD[OA]S?|SENTENCIAD[OA]S?|INDICIAD[OA]S?|AVERIGUAD[OA]S?|QUERELAD[OA]S?|"
                      r"AUTOR(A|ES|AS)? D[OE]S? FATOS?)?[\s,:]*")   # "do autor dos fatos NOME" (P47)
_PAL_M = r"[A-ZÀ-Ý][A-ZÀ-Ý'\-]+"
_PAL_T = r"[A-ZÀ-Ý][a-zà-ÿ'\-]+"
_PART = r"(?:da|de|do|das|dos|DA|DE|DO|DAS|DOS|D')"          # sem "e": "e" separa nomes
_PAL = rf"(?:{_PAL_M}|{_PAL_T})"
_NOME_ITEM = re.compile(rf"{_PAL}(?:\s+(?:{_PART}\s+)?{_PAL}){{0,7}}")
# qualificação entre nomes de uma lista: ", RG 22.272.064", ", portador do RG nº 48.421.312",
# ", qualificado nos autos", "(RG ...)". Sem dois "\s*" seguidos: com eles,
# um bloco de espaços entre o nome e a vírgula levava minutos (1.000 espaços: 25 s).
_QUALIF_LISTA = re.compile(
    r"(?:\s*(?:,\s*)?(?:\(\s*)?(?:portador[a]?\s+d[oa]\s+)?(?:R\.?\s?G\.?|C\.?P\.?F\.?)(?:\s*(?:/\s*)?SP)?\s*(?:(?:n[º°o.]*|n[úu]mero)\s*)?(?:[:\-]\s*)?[\dxX.\-/]+\)?"
    r"|\s*,\s*(?:j[áa]\s+)?(?:devidamente\s+)?qualificad[oa]s?(?:\s+nos\s+autos)?"
    r"|\s*,\s*(?:vulgo|alcunha)\s+[\"“]?[^,;\"”]{1,40}[\"”]?)*", re.I)
_SEP_LISTA = re.compile(r"\s*[,;]\s*(?:e\s+)?|\s+e\s+", re.I)
# palavras que encerram um nome em texto todo em maiúsculas
_PARA = {"COMO", "INCURSO", "INCURSA", "INCURSOS", "NAS", "NOS", "PELA", "PELO", "PELAS", "PELOS", "QUANTO", "POR",
         "PARA", "AO", "AOS", "NO", "NA", "JA", "QUALIFICADO", "QUALIFICADA", "QUALIFICADOS", "ACIMA", "DEVIDAMENTE",
         "BRASILEIRO", "BRASILEIRA", "PORTADOR", "PORTADORA", "RG", "FILHO", "FILHA", "VULGO", "NASCIDO", "NASCIDA",
         "EM", "COM", "SEM", "ART", "ARTS", "ARTIGO", "ARTIGOS", "PENA", "PENAS", "DAS", "IMPUTACAO", "IMPUTACOES",
         "CRIME", "CRIMES", "DELITO", "DELITOS", "DENUNCIA", "ACUSACAO", "SENTENCA", "PROCESSO", "AUTOS", "FLS",
         "NOS", "TERMOS", "COM", "FUNDAMENTO", "NA", "FORMA", "CONFORME", "SENDO", "SEJA", "QUE", "SE", "CP",
         "ACAO", "PRETENSAO", "PEDIDO", "REPRESENTACAO", "QUEIXA", "QUEIXA-CRIME", "MINISTERIO", "JUSTICA",
         "E", "ASSIM", "INCURSAS"}


# verbo de decisão colado no início do nome em texto todo em maiúsculas:
# "JULGO PROCEDENTE CONDENANDO MARCELO NASCIMENTO..." (amostra 200, C008)
_VERBO_INICIO = {"CONDENANDO", "CONDENO", "CONDENAR", "ABSOLVENDO", "ABSOLVO", "ABSOLVER", "PARA", "O", "A", "OS", "AS",
                 "REU", "RE", "REUS", "ACUSADO", "ACUSADA", "ACUSADOS", "DENUNCIADO", "DENUNCIADA"}


def _cortar(nome):
    pal = nome.split()
    while len(pal) > 2 and R.normalizar(pal[0]) in _VERBO_INICIO:
        pal = pal[1:]
    out = []
    for i, p in enumerate(pal):
        # "FILHO"/"FILHA" no fim é sobrenome ("A B FILHO"); só
        # encerra o nome quando abre a filiação ("filho de ...")
        if R.normalizar(p) in {"FILHO", "FILHA"} and i == len(pal) - 1 and out:
            out.append(p)
            break
        if R.normalizar(p) in _PARA:
            break
        out.append(p)
    while out and R.normalizar(out[-1]) in {"DA", "DE", "DO", "DAS", "DOS", "E", "D'"}:
        out.pop()
    return " ".join(out)


def _nomes_apos_verbos(orig, norm, ini, fim, verbos_pos):
    """Lista de nomes logo depois de cada verbo de decisão. Percorre a
    lista nome a nome, pulando RG e qualificação entre eles."""
    achados = []
    for pos_fim in verbos_pos:
        m = RE_DEPOIS_VERBO.match(norm, pos_fim)
        p = m.end() if m else pos_fim
        for _ in range(12):
            mm = _NOME_ITEM.match(orig, p, fim)
            if not mm:
                break
            n = R._limpar_nome(_cortar(mm.group(0)))
            if n:
                achados.append(n)
            q = _QUALIF_LISTA.match(orig, mm.end(), fim)
            q = q.end() if q else mm.end()
            s = _SEP_LISTA.match(orig, q, fim)
            # a lista continua só se houver separador e o nome atual não
            # tiver sido cortado por uma palavra como "incurso" ou "pela"
            if not s or _cortar(mm.group(0)) != mm.group(0).strip():
                break
            p = s.end()
    return achados


def _padrao_nome(nome):
    t = nome.split()
    cheio = re.compile(r"\b" + r"\s+".join(map(re.escape, t)) + r"\b")
    pontas = re.compile(r"\b" + re.escape(t[0]) + r"(?:\s+[A-Z'\-]+){0,4}?\s+" + re.escape(t[-1]) + r"\b") if len(t) > 2 else None
    primeiro = re.compile(r"\b" + re.escape(t[0]) + r"\b")
    return cheio, pontas, primeiro


RE_ART = _rx(r"\bART(IGO)?S?\.?\s*\d+")  # \s* e não " ?": _rx troca espaço por \s+ (obrigatório)
RE_ART_FIM = _rx(r"CODIGO PENAL|\bCP\b|DECRETO-?LEI|LEI (N\.?\s*|NO\s*|NUMERO )?[\d.]+(/\d+)?|\bCTB\b|CODIGO DE TRANSITO|ESTATUTO|LEI DE DROGAS|LEI DAS CONTRAVENCOES")


def _artigos(orig, norm, a, b):
    out, p = [], a
    while len(out) < 4:
        m = RE_ART.search(norm, p, b)
        if not m:
            break
        f = RE_ART_FIM.search(norm, m.start(), min(b, m.start() + 220))
        e = f.end() if f else min(b, m.start() + 70)
        out.append(re.sub(r"\s+", " ", orig[m.start():e]).strip())
        p = e
    return "; ".join(dict.fromkeys(out))


# ----- pena: algarismos ou por extenso ("dois (02) anos", "OITO ANOS E TRÊS MESES")
_UNID = {"UM": 1, "UMA": 1, "DOIS": 2, "DUAS": 2, "TRES": 3, "QUATRO": 4, "CINCO": 5, "SEIS": 6, "SETE": 7, "OITO": 8,
         "NOVE": 9, "DEZ": 10, "ONZE": 11, "DOZE": 12, "TREZE": 13, "QUATORZE": 14, "CATORZE": 14, "QUINZE": 15,
         "DEZESSEIS": 16, "DEZESSETE": 17, "DEZOITO": 18, "DEZENOVE": 19, "VINTE": 20, "TRINTA": 30, "QUARENTA": 40}
_W = "|".join(sorted(_UNID, key=len, reverse=True))
_NUM = rf"(?:\d{{1,2}}|(?:VINTE|TRINTA|QUARENTA) E (?:{_W})|{_W})"
RE_ANOS = re.compile(rf"\b({_NUM})\s*(?:\(\s*[^)]{{0,30}}\)\s*)?ANOS?\b")
RE_MESES = re.compile(rf"\b({_NUM})\s*(?:\(\s*[^)]{{0,30}}\)\s*)?MES(?:ES)?\b")
RE_DM = re.compile(r"(\d{1,4})\s*(?:\([^)]{0,40}\)\s*)?DIAS?[\s-]*MULTA")
RE_PENA_TIPO = re.compile(r"RECLUSAO|DETENCAO|PRISAO SIMPLES")


def _valor(s):
    s = re.sub(r"\s+", " ", s.strip())
    if s.isdigit():
        return int(s)
    if " E " in s:
        a, b = s.split(" E ", 1)
        return _UNID.get(a, 0) + _UNID.get(b, 0)
    return _UNID.get(s)


def _anos(norm, a, b):
    """Primeiro "N anos" entre a e b que não é idade, comparação ou prazo (regras.nao_e_pena)."""
    return next((m for m in RE_ANOS.finditer(norm, a, b) if not R.nao_e_pena(norm, m)), None)


def _anos_meses(norm, a, b):
    """Primeira pena (anos e meses) entre a e b. Meses só valem colados
    aos anos ("2 anos e 4 meses") ou, sem anos, seguidos do tipo de pena
    ("6 meses de detenção"). Devolve (anos, meses, posição do fim)."""
    m = _anos(norm, a, b)
    # pena só em meses ANTES dos anos ("3 meses de detenção. Apesar da pena
    # ser inferior a 4 anos..."): vale a que vem primeiro
    for mm in RE_MESES.finditer(norm, a, m.start() if m else a):
        if RE_PENA_TIPO.search(norm, mm.end(), min(b, mm.end() + 40)):
            return None, _valor(mm.group(1)), mm.end()
    if m:
        mm = RE_MESES.match(norm, m.end(), b) or RE_MESES.search(norm, m.end(), min(b, m.end() + 25))
        if mm and not re.search(r"[.;]", norm[m.end():mm.start()]):
            return _valor(m.group(1)), _valor(mm.group(1)), mm.end()
        return _valor(m.group(1)), None, m.end()
    for mm in RE_MESES.finditer(norm, a, b):
        if RE_PENA_TIPO.search(norm, mm.end(), min(b, mm.end() + 40)):
            return None, _valor(mm.group(1)), mm.end()
    return None, None, None


# ----- várias penas, uma por crime ("a) 3 anos de reclusão...; b) 3 meses de detenção...")
RE_ITEM = re.compile(r"(?:^|[\s(:;,])(?:[A-H]|[IVX]{1,4})\s?\)\s|(?:^|[\s:;,])[A-H]\s?[-–]\s")
# grupo "n": até a versão 0.3.1 o código lia o grupo 4, que é o "( DE)?" de
# "NO MONTANTE", e o total informado nunca era achado
RE_TOTAL = re.compile(rf"(TOTALIZ\w*|PERFAZ\w*|SOMAD\w*|SOMAM|SOMANDO|NO TOTAL( DE)?|TOTAL DE|PENA (FINAL |DEFINITIVA )?TOTAL|NO MONTANTE( DE)?)[\s,:]+(A |AS PENAS? DE |EM )?(?P<n>{_NUM})")
RE_NAO_SOMA = _rx(r"CONTINUIDADE|CONTINUAD[OA]|ART(IGO)?\.?\s*7[01]\b|CONCURSO FORMAL|PENA-?\s?BASE|AUMENT\w*|REDU[ZC]\w*|FRACAO|ATENUANTE|AGRAVANTE")


def _penas(norm, a, b):
    """Todas as penas (anos, meses, tipo, início) em [a, b), na ordem do texto."""
    out, p = [], a
    while p < b:
        ma = _anos(norm, p, b)
        mm = next((x for x in RE_MESES.finditer(norm, p, ma.start() if ma else b)
                   if RE_PENA_TIPO.search(norm, x.end(), min(b, x.end() + 40))), None)
        if mm:
            ini, anos, meses, fim = mm.start(), 0, _valor(mm.group(1)), mm.end()
        elif ma:
            anos, meses, fim = _anos_meses(norm, ma.start(), b)
            ini, meses = ma.start(), meses or 0
        else:
            break
        tp = RE_PENA_TIPO.search(norm, fim, min(b, fim + 40))
        out.append((anos or 0, meses or 0, tp.group(0).lower().replace("prisao simples", "prisão simples")
                    .replace("reclusao", "reclusão").replace("detencao", "detenção") if tp else "", ini))
        p = fim
    return out


def _pena_total(norm, a, b):
    """Penas por crime e total do réu no segmento [a, b).
    - total informado na sentença ("totalizando 6 anos") tem prioridade;
    - lista enumerada (a), b), c) / I), II)) com 2+ penas: soma reclusão e
      detenção, salvo se o segmento fala em continuidade (art. 71), concurso
      formal (art. 70) ou dosimetria (pena-base, aumento, redução), em que a
      soma simples erraria;
    - senão, a única pena achada.
    Devolve (lista, anos_total, meses_total, origem)."""
    ps = _penas(norm, a, b)
    mts = list(RE_TOTAL.finditer(norm, a, b))
    # vale o último total, e só se nenhuma pena vier depois dele: um
    # "totalizando" da dosimetria de um crime é a pena desse crime
    mt = mts[-1] if mts and not any(x[3] > mts[-1].start("n") for x in ps) else None
    itens = [x for x in ps if x[2] and RE_ITEM.search(norm[max(a, norm.rfind(";", a, x[3]) + 1, x[3] - 150):x[3]])
             and not (mt and x[3] == mt.start("n"))]   # o total não é uma das penas
    lista = " | ".join(f"{x[0]}a {x[1]}m {x[2]}".replace(" 0m", "").replace("0a ", "").strip() for x in itens) \
        if len(itens) >= 2 else None
    if mt:
        an, me, _ = _anos_meses(norm, mt.start("n"), min(b, mt.start("n") + 80))
        if an is not None or me is not None:
            return lista, an or 0, me or 0, "informado na sentença"
    if lista:
        if RE_NAO_SOMA.search(norm, a, b):
            return lista, None, None, "não somado (continuidade, concurso formal ou dosimetria)"
        m_tot = sum(x[0] * 12 + x[1] for x in itens)
        return lista, m_tot // 12, m_tot % 12, "somado pelo robô"
    if ps:
        return None, ps[0][0], ps[0][1], "uma pena achada"
    return None, None, None, None


RE_REGIMES = [("fechado", re.compile(r"REGIME\s+(INICIAL(MENTE)?\s+)?(DE\s+CUMPRIMENTO\s+)?FECHADO|INICIALMENTE\s+(EM\s+REGIME\s+)?FECHADO")),
              ("semiaberto", re.compile(r"REGIME\s+(INICIAL(MENTE)?\s+)?(DE\s+CUMPRIMENTO\s+)?SEMI-?\s?ABERTO|INICIALMENTE\s+(EM\s+REGIME\s+)?SEMI-?\s?ABERTO")),
              ("aberto", re.compile(r"REGIME\s+(INICIAL(MENTE)?\s+)?(DE\s+CUMPRIMENTO\s+)?ABERTO|INICIALMENTE\s+(EM\s+REGIME\s+)?ABERTO"))]
RE_SUBST = re.compile(r"SUBSTITU\w*|RESTRITIVAS? DE DIREITOS?")
RE_NEGA = re.compile(r"\b(INVIAVEL|INCABIVEL|DESCABID\w*|DESCABE|IMPOSSIVEL|VEDAD\w*|NEGO|DEIXO DE|NAO (E|SERA|HA|CABE|CABENDO|SE ADMITE|FAZ JUS|PREENCHE|PROCEDO|SE MOSTRA|E CABIVEL|E POSSIVEL|E O CASO)|INADMISSIVEL)\b")


def _subst(norm, a, b):
    """1 se há substituição da pena no pedaço [a, b) que não seja negada
    na mesma frase ("inviável a substituição")."""
    for m in RE_SUBST.finditer(norm, a, b):
        ini = max(a, norm.rfind(".", 0, m.start()) + 1, m.start() - 120)
        if not RE_NEGA.search(norm, ini, m.start()):
            return 1
    return 0


def _pena(norm, a, b):
    anos, meses, _ = _anos_meses(norm, a, b)
    s = norm[a:b]
    dm = RE_DM.search(s)
    reg = "; ".join(r for r, rx in RE_REGIMES if rx.search(s))
    sursis = int(bool(re.search(r"SURSIS|SUSPENSAO CONDICIONAL DA PENA", s)))
    return anos, meses, int(dm.group(1)) if dm else None, reg or None, _subst(norm, a, b), sursis


# ----- prisão na sentença ("permanecerão presos", "solto durante a tramitação")
RE_PRESO = _rx(r"PERMANECER(AO|A)? (PRES|RECOLHID|SEGREGAD)|(ESTAO|ESTA|ENCONTRAM-SE|ENCONTRA-SE|ACHAM-SE|ACHA-SE|SE ENCONTRAM|SE ENCONTRA) (PRES|RECOLHID|ENCARCERAD)|"
               r"RECOMENDE(M)?-SE(-OS|-O|-A|-AS)? (OS |O |A |AS |ESSES |ESTES )?(REUS?|RES?|ACUSAD\w*|SENTENCIAD\w*)? ?(NA PRISAO|NO LOCAL|NO ESTABELECIMENTO|ONDE|NO PRESIDIO|NA UNIDADE)|"
               r"NAO PODER(A|AO) (APELAR|RECORRER|AGUARDAR) (EM LIBERDADE|SOLT)|NEG(O|A-SE) .{0,60}(APELAR|RECORRER|AGUARDAR) EM LIBERDADE|"
               r"MANTENHO A (SUA |CUSTODIA|PRISAO)|MANTIDA A (CUSTODIA|PRISAO)|EXPECA-SE (O )?MANDADO DE PRISAO")
RE_SOLTO = _rx(r"SOLT[OA]S? DURANTE|RESPONDEU .{0,30}EM LIBERDADE|RESPONDERAM .{0,30}EM LIBERDADE|PERMANECEU (SOLT|EM LIBERDADE)|"
               r"PODER(A|AO) (APELAR|RECORRER) EM LIBERDADE|EXPECA-SE (O )?ALVARA DE SOLTURA|CONCEDO .{0,40}(APELAR|RECORRER) EM LIBERDADE")
RE_GENERICO_PLURAL = _rx(r"\b(OS|AMBOS OS|TODOS OS|ESSES|ESTES) (CO-?)?(REUS|ACUSADOS|SENTENCIADOS|DENUNCIADOS|APENADOS)\b|\bAMBOS\b")
RE_GENERICO_SING = _rx(r"\b(O|A) (REU|RE|ACUSAD[OA]|SENTENCIAD[OA]|DENUNCIAD[OA])\b")
RE_DETRACAO = _rx(r"DETRACAO")


RE_VERBO_1P = _rx(r"(CONDENO|ABSOLVO|DECLARO|JULGO|DECRETO|RECONHECO|PRONUNCIO|IMPRONUNCIO|DESCLASSIFICO|SUSPENDO|DETERMINO)\b")
RE_FIM_FRASE = re.compile(r"[a-zà-ÿ0-9)\]]\.\s+[A-ZÀ-Ý][a-zà-ÿ]")
RE_INTRO_NOME = _rx(r"(QUANTO A[OS]?|NO QUE (CONCERNE|TANGE|DIZ RESPEITO|SE REFERE) A[OS]?|(EM|COM) RELACAO A[OS]?|RELATIVAMENTE A[OS]?)"
                    r"( (CO-?)?(REUS?|RES?|ACUSAD[OA]S?|DENUNCIAD[OA]S?|SENTENCIAD[OA]S?))?[\s,:]*$")
# verbo com pronome que retoma o réu já nomeado: "e o condeno", "o ABSOLVO", "ABSOLVO-O"
RE_CLITICO_ANTES = _rx(r"\b(O|A|OS|AS)\s*$")
RE_CLITICO_DEPOIS = re.compile(r"-(O|A|OS|AS|LO|LA|LOS|LAS)\b")


def _fim_frase(orig, a, b):
    """True se há fim de frase entre a e b: minúscula/algarismo/parêntese +
    ponto + palavra com maiúscula seguida de minúscula ("Mendes. Procedam-se").
    Não pega "CONDENO: I – ... II – O réu" nem "art. 155"."""
    return bool(RE_FIM_FRASE.search(orig, a, b))


def _frases(norm, a, b):
    """Frases do pedaço [a, b): termina em ponto seguido de espaço e
    maiúscula, ou em ponto e vírgula."""
    out, p = [], a
    for m in re.finditer(r"[.;](?=\s+[A-Z(]|\s*$)", norm[a:b]):
        out.append((p, a + m.end()))
        p = a + m.end()
    if p < b:
        out.append((p, b))
    return out


RE_DEMONSTRATIVO = _rx(r"\b(ESSES|ESTES|TAIS|REFERIDOS) (CO-?)?(REUS|ACUSADOS|SENTENCIADOS|DENUNCIADOS|APENADOS)\b")


def _quem(norm, a, b, padroes, todos, anteriores=()):
    """Réus citados no pedaço; se nenhum, os genéricos ('esses réus' = os
    da frase anterior; 'os réus' = todos; 'o réu' = o único réu)."""
    nomes = [n for n, pats in padroes.items() if any(p and p.search(norm, a, b) for p in pats)]
    if nomes:
        return nomes
    if RE_DEMONSTRATIVO.search(norm, a, b):
        return list(anteriores)
    if RE_GENERICO_PLURAL.search(norm, a, b):
        return list(todos)
    if RE_GENERICO_SING.search(norm, a, b) and len(todos) == 1:
        return list(todos)
    return []


# ----- juiz que assinou a sentença
_NOME_JUIZ = r"([A-ZÀ-Ýa-zà-ÿ'. ]{5,80}?)"
# sem "[\r\n]*" entre dois "\s*": a ambiguidade travava a busca (C081, 27/11/2026);
# e com limite de tempo (regex), como as buscas de nome
RE_JUIZ_FIM = R.regex.compile(_NOME_JUIZ + r"\s*[,\-–]?\s*Ju[ií]z(?:\(a\)|a)?\s+(?:de\s+Direito|Substitut[oa]|Auxiliar)", R.regex.I)
# "Juiz de Direito Dr.: NOME" também (amostra 200, C046)
RE_JUIZ_ROTULO = re.compile(r"Ju[ií]z(?:\(a\)|a)?\s+(?:de\s+Direito|Substitut[oa])(?:\s+Substitut[oa])?(?:\s+Dra?\.?)?\s*:\s*(?:Dr\(?a?\)?\.?|Dra?\.)?\s*([^\r\n]{5,80})", re.I)
_NAO_JUIZ = {"VISTOS", "VISTO", "SENTENCA", "PROCESSO", "DATA", "SP", "SAO", "PAULO"}
# termo de conclusão lido como assinatura: "faço estes autos conclusos à Juiz(a) de Direito" (C140)
RE_NAO_JUIZ = re.compile(r"\b(JUIZ|DIREITO|VARA|FORO|COMARCA|AUTOS|CONCLUSOS?|CONCLUSAO|FACO|ESCREVENTE|ESCRIVAO|TERMO|LAVREI)\b")


def _limpa_juiz(s):
    s = re.split(r"\s{2,}|\bVISTOS\b|\bSENTEN|\bProcesso\b", s, flags=re.I)[0]
    s = re.sub(r"^.*\d{4}\s*\.?\s+", "", s.strip())                     # tira "São Paulo, 13 de maio de 2013."
    s = re.sub(r"^(?:Dr\(?a?\)?\.?|Dra?\.)\s*", "", s.strip())            # tira "Dr."
    s = re.split(r"\d", s)[0].strip(" .,;:-–")                          # "NOME Autos n. 1", "NOME."
    pal = [p.strip(".,;") for p in s.split() if p.strip(".,;")]
    while pal and (R.normalizar(pal[-1]) in _NAO_JUIZ or len(pal[-1]) == 1):
        pal.pop()
    n = R.normalizar(" ".join(pal))
    if 2 <= len(n.split()) <= 8 and re.fullmatch(r"[A-Z' ]+", n) and not RE_NAO_JUIZ.search(n):
        return n
    return None


def juiz_da_sentenca(texto, nao_sao=()):
    """Nome de quem assinou: rótulo do cabeçalho ("Juiz(a) de Direito: Dr(a). NOME")
    ou assinatura no fim ("NOME Juiz de Direito"). None se não achar.
    nao_sao: nomes de réus, que às vezes ficam colados ao rótulo do juiz no
    cabeçalho ("Réu: NOME Juiz de Direito Dr.: ...", C046)."""
    t = str(texto or "")
    reus = [R.normalizar(n) for n in nao_sao]

    def ok(n):
        return n and not any(n == r or n in r or r in n for r in reus)
    for m in RE_JUIZ_ROTULO.finditer(t[:1500]):
        n = _limpa_juiz(m.group(1))
        if ok(n):
            return n
    fim = t[-900:]
    for m in reversed(R._buscar(RE_JUIZ_FIM, fim)[0]):
        linha = re.split(r"[\r\n]", m.group(1).strip())[-1]
        n = _limpa_juiz(linha)
        if ok(n):
            return n
    for m in reversed(list(RE_JUIZ_ROTULO.finditer(fim))):
        n = _limpa_juiz(m.group(1))
        if ok(n):
            return n
    # formas menos comuns (amostra 200), em ordem de confiança:
    #  - assinatura sem "de Direito" no fim: "NOME Juíza Presidente", "NOME (assinatura
    #    digital)", "NOME Cargo do Juiz", texto cortado em "NOME Jui" (C029, C036, C076, C091, C174)
    #  - rótulo curto "MM(ª) Juiz(a) Dr(a). NOME" (C200)
    #  - termo de audiência: "presente o Meritíssimo Juiz de Direito, Dr. NOME",
    #    "sob a presidência do ... Doutor NOME", "Exmo. Sr. Dr. NOME, MM. Juiz" (C004, C005, C073, C089, C138, C156)
    #  - termo de conclusão: "conclusos ao MM. Juiz de Direito, Dr. NOME" (C031, C033);
    #    por último, porque nem sempre é quem assina (C060)
    for rx, trecho in ((RE_JUIZ_FIM_CURTO, t[-400:]), (RE_JUIZ_MM, t), (RE_JUIZ_AUDIENCIA, t), (RE_JUIZ_CONCLUSAO, t)):
        for m in (reversed(list(rx.finditer(trecho))) if rx is RE_JUIZ_FIM_CURTO else rx.finditer(trecho)):
            g = next(x for x in m.groups() if x)
            n = _limpa_juiz(g)
            if ok(n) and _maiusculas(g):
                return n
    return None


def _maiusculas(s):
    """Cada palavra do nome começa com maiúscula (menos partículas): evita
    pegar texto corrido ("decidiu o MM Juiz")."""
    pal = re.sub(r"^.*\d{4}\s*\.?\s+|^(?:Dr\(?a?\)?\.?|Dra?\.)\s*", "", s.strip()).replace(".", " ").split()
    return bool(pal) and all(p[0].isupper() or p.lower() in {"da", "de", "do", "das", "dos", "e"} for p in pal)


_DR = r"(?:Dr\(?a?\)?\.?|Dra\.?|Doutora?|Exm[oa]\.?\s+Sr[a]?\.?\s+Dr[a]?\.?|Excelent[íi]ssim[oa]\s+Sr[a]?\.?\s+Dr[a]?\.?)"
RE_JUIZ_FIM_CURTO = re.compile(r"(?:^|[.\n]|\d{4})\s*([A-ZÀ-Ý][A-Za-zÀ-ÿ'. ]{4,80}?)\s*[,\-–]?\s*"
                               r"(?:Ju[ií]za?\b|Ju[ií]z\(a\)|Jui\s*$|Ju[ií]z\s*$|\(assinatura digital\)|Cargo do Juiz)")
RE_JUIZ_MM = re.compile(r"MM\(?ª?\)?\.?\s*Ju[ií]z(?:\(a\)|a)?\s+Dr\(?a?\)?\.?\s+([A-ZÀ-Ý][^\r\n,]{4,60}?)\s+(?:Dr\(?a?\)?\.|Promotor|Defensor|$)")
RE_JUIZ_AUDIENCIA = re.compile(r"(?:presen\w+|presid[êe]ncia)[^.;]{0,60}?Ju[ií]z[^.;]{0,40}?" + _DR + r"\s+([A-ZÀ-Ý][^,\r\n(]{4,70}?)\s*[,(]"
                               r"|" + _DR + r"\s+([A-ZÀ-Ý][^,\r\n(]{4,70}?),\s*(?:MM\.?|Merit[íi]ssim[oa])\s+Ju[ií]z", re.I)
RE_JUIZ_CONCLUSAO = re.compile(r"conclus\w+\s+(?:ao\(?a?\)?|à|a)\s+(?:MM\.?\s*|Merit[íi]ssim[oa]\s+)?Ju[ií]z(?:\(a\)|a)?(?:\s+de\s+Direito)?"
                               r"\s*[:,]?\s*(?:Dr\(?a?\)?\.?|Dra?\.?)\s*([^\r\n.,]{4,70})", re.I)


def mesmo_juiz(a, b):
    """True se os dois nomes são do mesmo juiz (um contido no outro, ou mesmo primeiro e último nome)."""
    a, b = R.normalizar(a), R.normalizar(b)
    if not a or not b:
        return None
    if a in b or b in a:
        return True
    ta, tb = a.split(), b.split()
    return ta[0] == tb[0] and (ta[-1] == tb[-1] or set(ta[1:]) <= set(tb) or set(tb[1:]) <= set(ta))


def _dist1(x, y):
    """True se x e y diferem por no máximo uma letra (troca, falta ou sobra)."""
    if x == y:
        return True
    if abs(len(x) - len(y)) > 1:
        return False
    if len(x) == len(y):
        return sum(a != b for a, b in zip(x, y)) == 1
    if len(x) > len(y):
        x, y = y, x
    return any(y[:i] + y[i + 1:] == x for i in range(len(y)))


def reus_da_sentenca(texto, nomes_conhecidos=(), juiz_pagina=None, juiz_cjpg=None):
    """Devolve (lista de dicts, um por réu citado; info do dispositivo).
    juiz_pagina: juiz da página do processo (CPOPG); juiz_cjpg: "Magistrado"
    da consulta de julgados. Os dois só valem quando o texto não traz quem assinou."""
    orig = unicodedata.normalize("NFC", str(texto or ""))
    norm = _norm_mesmo_tamanho(orig)
    marcas = [m.start() for m in RE_INICIO_DISPOSITIVO.finditer(norm)]
    ini = marcas[-1] if marcas and 300 <= len(norm) - marcas[-1] <= R.MAX_DISPOSITIVO else max(0, len(norm) - R.TAMANHO_DISPOSITIVO)
    fim = len(norm)

    # verbos que narram uma sentença ANTERIOR ("Em 24/04/2013, foi proferida
    # sentença, condenando o réu às penas...", C107) não são decisão desta
    verbos = sorted((m.start(), m.end(), res) for res, rx in VERBOS for m in rx.finditer(norm, ini)
                    if not RE_SENT_ANTERIOR.search(norm, max(0, m.start() - 100), m.start()))
    # trechos: de um verbo até o próximo verbo de OUTRO resultado
    trechos = []
    for s, e, res in verbos:
        if trechos and trechos[-1][2] == res:
            continue
        if trechos:
            trechos[-1][1] = s
        trechos.append([s, fim, res])
    # trechos que valem para todos ("ABSOLVO os três réus da imputação...")
    # t[3]: "todos" (vale para todos os réus), "um" (o réu, se houver um só) ou False.
    # Olha todos os verbos do trecho ("julgo improcedente ... para ABSOLVER o réu").
    for t in trechos:
        tipo = False
        for s, e, r in verbos:
            if not (t[0] <= s < t[1]) or tipo:
                continue
            for rx, nome_tipo in ((RE_TODOS, "todos"), (RE_UM_GENERICO, "um")):
                mt = rx.match(norm, e)
                if mt and not _NOME_ITEM.match(orig, RE_DEPOIS_VERBO.match(norm, mt.end()).end()):
                    tipo = nome_tipo
                    break
        t.append(tipo)

    cand = {}
    for n in _nomes_apos_verbos(orig, norm, ini, fim, [e for _, e, _ in verbos]):
        cand.setdefault(n, set()).add("dispositivo")
    # cabeçalho ("Réu: X e outros") e 1º parágrafo do relatório ("X, Y e Z,
    # qualificados nos autos, foram denunciados"): o cabeçalho costuma trazer
    # só o 1º réu; a lista completa está no relatório (amostra 200: C055,
    # C057, C133, C180, C188...)
    lista_relatorio = set()
    nomes_texto, estourou = R.nomes_reu_texto_info(orig)
    for fonte, n in nomes_texto:
        if fonte == "cabecalho":
            cand.setdefault(n, set()).add("cabecalho")
        elif fonte == "qualificado":
            cand.setdefault(n, set()).add("relatorio")
            lista_relatorio.add(n)
    # partes que não são réus no cabeçalho ("Requerente: NOME", "Vítima: ...", C044)
    outras_partes = {R._limpar_nome(m.group(1)) for m in RE_OUTRA_PARTE.finditer(orig[:1500])} - {None}
    # rodapé da assinatura digital e outros textos que não são nomes
    for n in [n for n in cand if RE_NAO_PESSOA.search(n) or n in outras_partes]:
        cand.pop(n)
    for n in nomes_conhecidos:
        n = R._limpar_nome(n)  # tira Justiça Pública, Ministério Público, autoridades
        if n and n not in outras_partes and not re.search(r"\b(LTDA|S/?A|EIRELI|ME|EPP|MINISTERIO|PREFEITURA|MUNICIPIO|ESTADO|FAZENDA)\b", n):
            cand.setdefault(n, set()).add("pagina_processo")
    # mesmo réu com grafias diferentes: nome contido em outro (cabeçalho
    # abreviado); mesmo primeiro e último nome, com as palavras do mais
    # curto todas no mais longo ("A B C" e
    # "A B DE C"); ou mesmas palavras com UMA letra
    # diferente numa delas ("SOUZA" e "SOUSA"). Fica a grafia da página
    # do processo; sem ela, a mais longa.
    partic = {"DA", "DE", "DO", "DAS", "DOS", "E"}

    def mesmo(a, b):
        """'contido' se as palavras de a estão em b; 'digitacao' se diferem
        por uma letra numa palavra; None se são pessoas diferentes."""
        ta, tb = a.split(), b.split()
        # os dois na mesma lista de réus do relatório são pessoas diferentes,
        # mesmo com um nome contido no outro ("A B DA C D e
        # B DA C D", C010; "A B e A B DA C", C022)
        if a in lista_relatorio and b in lista_relatorio:
            return None
        if re.search(r"\b" + re.escape(a) + r"\b", b):
            return "contido"
        if ta[0] == tb[0] and ta[-1] == tb[-1] and set(ta) - partic <= set(tb) - partic:
            return "contido"
        # 1º nome com uma letra a mais ou a menos ("DAVI" e "DAVID", C063); não
        # vale troca de letra ("MARIA" x "MARIO" são pessoas diferentes)
        prim = ta[0] == tb[0] or (abs(len(ta[0]) - len(tb[0])) == 1 and min(len(ta[0]), len(tb[0])) >= 4 and _dist1(ta[0], tb[0]))
        if len(ta) == len(tb) >= 2 and prim:
            dif = [(x, y) for x, y in zip(ta, tb) if x != y]
            letra = [d for d in dif if min(len(d[0]), len(d[1])) >= 4 and _dist1(*d)]
            # página com o último sobrenome diferente e as 3+ primeiras palavras
            # iguais ou quase ("A RAMIREZ B C" na página, "A
            # RAMIRES B FILHO" na sentença, C036)
            pag = "pagina_processo" in cand.get(a, ()) or "pagina_processo" in cand.get(b, ())
            ult = [d for d in dif if d == (ta[-1], tb[-1]) and d not in letra and len(ta) >= 4 and pag]
            resto = [d for d in dif if d not in letra and d not in ult]
            if dif and not resto and len(dif) <= 2:
                return "digitacao"
        return None

    for n in sorted(cand, key=len):
        if n not in cand:
            continue
        outros = [(o, mesmo(n, o) or mesmo(o, n)) for o in cand if o != n]
        outros = [(o, tipo) for o, tipo in outros if tipo]
        if not outros:
            continue
        o, tipo = outros[0]
        if tipo == "contido":            # fica o nome mais completo
            fica, sai = (o, n) if len(o) >= len(n) else (n, o)
        else:                            # erro de digitação: fica a grafia da página
            fica, sai = (o, n) if ("pagina_processo" in cand[o], len(o)) >= ("pagina_processo" in cand[n], len(n)) else (n, o)
        cand[fica] |= cand.pop(sai)

    primeiros = [n.split()[0] for n in cand]
    # ocorrências de cada nome no dispositivo
    padroes, ocorrencias, como_achou, citado = {}, {}, {}, {}
    for nome in cand:
        cheio, pontas, primeiro = _padrao_nome(nome)
        ocorr = {m.start(): m for m in cheio.finditer(norm, ini)}
        como = "nome completo" if ocorr else None
        if pontas:
            novos = {m.start(): m for m in pontas.finditer(norm, ini) if m.start() not in ocorr}
            if novos and not como:
                como = "primeiro e último nome"
            ocorr.update(novos)
        unico = primeiros.count(nome.split()[0]) == 1 and len(nome.split()[0]) >= 4
        if not ocorr and unico:
            ocorr, como = {m.start(): m for m in primeiro.finditer(norm, ini)}, "só o primeiro nome"
        ocorrencias[nome] = [ocorr[k] for k in sorted(ocorr)]
        como_achou[nome] = como
        citado[nome] = bool(cheio.search(norm) or (pontas and pontas.search(norm)))
        padroes[nome] = (cheio, pontas, primeiro if unico else None)

    n_citados = sum(1 for n in cand if citado[n] or ocorrencias[n])
    # posições de TODOS os nomes, para cortar o segmento de cada réu
    todas = sorted((m.start(), n) for n, oc in ocorrencias.items() for m in oc)

    def prox_outro(nome, pos, ate):
        return next((p for p, n in todas if p > pos and n != nome and p < ate), ate)

    # verbos com pronome ("e o condeno", "o ABSOLVO da imputação", "ABSOLVO-O"):
    # o resultado vale para o réu nomeado mais perto ANTES do verbo, na mesma frase
    por_pronome = {}
    for s, e, r in verbos:
        if not (RE_CLITICO_ANTES.search(norm, max(0, s - 4), s) or RE_CLITICO_DEPOIS.match(norm, e)
                or re.search(r"-L?[OA]S?$", norm[s:e])):
            continue
        antes = [(p, n) for p, n in todas if p < s and not _fim_frase(orig, p, s)]
        if not antes:
            continue
        # plural ("ABSOLVÊ-LOS", "os condeno"): todos os réus nomeados antes na frase
        plural = re.search(r"-L?[OA]S$", norm[s:e]) or RE_CLITICO_DEPOIS.match(norm, e) and \
            RE_CLITICO_DEPOIS.match(norm, e).group(1) in ("OS", "AS", "LOS", "LAS") or \
            re.search(r"\b(OS|AS)\s*$", norm[max(0, s - 4):s])
        for n in (dict.fromkeys(n for _, n in antes) if plural else [antes[-1][1]]):
            por_pronome.setdefault(n, []).append((s, r))

    linhas, nao_citados = [], []
    for nome, fontes in cand.items():
        ocorr = ocorrencias[nome]
        res, arts, pena, trecho, segue = [], [], None, None, 0
        for s, r in por_pronome.get(nome, []):
            t = next((t for t in reversed(trechos) if t[0] <= s < t[1]), None)
            res.append(r)
            if t:
                a = _artigos(orig, norm, t[0], t[1])
                if a:
                    arts.append(a)
        for m in ocorr:
            t = next((t for t in reversed(trechos) if t[0] <= m.start() < t[1]), None)
            # nome que abre a oração, com o verbo logo depois: "Quanto a NOME,
            # DECLARO...", "No que concerne ao réu SÉRGIO, JULGO IMPROCEDENTE...",
            # "No que tange ao réu JOSÉ, desclassifico..."
            intro = RE_INTRO_NOME.search(norm, max(0, m.start() - 70), m.start())
            v_ant_frase = [s for s, _, _ in verbos if s <= m.start() and not _fim_frase(orig, s, m.start())]
            if intro or not v_ant_frase:
                # sem introdução ("quanto a"), só verbo de decisão em 1ª pessoa,
                # não um substantivo ("aceitou a suspensão condicional do processo")
                v_dep = next(((s, r) for s, _, r in verbos if m.end() <= s <= m.end() + 250
                              and not _fim_frase(orig, m.end(), s) and ";" not in norm[m.end():s]
                              and (intro or RE_VERBO_1P.match(norm, s))), None)
                if v_dep:
                    t = next((t2 for t2 in reversed(trechos) if t2[0] <= v_dep[0] < t2[1]), t)
                    r = v_dep[1]
                    res.append("suspensao_processo" if r == "desmembrado" and re.search(r"366|SUSPENS", norm[v_dep[0]:v_dep[0] + 300]) else r)
                    a = _artigos(orig, norm, t[0], t[1])
                    if a:
                        arts.append(a)
                    if trecho is None:
                        trecho = re.sub(r"\s+", " ", orig[t[0]:min(t[1], t[0] + 450)]).strip()
                    continue
            # o nome precisa estar na MESMA FRASE do verbo de decisão mais próximo
            # antes dele; em outra frase (ex.: dosimetria escrita depois do
            # dispositivo, "RÉU JUAN ... fixo a pena-base"), o resultado não vale
            v_ant = max((s for s, _, _ in verbos if s <= m.start()), default=None)
            # fim de frase: minúscula/algarismo/parêntese + ponto + palavra que começa
            # com maiúscula e segue em minúscula ("Mendes. Procedam-se"); não pega
            # "CONDENO: I – ... II – O réu" nem "art. 155"
            longe = t is not None and v_ant is not None and _fim_frase(orig, v_ant, m.start())
            # nome ANTES do verbo na mesma frase ("Quanto a NOME, DECLARO...")
            if t is None or longe:
                prox = next((t2 for t2 in trechos if 0 <= t2[0] - m.end() <= 120), None)
                t = prox or (None if longe else t)
            if t is None:
                continue
            r = t[2]
            if r == "extincao_punibilidade" and RE_EXTINGUE_PENA.search(norm, t[0], t[1]):
                r = "extincao_pena"
            if r == "desmembrado":
                r = "suspensao_processo" if re.search(r"366|SUSPENS", norm[t[0]:min(t[1], m.end() + 250)]) else "desmembrado"
            res.append(r)
            a = _artigos(orig, norm, t[0], t[1])
            if a:
                arts.append(a)
            if trecho is None:
                trecho = re.sub(r"\s+", " ", orig[t[0]:min(t[1], t[0] + 450)]).strip()
            if RE_PROSSEGUE.search(norm, max(ini, m.start() - 250), min(fim, m.end() + 250)):
                segue = 1
        # trechos "para todos" em que o nome não aparece
        if citado[nome] or ocorr:
            for t in trechos:
                vale = t[3] == "todos" or (t[3] == "um" and n_citados == 1)
                r = t[2]
                if r == "extincao_punibilidade" and RE_EXTINGUE_PENA.search(norm, t[0], t[1]):
                    r = "extincao_pena"
                if vale and r not in res:
                    res.append(r)
                    a = _artigos(orig, norm, t[0], t[1])
                    if a:
                        arts.append(a)
        # pena: segmento do réu = do nome até o nome de OUTRO réu. Usa a
        # primeira ocorrência cujo segmento tem pena; se nenhuma tem (nomes
        # em lista: "CONDENO A e B às penas de..."), a primeira pena depois
        # do nome, até o nome do réu seguinte que vier depois dessa pena.
        seg = None
        if "condenacao" in res:
            for m in ocorr:
                t = next((t for t in reversed(trechos) if t[0] <= m.start() < t[1] and t[2] == "condenacao"), None)
                if t is None:
                    continue
                b = prox_outro(nome, m.end(), t[1])
                if _anos_meses(norm, m.end(), b)[2] is not None:
                    pena = _pena(norm, m.end(), b)
                    seg = (m.end(), b)
                    break
            if pena is None:
                for m in ocorr:
                    t = next((t for t in reversed(trechos) if t[0] <= m.start() < t[1] and t[2] == "condenacao"), None)
                    if t is None:
                        continue
                    _, _, fp = _anos_meses(norm, m.end(), t[1])
                    if fp is None:
                        continue
                    b = prox_outro(nome, fp, t[1])
                    pena = _pena(norm, m.end(), b)
                    seg = (m.end(), b)
                    break
            if pena is None:
                # sem anos nem meses (ex.: só multa): regime e substituição do segmento
                for m in ocorr:
                    t = next((t for t in reversed(trechos) if t[0] <= m.start() < t[1] and t[2] == "condenacao"), None)
                    if t is not None:
                        pena = _pena(norm, m.end(), prox_outro(nome, m.end(), t[1]))
                        break
        anos, meses, dias, reg, subst, sursis = pena or (None,) * 6
        lista, tot_a, tot_m, tot_o = _pena_total(norm, *seg) if seg else (None,) * 4
        linha = {
            "nome": nome, "fonte_nome": "; ".join(sorted(fontes)),
            "achado_no_dispositivo": como_achou[nome] if ocorr else "não",
            "situacao_nome": ("decisão achada" if res else "citado na sentença, sem decisão achada" if (ocorr or citado[nome])
                              else "não citado na sentença"),
            "resultado_reu": "; ".join(dict.fromkeys(res)) or None,
            "artigos": " | ".join(dict.fromkeys(arts))[:400] or None,
            "pena_anos": anos, "pena_meses": meses, "pena_por_crime": lista, "pena_total_anos": tot_a,
            "pena_total_meses": tot_m, "pena_total_origem": tot_o, "dias_multa": dias, "regime": reg,
            "substituicao": subst if pena else None, "sursis": sursis if pena else None,
            "pena_detracao": None, "preso_sentenca": None, "trecho_prisao": None,
            "processo_segue": segue, "trecho": trecho,
        }
        if linha["situacao_nome"] == "não citado na sentença":
            nao_citados.append(nome)
        else:
            linha["_fontes"] = fontes
            linhas.append(linha)

    # nome que só veio do relatório e não tem decisão: fica só se for corréu
    # de alguém julgado na mesma lista; senão (vítima, testemunha) sai
    julgados_lista = any(l["resultado_reu"] and l["nome"] in lista_relatorio for l in linhas)
    for l in [l for l in linhas if not l["resultado_reu"] and l["_fontes"] <= {"relatorio"}]:
        if not (julgados_lista and len(lista_relatorio) >= 2):
            linhas.remove(l)
            nao_citados.append(l["nome"])
    # réu único sem nome no dispositivo ("DECLARO extinta a sua punibilidade",
    # "do autor dos fatos", "do(a) réu(é) acima nomeado(a)"; C011, C046, C066,
    # C197): recebe o(s) resultado(s) do dispositivo
    if len(linhas) == 1 and not linhas[0]["resultado_reu"] and trechos:
        rs = []
        for t in trechos:
            r = t[2]
            if r == "extincao_punibilidade" and RE_EXTINGUE_PENA.search(norm, t[0], t[1]):
                r = "extincao_pena"
            if r != "desmembrado":
                rs.append(r)
        if rs:
            linhas[0]["resultado_reu"] = "; ".join(dict.fromkeys(rs))
            linhas[0]["situacao_nome"] = "decisão achada (réu único, sem nome no dispositivo)"
            linhas[0]["trecho"] = re.sub(r"\s+", " ", orig[trechos[0][0]:min(trechos[0][1], trechos[0][0] + 450)]).strip()

    # ---- réu indicado pela posição: "move contra A e B, para CONDENAR o
    # primeiro ... e ABSOLVER o segundo" (P28). A ordem é a da 1ª menção de
    # cada réu no dispositivo; o resultado por posição substitui o do trecho.
    pos = [(_ORDEM[m.group(2)], r, s) for s, e, r in verbos for m in [RE_POSICAO.match(norm, e)] if m]
    ordem = sorted((ocorrencias[l["nome"]][0].start(), l["nome"]) for l in linhas if ocorrencias[l["nome"]])
    if pos and max(k for k, _, _ in pos) <= len(ordem):
        por_pos = {}
        for k, r, s in pos:
            por_pos.setdefault(ordem[k - 1][1], []).append(r)
        for l in linhas:
            if l["nome"] in por_pos:
                l["resultado_reu"] = "; ".join(dict.fromkeys(por_pos[l["nome"]]))
                l["situacao_nome"] = "decisão achada (réu indicado pela posição)"
                if "condenacao" not in l["resultado_reu"]:
                    for c in ("pena_anos", "pena_meses", "pena_por_crime", "pena_total_anos", "pena_total_meses",
                              "pena_total_origem", "dias_multa", "regime", "substituicao", "sursis"):
                        l[c] = None

    # ---- réu sem decisão no dispositivo, mas com decisão citada no texto, na
    # frase em que é nomeado ou na seguinte ("A e B, ocorrendo suas
    # respectivas absolvições", P31; "A ..., também denunciada. Entretanto,
    # com relação à mesma fez-se proposta de transação penal", P38). Vale também
    # uma palavra do nome que nenhum outro réu tem (o prenome).
    frases = _frases(norm, 0, len(norm))
    for l in [l for l in linhas if not l["resultado_reu"]]:
        outros = {p for o in linhas if o is not l for p in o["nome"].split()}
        # só os dois primeiros nomes (prenomes): sobrenome comum ("SILVA") pegaria vítima ou testemunha
        proprias = [p for p in l["nome"].split()[:2] if len(p) >= 4 and p not in outros]
        pats = [p for p in padroes[l["nome"]] if p] + [re.compile(r"\b" + re.escape(p) + r"\b") for p in proprias]
        for i, (a, b) in enumerate(frases):
            if not any(p.search(norm, a, b) for p in pats):
                continue
            b2 = frases[i + 1][1] if i + 1 < len(frases) else b
            achou = next((r for r, rx in RE_DECISAO_CITADA if rx.search(norm, a, b2)), None)
            if achou:
                l["resultado_reu"] = achou
                l["situacao_nome"] = "decisão citada no texto (fora do dispositivo ou anterior)"
                l["trecho"] = re.sub(r"\s+", " ", orig[a:b2]).strip()[:450]
                break

    for l in linhas:
        l.pop("_fontes")
        l["desfecho"], l["absolvicao_parcial"] = desfecho_principal(l["resultado_reu"])

    # ---- frases do dispositivo que valem para réus nomeados ou genéricos
    por_nome = {l["nome"]: l for l in linhas}
    pads = {n: padroes[n] for n in por_nome}
    condenados = [n for n, l in por_nome.items() if l["resultado_reu"] and "condenacao" in l["resultado_reu"]]
    anteriores = []
    for a, b in _frases(norm, ini, fim):
        preso, solto = RE_PRESO.search(norm, a, b), RE_SOLTO.search(norm, a, b)
        nomeados = [n for n, pats in pads.items() if any(p and p.search(norm, a, b) for p in pats)]
        if preso or solto:
            for n in _quem(norm, a, b, pads, por_nome, anteriores):
                if por_nome[n]["preso_sentenca"] != "preso":   # "preso" prevalece
                    por_nome[n]["preso_sentenca"] = "preso" if preso else "solto"
                    por_nome[n]["trecho_prisao"] = re.sub(r"\s+", " ", orig[a:b]).strip()[:300]
        # substituição decidida numa frase própria, sem repetir o nome
        # ("Em face do art. 44, SUBSTITUO a pena..."): vale para o único condenado
        if _subst(norm, a, b) and re.search(r"SUBSTITUO|SUBSTITUI-SE|FICA SUBSTITUIDA", norm[a:b]):
            quem = [n for n in _quem(norm, a, b, pads, condenados) if n in condenados] or (condenados if len(condenados) == 1 else [])
            for n in quem:
                if not por_nome[n]["substituicao"]:
                    por_nome[n]["substituicao"] = 1
        # regime e substituição decididos numa frase própria, sem nome
        # ("O cumprimento das penas dar-se-á no regime semiaberto"; "inadmissível
        # a substituição"): só preenchem o que ficou em branco nos condenados
        if not nomeados and condenados:
            alvo = condenados if (len(condenados) == 1 or not RE_GENERICO_SING.search(norm, a, b)) else []
            regs = [r for r, rx in RE_REGIMES if rx.search(norm, a, b)]
            if len(regs) == 1:
                for n in alvo:
                    if por_nome[n]["regime"] is None:
                        por_nome[n]["regime"] = regs[0]
            if RE_SUBST.search(norm, a, b):
                for n in alvo:
                    if por_nome[n]["substituicao"] is None:
                        por_nome[n]["substituicao"] = _subst(norm, a, b)
        if nomeados:
            anteriores = nomeados
    # ---- detração ("considerada a detração, resulta em 04 anos, 08 meses..."), em todo o texto
    for m in RE_DETRACAO.finditer(norm):
        anos, meses, fp = _anos_meses(norm, m.end(), min(fim, m.end() + 300))
        if fp is None or anos is None:
            continue
        a = max(0, norm.rfind(".", 0, m.start()))
        quem = _quem(norm, a, fp + 120, pads, por_nome) or (list(por_nome) if len(por_nome) == 1 else [])
        for n in quem:
            if por_nome[n]["pena_detracao"] is None and "condenacao" in (por_nome[n]["resultado_reu"] or ""):
                por_nome[n]["pena_detracao"] = f"{anos}a {meses or 0}m"

    # ---- juiz: juiz_sentenca = quem assinou, lido no texto; sem nome no texto,
    # o "Magistrado" da consulta de julgados (CJPG); sem ele, o juiz da página.
    # Mudança de 02/12/2026 (antes: texto, senão página). Nas 152.286 sentenças
    # com assinatura no texto, o CJPG concorda com ela em 93,7%; a página, em
    # 19,5% (a página mostra o juiz ATUAL da vara). Na conferência réu × processo,
    # o CJPG acertou os 4 casos sem nome no texto (P21, P32, P47, P50). Os três
    # ficam em variáveis próprias (juiz_texto, juiz_cjpg, juiz_pagina).
    jt = juiz_da_sentenca(orig, [l["nome"] for l in linhas] + nao_citados)
    jp = R.normalizar(juiz_pagina) if juiz_pagina else None
    jc = R.normalizar(juiz_cjpg) if isinstance(juiz_cjpg, str) and juiz_cjpg.strip() else None
    js, jo = (jt, "texto") if jt else (jc, "cjpg") if jc else (jp, "pagina") if jp else (None, None)
    for l in linhas:
        l["juiz_pagina"], l["juiz_texto"], l["juiz_cjpg"] = jp, jt, jc
        l["juiz_sentenca"], l["juiz_origem"] = js, jo
    info = {"n_trechos": len(trechos), "resultados_no_dispositivo": "; ".join(dict.fromkeys(t[2] for t in trechos)),
            "inicio_dispositivo": re.sub(r"\s+", " ", orig[ini:ini + 200]).strip(),
            "reus_nao_citados": nao_citados, "juiz_texto": jt, "juiz_pagina": jp, "juiz_cjpg": jc,
            "juiz_sentenca": js, "juiz_origem": jo, "nome_timeout": int(estourou)}
    return linhas, info
