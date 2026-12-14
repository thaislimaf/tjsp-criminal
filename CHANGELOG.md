# Histórico de versões

## 0.3.1 — 14/12/2026

- **Correção da contagem do CJPG.** O `cjpg_n_results` do juscraper decide que a busca veio vazia quando acha "nenhum resultado", "não foram encontrados" ou "sem resultados" em qualquer lugar da página, inclusive no texto das sentenças exibidas. Uma sentença com "os réus não foram encontrados juntos" fazia a janela inteira valer 0 e ser gravada como concluída, sem baixar nada. Exemplos: Ação Penal Ordinária em 26/03/2014 (0 no robô, 216 no site) e no ano de 2021 (0 no robô, 100.048 no site). Nova função `base.n_resultados`, que apaga o texto das sentenças antes de ler o total, usada pela etapa 1 e pelo mapa das classes.
- Novo `conferir_zeros.py`, rodado pelo `robo.bat` antes do mapa: para cada classe × mês com janela gravada com zero antes da correção, compara o total do mês no CJPG com a soma das janelas e devolve a "incompleta" as janelas com zero dos meses em que falta sentença (a etapa 1 as refaz). Apaga também os totais zero do mapa das classes contados antes da correção, que são contados de novo. Nova tabela `cjpg_zero_mes`.

## 0.3.0 — 11/12/2026

- **Classes coletadas.** `config.CLASSES_CJPG` passa de 4 para 13 classes. Entram as ações penais do ramo "Processo Especial": Lei Antitóxicos, Abuso de Autoridade, Crimes Ambientais, Propriedade Industrial, Propriedade Intelectual, Imprensa, Responsabilidade dos Funcionários Públicos, Calúnia/Injúria/Difamação (juiz singular) e Propriedade Imaterial. Motivo: pela tabela de classes e assuntos do TJSP (competência criminal, 2012 e 2022), o tráfico de drogas só pode ser cadastrado, entre as ações penais, na classe Lei Antitóxicos; na coleta de 2012–2015 com as quatro classes antigas, só 7,1% das sentenças tinham assunto de drogas. IDs conferidos na árvore de classes do CJPG em 11/12/2026, com o código CNJ de cada um no comentário.
- A etapa 1 já pula as janelas concluídas, então rodá-la de novo para 2012–2015 baixa só as classes novas.
- **Um único comando, `robo.bat`** (chama `robo.py`), no lugar de `coletar_ano.bat`, `rodar_anos.bat`, `rodar_robo.bat` e `ler_e_exportar.bat`. Faz o mapa das classes, a coleta de `config.ANO_INICIO` a `config.ANO_FIM` (pulando o que já foi baixado) e a leitura/exportação no máximo uma vez a cada 24 h e sempre no fim. A última leitura fica marcada em `ultima_leitura.txt`, na pasta de trabalho, com o tamanho da base que ela cobriu. Modos `ler` e `status`.
- Novo `mapear_classes_cjpg.py`: conta, sem baixar, o total anunciado pelo CJPG por classe e ano em todo o ramo PROCESSO CRIMINAL e nas classes antigas do SAJ (`config.CLASSES_SO_CONTAR`). Nova tabela `cjpg_contagem` no banco.

## 0.2.0 — 09/12/2026

- Base réu × processo (etapa 5), conferida em 50 processos sorteados (74 réus): réus achados 74/74, desfecho 68/68, juiz que assinou 49/50 (o caso restante não tem o nome do juiz na sentença).
- `desfecho`: desfecho principal do réu quando a sentença tem mais de um resultado para ele (condenado por um crime e absolvido por outro = condenação) e `absolvicao_parcial` = 1 nesses casos.
- Novas categorias de resultado: rejeição da denúncia (art. 395 do CPP) e transação penal.
- Réu indicado pela posição no dispositivo ("CONDENAR o primeiro ... ABSOLVER o segundo").
- Decisão citada no texto, fora do dispositivo ou de decisão anterior ("ocorrendo suas respectivas absolvições"), vale só para réu sem decisão no dispositivo e é marcada em `situacao_nome`.
- Juiz que assinou (`juiz_sentenca`): o lido no texto; sem nome no texto, o "Magistrado" da consulta de julgados (CJPG); sem ele, o juiz da página do processo. O juiz da página é o atual da vara e só concordou com a assinatura em 19,5% das sentenças; o do CJPG, em 93,7%. As três fontes ficam em `juiz_texto`, `juiz_cjpg` e `juiz_pagina`, e a usada em `juiz_origem`.
- `rodar_anos.bat` roda também as etapas 4b e 5 a cada ano; novo `ler_e_exportar.bat` só relê e exporta, sem acessar o TJSP.
- Comentários do código sem nomes de pessoas (exemplos com letras: "A B FILHO").

- Etapa 5 (`etapa5_reu_processo.py`, 02/12/2026): nova base `reu_processo.dta`, uma linha por réu em cada processo. Junta os réus da sentença (etapa 4b) e os da página (o mesmo réu vira uma linha só: nome igual ou uma letra por palavra; vale a grafia da página), com desfecho, pena e juiz da primeira sentença com resultado, resultado da última, vara, comarca, distribuição e, em sentença de réu único, RG, filiação e nascimento do texto. Marcada `piloto = 1`.
- Anos: `ano_distribuicao` e `ano_sentenca` em processos.dta e reu_processo.dta; `ano_janela` (ano da coleta no CJPG) em decisoes.dta e reu_processo.dta.
- Teste do réu oculto LOGADO (02/12/2026, `validacao/teste_login_reu_oculto.R`): 0 de 16 processos mostram o réu, com ou sem `gateway=true`. O login não revela o réu oculto; nos extintos o nome só está na sentença.

- Etapa 4b (`etapa4b_reu_sentenca.py`, 01/12/2026): grava `reu_sentenca.dta`, uma linha por réu citado em cada sentença, com o resultado do piloto `reu_sentenca.py` (marcado `piloto = 1`) e se o nome bate com o réu da página (`bate_pagina`: igual ou uma letra por palavra). Teste com 500 sentenças: 0 erros, 96% com algum réu achado.

- Nome do réu extraído do texto da sentença (`regras.nomes_reu_texto`): cabeçalho ("Réu:", "Indiciado:", "Sentenciado:"...), 1º parágrafo ("NOME, qualificado nos autos...") e trechos como "extinta a punibilidade de". Nova tabela `nomes_reus.dta` (processo × nome, com a fonte). Em jan–set/2012, processos com nome de réu passaram de 39% para 92%; onde o CPOPG mostra o réu, 91,5% batem.
- `reu_oculto` passa a valer para todo processo sem linha de réu (antes só pegava o formato com defesa solta; faltavam 5.085 com só o Autor). Nova variável `reu_oculto_formato`.
- `reus.dta`: a defensoria do réu passa a se chamar `defensoria_reu` (antes `defensoria_x`/`defensoria_y`).
- Nomes do texto: `confianca` (alta = CPOPG ou cabeçalho da sentença; baixa = só o 1º parágrafo) e `tem_nome_reu_alta` em processos.dta. Fontes "verbo" e "punibilidade" deixam de ser exportadas (63-81% eram outra pessoa). Corrigidos cortes de nome (acento separado da letra; "JORGE" lido como "JO" + "RG"); títulos (Dr., Dra., Promotor) descartados.
- Teste: juscraper e tjsp (R), sem login, também não mostram o réu oculto (0 de 16). Script `validacao/teste_login_reu_oculto.R` repete o teste logado.
- Etapa 1: página do CJPG com erro 500 fixo (ex.: 28/09/2012, classe 8657, pág. 12) não para mais o robô. Ele desiste da página depois de 3 tentativas, busca a janela em ordem crescente e segue; a janela fica `ok_quase` se atingir 97%.

- Teste com login no e-SAJ: a página do processo funciona com login, mas a pasta digital (denúncia e documentos) exige a senha do processo, entregue só às partes. Resultado registrado no README.

## 0.1.0 — 18/11/2026

Primeira versão, testada num piloto (04/09/2023, ação penal ordinária, estado inteiro) e usada na coleta de 2012 do Foro Central Criminal Barra Funda.

- **Etapa 1 (CJPG).**
  - Usa sessão própria e confere o total anunciado pelo site.
  - Confirma resultados zero com uma segunda consulta.
  - Refaz a busca quando o servidor perde a sessão.
  - Faz até 2 passadas por janela e aceita a janela com 97% das decisões distintas.
  - Filtra por vara (`varas_barra_funda.txt`).
  - Guarda `doc_ref`, o identificador do documento que abre o PDF.
- **Etapa 2 (CPOPG).**
  - Baixa a página do processo pelo código interno, sem login.
  - Baixa as movimentações sob demanda (`carregarMovimentacoesAjax.do`, páginas de 5 com cursor) com `--com-movs` ou `--lista`.
- **Etapa 3.** Aplica as regras de eventos (prisão, soltura, andamento, sentença) e de classificação da sentença:
  - o dispositivo é localizado pela última fórmula de fechamento;
  - "extinção da pena" fica separada de "extinção da punibilidade";
  - processos extintos ganham a marca de réu oculto.
- **Etapa 4.** Exporta para Stata (`.dta`, versão 118).
