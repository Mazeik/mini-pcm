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

As revisões das paradas 1 e 2 (21/12/2026) não têm linha própria: o que elas decidiram está na seção 12 do `CLAUDE.md`, mas a contagem de erros não foi registrada.
