# Mini-PCM

Automação de tarefas de **Planejamento e Controle de Manutenção (PCM)** para uma planta industrial fictícia, a *Lubrificantes Serra Azul*, com Python e pandas.

> Todos os dados são **100% sintéticos**, gerados por um script com semente fixa. Nenhuma empresa real está envolvida.

## 1. Problema

Toda semana, o planejador de manutenção exporta as ordens de serviço (OS) do sistema, corrige à mão TAGs digitadas de formas diferentes, apaga OS duplicadas, procura horas lançadas erradas e monta numa planilha os indicadores da semana: MTBF, MTTR, disponibilidade, backlog, aderência à preventiva e cumprimento da programação.

É um trabalho repetitivo, que costuma consumir algumas horas por semana e depende de quem faz. Os erros de digitação passam despercebidos e distorcem os indicadores.

## 2. Solução

Um comando (`python main.py`) faz o fluxo inteiro:

```
dados brutos (CSV) -> limpeza -> indicadores -> relatório Excel
```

- **Limpeza** ([src/limpeza.py](src/limpeza.py)): padroniza TAGs, remove duplicadas, corrige datas trocadas e **marca** (sem excluir) horas absurdas, horas vazias e descrições sem informação. Cada regra fica registrada num log.
- **Indicadores** ([src/indicadores.py](src/indicadores.py)): uma função por indicador, testada com exemplos calculados à mão ([tests/](tests/)).
- **Preventivas** ([src/preventivas.py](src/preventivas.py)): cruza o plano de preventiva com a última execução de cada plano e lista o que está atrasado e o que vence na próxima semana, com as horas por especialidade. Gera um CSV pronto para virar OS, sem duplicar OS que já estão abertas.
- **Programação semanal** ([src/programacao.py](src/programacao.py)): distribui as OS abertas entre os técnicos de duas formas, uma regra simples e uma otimização com `pulp`, e gera a programação por técnico e por dia.
- **Relatório** ([src/relatorio.py](src/relatorio.py)): Excel com 6 abas (Resumo, Equipamentos, Backlog, Preventivas, Qualidade dos dados e Log), com gráficos de tendência e ranking.

## 3. Resultado

Relatório da semana 2026-50 ([saidas/relatorio_pcm_2026-50.xlsx](saidas/relatorio_pcm_2026-50.xlsx)):

| Indicador | Semana 2026-50 | Média de 12 semanas |
|---|---:|---:|
| Falhas | 2 | 2,3 |
| MTBF da planta (h) | 2.433 | 2.654 |
| MTTR da planta (h) | 2,9 | 3,6 |
| Disponibilidade | 99,9% | 99,8% |
| Backlog (semanas) | 1,70 | 2,02 |
| % preventiva | 39,8% | 22,9% |
| Aderência à preventiva | 91,4% | 86,2% |
| Cumprimento da programação | 88,0% | 82,3% |

![Aderência, cumprimento e % preventiva](docs/img/aderencia_cumprimento.png)

![Ranking de horas paradas](docs/img/ranking_horas_paradas.png)

**O que os números mostram:** a planta é reativa. Só 23% das horas, em média, vão para preventiva; as envasadoras (EV-401 a EV-403) lideram o tempo parado e são o primeiro alvo de melhoria.

**Os indicadores conferem com a verdade.** O gerador guarda os valores verdadeiros num gabarito. Depois da limpeza, o MTBF e o MTTR calculados por tipo de equipamento batem com o gabarito com diferença máxima de 0,17% (só arredondamento), e a limpeza encontrou exatamente os defeitos inseridos de propósito:

| Defeito inserido | Inseridos | Encontrados |
|---|---:|---:|
| OS duplicadas | 54 | 54 removidas |
| TAG fora do padrão | 270 | 270 corrigidas |
| Data de fim antes do início | 26 | 26 corrigidas |
| Horas reais absurdas | 15 | 15 marcadas |
| OS concluída sem horas | 104 | 104 marcadas |
| Descrição sem informação | 157 | 157 marcadas |

Total conferido: 5.464 linhas na entrada = 5.410 na saída + 54 duplicadas removidas.

**Preventivas da semana 2026-51** (aba Preventivas e [saidas/preventivas_para_abrir_2026-51.csv](saidas/preventivas_para_abrir_2026-51.csv)): 3 planos atrasados (o mais antigo com 9 dias) e 24 vencendo, somando 36 h de preventiva (30 h de mecânica e 6 h de lubrificação). 25 desses planos já têm OS aberta; só 2 viram OS novas.

### Programação semanal: regra simples x otimização

Semana 2026-51 ([saidas/programacao_2026-51.xlsx](saidas/programacao_2026-51.xlsx)): 78 OS candidatas (591,5 h estimadas) para 10 técnicos com 35,2 h programáveis cada (80% de 44 h). Não cabe tudo, então é preciso escolher.

| | Versão 1: regra simples | Versão 2: otimização (`pulp`) |
|---|---:|---:|
| Como decide | ordena por prioridade, criticidade e idade; dá cada OS ao técnico mais livre | escolhe o conjunto de OS de maior valor que cabe nas horas de cada técnico |
| OS programadas | 68 | 69 |
| Horas programadas | 299,5 h | 324,5 h |
| Valor programado | 294 (94,2%) | 296 (94,9%) |
| OS prioridade 1 e 2 | 3 de 3 | 3 de 3 |
| Menor ocupação (fora a lubrificação) | 70% | 95% |

Valor da OS = peso da prioridade (P1=8 ... P4=1) × peso da criticidade (A=3, B=2, C=1). Nenhuma das versões viola as restrições (especialidade, horas do técnico, OS aguardando peça), o que é conferido a cada execução.

**Onde cada uma erra:**

- **A regra simples fragmenta a capacidade.** "Dar ao técnico mais livre" espalha as OS pequenas por todos; quando chega a vez de uma OS grande (a melhoria de 34,5 h da EV-403), nenhum eletricista tem um bloco livre desse tamanho, e dois deles terminam a semana com 70% e 77% de ocupação. É o problema clássico de "encher caixas" (*bin packing*).
- **A otimização só é tão boa quanto o valor que recebe.** Como uma OS de prioridade 4 vale de 1 a 3 pontos, as duas versões empatam no que importa (todas as urgentes entram) e a otimização ganha pouco em valor (+0,6 ponto percentual), mas aproveita 25 h a mais da equipe. Com outro critério de valor (por exemplo, dar peso à idade da OS), o resultado muda.
- **Nenhuma das duas resolve OS maiores que a semana de um técnico.** Três melhorias elétricas (45 a 47 h) ficam fora com o motivo "dividir em etapas".
- **Sobra lubrificação.** O lubrificador fica com 37% de ocupação nas duas versões, porque só há 13 h de lubrificação em aberto. A regra "só a própria especialidade" impede que ele ajude a mecânica.

Num caso pequeno montado nos testes, a diferença aparece inteira: com um técnico de 10 h e as OS A (10 h, valor 12), B e C (5 h, valor 8 cada), a regra pega A e para (valor 12), e a otimização pega B + C (valor 16).

## 4. Como rodar

Requer Python 3.12 no Windows.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python src\gerar_dados.py   # gera os dados (só na primeira vez)
.venv\Scripts\python main.py              # limpa, calcula e gera o relatório
.venv\Scripts\python -m pytest            # roda os testes
```

O relatório sai em `saidas/relatorio_pcm_AAAA-SS.xlsx`, a lista de preventivas a abrir em `saidas/preventivas_para_abrir_AAAA-SS.csv`, a programação da semana seguinte em `saidas/programacao_AAAA-SS.xlsx` e os dados tratados em `dados/tratados/`.

### Agendar a execução semanal (Agendador de Tarefas do Windows)

Pelo PowerShell, trocando `C:\caminho\mini-pcm` pela pasta do projeto:

```powershell
schtasks /Create /SC WEEKLY /D MON /ST 07:00 /TN "Mini-PCM relatorio semanal" /TR "\"C:\caminho\mini-pcm\.venv\Scripts\python.exe\" \"C:\caminho\mini-pcm\main.py\""
```

Isso roda o relatório toda segunda-feira às 7h. Os caminhos do projeto são resolvidos a partir do `main.py`, então não é preciso definir a pasta de trabalho.

Pela interface: abra o **Agendador de Tarefas** > **Criar Tarefa Básica** > gatilho **Semanalmente** (segunda, 07:00) > ação **Iniciar um programa**, com o `python.exe` do `.venv` em *Programa* e o caminho do `main.py` em *Argumentos*. Nas propriedades da tarefa, marque **"Executar a tarefa o mais cedo possível após uma inicialização agendada ter sido perdida"**, para o relatório sair mesmo se o computador estiver desligado no horário.

## 5. Premissas

- **Dados sintéticos**: 104 semanas (16/12/2024 a 13/12/2026), 29 equipamentos, 10 técnicos de 44 h/semana. Falhas sorteadas por distribuição exponencial (MTBF por tipo de equipamento) e reparos por lognormal. Ver [src/gerar_dados.py](src/gerar_dados.py).
- **Definições dos indicadores**:

| Indicador | Fórmula |
|---|---|
| Falha | OS corretiva com parada do equipamento |
| MTBF (h) | (horas corridas do período − tempo parado) ÷ nº de falhas |
| MTTR (h) | tempo parado ÷ nº de falhas |
| Disponibilidade | (horas do período − tempo parado) ÷ horas do período |
| Backlog (semanas) | horas estimadas das OS não concluídas ÷ capacidade semanal da equipe |
| % preventiva | horas em preventiva ÷ horas executadas (sem horas absurdas) |
| Aderência à preventiva | preventivas concluídas até o dia programado ÷ preventivas vencidas |
| Cumprimento da programação | OS programadas e concluídas na semana ÷ OS programadas (sem emergências) |

- **Vencimento da preventiva**: dia da última execução concluída + periodicidade do plano. Atrasada = venceu antes da segunda-feira da semana; Vencendo = vence de segunda a domingo.

As decisões por trás de cada definição estão no registro de decisões do [CLAUDE.md](CLAUDE.md).

## 6. Próximos passos

- **Fase 4**: classificação do texto livre das OS em componente, problema e ação.
