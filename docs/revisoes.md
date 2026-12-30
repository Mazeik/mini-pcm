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

As revisões das paradas 1 e 2 (21/12/2026) não têm linha própria: o que elas decidiram está na seção 12 do `CLAUDE.md`, mas a contagem de erros não foi registrada.

## Bloqueios em aberto

> **Situação em 30/12/2026:** o passo 1 ("avisar dados ruins na programação e nas preventivas") faz a rotina avisar os casos abaixo no Resumo e em "Para decidir". O dado continua sem correção, então o número errado também continua, agora com aviso. Eles só saem desta lista depois da verificação independente. As provas abaixo são de antes do passo 1.

Enquanto existirem, **nada de indicador ou lista de preventivas com dados reais**. Decisão do John em 30/12/2026: juntar o PR 2 mesmo reprovado, porque ele resolve os 9 erros anteriores sem piorar nada, e tratar estes três na conciliação por indicador, depois de medir uma exportação real.

Prova: os dados de exemplo, alterados só nas preventivas da semana de 07/12/2026, com `python main.py --foto 2026-12-14`. Nenhum caso gerou aviso.

| Erro grave | Resultado certo | Resultado obtido |
|---|---|---|
| OS cancelada com serviço feito (data de fim e horas preenchidas) | 2 preventivas para abrir; 36,8% de preventiva na semana | 23 para abrir; 0% |
| Tipo que contradiz o código do plano (preventiva gravada como Corretiva) | 2 para abrir; 36,8% | 23 para abrir; 0% |
| Data programada impossível (ano 2062) | 88,9% de aderência na semana; 65 OS programadas | aderência vazia; 62 OS |
| Data de abertura impossível (ano 2006) | backlog médio de 2,02 semanas; 65 OS programadas | 2,09 semanas; 64 OS |

Uma única data de abertura impossível também estica o período do histórico inteiro. Com a preventiva 13008, da EV-403, aberta em 2006, o MTBF da EV-403 passa de 448,9 h para 4.755,8 h, e o da B-101, que não tem nada com isso, de 763,9 h para 8.052,5 h. Acontece na aba Equipamentos e no histórico de manutenções, sem aviso.

### Acrescentados em 30/12/2026, no teste com uma exportação fictícia de outro sistema

Decisão do John: registrar agora e corrigir depois de medir uma exportação real. Prova: os dados de exemplo, com a alteração descrita, e `python main.py --foto 2026-12-14`.

| Caso | Resultado certo | Resultado obtido | Aviso |
|---|---|---|---|
| Datas sem hora (as quatro colunas de data só com o dia) | MTTR de 4,9 h na semana; disponibilidade de 99,5% | 1,0 h; 99,9% | O Resumo avisa "Tempo parado passa do fim da OS", mas diz que o MTTR pode **aumentar**; ele cai, porque a parada passa a começar à meia-noite, com a planta fechada |
| Exportação só com as OS abertas desde 14/09/2026, na primeira execução | 2 preventivas para abrir; backlog de 2,06 semanas | 9 para abrir; 1,57 semana | Nenhum. Se já houve uma execução com a base completa, a trava de OS sumidas para a rotina |
| 16 das 96 OS em aberto sem horas estimadas (sorteio com semente 1) | backlog de 2,06 semanas; 65 OS programadas | 1,78 semana; 55 OS | "Estimar horas da OS" em "Para decidir" e na aba Qualidade; nada no Resumo, ao lado do backlog |

### Achados do passo 1 que ficaram fora do escopo

Reproduzidos em 30/12/2026, com os dados de exemplo e `python main.py --foto 2026-12-14`. Os dois ainda passam **sem aviso**.

| Caso | Resultado certo | Resultado obtido |
|---|---|---|
| Ano da abertura errado, mas dentro do limite de 10 anos (uma preventiva aberta em 2017) | MTBF da B-101 no histórico: 763,9 h | 3.474,1 h |
| Código de outro plano, que existe (6 preventivas da semana de 07/12 gravadas com o código PP-001, de outro equipamento) | 2 preventivas para abrir | 4 para abrir |
