# Planta 24 h e escala dos técnicos

Desde 30/12/2026 a planta fictícia opera 24 h, todos os dias, e a programação segue a escala de cada técnico. Esta página diz como preencher a escala e por que os números mudaram.

## Como preencher `dados/brutos/escala.csv`

Uma linha por técnico e por dia. Nada de escala fica fixo no código: 12 x 36, 6 x 2 ou turno que reveza são só linhas diferentes.

| Coluna | Conteúdo |
|---|---|
| `id_tecnico` | o mesmo código de `tecnicos.csv` |
| `data` | `AAAA-MM-DD` ou `DD/MM/AAAA` |
| `horas` | horas do turno nesse dia; `0` = folga |
| `turno` | opcional; só é preciso se a pessoa muda de turno. Vazio = o turno de `tecnicos.csv` |

- **O turno que atravessa a meia-noite fica inteiro no dia em que começa.** Das 19h de segunda às 7h de terça: 12 h na segunda.
- A reserva de 20% para emergências também vale: 12 h de turno = 9,6 h programáveis.
- Dia que falta conta como folga, com aviso. Técnico de férias (`horas_semana = 0`) não precisa aparecer.
- **Param a rotina:** técnico que não está em `tecnicos.csv`, horas vazias ou fora de 0 a 24, dia repetido, mais de 60 h na semana, semana sem nenhuma linha.
- Sem o arquivo, vale a jornada de `src/configuracao.py`, igual para todos, com aviso.
- `horas_semana` continua sendo usado no backlog e na ocupação das preventivas. Use a média da escala (12 x 36 = 42 h).
- Feriado sai das horas de operação da planta. A folga da equipe no feriado vem só da escala.

## A escala da planta fictícia

12 x 36 (12 h de trabalho, 36 h de folga), com os mesmos 10 técnicos e os mesmos turnos de antes. É uma escolha do Claude, para ter equipe em todos os turnos; troca-se em `LISTA_TECNICOS`, no `src/gerar_dados.py`.

| Turma | Dia (7h às 19h) | Noite (19h às 7h) |
|---|---|---|
| A (segunda, quarta, sexta e domingo na semana 2026-51) | Carlos e Paulo (mecânica), Juliana (instrumentação) | Marcos (mecânica), Rafael (instrumentação) |
| B (terça, quinta e sábado) | Ana e Fernanda (elétrica), Luciana (lubrificação) | Diego (mecânica), Roberto (elétrica) |

Com 10 pessoas e 4 combinações de turma e turno, nem toda especialidade cobre todo dia. Os pontos fracos: não há mecânico de dia na turma B, nem eletricista na turma A.

## Por que os números mudaram

Três rodadas de `python main.py --foto 2026-12-14`, mudando uma coisa por vez:

1. **Antes:** 2 turnos, base antiga. O código novo, sozinho, não muda nenhum número.
2. **Só o calendário e a escala:** a base antiga de OS, com planta 24 h, escala 12 x 36 e 42 h por técnico.
3. **Agora:** o histórico gerado de novo, também para 24 h.

| Número | 1. Antes | 2. Calendário e escala | 3. Agora | O que explica |
|---|---:|---:|---:|---|
| Horas de operação por semana | 96 | 168 | 168 | 24 h x 7 dias |
| Horas programáveis da equipe na semana | 352 | 336 | 336 | 5 técnicos com 4 turnos e 5 com 3, x 12 h x 80% |
| OS candidatas | 85 | 85 | 78 | menos OS em aberto no histórico novo |
| OS programadas | 65 | 65 | **64** | menos candidatas |
| Horas programadas | 299,0 | 295,0 | **262,5** | as 14 OS que ficam de fora são todas de dupla, e a dupla só trabalha nos dias e no turno em comum |
| Valor programado | 350 | 346 | **330** | menos candidatas |
| Prometidas mantidas na semana | 45 de 45 | 45 de 45 | **46 de 46** | uma promessa a mais no histórico novo |
| Data prometida ajustada | 13 | 24 | 15 | o histórico não conhece a escala: há promessa em dia de folga da especialidade |
| Itens para decidir | 70 | 81 | 63 | datas ajustadas, OS para a próxima semana (19, 19 e 14), problemas de dados (13, 13 e 10) e o resto |
| Preventivas para abrir | 2 | 2 | 2 | — |
| MTBF da planta, 12 semanas (h) | 738 | 1.295 | 2.084 | 2: mais horas de operação com as mesmas 45 falhas. 3: novo sorteio, com 28 falhas no período |
| MTTR da planta, 12 semanas (h) | 4,2 | 4,7 | 3,7 | 2: a noite e o domingo parados agora contam. 3: novo sorteio |
| Disponibilidade, 12 semanas | 99,4% | 99,6% | 99,8% | as mesmas razões do MTBF |
| Backlog na semana (semanas) | 2,06 | 2,16 | 1,78 | 2: 42 h por técnico, e não 44. 3: 746,5 h em aberto, e não 906: o trabalho planejado também anda à noite e no domingo |
| OS no histórico | 5.408 | 5.408 | 5.410 | novo sorteio |
| Falhas em 2 anos | 289 | — | 311 | novo sorteio; o esperado pelos parâmetros é 305 |
| Horas paradas em 2 anos | 1.201,6 | — | 1.681,4 | a noite e o domingo parados agora contam, e há mais falhas |
| Custo de material (R$) | 1.010.323,15 | 1.010.323,15 | 1.020.205,38 | novo sorteio |

**Conta à mão da semana 2026-50:** 29 equipamentos x 168 h = 4.872 h. Duas falhas, 5,85 h paradas. MTBF = (4.872 − 5,85) ÷ 2 = 2.433,1 h. Disponibilidade = 4.866,15 ÷ 4.872 = 99,88%. São os números do relatório.

**Domingo.** Das 6 OS prometidas para domingo, 20/12, 2 ficam no domingo. As outras 4 são de elétrica e lubrificação, que folgam nesse dia: vão para o sábado e aparecem na aba "Uma a uma" com o motivo.

## Equipe maior: tempo da programação

Tempo da otimização, com a base de exemplo repetida (técnicos, escala e OS), e da rotina inteira (`main.py`) com a mesma base:

| Técnicos | Otimização | Rotina inteira | OS programadas | Valor (regra simples) | Prometidas | Provou que é a melhor? |
|---:|---:|---:|---:|---:|---:|---|
| 10 | 0,2 s | 4 s | 64 | 330 (330) | 46 de 46 | sim |
| 20 | 23 s | 29 s | 136 | 712 (706) | 92 de 92 | não, em mecânica |
| 40 | 30 s | 44 s | 269 | 1.417 (1.405) | 184 de 184 | não, em 3 especialidades |

A otimização tem 60 s no total (`SEGUNDOS_DA_OTIMIZACAO`, em `src/configuracao.py`), divididos entre as especialidades. Quando o tempo acaba, sai a melhor programação encontrada: ela respeita todas as restrições e as datas prometidas, nunca vale menos que a da regra simples, e um aviso aparece no terminal e em "Para decidir". Num computador mais lento, o resultado pode mudar um pouco de uma execução para outra quando não há prova.

**Quem faz o quê mudou, o resto não.** Resolver uma especialidade de cada vez desempata de outro jeito: na semana 2026-51 as 64 OS são as mesmas (262,5 h, valor 330), mas algumas trocaram de técnico ou de dia.
