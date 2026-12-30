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

As revisões das paradas 1 e 2 (21/12/2026) não têm linha própria: o que elas decidiram está na seção 12 do `CLAUDE.md`, mas a contagem de erros não foi registrada.

## Bloqueios em aberto

Enquanto existirem, **nada de indicador ou lista de preventivas com dados reais**. Decisão do John em 30/12/2026: juntar o PR 2 mesmo reprovado, porque ele resolve os 9 erros anteriores sem piorar nada, e tratar estes três na conciliação por indicador, depois de medir uma exportação real.

Prova: os dados de exemplo, alterados só nas preventivas da semana de 07/12/2026, com `python main.py --foto 2026-12-14`. Nenhum caso gerou aviso.

| Erro grave | Resultado certo | Resultado obtido |
|---|---|---|
| OS cancelada com serviço feito (data de fim e horas preenchidas) | 2 preventivas para abrir; 36,8% de preventiva na semana | 23 para abrir; 0% |
| Tipo que contradiz o código do plano (preventiva gravada como Corretiva) | 2 para abrir; 36,8% | 23 para abrir; 0% |
| Data programada impossível (ano 2062) | 88,9% de aderência na semana; 65 OS programadas | aderência vazia; 62 OS |
| Data de abertura impossível (ano 2006) | backlog médio de 2,02 semanas; 65 OS programadas | 2,09 semanas; 64 OS |
