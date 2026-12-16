# tjsp-criminal

Coleta de processos criminais de primeiro grau do Tribunal de Justiça de São Paulo (TJSP) a partir das consultas públicas do e-SAJ, sem login. O objetivo é montar uma base para estimar efeitos da prisão de pais e mães sobre os filhos, com um desenho de juiz sorteado como instrumento (Norris, Pecenco e Weaver, 2021).

Versão: ver `VERSION` e `CHANGELOG.md`.

## O que o robô faz

| Etapa | Arquivo | Fonte | O que guarda |
|---|---|---|---|
| 1 | `etapa1_cjpg.py` | CJPG (Consulta de Julgados de 1º Grau) | Cada sentença das classes de ação penal listadas em `config.CLASSES_CJPG` (as quatro do Procedimento Comum e, desde a 0.3.0, as nove ações penais do Processo Especial, entre elas a Lei Antitóxicos), dia a dia, com o filtro de varas do `config.py`. Guarda número do processo, código interno, **magistrado que assinou**, vara, foro e texto integral. |
| 2 | `etapa2_cpopg.py` | CPOPG (Consulta Processual de 1º Grau) | Para cada processo da etapa 1, guarda a página do processo: **tipo de distribuição (Livre, Prevenção...)**, juiz atual, partes com a marca **"Réu Preso"**, delegacia, audiências, histórico de classes e incidentes. Com `--com-movs` ou `--lista`, baixa também **todas as movimentações**. |
| 3 | `etapa3_ler.py` | banco local | Monta as tabelas de processos, partes, movimentações, **eventos com data** (flagrante, preventiva, alvará de soltura, mandado de prisão, denúncia, sentença, execução...) e decisões classificadas. |
| 4 | `etapa4_exportar.py` | tabelas da etapa 3 | Gera arquivos `.dta` para o Stata. A base de partida é `reus.dta`. |
| 4b | `etapa4b_reu_sentenca.py` | exportação da etapa 4 | **Piloto:** resultado por réu em cada sentença (`reu_sentenca.dta`): condenação, absolvição, extinção, pena, regime, substituição, preso na sentença e juiz. Conferido em 15 sentenças; falta conferência numa amostra aleatória. |
| 5 | `etapa5_reu_processo.py` | etapas 4 e 4b | **Piloto:** base **réu × processo** (`reu_processo.dta`), uma linha por réu em cada processo. Junta os réus da sentença e os da página (o mesmo réu vira uma linha só), com desfecho, pena e juiz da primeira sentença com resultado, resultado da última, vara, comarca, distribuição, `ano_distribuicao`, `ano_sentenca` e, em sentença de réu único, RG, filiação e nascimento lidos no texto. |

- `mapear_classes_cjpg.py` não baixa sentenças: conta, para cada classe do ramo PROCESSO CRIMINAL (e para as classes antigas do SAJ) e cada ano, o total que o CJPG anuncia. Grava `arvore_classes_cjpg.csv` e `mapa_classes_cjpg.csv`, que documentam quanto fica dentro e fora da coleta. Não rode junto com as etapas 1 e 2.
- `status.py` mostra quanto já foi coletado e estima o tempo que falta.
- `config.py` reúne tudo o que se ajusta: período, classes, varas, pausas, pastas.
- `regras.py` reúne as regras (expressões regulares) que transformam texto em eventos e resultados.

## Instalação

Requer Python 3.12.

```
python -m venv %USERPROFILE%\.venvs\tjsp
%USERPROFILE%\.venvs\tjsp\Scripts\pip install -r requirements.txt
```

O ambiente e o banco de trabalho devem ficar **fora** de pastas sincronizadas (Google Drive, OneDrive). A sincronização deixa tudo lento e pode corromper o banco SQLite.

## Como rodar

Um único comando: **`robo.bat`** (clique duas vezes). Ele chama `robo.py`, que faz, em ordem:

1. a conferência das janelas gravadas com zero antes da correção da contagem de 14/12/2026 (`conferir_zeros.py`; depois da primeira vez, leva segundos);
2. o mapa das classes do CJPG (`mapear_classes_cjpg.py`), só com as contagens que faltam;
3. a coleta (etapas 1 e 2) de `ANO_INICIO` a `ANO_FIM` (`config.py`), ano a ano. O que já foi baixado é pulado, e, se o TJSP derrubar a coleta, ele espera 15 min e repete (até 3 voltas);
4. a leitura e a exportação (etapas 3, 4, 4b e 5). Desde a 0.4.0 elas leem só o que é novo e guardam o resto em `cache_leitura.sqlite`; a primeira leitura, ou a primeira depois de mudar `regras.py` ou `reu_sentenca.py`, relê a base inteira. Rodam no máximo uma vez a cada 24 h durante a coleta e sempre no fim, se houve coleta nova.

Outros modos: `robo.bat ler` (só relê e exporta, sem acessar o TJSP) e `robo.bat status`. Anos e classes se mudam no `config.py`. Desde a 0.3.0, `robo.bat` substitui `coletar_ano.bat`, `rodar_anos.bat`, `rodar_robo.bat` e `ler_e_exportar.bat`.

As etapas também podem ser rodadas uma a uma, a partir desta pasta:

```
python -X utf8 etapa1_cjpg.py --inicio 2012-01-01 --fim 2012-12-31
python -X utf8 etapa2_cpopg.py --aleatorio
python -X utf8 etapa3_ler.py
python -X utf8 etapa4_exportar.py
python -X utf8 etapa4b_reu_sentenca.py
python -X utf8 etapa5_reu_processo.py
python -X utf8 status.py
```

Algumas opções:
- `TJSP_ROBO_TRABALHO`: variável de ambiente que define a pasta do banco. O padrão é `~/TJSP_ROBO`.
- `TJSP_ROBO_EXPORTACAO`: variável de ambiente que define a pasta dos `.dta`.
- `etapa2_cpopg.py --lista processos.txt`: baixa as movimentações só dos processos listados, um número CNJ ou código por linha.
- `etapa2_cpopg.py --refazer-sem-acesso`: baixa de novo os processos marcados `sem_acesso`, por exemplo os de um dia com bloqueio do TJSP (`status.py` mostra os dias com mais `sem_acesso`).

As etapas 1 e 2 podem ser interrompidas a qualquer momento e recomeçam de onde pararam. As etapas 3 e 4 não acessam a internet. Elas podem ser refeitas, por exemplo, depois de mudar uma regra em `regras.py`: a mudança invalida o cache da leitura, e tudo é lido de novo. Para forçar a releitura, apague `cache_leitura.sqlite`.

## Cuidados com o servidor

- O robô faz uma requisição por vez, com pausa de 1,5 a 2,5 s entre elas.
- Se o servidor falha, ele espera cada vez mais (30 s, 60 s, 120 s...) e para depois de 6 falhas seguidas.
- Para rodar só à noite, use `JANELA_HORARIO = (19, 7)` em `config.py`.

## O que os testes mostraram (18/11/2026)

1. **Movimentações sob demanda.** O e-SAJ deixou de mandar as movimentações junto com a página do processo. Elas carregam por `carregarMovimentacoesAjax.do`, em páginas de 5, com um cursor criptografado: não há como pular páginas nem pedir páginas maiores. Um processo criminal exigiu 42 requisições em média, de 100 a 400 movimentações. Por isso a fase 1 não baixa as movimentações.
2. **Zeros falsos no CJPG.** Quando sobrecarregado, o CJPG às vezes responde "nenhum resultado". A etapa 1 confere o total anunciado e repete a consulta.
3. **Ordem instável.** A ordem dos resultados no CJPG muda entre páginas, então uma decisão pode se repetir e outra faltar. A etapa 1 faz até duas passadas.
4. **Sessão perdida.** Depois de vários erros 500, o servidor esquece a busca. A etapa 1 refaz a consulta quando uma página vem vazia.
5. **Nem toda linha do CJPG é sentença.** No piloto, 28% das linhas vieram sem texto. As que abrimos eram certidões de trânsito em julgado. Elas recebem `resultado = "sem_texto"`. O PDF pode ser aberto com `doc_ref`:
   - `cjpg/obterArquivo.do?cdProcesso=..&cdForo=..&cdDocumento=..` leva à pasta digital;
   - o campo `parametros` da pasta digital vai em `pastadigital/getPDF.do?`.
6. **Réu oculto.** Em processos extintos, a página omite o réu e mostra só os advogados (`reu_oculto = 1`). O nome continua no texto da sentença.

## Créditos

O robô usa duas funções do pacote [juscraper](https://github.com/jtrecenti/juscraper) (Julio Trecenti, licença MIT), na versão 0.5.0, fixada em `requirements.txt`, para ler as páginas de resultado do CJPG:

- `_extrair_dados_processo` (em `etapa1_cjpg.py`): lê cada bloco da lista de resultados do CJPG e devolve os dados da sentença (número do processo, classe, assunto, magistrado, comarca, foro, vara, data de disponibilização e texto).
- `cjpg_n_results` (em `base.py`): lê o total de sentenças que o CJPG anuncia para a busca. O robô apaga o texto das sentenças antes de chamar a função, porque ela confundia expressões como "não foram encontrados" no texto de uma sentença com uma busca vazia (ver CHANGELOG, versão 0.3.1).

O restante da coleta (janelas por dia e classe, conferência de completude, retomada, páginas do processo e movimentações) e toda a leitura das sentenças (réus, desfecho de cada réu, pena, regime e juiz que assinou) foram escritos para este repositório.

Os pacotes juscraper (Python) e [tjsp](https://github.com/jjesusfilho/tjsp) (R, José de Jesus Filho) também foram usados na validação cruzada da coleta, descrita a seguir.

## Validação

A coleta usa um único instrumento: este robô. Dois pacotes de referência servem para validar amostras, em `validacao/`:

| Pacote | Versão testada | Situação em 18/11/2026 |
|---|---|---|
| `juscraper`, Python (J. Trecenti) | PyPI 0.5.0 e GitHub `871d141` | A versão do PyPI volta sem movimentações. A do GitHub já traz as movimentações sob demanda e coincidiu com o robô: 119 de 119 num processo; 69 de 69 sentenças num dia de 2012. O robô usa funções de leitura do CJPG do `juscraper`. |
| `tjsp`, R (J. de Jesus Filho) | GitHub `4053743` (2.6.1.9005) | **CJPG:** coincidiu, 69 de 69, mas quebra com filtro de muitas varas. **CPOPG:** cai na tela de login por causa de `&gateway=true`; com um contorno, coincidiu com o robô (119, 123 e 139 movimentações). **Classificação:** `tjsp_classificar_sentenca` concorda com o robô em 52 de 68 sentenças; nas divergências lidas, marcou extinções da punibilidade como "procedente". |

A validação manual de uma amostra aleatória de sentenças completa a conferência.

**Teste com login no e-SAJ** (`validacao/teste_login_esaj.R`, 18/11/2026). O teste usou CPF, senha e código por e-mail de uma usuária comum, que não é parte nem advogada no processo.
- A página do processo pelo número (`tjsp_baixar_cpopg`) passa a funcionar e coincide com o robô: mesmos dados e partes, 119 movimentações.
- A **pasta digital continua fechada**. O botão "Pasta digital" aponta para `#liberarAutoPorSenha`, com ou sem login, e `abrirPastaDigital.do` responde "Não foi possível validar o seu acesso a esse recurso".
- A pasta exige a senha do processo, entregue só às partes e aos advogados. Por isso a denúncia (`tjsp_baixar_inicial`) e os demais documentos dos autos não estão disponíveis para a pesquisa. O texto da sentença (CJPG) e as movimentações são públicos.

## Limitações

- Só entram processos com sentença publicada no CJPG. Processos suspensos, em andamento ou arquivados sem decisão ficam de fora.
- O juiz da página do processo é o juiz atual da vara. Quem assinou a sentença está em `magistrado` (CJPG).
- Os eventos das movimentações valem para o processo, não para cada réu. A variável `n_reus` permite separar os processos com mais de um réu.
- Processos em segredo de justiça ficam com `status = sem_acesso`. Uma página de bloqueio do TJSP tem a mesma cara; por isso, 20 processos seguidos assim voltam para a fila e param o robô.

## Dados pessoais

As bases geradas contêm nomes de pessoas. São dados públicos, mas pessoais (LGPD). **Nenhum dado coletado é versionado neste repositório** (ver `.gitignore`).
