# Registro das revisões

Uma linha por revisão. O sinal de confiança é a queda dos **erros graves** e dos que **escaparam**, não o total de achados.

- **Erro grave:** número errado sem aviso, dado perdido ou decisão errada de manutenção.
- **Erro comum:** contraria uma regra registrada, mas aparece para o usuário ou tem contorno.
- **Escapou:** já existia, e uma revisão anterior cobria a área.
- **De correção:** foi criado por uma correção anterior.

| Data | Versão | Áreas cobertas | Graves | Comuns | Escaparam | De correção | Veredito |
|---|---|---|---:|---:|---:|---:|---|
| 2026-12-21 | `3e664e1` | Limpeza, indicadores, preventivas, programação, classificador | 11 erros, sem classificação na época | — | — | — | Não serve para dados reais; todos os 11 corrigidos até `c79fdcc` |
| 2026-12-30 | `c79fdcc` | Entrada e limpeza, indicadores, preventivas, programação, classificador, relatórios, execução agendada (sem o Windows), README | 9 | 10 | 17 | 1 | Reprovado para dados reais; os números dos dados de exemplo conferem |
| 2026-12-30 | `ed9c16b` (PR 2) | Só o que o PR 2 mudou e o que depende disso: conferência de entrada, indicadores, preventivas, Resumo e travas (sem o Windows) | 3 | 4 | 3 | 4 | Reprovado: os 9 erros graves de `c79fdcc` estão resolvidos, mas falta conferir contradições de status, tipo e datas (critério 3) |
| 2026-12-30 | `f692968` (PR 3) | Só o histórico de manutenções e o que depende dele: ficha, linha do tempo, causas, custo, Excel, travas e README (sem o Excel do Windows) | 0 | 0 | 0 | 0 | Aprovado com ressalvas: os 6 critérios passam; faltam confirmar 2 regras propostas, e os bloqueios para dados reais também valem para o histórico |
| 2026-12-30 | `6c9f5f3` (PR 4) | Só o que o PR 4 mudou e o que depende disso: avisos de dados contraditórios, datas, exportação curta, horas previstas, trava de 5%, Resumo, "Para decidir", preventivas e README (sem o Windows) | 0 | 2 | 2 | 0 | Aprovado com ressalvas: os 8 critérios e os 3 ajustes passam nos casos previstos. Comuns: ano de abertura anterior a 1678 derruba a rotina sem dizer a OS; só a data de fim sem hora gera aviso falso sobre o MTTR. Continuam sem aviso: datas sem hora em planta 24 h e backlog menor quando a exportação cobre os planos, mas não as OS em aberto antigas |
| 2026-12-30 | `0d2806c` (PR 5) | Só o que o PR 5 mudou e o que depende disso: planta 24 h, escala, domingo, duplas, turno da noite, base fictícia regerada, avisos de MTTR, datas sem hora e backlog, Excel e README (sem o Windows) | 0 | 4 | 2 | 0 | Aprovado com ressalvas: os critérios passam com a equipe de 10 técnicos, e o código novo repete 65 OS, 299,0 h e valor 350 com a base antiga. Comuns: com 20 técnicos (base multiplicada por 2) a otimização não terminou em 4 minutos, sem alerta (na `main`, 27 s; com 30 técnicos, a `main` também passou de 1 minuto); datas sem hora em planta 24 h avisam só ao lado do MTBF, mas o MTTR também muda; dupla sem turno em comum no dia prometido aparece como "dia já cheio" com o dia vazio; preventiva nova que vence no domingo fica no domingo no CSV, mas a programação pode adiantá-la sem aviso. Escaparam: o tempo da otimização (agravado no PR) e a data da preventiva nova |
| 2026-12-30 | `fe1fb18` (PR 5, correções) | Só as correções dos 4 erros comuns de `0d2806c` e o que depende delas: tempo da otimização, avisos de datas sem hora, motivos em "Para decidir", preventiva nova, CSV e README (sem o Windows) | 0 | 3 | 0 | 3 | Aprovado com ressalvas: os 4 casos originais estão resolvidos, a referência se mantém (64 OS, 262,5 h, valor 330, 46 de 46) e o valor é igual ao do cálculo antigo em 254 casos sorteados. Comuns: em 1 de 10 casos sorteados com 40 técnicos o otimizador devolveu resposta inválida como "ótima", o código a aceitou e a rotina parou com "não coube na semana", sem gravar (nenhum caso com 10 ou 20); preventiva nova que começa no dia do vencimento e termina depois não gera aviso; o README ainda diz que as eletricistas do dia têm mais de 90% das horas tomadas (são 82% e 78%) |
| 2026-12-30 | `0c72e6f` (PR 6) | Só o que o PR 6 mudou e o que depende disso: coluna, prioridade e vencimento das inspeções legais (NRs), "Para decidir", relatório, conferência do otimizador, aviso de preventiva que termina depois do vencimento e README (sem o Windows) | 0 | 4 | 1 | 0 | Aprovado com ressalvas: a referência se mantém e os 3 erros comuns do PR 5 estão resolvidos. Comuns: marcar uma inspeção já prometida pode tirar da semana uma P1 ou outra prometida; quando a reserva de dias é abandonada (tempo esgotado ou P1 em dupla que não cabe sem escala), a inspeção pode passar do vencimento havendo vaga, com motivo falso; falta "(NRs)" numa nota do relatório; especialidade de folga a semana toda aparece como "maior que a semana de um técnico" (escapou) |
| 2026-12-31 | `73818cb` (PR 6, correções) | Só as correções dos 4 erros comuns de `0c72e6f`, a prioridade de 21 dias, a planta fictícia com 5 inspeções marcadas e o que depende disso (sem o Windows) | 0 | 0 | 0 | 0 | Aprovado: os 4 casos originais estão resolvidos, 74 casos sorteados com 10, 20 e 40 técnicos não mostraram erro, e a referência se mantém com e sem inspeção marcada. A confirmar: inspeção que vence em até 21 dias, mas sem OS aberta, só aparece na aba do relatório. Suspeita: se o tempo do otimizador acabar antes de incluir uma P1 que caberia, a inspeção pode ficar com a vaga (só em simulação) |
| 2026-12-31 | `b69b025` (PR 7) | Só o que o PR 7 mudou e o que depende disso: OS aguardando peça e inspeções (NRs) sem OS em "Para decidir", retirada de repetições, Resumo, README e os 2 Excel de exemplo (sem o Windows) | 0 | 1 | 1 | 0 | Aprovado com ressalvas: os 7 critérios passam, a referência se mantém (64 OS, 262,5 h, valor 330, 46 de 46) e 30 bases sorteadas não mostraram diferença na lista nem na programação. Comum (escapou): OS comum P3 ou P4 que não coube na semana some de "Para decidir" se tiver o mesmo número de uma inspeção (NRs) que está no topo; a aba Qualidade acusa o número repetido |
| 2026-12-31 | `0c872af` (PR 7, correções) | Só o que mudou desde `b69b025` e o que depende disso: inspeções (NRs) vencidas em assunto próprio, correção do número repetido, README e o Excel de exemplo da programação (sem o Windows) | 0 | 0 | 0 | 0 | Aprovado: o caso original está resolvido, e nenhuma de 14 OS com número repetido some da lista (antes, 13); 56 combinações de vencimento e situação da OS sem inspeção perdida ou em dois tópicos de inspeção; 563 testes e a referência se mantém |
| 2026-12-31 | `f21cc2c` (passo 5, ensaio no Windows) | Instalação pelo README, testes, rotina, Excel, tarefa agendada, arquivo faltando, vazio ou aberto no Excel | 0 | 4 | 4 | 0 | Aprovado com ressalvas (provisório: faltam os critérios 3 e 6, do John): 563 testes e a referência se mantém no Windows, e a tarefa agendada rodou sozinha. Comuns: o comando de agendar do README falha no PowerShell; os comandos do README sem `--foto` param com os dados de exemplo; a mensagem de arquivo faltando não diz o que fazer; arquivo de OS vazio dá mensagem em inglês, sem o nome do arquivo |
| 2026-12-31 | `f4d965e` (PR 8) | No Windows, só as correções dos 4 erros comuns do ensaio e o que depende delas: comandos do README, tarefa agendada, mensagens de arquivo faltando ou vazio | 0 | 1 | 1 | 0 | Aprovado com ressalvas: os 4 erros estão corrigidos, sem erro novo; 582 testes e a mesma referência. Comum (escapou): fechar a janela da tarefa agendada antes do fim mata a rotina sem gerar os arquivos, sem linha no registro e sem o alerta. Não conferido: com o comando novo, a tarefa agendada parou em "Exportação velha?", como esperado com os dados de exemplo, e não chegou a gerar os arquivos |
| 2027-01-01 | `991445f` (PR 9) | Só o que o PR 9 mudou e o que depende disso, no Windows: alerta desde o começo, execução interrompida, duas ao mesmo tempo, erros sem tela e tarefa agendada com `pythonw.exe` | 0 | 0 | 0 | 0 | Aprovado: a execução seguinte avisa que a anterior não terminou, a tarefa do README roda sozinha sem abrir janela, 594 testes passam e a referência se mantém (64 OS, 262,5 h, valor 330, 46 de 46, 74 itens). Limitações: morta antes de criar o alerta (cerca de 1 s, mais com o disco ocupado), a rotina não deixa rastro; com duas ao mesmo tempo, a primeira que termina apaga o alerta da outra |
| 2027-01-01 | `a83e3be` (PR 10) | Só o que o PR 10 mudou e o que depende disso: visual das três planilhas, avisos no topo, gráficos, textos curtos de "Para decidir", letra normal e junção com o PR 9 (sem o Excel e sem o Windows) | 0 | 5 | 0 | 0 | Aprovado com ressalvas: os valores são iguais aos das planilhas antigas na base de exemplo e em 12 bases modificadas, e a referência se mantém (609 testes; 621 com o PR 9). Comuns: o gráfico da aba Equipamentos do histórico passa de 1.366 px; o vencimento da preventiva aparece sem o ano; "O que fazer" é fixo por assunto e pode contradizer a situação; a letra normal muda siglas e TAG com espaço (CLP, NR 13, B 101); a Situação corta o ano do número da OS (15376/2026). Falta o John responder ao critério 8 |
| 2027-01-01 | `154997c` (PR 10, correções) | Só as correções dos 5 erros comuns de `a83e3be` e o que depende delas: gráficos, datas, "O que fazer", letra normal, número da OS, Excel de exemplo, README e CLAUDE.md (sem o Excel e sem o Windows) | 0 | 1 | 0 | 1 | Aprovado com ressalvas: os 5 casos originais estão resolvidos, 647 testes passam e a referência se mantém (64 OS, 262,5 h, valor 330, 46 de 46, 74 itens). Comum: na letra normal, palavras curtas fora da lista ficam em maiúsculas (LUZ, MÃO, VÃO) e siglas compridas com vogal fora da lista viram minúsculas (PTFE, AISI, AVCB); só na aparência, e não ocorre na base de exemplo. A decidir: com exportação curta, o CSV de preventivas inclui as que o Excel manda conferir. Falta o John responder ao critério 8 |
| 2027-01-01 | `6601ecf` (PR 10, planilhas por decisão) | Só o que mudou desde `154997c` e o que depende disso: textos e recomendações, vaga para inspeção, melhor ou pior, defeitos repetidos, escolha do técnico, horas da equipe, README, CLAUDE.md e Excel de exemplo (sem o Excel e sem o Windows) | 1 | 7 | 1 | 0 | Reprovado: "Onde agir primeiro" conta OS cancelada e em aberto como conserto e recomenda com base nisso (na base de exemplo, só 8 dos 18 defeitos têm 3 consertos feitos). O resto se mantém: 685 testes, 64 OS, 262,5 h, valor 330, 46 de 46, 74 itens, valores iguais aos das amostras e horas por técnico certas em 4 bases. Comuns: recomendações opostas para a mesma inspeção legal (NRs), inspeção legal sem OS não identificada na aba Decidir, empate de ação, máquina parada sem aviso, frases falsas no Resumo, horas da vaga e um plural |
| 2027-01-01 | `6601ecf` (PR 10) | Windows e Excel 16: testes, rotina, abertura, fórmulas, listas, links, botões, altura das linhas e tamanho de tela | 0 | 1 | 0 | 0 | Aprovado com ressalvas |
| 2027-01-01 | `35b35e1` (PR 10, correções) | Só o que mudou desde `6601ecf` e o que depende disso: defeitos repetidos, os 7 erros comuns, altura das linhas, README, CLAUDE.md e Excel de exemplo (sem o Excel e sem o Windows) | 0 | 3 | 3 | 0 | Aprovado com ressalvas: o erro grave e os 7 comuns estão corrigidos; 15 defeitos e 71 itens conferidos por fora do código; 734 testes e a mesma referência (64 OS, 262,5 h, valor 330, 46 de 46). Comuns, todos anteriores às correções: disponibilidade "melhor" quando falta a duração das paradas, "outra data" recomendada para inspeção legal (NRs) a vencer sem mecânico, e "1 decisões" na tela |
| 2027-01-01 | `35b35e1` (PR 10) | Windows e Excel 16, só o que mudou: testes, rotina, textos cortados, defeitos repetidos, listas, técnico e links | 0 | 1 | 0 | 0 | Aprovado com ressalvas: 1 teste falha no Windows |
| 2027-01-01 | `d291b9f` (PR 10) | Windows, só o que mudou: diff (só testes e registro), suíte completa e rotina | 0 | 0 | 0 | 0 | Aprovado |
| 2027-01-01 | `8d498ac` (PR 10) | Windows e Excel 16, só o que mudou: diff, planilhas comparadas célula a célula, suíte completa, rotina, textos cortados, decisão 8 e frases dos 15 defeitos | 0 | 1 | 1 | 0 | Aprovado com ressalvas: 2 dos 15 defeitos recomendam repetir uma troca que já falhou |
| 2027-01-02 | `e16828b` (PR 10) | Só o que mudou desde `8d498ac` e o que depende disso: recomendação dos defeitos repetidos, planilhas comparadas célula a célula, suíte completa, rotina, CLAUDE.md e Excel de exemplo (sem o Excel e sem o Windows) | 0 | 1 | 0 | 0 | Aprovado com ressalvas: os 15 defeitos conferem por fora do código e nenhum recomenda repetir uma troca que falhou; 757 testes e a mesma referência. Comum: se a OS descreve dois serviços ("trocada, testado e liberado"), a troca não é vista e pode ser recomendada de novo; não ocorre na base de exemplo |
| 2027-01-02 | `e16828b` (PR 10) | Windows e Excel 16, só o que mudou: diff, planilhas comparadas célula a célula, suíte completa, rotina, textos e listas de "Onde agir primeiro" | 0 | 0 | 0 | 0 | Aprovado |

As revisões das paradas 1 e 2 (21/12/2026) não têm linha própria: o que elas decidiram está na seção 12 do `CLAUDE.md`, mas a contagem de erros não foi registrada.

## Bloqueios em aberto

Situação em 31/12/2026, com o passo 3 (inspeções legais, NRs) na `main`. Os quatro primeiros casos passaram pela verificação independente do passo 1 (PR 4), e os dois últimos, pela do passo 2 (PR 5). A rotina avisa, mas não corrige o dado: o número continua errado até a correção na origem.

| Caso | Situação | O que falta |
|---|---|---|
| OS cancelada com serviço feito | Resolvido com aviso | — |
| Tipo que contradiz o código do plano | Resolvido com aviso | — |
| Data de abertura ou programada impossível | Resolvido com aviso | — |
| OS em aberto sem horas previstas | Resolvido com aviso | — |
| Datas sem hora | Com aviso também em planta 24 h, verificado | O número continua errado: com a base antiga em planta 24 h, o MTBF da RT-401 vai de 968,3 h para 1.025,3 h (18 para 17 falhas), agora com aviso ao lado do MTBF, do MTTR e da disponibilidade. Uma única falha às 00:00, sem outro sinal, não é avisada |
| Exportação só dos últimos meses | Com aviso também no backlog, verificado | Com 200 dias de exportação, o backlog cai de 2,06 para 1,73 semana, agora com aviso ao lado. O aviso é um indício: exportação de mais de 1 ano com a fila bem mais nova que o corte não avisa. Limites (350 dias e 80%) confirmados pelo John em 30/12/2026 |

**Os 4 erros comuns da revisão do PR 5, corrigidos no próprio PR e verificados em 30/12/2026:**

- Equipe maior travava a otimização: agora termina em até cerca de 1 minuto, com aviso quando não prova que a solução é a melhor (tempos em `docs/planta-24h.md`).
- Datas sem hora em planta 24 h: o aviso também aparece no MTTR e na disponibilidade.
- "Dia já cheio" num dia vazio: a aba "Para decidir" mostra o motivo verdadeiro.
- Preventiva nova que mudava de dia em silêncio: há aviso com o motivo, e o CSV usa a data da programação.

**Os 4 erros comuns da verificação do PR 6, corrigidos no próprio PR e verificados em 31/12/2026:**

- Marcar uma inspeção já prometida mudava a ordem das prometidas. Agora a marca não muda nada entre as OS prometidas.
- Inspeção depois do vencimento havendo vaga: quando o tempo do otimizador acaba, as inspeções que faltam são encaixadas uma a uma, no prazo; sem escala, as emergências são escolhidas primeiro e as inspeções ocupam o que sobra. Se ainda assim uma OS comum estiver na vaga, o motivo diz isso.
- "(NRs)" acrescentado na nota do relatório, com um teste que procura o nome incompleto nas abas e no terminal.
- Especialidade de folga a semana toda: o motivo agora é "ninguém da especialidade trabalha nesta semana (folga ou férias)", também para as OS comuns.

**Os 3 erros comuns das correções do PR 5, corrigidos no passo 3 e verificados em 30/12/2026:**

- Preventiva nova que começa no dia do vencimento e termina depois não gerava aviso. Agora o aviso olha também o último dia de trabalho.
- Com 40 técnicos, 1 de 10 casos sorteados parou com "não coube na semana", sem gravar nada (nenhum com 10 ou 20): o otimizador devolveu uma resposta inválida como "ótima", e o código a aceitou. Agora toda resposta é conferida; a inválida é refeita e, se vier errada de novo, fica a solução anterior. **A parada original não foi reproduzida**: 80 casos novos com o código antigo não pararam. A correção foi provada com um otimizador simulado que devolve resposta inválida.
- O README dizia que as eletricistas do dia tinham mais de 90% das horas tomadas; são 82% e 78%. Corrigido.

Os dois "achados do passo 1", no fim desta página, também continuam sem aviso.

**Corrigidos antes do uso com dados reais, em 02/01/2027 (falta a verificação independente):**

- Base sem nenhuma corretiva derrubava a rotina: agora gera as planilhas, avisa e mostra "Sem dados".
- Exportação curta: as preventivas que a planilha manda conferir iam para o CSV de OS a abrir. Agora saem (com os 3 meses da prova abaixo, 2 vão para o CSV, e não 9) e a tela diz quantas saíram.
- OS com dois serviços escondia a troca, e a troca que já falhou voltava a ser recomendada.
- Peça trocada há pouco, sem o defeito ter voltado: agora recomenda esperar mais uma semana.
- Disponibilidade "melhor que o normal" com parada sem duração: agora é "Número a conferir", também no MTBF e no MTTR.
- Inspeção legal (NRs) a vencer sem técnico recomendava outra data: agora recomenda reforço.
- **Erro grave:** exportação sem as preventivas mandava abrir 85 OS, sem avisar. Corrigida a causa (falta de dado na exportação não vira OS a abrir) e a família; as provas estão em "Falta de dado que virava OS a abrir", abaixo.
- "1 decisões" na tela, e as outras frases do mesmo tipo no terminal e nas planilhas.

**Aviso falso (erro comum), corrigido no passo 2:** quando só a data de fim vinha sem hora, o Resumo avisava que o MTTR podia estar errado, mas ele estava certo (4,9 h).

**Aviso que não para a rotina (custo conhecido):** a OS cancelada só com data de fim não conta no limite de 5%. Com 36 preventivas feitas gravadas assim, a rotina avisa, mas não para. Até 02/01/2027 ela mandava abrir 23 preventivas em vez de 2; agora elas ficam fora do CSV, para conferir.

**Limitação aceita pelo John em 30/12/2026:** ano de abertura anterior a 1678 derruba a rotina com uma mensagem em inglês, sem dizer a OS. Nada é gravado. Não será corrigido, porque a base a ser usada não terá datas tão antigas.

### Provas dos quatro primeiros erros (de antes do passo 1)

Enquanto houver caso em aberto, **nada de indicador ou lista de preventivas com dados reais**. Decisão do John em 30/12/2026: juntar o PR 2 mesmo reprovado, porque ele resolve os 9 erros anteriores sem piorar nada, e tratar estes três na conciliação por indicador, depois de medir uma exportação real.

Prova: os dados de exemplo, alterados só nas preventivas da semana de 07/12/2026, com `python main.py --foto 2026-12-14`. Na época, nenhum caso gerou aviso.

| Erro grave | Resultado certo | Resultado obtido |
|---|---|---|
| OS cancelada com serviço feito (data de fim e horas preenchidas) | 2 preventivas para abrir; 36,8% de preventiva na semana | 23 para abrir; 0% |
| Tipo que contradiz o código do plano (preventiva gravada como Corretiva) | 2 para abrir; 36,8% | 23 para abrir; 0% |
| Data programada impossível (ano 2062) | 88,9% de aderência na semana; 65 OS programadas | aderência vazia; 62 OS |
| Data de abertura impossível (ano 2006) | backlog médio de 2,02 semanas; 65 OS programadas | 2,09 semanas; 64 OS |

Uma única data de abertura impossível também estica o período do histórico inteiro. Com a preventiva 13008, da EV-403, aberta em 2006, o MTBF da EV-403 passa de 448,9 h para 4.755,8 h, e o da B-101, que não tem nada com isso, de 763,9 h para 8.052,5 h. Acontece na aba Equipamentos e no histórico de manutenções, sem aviso.

### Acrescentados em 30/12/2026, no teste com uma exportação fictícia de outro sistema (provas de antes do passo 1)

Decisão do John: registrar agora e corrigir depois de medir uma exportação real. Prova: os dados de exemplo, com a alteração descrita, e `python main.py --foto 2026-12-14`.

| Caso | Resultado certo | Resultado obtido | Aviso |
|---|---|---|---|
| Datas sem hora (as quatro colunas de data só com o dia) | MTTR de 4,9 h na semana; disponibilidade de 99,5% | 1,0 h; 99,9% | O Resumo avisa "Tempo parado passa do fim da OS", mas diz que o MTTR pode **aumentar**; ele cai, porque a parada passa a começar à meia-noite, com a planta fechada |
| Exportação só com as OS abertas desde 14/09/2026, na primeira execução | 2 preventivas para abrir; backlog de 2,06 semanas | 9 para abrir; 1,57 semana | Nenhum. Se já houve uma execução com a base completa, a trava de OS sumidas para a rotina |
| 16 das 96 OS em aberto sem horas estimadas (sorteio com semente 1) | backlog de 2,06 semanas; 65 OS programadas | 1,78 semana; 55 OS | "Estimar horas da OS" em "Para decidir" e na aba Qualidade; nada no Resumo, ao lado do backlog |

### Achados do passo 1 que ficaram fora do escopo

Reproduzidos em 30/12/2026, com os dados de exemplo e `python main.py --foto 2026-12-14`. O primeiro ainda passa **sem aviso**; o segundo foi corrigido em 02/01/2027 (2 para abrir, e as outras para conferir).

| Caso | Resultado certo | Resultado obtido |
|---|---|---|
| Ano da abertura errado, mas dentro do limite de 10 anos (uma preventiva aberta em 2017) | MTBF da B-101 no histórico: 763,9 h | 3.474,1 h |
| Código de outro plano, que existe (6 preventivas da semana de 07/12 gravadas com o código PP-001, de outro equipamento) | 2 preventivas para abrir | 4 para abrir |

### Achados de 02/01/2027, fora do escopo das correções

Reproduzidos com os dados de exemplo alterados e `python main.py --foto 2026-12-14`. Nenhum dos dois foi corrigido.

| Caso | Resultado certo | Resultado obtido |
|---|---|---|
| Corretivas só de meses atrás, nenhuma recente | Aviso de que pode faltar parte da exportação | 0 paradas e 100% de disponibilidade nas últimas semanas, sem esse aviso |
| Correção de digitação que inventa: "aguardando" vira "agarrando" e "desligado" vira "desalinhado" | Sem problema reconhecido | Problema errado na classificação |

### Falta de dado que virava OS a abrir (corrigido em 02/01/2027, falta a verificação independente)

Prova: os dados de exemplo sem as preventivas indicadas, ou com elas alteradas, e `python main.py --foto 2026-12-14`. A base completa manda abrir 2. "Antes" é o commit `f96bc6a`. Depois da correção, as outras ficam na planilha, em "Conferir antes de abrir", e a tela diz quantas são.

| O que falta ou está errado na exportação | No CSV antes | No CSV depois |
|---|---:|---:|
| Nenhuma preventiva | 85 | 0 |
| Todas as preventivas canceladas | 85 | 0 |
| Só as preventivas em aberto | 61 | 0 |
| Nenhuma com código de plano (com `--mesmo-assim`) | 85 | 0 |
| Sem as da área Mistura | 28 | 2 |
| Sem as de lubrificação | 22 | 1 |
| Sem as de 30 dias | 25 | 2 |
| Sem as abertas nos últimos 3 meses | 82 | 1 (a mais) |
| Sem as da área Mistura abertas nos últimos 3 meses | 24 | 2 |
| Sem as abertas nas últimas 2 semanas | 44 | 14 (13 a mais) |
| As feitas na última semana gravadas como canceladas, só com data de fim | 21 | 1 |
| 5 feitas gravadas como canceladas | 4 | 2 |
| 5 feitas gravadas como Corretiva | 4 | 2 |
| 5 feitas sem o código do plano | 4 | 2 |
| 6 feitas com o código PP-001, de outra máquina | 5 | 2 |
| Tipo vazio ou com grafia desconhecida | A rotina para | A rotina para |

**Limite que continua:** a preventiva que vence na semana e cuja OS, aberta há poucos dias, não veio na exportação ainda vai para o CSV. São as 13 e a 1 "a mais" da tabela. Nada no arquivo mostra que a OS existe. Parar a rotina quando nenhuma preventiva recente aparece exige um limite novo, a escolher depois de medir uma exportação real.
