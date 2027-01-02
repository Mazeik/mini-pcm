# Mini-PCM: automação de Planejamento e Controle de Manutenção

> Este arquivo é lido pelo Claude Code no início de cada sessão. Ele define o projeto, as regras de trabalho e as fases.
> Dono do projeto: John (Engenheiro de Produção, aprendendo Python/pandas). Repositório pessoal de portfólio para o GitHub.

---

## 1. Objetivo

Simular o PCM de uma planta industrial **fictícia** e automatizar as tarefas que um planejador de manutenção costuma fazer à mão: relatórios de indicadores, controle de preventivas, programação semanal e leitura das descrições das OS.

### Princípio principal
**Liberar tempo do programador de PCM.** Toda automação do projeto existe para tirar trabalho manual do programador (planejador) de manutenção, e não para otimizar a carga de eletricistas, mecânicos ou outros técnicos. Indicadores, ocupação da equipe e programação são produtos *para* o programador, não o fim.

Ao decidir entre duas soluções, prefira a que tira mais trabalho manual do programador. Ao mostrar resultados, diga o que ele deixou de fazer à mão e o que ainda depende da decisão dele.

O objetivo pessoal é **aprender fazendo**. Por isso, explicar o código importa mais do que entregá-lo rápido.

### Fora do escopo
- Dados ou nome de qualquer empresa real (os dados são 100% sintéticos).
- Interface web, banco de dados em servidor, sensores reais.
- Power Automate (depende de licença corporativa; fica para o trabalho).

---

## 2. Regras de trabalho para o Claude Code

1. **Uma fase por vez.** Só comece a próxima quando os critérios de aceite da atual estiverem cumpridos e o John confirmar.
2. **Explique antes de escrever.** Para cada arquivo novo, diga em 2 a 4 linhas o que ele faz e por quê. Depois do código, explique os trechos menos óbvios.
3. **Código simples e comentado em português.** Prefira clareza a elegância: nomes de variáveis em português, funções curtas, sem truques. O John está aprendendo pandas.
4. **O Claude executa os comandos** (ambiente, instalação, scripts, testes, git) e mostra a saída explicada. O que exige login ou credencial do John (GitHub, chaves de API) fica com ele. *(Alterado em 2026-12-18 a pedido do John; antes era "deixe o John executar".)*
5. **Dados brutos são intocáveis.** Nada em `dados/brutos/` é editado depois de gerado. Todo tratamento gera arquivo novo em `dados/tratados/`.
6. **Registre toda transformação** (linhas removidas, valores corrigidos, outliers marcados) no log de limpeza. Outliers são **marcados**, nunca excluídos sem aviso.
7. **Confirme antes de apagar, sobrescrever ou renomear** arquivos. Mostre o que muda e espere o "ok".
8. **Pergunte quando houver duas leituras possíveis** de uma regra de negócio (ex.: como contar uma falha). Não decida sozinho.
9. **Confira totais.** Ao fim de cada etapa de tratamento, informe em 1 linha: linhas na entrada, linhas na saída e a diferença explicada.
10. **Commits pequenos**, com mensagem em português descrevendo o que mudou.
11. **Compatível com Windows**: caminhos com `pathlib`, arquivos em UTF-8.
12. **Nunca suba segredos** (chaves de API) para o repositório. Use `.env` e `.gitignore`.

---

## 3. Estrutura do repositório

```
mini-pcm/
├── CLAUDE.md               # este arquivo
├── README.md               # vitrine do projeto (escrito ao fim de cada fase)
├── requirements.txt
├── .gitignore
├── main.py                 # roda a rotina semanal completa do programador (--foto AAAA-MM-DD)
├── dados/
│   ├── brutos/             # gerados pelo gerar_dados.py; nunca editados
│   ├── tratados/           # saída da limpeza
│   └── externos/           # bases públicas baixadas (AI4I 2020); nunca editadas
├── saidas/                 # relatórios Excel gerados
├── docs/img/               # gráficos do README
├── docs/implantacao.md     # roteiro para usar com dados reais
├── docs/planta-24h.md      # como preencher a escala e por que os números mudaram
├── src/
│   ├── configuracao.py     # nome da planta, calendário, pesos, reserva e limites
│   ├── conferencia.py      # conferência com o gabarito, roda à parte
│   ├── calendario.py       # horas de operação da planta (24 h, todos os dias; ajustável)
│   ├── escala.py           # escala dos técnicos: quem trabalha em que dia (escala.csv)
│   ├── arquivos.py         # gravação segura (tudo ou nada, versões anteriores), registro e alerta
│   ├── gerar_dados.py      # fase 0
│   ├── limpeza.py          # fase 1
│   ├── ressalvas.py        # campos vazios ou contraditórios que mexem nos indicadores
│   ├── travas.py           # travas de entrada: param a rotina se os dados forem impossíveis ou suspeitos
│   ├── indicadores.py      # fase 1
│   ├── relatorio.py        # fase 1: o que cada aba das planilhas mostra
│   ├── decisoes.py         # as decisões da semana: o que está acontecendo, o recomendado e a outra saída
│   ├── frases.py           # nomes de máquinas, técnicos e serviços, datas e frases curtas
│   ├── visual.py           # cores, tabelas, listas de escolha e faixas de aviso das planilhas
│   ├── preventivas.py      # fase 2
│   ├── inspecoes.py        # inspeções legais (NRs): vencimentos e itens para decidir
│   ├── pecas.py            # OS aguardando peça: lista para cobrar e total do Resumo
│   ├── programacao.py      # fase 3
│   ├── classificador.py    # fase 4
│   ├── historico.py        # histórico de manutenções: ficha, linha do tempo, causas e custo
│   ├── preditiva.py        # fase 5 (opcional), roda à parte
│   └── graficos_readme.py  # refaz os gráficos do README, roda à parte
├── notebooks/              # exploração livre, não faz parte do fluxo
└── tests/                  # testes (dados/frases_novas.csv: 30 descrições para o classificador)
```

Bibliotecas: `pandas`, `numpy`, `openpyxl`, `matplotlib`, `pytest`. Na fase 3, `pulp`. Na fase 5, `scikit-learn` (autorizado pelo John). Nada além disso sem perguntar.

---

## 4. A planta fictícia

**Lubrificantes Serra Azul (fictícia)**: planta de mistura e envase de óleos lubrificantes, operação **24 h por dia, todos os dias (168 h por semana)**, com manutenção em todos os turnos. *(Até 30/12/2026: 2 turnos, segunda a sábado, 96 h.)*

### Áreas e equipamentos (cerca de 30)

| Área | Exemplos de TAG | Tipos |
|---|---|---|
| Recebimento e tancagem | TQ-101 a TQ-106, B-101 a B-104 | tanques, bombas de transferência |
| Mistura | M-201 a M-204, P-201, P-202 | misturadores, trocadores de calor |
| Utilidades | CA-301, C-301, C-302, TR-301 | caldeira, compressores de ar, torre de resfriamento |
| Envase | EV-401 a EV-403, ES-401, RT-401 | envasadoras, esteiras, rotuladora |
| Expedição | EM-501, PA-501 | empilhadeira elétrica, paletizadora |

Cada equipamento tem **criticidade A, B ou C** (A = para a produção ou envolve segurança).

### Especialidades e equipe
Mecânica, elétrica, instrumentação e lubrificação. 10 técnicos fictícios em escala 12 x 36 (média de 42 h por semana), em turmas alternadas, de dia e de noite.

---

## 5. Fase 0: gerador de dados sintéticos (`src/gerar_dados.py`)

Gera 2 anos de histórico. **Usar semente fixa** (`numpy.random.default_rng(42)`) para o resultado ser reproduzível.

### Arquivos gerados em `dados/brutos/`

**equipamentos.csv**: `tag, descricao, tipo, area, criticidade, data_instalacao`

**tecnicos.csv**: `id_tecnico, nome, especialidade, turno, horas_semana`

**escala.csv** (opcional): `id_tecnico, data, horas, turno`. Uma linha por técnico e dia; folga = 0. Ver `docs/planta-24h.md`.

**plano_preventiva.csv**: `id_plano, tag, tarefa, especialidade, periodicidade_dias, horas_estimadas` e, opcional, `inspeção legal (NRs)` (S ou N)

**ordens_servico.csv**:

| Coluna | Conteúdo |
|---|---|
| numero_os | identificador sequencial |
| tag | equipamento |
| tipo | Preventiva, Corretiva, Preditiva, Melhoria |
| prioridade | 1 (emergência) a 4 (baixa) |
| especialidade | mecânica, elétrica, instrumentação, lubrificação |
| descricao | texto livre, como um técnico escreveria |
| data_abertura, data_programada, data_inicio, data_fim | datas e horas |
| horas_estimadas, horas_reais | homem-hora |
| executantes | técnicos necessários na OS (1 ou 2); cada um faz homem-hora ÷ executantes |
| status | Aberta, Programada, Em execução, Aguardando peça, Concluída, Cancelada |
| parada_equipamento | S ou N |
| tempo_parado_h | horas de equipamento parado |
| causa_falha | só para corretivas: desgaste, lubrificação, operação, elétrica, desconhecida |
| custo_material | R$ |

### Como gerar de forma realista
- Preventivas: geradas a partir do plano, com cerca de 85% executadas no prazo e o restante com atraso.
- Corretivas: intervalo entre falhas sorteado por distribuição exponencial, com MTBF diferente por tipo de equipamento (bombas falham mais que tanques).
- Tempo de reparo: distribuição lognormal (a maioria curta, poucas longas).
- Descrições: montadas a partir de listas de componente + sintoma + ação ("bomba B-102 vazando no selo, trocado selo mecânico"), com abreviações e erros de digitação ocasionais.

### Defeitos inseridos de propósito (para treinar a limpeza)
- OS duplicadas (cerca de 1%).
- TAG escrita de formas diferentes: `B-101`, `B101`, `b-101 `.
- `data_fim` anterior a `data_inicio`.
- `horas_reais` vazias em OS concluídas.
- Descrições inúteis: "feito", "ok", "manutenção".
- Alguns valores absurdos de horas (ex.: 800 h numa troca de rolamento).

**Salvar também `dados/brutos/gabarito_descricoes.csv`** (Fase 4) com o componente, problema e ação verdadeiros de cada corretiva.

**Salvar também `dados/brutos/gabarito.json`** com os parâmetros usados (MTBF e MTTR verdadeiros por tipo, quantidade de defeitos inseridos). Serve para conferir se a limpeza e os indicadores chegaram perto da verdade.

### Critério de aceite
- [ ] Rodar `python src/gerar_dados.py` gera os 5 CSVs e o gabarito.
- [ ] Rodar de novo gera exatamente os mesmos dados.
- [ ] O John consegue abrir os CSVs no Excel e entende cada coluna.

---

## 6. Fase 1: robô de relatório semanal

**Ganho para o programador:** não limpa dados nem monta indicadores à mão; só corrige na origem os problemas novos da semana.

Fluxo: **ler → limpar → calcular → gerar Excel**, tudo com um comando (`python main.py`).

### 6.1 Limpeza (`src/limpeza.py`)
- Diagnóstico inicial: linhas, tipos, vazios, duplicados.
- Padronizar TAGs, remover duplicadas, corrigir ou marcar datas impossíveis.
- Marcar (não excluir) outliers de horas e descrições inúteis.
- Gerar `log_limpeza` com: regra aplicada, linhas afetadas, exemplos.

### 6.2 Indicadores (`src/indicadores.py`)

Definições usadas no projeto. Se alguma for alterada, registrar aqui.

| Indicador | Fórmula |
|---|---|
| Falha | Parada por OS corretiva com `parada_equipamento = S`, não cancelada; paradas sobrepostas do mesmo equipamento são uma só |
| MTBF (h) | (horas de operação do período − tempo parado em operação) ÷ nº de falhas, por equipamento |
| MTTR (h) | tempo parado em operação das falhas iniciadas no período ÷ essas falhas (só as de duração conhecida) |
| Disponibilidade | (horas de operação − tempo parado em operação) ÷ horas de operação |
| Backlog (semanas) | horas estimadas das OS abertas ÷ capacidade semanal da equipe |
| % preventiva | horas em preventiva ÷ horas totais executadas |
| Aderência à preventiva | preventivas concluídas até a data programada ÷ preventivas vencidas no período |
| Cumprimento da programação | OS programadas na semana e concluídas na semana ÷ OS programadas na semana |

**Testes obrigatórios** em `tests/`: para cada indicador, um exemplo pequeno (5 a 10 linhas) com o resultado calculado à mão.

### 6.3 Relatório (`src/relatorio.py`)
Três Excel em `saidas/`, cada um para um momento e com uma cor. Princípio: **o programador escolhe "isso ou aquilo"; ele não analisa dados.** Os textos vêm de `src/frases.py` e `src/decisoes.py`.

**Programação** (azul, montar a semana), `programacao_AAAA-SS.xlsx`:

1. **Decidir**: uma linha por decisão, da mais urgente para a menos urgente, com o recomendado, a outra saída e a lista para escolher.
2. **Quem faz o quê**: escolha do técnico, ou "Todos".
3. **Horas da equipe**: quem pode pegar mais serviço, e cada dia livre, cheio ou de folga.
4. **Uma a uma**: os mesmos itens, um por linha, para tratar algum de um jeito diferente.
5. Ocultas: **Comparação** (regra simples x otimização) e **dados_tecnicos** (apoio da escolha do técnico).

**Relatório** (verde, como foi a semana), `relatorio_pcm_AAAA-SS.xlsx`:

1. **Resumo**: inspeção legal (NRs) vencida em primeiro lugar, o que fazer agora e cada indicador como melhor, normal ou pior.
2. **Onde agir primeiro** (Fase 4): os 5 defeitos repetidos que mais pesam, e os outros recolhidos.
3. **Preventivas** (Fase 2): sem OS, atrasadas e as que passam do vencimento.
4. **Inspeções legais (NRs)**: as que precisam de decisão primeiro, depois as outras por prazo.
5. **Corrigir dados**: só os problemas **novos da semana**, que precisam de correção na origem.
6. Consulta: **Serviço em aberto** (o backlog), **12 semanas** e **Dados (histórico)**.

**Histórico de manutenções** (roxo, planejar o mês; contas em `src/historico.py`), `historico_AAAA-SS.xlsx`:

1. **Equipamentos**: as 5 máquinas que mais ficaram paradas, por quê e o que fazer; as outras recolhidas.
2. **Causas e custo**: causas por horas paradas, equipamentos por custo e de que situação de OS vem o custo.
3. **Linha do tempo**: todas as OS, em ordem de data, com filtro por equipamento.

Visual sóbrio: uma cor por planilha, mais vermelho e amarelo claros só para aviso; sem emojis, sem degradês, sem gráficos e sem siglas à vista (a sigla só na aba 12 semanas). Poucas colunas à vista; o resto fica recolhido na mesma aba. Semana escrita como data, nunca como "2026-39". Fórmulas só nas listas e nos contadores, sem macro, sempre com o resultado gravado junto.

As transformações da limpeza ficam em `dados/tratados/log_limpeza.csv`, e a contagem de campos vazios da exportação, em `dados/tratados/diagnostico_entrada.csv`.

### 6.4 Automação
Documentar no README como agendar a execução semanal pelo **Agendador de Tarefas do Windows**.

### Critério de aceite
- [ ] `python main.py` gera o relatório sem erro.
- [ ] Os testes passam (`pytest`).
- [ ] MTBF e MTTR por tipo ficam próximos dos valores do gabarito (diferença explicada se não ficarem).
- [ ] O total de OS na entrada bate com saída + removidas, registradas no log.

---

## 7. Fase 2: gerador de preventivas (`src/preventivas.py`)

**Ganho para o programador:** não confere plano por plano o que venceu; recebe a lista e o CSV de OS a abrir, sem duplicar as que já existem.

Cruza `plano_preventiva` com a última execução de cada plano e gera a lista da semana:
- **Vencendo** nos próximos 7 dias.
- **Atrasadas**, com dias de atraso.
- Horas necessárias por especialidade, comparadas com a capacidade.

Saída: nova aba no relatório e um CSV pronto para virar OS.

**Aceite**: um plano com última execução conhecida aparece no dia certo; atrasos são calculados corretamente nos testes.

---

## 8. Fase 3: programador semanal (`src/programacao.py`)

**Ganho para o programador:** não encaixa OS por técnico e por dia; recebe a semana montada, mantendo as datas que ele já prometeu, e uma aba "Decidir" só com o que depende dele.

Entrada: OS abertas (corretivas + preventivas da fase 2) e técnicos disponíveis.

1. **Versão 1, regra simples**: ordenar por prioridade, criticidade e idade; alocar ao técnico da especialidade certa com horas livres.
2. **Versão 2, otimização** com `pulp`: maximizar o valor das OS atendidas respeitando as horas de cada técnico.
3. Comparar as duas versões no README.

Restrições: especialidade compatível; não passar das horas semanais; OS com status "Aguardando peça" não entram.

**Aceite**: nenhuma alocação viola as restrições; a programação sai em Excel por técnico e por dia; a primeira aba (Decidir) lista o que o programador precisa decidir.

---

## 9. Fase 4: classificador de texto das OS (`src/classificador.py`)

**Ganho para o programador:** não lê descrição por descrição para saber o que mais quebra. A classificação vira a aba "Onde agir primeiro" do relatório e destaca as falhas repetidas que pedem análise.

Transformar a descrição livre em **componente + problema + ação**.

1. **Versão por regras**: dicionário de palavras-chave e sinônimos (incluindo abreviações e erros comuns).
2. **Versão com IA (opcional)**: chamada a um modelo de linguagem por API, com a chave em `.env`. Avisar o custo estimado antes de rodar em lote. *Não feita por decisão do John (2026-12-18).*
3. Conferir com o gabarito do gerador (`gabarito_descricoes.csv`), em todas as corretivas com descrição útil. *Substitui as 100 OS classificadas à mão, por decisão do John.*

Referência: projeto Nestor, do NIST, que trata exatamente da marcação de texto de OS de manutenção.

**Aceite**: tabela de acertos; o README explica onde a versão por regras erra; o relatório ganha a aba de falhas repetidas.

---

## 10. Fase 5 (opcional): preditiva

Classificação de falha com a base pública AI4I 2020 (UCI). Só depois das fases 1 a 4. Deixar claro no README que a base é sintética e muito usada.

É a fase que **menos tira trabalho do programador** (a base não é da planta e não entra na rotina semanal); serve mais como estudo de portfólio. Se for feita, a saída útil para ele seria uma lista de equipamentos com risco de falha para antecipar na programação.

---

## 11. README (vitrine para o GitHub)

Atualizar ao fim de cada fase, nesta ordem:
1. Problema: o que o planejador faz à mão e quanto tempo isso leva.
2. Solução: o que o projeto automatiza.
3. Resultado: print do relatório e principais números.
4. Como rodar: instalação e comandos.
5. Premissas: dados sintéticos, definições dos indicadores.
6. Próximos passos.

---

## 12. Registro de decisões

Anotar aqui toda decisão de regra de negócio tomada durante o projeto (data, decisão, motivo).

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-18 | Repositório `Mazeik/mini-pcm` criado **privado**. | Tornar público quando a Fase 1 estiver pronta para o portfólio. |
| 2026-12-18 | CSVs em `dados/brutos/` usam `;` como separador, vírgula decimal e UTF-8 com BOM. | É o padrão do Excel em português: abre em colunas e com acentos certos. |
| 2026-12-18 | Gerador ajustado para ~44% da capacidade da equipe em OS (193 HH/semana) e backlog de ~1,7 semana no corte. | Com 10% de carga, backlog e programação ficariam vazios. As falhas (MTBF/MTTR verdadeiros) não mudaram. |
| 2026-12-18 | "Horas do período" do MTBF = **horas corridas** (24 h × 7 dias). | Igual à base usada pelo gerador; permite comparar direto com o gabarito. |
| 2026-12-18 | OS com horas marcadas como absurdas **ficam fora** dos indicadores de horas (% preventiva). Continuam nos dados e na aba Qualidade. | Não distorcer os indicadores sem excluir a linha. |
| 2026-12-18 | Backlog conta **todos os status não concluídos**: Aberta, Programada, Em execução e Aguardando peça. Aguardando peça aparece separado na aba Backlog. | É tudo o que a equipe ainda deve. |
| 2026-12-18 | Cumprimento da programação **exclui prioridade 1** (emergências) e OS canceladas. | Emergência nunca esteve na programação; inflaria o indicador. |
| 2026-12-18 | Falha ainda aberta conta tempo parado até o fim da janela de cálculo; falha que passa do fim da janela é cortada no fim. | Mesmo critério do gabarito. |
| 2026-12-18 | Disponibilidade calculada como (horas do período − tempo parado) ÷ horas do período. | É a mesma conta que MTBF ÷ (MTBF + MTTR), mas também funciona para equipamento sem falha (100%). |
| 2026-12-18 | Aderência à preventiva: no prazo = concluída até o fim do dia programado. Canceladas fora do denominador. "% preventiva" usa só o tipo Preventiva (preditiva não entra). | Leitura literal das fórmulas da seção 6.2. |
| 2026-12-18 | Horas absurdas = `horas_reais` acima de 5 × `horas_estimadas`. | Nos dados normais a razão nunca passa de 1,5; o erro típico (vírgula esquecida) multiplica por 100. |
| 2026-12-18 | Data_fim antes de data_inicio: datas **trocadas de volta** (corrigidas) e a linha fica marcada. | O erro típico é digitar uma data no campo da outra. |
| 2026-12-18 | Aba Equipamentos usa o **histórico completo** (104 semanas). | Em 12 semanas há poucas falhas por equipamento; o ranking ficaria sem sentido estatístico. |
| 2026-12-18 | Semana do relatório = última semana completa (segunda a domingo) antes da data mais recente de abertura de OS. | Os dados são uma "foto" tirada numa segunda-feira. |
| 2026-12-18 | Coluna `id_plano` adicionada ao `ordens_servico.csv` (preenchida só nas preventivas) e dados brutos regerados. Conferido: todos os outros valores e o gabarito ficaram idênticos. | Sistemas reais guardam o número do plano na OS; casar pela descrição seria frágil. |
| 2026-12-18 | Próximo vencimento = **dia** da última execução concluída (`data_fim`) + periodicidade. | Leitura literal da Fase 2 ("cruza o plano com a última execução"). |
| 2026-12-18 | Atrasada = vencimento antes do 1º dia da semana; Vencendo = vence entre o 1º e o 7º dia. Dias de atraso contados até o 1º dia da semana. | Semana de programação começa na segunda da "foto". |
| 2026-12-18 | Plano com OS de preventiva já aberta **entra na lista** (com o nº da OS) e nas horas, mas **não** vai para o CSV de OS a abrir. | Mostra toda a carga sem criar OS duplicada. |
| 2026-12-18 | Plano sem nenhuma execução registrada aparece como "Sem execução registrada" e conta como atrasado nas horas. | Não há como calcular o vencimento; precisa de atenção. |
| 2026-12-18 | No CSV de OS a abrir (desde 02/01/2027 a atrasada sem OS não vai mais para ele, só para a programação), atrasada é programada para o 1º dia da semana às 7h; vencendo, para o dia do vencimento às 7h. | Atrasada deve ser feita o quanto antes. |
| 2026-12-18 | Valor da OS (Fase 3) = peso da prioridade (P1=8, P2=4, P3=2, P4=1) × peso da criticidade (A=3, B=2, C=1). | Simples de explicar; a urgência pesa mais que o equipamento. |
| 2026-12-18 | Capacidade programável = **80%** das horas semanais de cada técnico (35,2 h); 20% de reserva. | Prática de PCM: deixar espaço para as emergências da semana. |
| 2026-12-18 | Uma OS vai para **um técnico só**; OS maior que a semana de um técnico fica fora, com o motivo "dividir em etapas". | Programação mais fácil de ler e de executar. |
| 2026-12-18 | Candidatas: OS Aberta, Programada ou Em execução (horas estimadas inteiras) + preventivas novas da Fase 2. Aguardando peça fica fora. | Restrição da seção 8; não há registro de horas já gastas nas OS em execução. |
| 2026-12-18 | Versão 1: entre os técnicos da especialidade, a OS vai para o que tem **mais horas livres**; empate fica com o primeiro da lista. | Equilibra a carga da equipe. |
| 2026-12-18 | Distribuição por dia: jornada de 8 h de segunda a sexta e 4 h no sábado (× 80%); as OS entram em ordem e podem continuar no dia seguinte. O turno do técnico não é usado. | 44 h em 6 dias, como na planta; turno não muda a alocação semanal. |
| 2026-12-18 | `pulp` fixado em versão 2.x (`pulp<3`). | A 2.x já traz o solver CBC; as versões novas exigem instalar outra biblioteca de solver. |
| 2026-12-18 | Princípio do projeto: **liberar tempo do programador de PCM** (seção 1). Revisão de todo o projeto por esse critério. | Pedido do John: o objetivo é o programador, não a carga dos técnicos. |
| 2026-12-18 | OS "Programada" ficam **fixas no dia prometido** e entram antes de todas as outras, iguais nas duas versões, mesmo valendo menos que uma OS solta. A ferramenta escolhe o técnico (as OS não têm técnico registrado): o da especialidade com mais horas livres no dia. | Desfazer datas combinadas com a produção desfaz o trabalho do programador. Emergências usam os 20% de reserva. |
| 2026-12-18 | Data prometida que já passou vai para a segunda; data no domingo vai para o sábado. As duas aparecem em "Para decidir". | Planta trabalha de segunda a sábado; a promessa vencida precisa da atenção dele. |
| 2026-12-18 | Se o dia prometido estiver cheio, a OS continua no dia seguinte; se não couber até sábado, é adiantada. Os dois casos geram aviso. | A OS nunca sai da semana em que foi prometida, e o programador sabe o que mudou. |
| 2026-12-18 | Versão entregue ao programador = **Otimização**. A regra simples fica só na aba Comparação. | Encaixa mais horas e devolve menos OS para ele decidir; duas programações completas dobravam a leitura. |
| 2026-12-18 | Programação abre na aba **"Para decidir"**: dividir em etapas, datas ajustadas, preventivas a abrir, OS que ficam para a próxima semana e problemas de dados novos. | Ele só revisa o que a ferramenta não resolve. |
| 2026-12-18 | Aba "Qualidade dos dados" mostra só problemas de OS **abertas ou concluídas na semana** do relatório; o resto vai para "Qualidade (histórico)". | Antes repetia 640 linhas de 2 anos toda semana. |
| 2026-12-18 | Fase 4: só a **versão por regras**; a versão com IA não será feita. | Decisão do John. |
| 2026-12-18 | Acerto do classificador medido contra o **gabarito do gerador** (`gabarito_descricoes.csv`), não em 100 OS classificadas à mão. Dados brutos regerados; conferido: os 5 arquivos anteriores ficaram idênticos. O README avisa que o gabarito usa as mesmas listas de palavras do dicionário. | Decisão do John: sem trabalho manual de classificação. |
| 2026-12-18 | Classificador só lê **corretivas**. Componente procurado no texto inteiro; problema e ação, só depois da TAG. Descrição marcada como inútil na limpeza fica sem classificação. | É nas corretivas que está o que quebrou; preventivas já têm a tarefa padronizada no plano. |
| 2026-12-18 | **Falha repetida** = mesmo equipamento e mesmo componente com **3 ou mais corretivas em 90 dias** (com ou sem parada). Entra em "Para decidir" como "Analisar falha repetida". Confirmado pelo John. | 18 itens na semana: lista curta e pega defeitos recorrentes antes de virarem parada. |
| 2026-12-18 | Fase 5: base AI4I 2020 baixada da UCI (CC BY 4.0, 510 KB) para `dados/externos/`, e `scikit-learn` instalado. | Autorizado pelo John. A licença permite guardar o arquivo no repositório, citando a fonte. |
| 2026-12-18 | Preditiva roda **à parte** (`python -m src.preditiva`), fora do `main.py`. | A base não é da planta; não deve entrar na rotina semanal do programador. |
| 2026-12-18 | Modelo = **árvore de decisão** de até 5 níveis, com 3 variáveis de engenharia (diferença de temperatura, potência, esforço), **sem peso extra para falhas**. Teste com 30% da base, estratificado, semente 42. | Regras legíveis para o programador. O peso extra pegaria 6 falhas a mais com 133 alarmes falsos a mais. |
| 2026-12-18 | 27 linhas incoerentes da AI4I (falha sem modo, modo sem falha) **marcadas, não excluídas**; o alvo é a coluna `Machine failure` original. | Regra 6 do projeto: marcar, não excluir. |
| 2026-12-18 | Repositório `Mazeik/mini-pcm` tornado **público**, depois das Fases 0 a 5. Antes, conferido: nenhum segredo, chave ou caminho local no histórico; só o e-mail noreply do GitHub. | Pedido do John: vitrine para o portfólio. |
| 2026-12-18 | Arquivo de saída aberto no Excel: grava com sufixo de hora (`_15h36`) e avisa, em vez de parar. | Um relatório esquecido aberto derrubava a execução agendada. |
| 2026-12-20 | **D1** Calendário da planta: segunda a sábado, das 06:00 às 22:00 (96 h por semana); domingo parado. Gerador e indicadores usam `src/calendario.py`. | Os dados tinham OS programadas no domingo e falhas às 3 h da manhã numa planta de 2 turnos. |
| 2026-12-20 | **D2** MTBF do gerador convertido para horas de operação (parâmetro × 96/168); as falhas são sorteadas em horas de operação e o reparo de emergência em horas de relógio. Trabalho planejado só no horário da planta. Dados brutos regerados (5.408 OS, antes 5.410; mesmas quantidades de defeitos, exceto 156 descrições inúteis, antes 157). Carga continua em 43% da equipe; backlog no corte subiu de 1,70 para 2,06 semanas (o trabalho planejado agora para à noite e no domingo). Não recalibrado. | Mantém o número de falhas por semana e a carga da equipe. |
| 2026-12-20 | **D3** Nos indicadores, o tempo parado conta só a parte dentro do horário de operação. **Substitui** a decisão de 2026-12-18 de usar horas corridas. No CSV, `tempo_parado_h` continua sendo o tempo de relógio. | É o que de fato tirou produção. |
| 2026-12-20 | **D4** Menos de 10 falhas = "poucas falhas" na coluna "Base do MTBF". O equipamento continua no ranking. | Contra o parâmetro verdadeiro, MTBF com menos de 10 falhas errou até 61%. |
| 2026-12-20 | **D5** Classificador medido também em 30 frases novas (`tests/dados/frases_novas.csv`), escritas pelo Claude no estilo de técnicos, a pedido do John. Medido **antes** de ajustar o dicionário (3 de 30) e depois (25 de 30, não é teste). | O gabarito do gerador usa as mesmas palavras do dicionário. |
| 2026-12-20 | **D6** README ganha a seção "Como foi feito": rascunho do Claude, revisado pelo John antes do merge. `CLAUDE.md` continua público. | Transparência: o histórico mostra que o código foi escrito com o Claude Code. |
| 2026-12-20 | Indicadores das 12 semanas **somam** falhas, horas e OS do período (MTBF, MTTR, disponibilidade, % preventiva, aderência, cumprimento); falhas = média por semana; backlog = média das fotos semanais. | A média de 12 MTBFs semanais inflava o MTBF em 27% e ignorava a semana sem falha. |
| 2026-12-20 | Foto = segunda-feira 00:00 do dia da exportação (ou antes); `main.py --foto AAAA-MM-DD`, padrão = hoje. **Substitui** a decisão de 2026-12-18 (semana pela última abertura de OS). | Com exportação no meio da semana, a regra antiga pegava a semana corrente incompleta. |
| 2026-12-20 | Coluna `executantes` (1 ou 2) no `ordens_servico.csv`. A OS vai para esse número de técnicos da especialidade, cada um com HH ÷ executantes, nos mesmos dias; sem horário comum, aviso "Dupla em dias diferentes". **Substitui** a decisão "uma OS vai para um técnico só". | Melhorias de dupla viravam "dividir em etapas", a recomendação errada. |
| 2026-12-20 | Envelhecimento: a OS sobe 1 nível de prioridade a cada 28 dias na fila, até P2; o valor da OS usa essa prioridade. "Urgente fora da semana" continua olhando a prioridade original. | Sem isso, OS de prioridade 4 nunca era programada (uma tinha 277 dias). |
| 2026-12-20 | Limpeza: TAG aceita espaço, sublinhado, ponto e travessão como separador e uma letra no fim (`M-201A`); números digitados com ponto são convertidos; descrição feita só de palavras genéricas é inútil. Antes do ajuste: 1 de 9 variantes novas. | Erros comuns em exportações reais que o gerador não produz. |
| 2026-12-20 | Classificador: componente e ação procurados primeiro no último trecho da frase (depois da última vírgula); termo genérico no fim ("sensor") cede ao específico do texto ("sensor de presença"). | É no último trecho que o técnico diz o que fez. |
| 2026-12-20 | Preditiva: versão com peso extra calculada no código e mostrada (137 alarmes falsos), sem ser entregue. Números no formato brasileiro. | Todo número do README sai de um comando. |
| 2026-12-20 | Texto "Como foi feito" aprovado pelo John, sem a parte "o que eu aprendi"; o README diz que o projeto é um **modelo** para ser adaptado a uma empresa ou pessoa. Merge de `melhorias-revisao-2` na `main`. O branch `melhorias-revisao` (outro chat, 18–19/12) fica no GitHub sem merge. | Decisão do John. |
| 2026-12-21 | **Correções, D1** (aceita pelo John; vale quando a etapa correspondente for implementada): Falha concluída sem tempo parado conta como falha, mas fica fora do tempo parado e do MTTR; vai para a aba Qualidade e o Resumo mostra quantas são. Não estimar pela data de fim. | A OS costuma ser fechada dias depois do reparo. |
| 2026-12-21 | **Correções, D2** (aceita pelo John; vale quando a etapa correspondente for implementada): Dupla em especialidade sem 2 técnicos no mesmo turno é mantida e avisada em "Para decidir" como "Dupla em turnos diferentes". | Proibir deixaria essas OS sem execução. |
| 2026-12-21 | **Correções, D3** (aceita pelo John; vale quando a etapa correspondente for implementada): Emergência (P1) não desloca OS já prometida: aparece em "Urgente fora da semana" e usa a reserva de 20%. | Mantém o que foi combinado com a produção. |
| 2026-12-21 | **Correções, D4** (aceita pelo John; vale quando a etapa correspondente for implementada): Paradas sobrepostas do mesmo equipamento são uma falha só, da primeira abertura até o último fim. | Duas OS da mesma parada contavam em dobro. |
| 2026-12-21 | **Correções, D5** (aceita pelo John; vale quando a etapa correspondente for implementada): OS com TAG fora do cadastro recebe criticidade B provisória, com aviso. | Não travar a programação por cadastro incompleto. |
| 2026-12-21 | **Correções, D6** (aceita pelo John; vale quando a etapa correspondente for implementada): Semana programada: exportação na segunda = a semana que começa; de terça a domingo = a próxima. `--programar AAAA-MM-DD` escolhe outra. | Exportar na sexta programava a semana que estava acabando. |
| 2026-12-21 | **Correções, D7** (aceita pelo John; vale quando a etapa correspondente for implementada): Preventiva que vence no domingo vai para o sábado anterior. | Para não vencer. |
| 2026-12-21 | **Correções, etapa 2:** falha conta no período em que a parada **começa**; o tempo parado conta em todos os períodos que a parada atravessa, mesmo sem falha nova. Sem `tempo_parado_h` e não concluída = ainda parada. Numa janela curta, disponibilidade não é exatamente MTBF ÷ (MTBF + MTTR). **Completa** as decisões de 2026-12-18 sobre falha aberta. | A parada longa sumia depois da 1ª semana e a OS concluída sem tempo parado contava como parada até hoje. |
| 2026-12-21 | **Correções, etapa 3:** a otimização resolve por níveis da prioridade **original**: primeiro o máximo em P1, depois em P2, depois o total. Dupla no mesmo turno: a otimização proíbe a mista quando a especialidade tem 2 técnicos no mesmo turno; nas OS prometidas e na regra simples, a mista é a última opção e é avisada. | Cinco P3 podiam vencer uma P1, e 13 das 18 duplas juntavam turnos diferentes. |
| 2026-12-21 | **Revisão da parada 1:** `tempo_parado_h` igual a zero numa falha vale como **vazio** (não preenchido): ainda parada, se a OS está aberta; duração desconhecida (D1), se concluída. | Zero é o valor padrão do campo; a caldeira parada aparecia com 100% de disponibilidade. |
| 2026-12-21 | **Revisão da parada 1:** OS de parada ainda aberta em equipamento que falhou de novo: a D4 é mantida (uma falha só) e a OS antiga aparece em "Para decidir" como "Parada aberta com falha nova". | A OS esquecida aberta escondia as falhas novas sem ninguém saber. |
| 2026-12-21 | **Revisão da parada 1:** na distribuição por dia, depois das prometidas entram as P1, depois as P2 e só então o resto (duplas antes das individuais dentro de cada nível). Prioridade 1 ou 2 que fica fora da semana aparece sempre em "Urgente fora da semana", com o motivo no detalhe. | Uma P1 caía na quinta, atrás de duplas P3. |
| 2026-12-21 | **Revisão da parada 1:** a dupla mista só é proibida se algum turno tem técnicos suficientes **com capacidade na semana** para a OS (férias = 0 h não conta). A conferência final da otimização verifica isso. **Completa** a D2. | Um técnico de férias deixava 8 das 9 duplas de elétrica de fora. |
| 2026-12-21 | **Revisão da parada 1:** falha em TAG fora do cadastro continua fora dos indicadores, e o Resumo mostra quantas são. | Sem o cadastro não há horas de operação para ela; antes ela sumia sem aviso. |
| 2026-12-21 | **Correções, etapa 4:** problema e ação negados são ignorados (`sem`, `nao`, `nem`, `nenhum` antes do termo, pulando palavras de ligação; "sem ruído e vibração" nega os dois). Termos que começam com negação ("sem pressão", "não liga") continuam valendo, e o componente não é afetado. | "sem vazamento" era contado como vazamento. |
| 2026-12-21 | **Correções, etapa 5:** a semana programada é separada da semana do relatório (D6). OS prometida entre o dia da exportação e a semana programada fica fora (ainda no prazo); o terminal diz quantas são, e a preventiva ligada a ela ganha uma observação. Preventivas, idade das OS e nomes dos arquivos de programação usam a semana programada. | Exportar na sexta programava a semana que estava acabando. |
| 2026-12-21 | **Correções, etapa 6:** a entrada aceita UTF-8 ou ANSI e datas `AAAA-MM-DD` ou `DD/MM/AAAA`. A rotina **para com mensagem** se faltar coluna, se uma data for ilegível, se o cadastro tiver TAG repetida ou criticidade fora de A/B/C, ou se uma OS em aberto estiver sem data de abertura ou sem prioridade de 1 a 4. Criticidade minúscula é corrigida. Planta, calendário, pesos e limites em `src/configuracao.py`; conferência com o gabarito em `python -m src.conferencia`. | Arquivo de outro sistema não pode gerar número errado em silêncio. |
| 2026-12-21 | **Revisão da parada 2:** OS prometida para depois da semana programada fica **fora** da programação, com a data mantida; o terminal diz quantas são e a preventiva ligada a ela ganha uma observação. | Uma OS prometida para janeiro era puxada para a semana atual, sem aviso. |
| 2026-12-21 | **Revisão da parada 2:** a D6 continua, e a tarefa agendada usa `--programar atual`: programa sempre a semana em que roda. | Se a tarefa de segunda só rodasse na terça, a semana atual ficava sem programação. |
| 2026-12-21 | **Revisão da parada 2:** grafias de status, tipo, parada e especialidade são padronizadas e vão para o log. Status, tipo ou parada desconhecidos, e números ilegíveis ou ambíguos (`3h`, `1.234`), **param a rotina** com a linha ou a OS. Parada vazia continua valendo como "não parou". Datas de `--foto` e `--programar` seguem a regra dos arquivos (dia antes do mês). | `Sim` no lugar de `S` dava 0 falhas e 100% de disponibilidade. |
| 2026-12-21 | **Revisão da parada 2:** a negação não atravessa a vírgula, e depois de "e" só passa para um termo da mesma forma ("sem ruído e vibração", mas não "sem ruído e vazando"). | "não está vazando" contava como vazamento, e "sem ruído e vazando" escondia um vazamento real. |
| 2026-12-21 | **Item 8 da revisão da parada 2:** OS concluída sem data de fim **sai do backlog** e vai para a aba Qualidade (na da semana, se aberta nas últimas 12 semanas). A data não é estimada. A preventiva dela continua na lista com o aviso "Conferir antes de abrir", mas fora do CSV de OS a abrir. Na aderência e no cumprimento, continua contando como não cumprida. | Ela contava como serviço por fazer, e a preventiva já executada era aberta de novo. |
| 2026-12-21 | **Item 8 da revisão da parada 2:** OS sem o número de `executantes` (coluna ausente, vazia ou zero) conta como de 1 técnico, com aviso no terminal e em "Para decidir". | Sem a coluna, as duplas sumiam sem ninguém perceber. |
| 2026-12-21 | **Travas de entrada, valores impossíveis:** a rotina para, sem gravar nada, se houver horas ou custo negativos, número de executantes quebrado, abertura, início ou fim depois do dia da exportação, OS em aberto acima de 500 HH, OS sem número, técnico com horas vazias ou fora de 0 a 60 ou com código repetido, e plano repetido, sem periodicidade ou sem horas. Limites propostos pelo Claude; a ajustar com dados reais. | Um técnico com horas vazias recebia 85 h na semana, "sem violar restrições". |
| 2026-12-21 | **Travas de entrada, dados suspeitos:** a rotina também para se nenhuma OS foi aberta nos 7 dias antes da exportação, se mais de 5% das OS da última execução sumiram ou se mais de 5% das OS das últimas 12 semanas têm TAG fora do cadastro. O programador pode liberar com `--mesmo-assim`, que não vai na tarefa agendada. **Substitui** o aviso de exportação antiga. | Uma exportação de 3 semanas atrás mandava abrir 57 preventivas, e 56 já tinham OS; o aviso no terminal ninguém vê na tarefa agendada. |
| 2026-12-21 | **Saídas protegidas:** os arquivos da semana são trocados só se todos ficarem prontos; a versão anterior vai para `saidas/anteriores/` e não é apagada sozinha. Texto que começa com `=` fica como texto no Excel e ganha apóstrofo no CSV. Toda execução vai para `saidas/execucoes.log`, e a parada cria `ATENCAO_A_ROTINA_PAROU.txt`. | Rodar de novo apagava as anotações do programador, e na tarefa agendada ninguém via o erro. |
| 2026-12-21 | **Gerador:** `gerar_dados.py` para se `dados/brutos/` tiver algo diferente dos dados de exemplo; `--sobrescrever` libera. | Ele apagava uma exportação real sem perguntar. |
| 2026-12-21 | **Feriados** (lista vazia por padrão): saem das horas de operação e da jornada; a capacidade da semana diminui na proporção. OS prometida para feriado vai para o próximo dia com horas, com aviso; preventiva que vence em feriado recua para o dia de trabalho anterior (ou avança, se não houver na semana). Regra proposta pelo Claude, a pedido do John de seguir sem consulta. | A planta parada não produz nem tem técnico disponível. |
| 2026-12-21 | **Adaptação a outra empresa:** colunas e valores convertidos em `src/configuracao.py`; `MOSTRAR_NOMES = False` troca o nome do técnico pelo código nos relatórios. Dados reais nunca entram neste repositório: a empresa usa uma cópia separada (`docs/implantacao.md`). | O repositório é público e serve de portfólio. |
| 2026-12-30 | **Conferência de entrada refeita:** a OS concluída também é conferida. Os casos de campo vazio, zero ou contraditório listados em `src/ressalvas.py` são marcados; o caso vai para a aba Qualidade e aparece no Resumo e no terminal com a quantidade. Nada é corrigido nem excluído, e o indicador não muda. Aprovado pelo John no cartão de decisão. | A revisão de 30/12 achou 9 erros graves em que o indicador mudava sem aviso: a conferência só cobria as OS em aberto. |
| 2026-12-30 | **Conferência de entrada:** TAG do cadastro e dos planos segue a mesma padronização da TAG das OS, e o `id_plano` da OS é comparado sem maiúsculas, espaços e hífens. TAG vazia ou repetida no cadastro, e planos que só diferem na grafia, param a rotina. Prioridade desconhecida para a rotina também na OS concluída; vazia, é marcada. | `TQ103` no cadastro dava 0 falhas ao tanque, e `pp-001` na OS mandava abrir 90 preventivas em vez de 2. |
| 2026-12-30 | **Conferência de entrada:** OS em aberto com data de fim continua no backlog e não conta como concluída (vale o status). Estimativa zero e horas reais zero valem como vazias. | Completa a decisão de 2026-12-18 (o backlog conta todos os status não concluídos) e a de 2026-12-21 (zero é o valor padrão do campo). |
| 2026-12-30 | **Conferência de entrada (limite novo, confirmado pelo John):** a rotina para se mais de 5% das preventivas das últimas 12 semanas tiverem `id_plano` vazio ou desconhecido; `--mesmo-assim` libera. | Mesmo limite da TAG fora do cadastro. Sem o plano, a última execução se perde. |
| 2026-12-30 | **Conferência de entrada:** tempo parado e horas suspeitas geram só aviso e **continuam na conta**. Confirmado pelo John. | Tirar da conta esconderia uma parada longa real. |
| 2026-12-30 | **Feriados:** a regra de 2026-12-21, proposta pelo Claude, foi confirmada pelo John. Nada muda no código. | Ela tinha entrado sem consulta. |
| 2026-12-30 | **Bloqueio para dados reais:** OS cancelada com serviço feito, tipo que contradiz o código do plano e data de abertura ou programada impossível ainda mudam indicadores ou a lista de preventivas sem aviso. Não corrigir agora; até resolver, nada de indicador ou lista de preventivas com dados reais. Primeiro medir uma exportação real (com autorização da empresa), depois fazer a conciliação por indicador: quantas OS entraram, quantas ficaram fora e por quê. Aprovado pelo John. | Listar erros um a um não ataca a causa; a medição mostra quais acontecem de verdade. |
| 2026-12-30 | **Histórico de manutenções:** Excel separado do relatório semanal, com ficha por equipamento, linha do tempo e causas e custo. Falhas e horas paradas são as do relatório, no mesmo período; a linha do tempo e o custo têm todas as OS da base. Fora: estoque de peças, custo de mão de obra, Power BI e dados reais. Aprovado pelo John. | O programador procurava OS por OS o que já foi feito em cada máquina. |
| 2026-12-30 | **Histórico, custo:** OS com custo zero entra na soma, e a quantidade aparece ao lado do custo; o custo vazio é contado à parte. Aprovado pelo John. | 2.103 das 5.408 OS (39%) têm custo zero, e não dá para saber se não houve material ou se ninguém lançou. |
| 2026-12-30 | **Histórico, causa:** vazia ("não informada") e "desconhecida" ficam no Pareto, com a quantidade. Sem a coluna `causa_falha` ou `custo_material`, a rotina para. Aprovado pelo John. | Esconder a causa que falta faria as outras parecerem maiores. |
| 2026-12-30 | **Histórico, regras propostas pelo Claude e confirmadas pelo John:** (1) parada que junta OS com causas diferentes aparece como "mais de uma causa"; (2) o custo soma OS em aberto e cancelada, com o valor separado por situação. Nos dados de exemplo, nenhuma parada junta causas e o custo das canceladas é zero. | (1) Não dá para saber quantas horas são de cada causa. (2) É o que fecha com o total da base. |
| 2026-12-30 | **Bloqueio para dados reais, ampliado:** além das três contradições acima, também bloqueiam: datas exportadas sem hora, exportação só dos últimos meses na primeira execução e OS em aberto sem horas previstas (prova em `docs/revisoes.md`). Registrar agora e corrigir depois de medir uma exportação real. Aprovado pelo John. | Um teste com uma exportação fictícia, no formato de outro sistema, gerou Excel de aparência normal com número errado. |
| 2026-12-30 | **Dados ruins na programação e nas preventivas (passo 1):** geram aviso no Resumo e, OS a OS, em "Para decidir": OS cancelada com data de fim, horas reais ou tempo parado; tipo que contradiz o código do plano; data programada antes da abertura ou mais de 1 ano depois da exportação; abertura há mais de 10 anos. Abertura depois da exportação continua parando a rotina. Nada é corrigido, e a programação não muda. Critérios e limites aprovados pelo John; os limites são sugestão do Claude, sem dado real, e ficam em `src/configuracao.py`. | Aceitar dado ruim sem avisar é falha do programa, seja qual for o sistema. **Substitui** o "não corrigir agora" das duas decisões "Bloqueio para dados reais". |
| 2026-12-30 | **Passo 1, exportação:** OS em aberto sem horas previstas aparece ao lado do backlog; exportação que não cobre a maior periodicidade dos planos gera aviso (a cobertura é medida pelas OS concluídas, sem o 1% mais antigo); falha aberta exatamente às 00:00 conta como data sem hora, e o aviso diz que o MTTR tende a ficar **menor** (não vale para planta 24 h, 7 dias). Critérios aprovados pelo John; a forma de medir é do Claude. | Uma OS antiga solta esconderia a exportação curta, e o aviso antigo sobre o MTTR dizia o sentido contrário. |
| 2026-12-30 | **Passo 1, trava:** se mais de 5% das OS das últimas 12 semanas tiverem status, tipo ou data contraditória (os três casos somados, cada OS uma vez), a rotina para; `--mesmo-assim` libera. Aprovado pelo John. | Muitos casos juntos mostram exportação ou conversão errada, e não um erro de digitação. |
| 2026-12-30 | **Passo 1, ajuste 1 da pesquisa:** data de abertura, início ou fim depois da exportação continua **parando** a rotina, e `--mesmo-assim` não libera. Aprovado pelo John. | Os sistemas de manutenção costumam bloquear data real no futuro; trocar a parada por aviso enfraqueceria a trava de 21/12. |
| 2026-12-30 | **Passo 1, ajuste 2 da pesquisa:** código de plano `000000` (ou outro de `CODIGOS_SEM_PLANO`, em `src/configuracao.py`) conta como OS sem plano. Aprovado pelo John. | O TOTVS Protheus grava as corretivas no plano 000000: todas pareceriam contradição. |
| 2026-12-30 | **Passo 1, ajuste 3 da pesquisa:** OS programada antes da abertura e OS cancelada só com data de fim (sem horas e sem tempo parado) geram aviso, mas **não contam nos 5%** que param a rotina. O limite da data programada é o maior entre 1 ano e a maior periodicidade dos planos. **Completa** a trava do passo 1. Aprovado pelo John. | Emergência é registrada depois do serviço, o sistema pode gravar no fim a data do cancelamento, e um plano de 2 anos gera data distante e correta. |
| 2026-12-30 | **Limitação aceita:** ano de abertura anterior a 1678 derruba a rotina com mensagem em inglês, sem dizer a OS; nada é gravado. Não corrigir. Decisão do John. | A base a ser usada não terá datas tão antigas. |
| 2026-12-30 | **Planta 24 h (passo 2):** a planta fictícia opera 24 h, todos os dias (168 h por semana). **Substitui** a D1 de 2026-12-20. Dados brutos regerados: 5.410 OS, antes 5.408. Aprovado pelo John. | A manutenção que o projeto quer imitar trabalha 24 h, em turnos. |
| 2026-12-30 | **Escala dos técnicos:** com `escala.csv`, a programação só usa cada técnico nos dias e nas horas dele, com a mesma reserva de 20%. Nenhuma escala fica no código. Sem o arquivo, vale `JORNADA_DIA`, com aviso. **Completa** a distribuição por dia de 2026-12-18. Aprovado pelo John. | A escala real só será conhecida na implantação, e deve ser de 12 h. |
| 2026-12-30 | **Escala, turno da noite:** as horas ficam no dia em que o turno começa. Confirmado pelo John em 30/12/2026. | Dividir na meia-noite faria um turno de 12 h parecer dois meios dias. |
| 2026-12-30 | **Escala, erros:** técnico desconhecido, horas vazias ou fora de 0 a 24, dia repetido, mais de 60 h na semana, horas para quem está de férias ou semana sem nenhuma linha param a rotina, antes de gravar. Dia que falta conta como **folga**, com aviso. Confirmado pelo John em 30/12/2026. | Programar quem não está na planta é pior do que deixar horas livres. |
| 2026-12-30 | **Domingo:** OS prometida ou preventiva que vence no domingo fica no domingo se alguém da especialidade trabalha nesse dia. Se não, a prometida é adiantada, com aviso, e a preventiva vai para o último dia com equipe antes de vencer. **Substitui**, para quem trabalha no domingo, a D7 e a regra de 2026-12-18. Aprovado pelo John, inclusive a mudança de dia da OS prometida para a folga da especialidade. | A folga da especialidade impede manter o domingo sem descumprir a escala. |
| 2026-12-30 | **Dupla com escala:** os dois fazem a OS nos mesmos dias, no mesmo turno e com as mesmas horas por dia. Dupla de dia e noite só quando nenhum turno dá conta (D2), com aviso. A otimização escolhe a equipe pelas horas em comum, e a conferência é feita de novo no resultado pronto (`verificar_escala`). | Dois técnicos do mesmo turno em turmas alternadas nunca se encontram. |
| 2026-12-30 | **Escala, P1 e P2:** entre equipes com o mesmo valor, a otimização escolhe a que trabalha mais cedo. Confirmado pelo John em 30/12/2026. | A emergência podia cair com quem só volta na quinta. |
| 2026-12-30 | **Horas da equipe:** a programação usa a escala da semana; o backlog e a ocupação das preventivas continuam com `horas_semana` (média da escala). Feriado sai só das horas de operação quando há escala. | No 12 x 36, uma semana tem 48 h e a outra 36 h: o backlog oscilaria sem o trabalho mudar. |
| 2026-12-30 | **Datas sem hora em planta 24 h:** a falha às 00:00 é avisada se as outras datas da OS também vieram às 00:00, ou se o mesmo equipamento tem outra falha às 00:00 do mesmo dia. O aviso aparece ao lado do MTBF e do MTTR. | Em planta 24 h uma falha à meia-noite é possível, então 00:00 sozinho não basta. |
| 2026-12-30 | **Backlog com exportação curta (dois limites novos, confirmados pelo John):** avisa se a exportação cobre menos de 350 dias (`DIAS_MINIMOS_DO_BACKLOG`), ou se a OS em aberto mais antiga tem 80% ou mais da idade da exportação (`FILA_PERTO_DO_CORTE`). Não avisa se há OS em aberto bem mais antigas que o histórico: elas foram exportadas à parte. | Com 200 dias, o backlog caía de 2,06 para 1,73 sem aviso. O arquivo não diz o que falta nele: o aviso é um indício. |
| 2026-12-30 | **Fim sem hora:** data de fim às 00:00 do mesmo dia do início não é mais tratada como data invertida. | Gerava aviso falso sobre o MTTR. |
| 2026-12-30 | **Equipe da planta fictícia:** 12 x 36, os mesmos 10 técnicos e turnos, em duas turmas; 42 h por semana, antes 44 h. Confirmado pelo John em 30/12/2026; fácil de trocar. | Ter gente em todos os turnos mudando o mínimo. |
| 2026-12-30 | **Nova referência** (`main.py --foto 2026-12-14`): 433 testes; 64 OS, 262,5 h, valor 330, 46 de 46 prometidas. Antes: 65 OS, 299,0 h, valor 350, 45 de 45, que o código novo repete com a base antiga. Cada diferença está em `docs/planta-24h.md`. Os testes com conta à mão de 96 h fixam o calendário de 2 turnos (`tests/conftest.py`). | A base mudou, e não o cálculo. |
| 2026-12-30 | **Tempo da otimização:** cada especialidade é resolvida em separado, com 60 s no total (`SEGUNDOS_DA_OTIMIZACAO`). Se o tempo acaba, vale a melhor programação achada, nunca pior que a da regra simples, com aviso no terminal e em "Para decidir". Restrições e datas prometidas valem sempre. Correção pedida pelo John; o valor de 60 s é proposta do Claude, a confirmar. | Com 20 técnicos, a rotina não terminava em 4 minutos: quase todo o tempo ia para provar que a solução era a melhor. |
| 2026-12-30 | **Preventiva nova:** fica no dia em que vence (a atrasada, no primeiro da semana). Sem espaço, vai para o dia livre mais perto **antes** do vencimento e, se não houver, para os primeiros dias livres. Toda mudança aparece em "Para decidir" como "Preventiva mudou de dia", com o motivo. O CSV de preventivas a abrir usa a data da programação; a que não coube na semana sai sem data, com aviso. Mudança com aviso autorizada pelo John; a ordem dos dias é do Claude. | A preventiva mudava de dia sem aviso, e o CSV dizia uma data e a programação outra. |
| 2026-12-30 | **Motivo da data ajustada:** "dia já cheio" só aparece quando as OS prometidas ocuparam as horas do dia. Os outros motivos têm texto próprio: folga da especialidade, feriado, técnicos em turnos diferentes, técnicos de menos no dia ou horas livres que não bastam para a OS inteira. | O motivo errado levava o programador a procurar espaço num dia vazio. |
| 2026-12-30 | **Datas sem hora em planta 24 h:** o aviso vale para MTBF, MTTR e disponibilidade: os três tendem a ficar maiores que o real. | Quando duas falhas viram uma só, sobra a duração da mais longa. |
| 2026-12-30 | **Inspeções legais (NRs), passo 3:** a planilha de planos ganha a coluna "inspeção legal (NRs)" (S ou N); sem ela, a rotina funciona e avisa. A inspeção legal entra na programação antes de todas as outras, menos emergência (P1) e OS já prometida. Se não couber até o vencimento, vai para o topo de "Para decidir", com o motivo. O relatório lista as vencidas e as que vencem em 90, 60 e 30 dias; sem data da última execução, a inspeção aparece como "vencimento desconhecido", nunca como em dia. Sem nenhuma marcada, a referência não muda. Aprovado pelo John, que pediu o nome "inspeção legal (NRs)" em todo texto que o usuário lê. | Inspeção obrigatória por lei vencida é risco de segurança e de interdição. Quais equipamentos se enquadram e os prazos são do Profissional Habilitado. |
| 2026-12-30 | **Inspeções legais (NRs), regras confirmadas pelo John em 30/12/2026:** (1) célula vazia conta como N, com aviso, e valor diferente de S ou N para a rotina; (2) os prazos do relatório contam do dia da exportação, em faixas de 0 a 30, 31 a 60 e 61 a 90 dias; (3) a vencida, a de vencimento desconhecido e a que vence até o fim da semana vêm primeiro; (4) a nova fica no dia do vencimento, e a vencida ou desconhecida vai para os primeiros dias; (5) a prometida para depois do vencimento mantém a data e aparece no topo de "Para decidir". | Os critérios aprovados não dizem o que fazer nesses casos. |
| 2026-12-30 | **Resposta do otimizador conferida:** a solução só vale se respeitar todas as restrições na conta refeita; senão, é calculada de novo e, se continuar errada, fica a anterior. | O otimizador já devolveu resposta inválida como "ótima". |
| 2026-12-30 | **Preventiva nova que termina depois do vencimento** gera aviso, mesmo começando no dia certo. **Completa** a regra "Preventiva nova". | Só o primeiro dia era conferido. |
| 2026-12-30 | **Referência do passo 3:** 486 testes; os mesmos 64 OS, 262,5 h, valor 330 e 46 de 46 prometidas. | A base de exemplo não tem inspeção marcada. |
| 2026-12-31 | **Inspeções legais (NRs), prioridade:** só passa na frente das OS comuns a inspeção que vence em até 21 dias da exportação (`DIAS_PRIORIDADE_LEGAL`), a vencida e a de vencimento desconhecido. As outras disputam vaga como uma OS comum. **Substitui**, no passo 3, "antes de todas as outras". Decisão do John ("2 semanas, 3 semanas"); o número 21 é a leitura do Claude. | Uma inspeção que só vencia em 300 dias tirava a vaga de uma P2 da semana. |
| 2026-12-31 | **Inspeções legais (NRs) já prometidas** não passam na frente das outras OS prometidas: a ordem entre as prometidas é a de sempre. | A marca mudava a divisão entre os técnicos e podia tirar da semana uma emergência ou outra promessa. |
| 2026-12-31 | **Especialidade de folga ou férias a semana toda** tem motivo próprio, e não "dividir em etapas"; a OS prometida vai para "Data prometida não cabe". | O motivo errado mandava dividir uma OS de 2 h. |
| 2026-12-31 | **Planta fictícia com 5 inspeções marcadas** (2 da caldeira, 1 de cada compressor e 1 da empilhadeira), só como exemplo. `dados/brutos/` regerado: só mudou a coluna nova de `plano_preventiva.csv`. Autorizado pelo John. | Mostrar a função nos Excel do repositório. |
| 2026-12-31 | **Referência com as inspeções marcadas:** 510 testes; os mesmos 64 OS, 262,5 h, valor 330 e 46 de 46. "Para decidir" passa de 63 para 65 itens: as duas inspeções fora do prazo. | As duas inspeções da semana já estavam prometidas, então a programação não muda. |
| 2026-12-31 | **Falta de peça e inspeção sem OS, passo 4:** toda OS "Aguardando peça" aparece em "Para decidir", na ordem inspeção legal (NRs) com prazo apertado, equipamento parado, prioridade e idade, e o Resumo mostra a quantidade e as horas. Ela continua fora da programação. Inspeção legal (NRs) que vence em até 21 dias e não tem OS aberta aparece como "abrir OS". A mesma OS não aparece duas vezes pelo mesmo motivo. Fora: estoque, compra e previsão de chegada. Aprovado pelo John. | Essas OS ficavam fora da programação e ninguém era cobrado por elas. |
| 2026-12-31 | **Passo 4, leituras confirmadas pelo John em 31/12/2026:** (1) "horas paradas" são as horas previstas de serviço (homem-hora), como no backlog; (2) equipamento parado = corretiva com parada S e sem tempo parado, a regra dos indicadores; (3) a prioridade é a original da OS, sem o envelhecimento; (4) a idade conta até a segunda-feira da semana programada, com a data de abertura ao lado; (5) a inspeção sem peça que já venceu ou vence na semana aparece só no topo, por isso a lista pode ter uma OS a menos que o total; (6) a inspeção sem OS que vence na própria semana aparece como "Abrir preventiva no sistema". | Os critérios aprovados não definem esses termos; foram usadas as regras que já existiam. |
| 2026-12-31 | **Inspeções legais (NRs) vencidas em assunto próprio:** em "Para decidir", a que venceu antes do dia da exportação aparece como "Inspeção legal (NRs) vencida", no topo e sempre. "Fora do prazo" fica com a que ainda não venceu, mas não termina até o vencimento, e a de vencimento desconhecido continua separada. "Prazo apertado" passa a ser só a que ainda vai vencer, em até 21 dias. A programação não muda: vencidas e desconhecidas continuam com prioridade. Pedido do John. | Vencida é descumprimento que já aconteceu; as outras ainda dá para evitar. |
| 2026-12-31 | **Passo 4, repetição:** a inspeção legal (NRs) que está no topo de "Para decidir" não aparece de novo com o mesmo motivo em "Data prometida não cabe", "Urgente fora da semana", "Dividir em etapas", "Estimar horas da OS" ou "Sem técnicos suficientes". Com motivo diferente, continua nos dois lugares. A comparação só vale entre OS da programação, onde o número é único: outra OS com o mesmo número de uma inspeção não some da lista (corrigido em 31/12/2026). | A verificação do passo 3 achou a inspeção prometida duas vezes na lista. |
| 2026-12-31 | **Referência do passo 4:** 563 testes; os mesmos 64 OS, 262,5 h, valor 330 e 46 de 46. "Para decidir" passa de 65 para 74 itens: as 9 OS aguardando peça (158,0 h). | Nenhuma inspeção da base de exemplo vence em até 21 dias sem OS: a mais próxima vence em 24. |
| 2027-01-01 | **Execução interrompida:** a rotina registra o começo em `execucoes.log` e já cria o `ATENCAO_A_ROTINA_PAROU.txt`, que some quando os arquivos ficam prontos. Se a anterior começou e não terminou, a seguinte avisa no terminal e no registro. O README agenda com `pythonw.exe`, sem janela. Aprovado pelo John; criar o alerta já no começo é do Claude. | Fechar a janela da tarefa agendada matava a rotina sem registro e sem alerta, e as planilhas antigas pareciam novas. |
| 2027-01-01 | **Visual das três planilhas simplificado:** poucas colunas à vista (o resto recolhido na mesma aba), semana como data, avisos numa faixa no topo, descrição em letra normal com o original recolhido. Saem o % acumulado do custo, a linha de % preventiva do gráfico, as contagens zeradas e a aba Equipamentos do relatório (o histórico ganha a disponibilidade). Nenhum cálculo muda. Nas decisões anteriores, leia: "Qualidade dos dados" = **Corrigir dados**; "Qualidade (histórico)" = **Dados (histórico)**; "Equipamentos" e "Ficha por equipamento" = **Equipamentos**, no histórico; "Por técnico" e "Por dia" = **Quem faz o quê** e **Horas da equipe**. Aprovado pelo John. | Ele achou as planilhas pesadas, com informação demais, e não entendeu "2026-39" no gráfico. |
| 2027-01-01 | **Planilhas por decisão:** as três planilhas foram refeitas para o programador escolher, e não analisar. Programação = montar a semana, Relatório = como foi a semana, Histórico = planejar o mês, cada uma com a sua cor. Inspeções legais (NRs) e preventivas sem OS se decidem só na Programação. A aba Log sai (vira CSV), a Comparação fica oculta e não há gráficos. Nenhum cálculo muda. **Substitui** o visual da linha acima. Nas decisões anteriores, leia: "Para decidir" = **Decidir** e **Uma a uma**; "O que mais quebra" = **Onde agir primeiro**; "Backlog" = **Serviço em aberto**. Aprovado pelo John. | O John: "o que eu quero é o programador escolher, quero fazer isso ou aquilo. Não ficar analisando os dados". |
| 2027-01-01 | **Melhor ou pior que o normal:** a semana é "melhor" se está entre as 2 melhores das últimas 12 (`SEMANAS_EXTREMAS`, `SEMANAS_COMPARADAS`) e "pior" se está entre as 2 piores; empate que passe das 2 é "normal". Sem 12 semanas de histórico, "sem comparação ainda". Aceita pelo John. | Comparar "2" com "2,3" não dizia se a semana foi boa. |
| 2027-01-01 | **Resumo com inspeção legal (NRs) vencida:** enquanto houver uma, ele começa por esse alerta e não diz que a semana foi boa. Pedido do John. | Número bom não compensa descumprimento da lei. |
| 2027-01-01 | **Dia cheio:** menos de 1 h livre (`HORAS_LIVRES_DO_DIA`), já descontada a reserva de 20%. **Quem pode pegar mais serviço:** 5 h livres ou mais na semana (`HORAS_PARA_PEGAR_SERVICO`). Aceitas pelo John. | Sobra de minutos não serve para encaixar OS, e a lista curta mostra por quem começar. |
| 2027-01-01 | **Ordem dos defeitos repetidos:** primeiro os que pararam a máquina, depois mais corretivas, depois mais horas paradas; à vista, os 5 primeiros (`PRIMEIROS_DA_LISTA`). Aceita pelo John. | Parada pesa mais do que quantidade de consertos. |
| 2027-01-01 | **Recomendado por defeito repetido**, pela ação mais comum: troca = descobrir por que a peça não dura; ajuste = trocar a peça em vez de ajustar; lubrificação = trocar a peça em vez de lubrificar; reparo de conexão = revisar a parte elétrica. Aceita pelo John. | Repetir o que já não resolveu não é recomendação. |
| 2027-01-01 | **Recomendado por causa, no Histórico:** desgaste = ver se a peça precisa ser trocada mais cedo; elétrica = inspecionar a parte elétrica; lubrificação = rever o plano de lubrificação; operação = orientar os operadores; desconhecida = registrar a causa nas OS. Com menos de 10 paradas, só acompanhar. Aceita pelo John. | Com poucas falhas, a causa principal pode ser acaso (D4 de 2026-12-20). |
| 2027-01-01 | **Inspeção legal (NRs) que vai passar do prazo:** o programa procura, nas horas livres, a primeira vaga antes do vencimento e **só sugere**; a programação não muda. A mesma vaga não é oferecida a duas inspeções. Aceita pelo John. | O programador não precisa procurar a vaga à mão. |
| 2027-01-01 | **Inspeção legal (NRs) vencida em máquina com conserto em aberto:** a decisão avisa e recomenda "Não usar até inspecionar e fazer no dia marcado"; a alternativa é "Não usar e inspecionar depois dos consertos". Confirmada pelo John. | Inspecionar antes do conserto pode obrigar a inspecionar de novo. |
| 2027-01-01 | **Fórmulas no Excel:** permitidas só nas listas e nos contadores, sem macro. **Muda** a regra de não gravar fórmulas. Cada uma leva o resultado já calculado, para quem abre sem recalcular. Texto que vem do sistema e começa com `=` continua sendo texto. Aceita pelo John. | Sem fórmula, não há como escolher o técnico na própria planilha. |
| 2027-01-01 | **Textos corrigidos depois da verificação (nenhum cálculo muda; confirmados pelo John em 02/01/2027):** (1) a inspeção legal (NRs) que vence na semana e não tem OS aparece na decisão "Abrir OS de inspeção legal (NRs)", em vermelho, e não mais em "Preventivas sem OS"; se vence até o fim da semana seguinte, a outra saída é combinar outra data antes do vencimento, e não adiar. **Substitui**, só na planilha, a leitura (6) do passo 4. (2) A inspeção com decisão própria não recebe outra: nas demais, aparece "Seguir a decisão N". (3) Ações empatadas num defeito repetido: "Procurar a causa do defeito", sem dizer que uma delas não resolveu. (4) Serviço fora da semana com a máquina parada é avisado; a regra de urgência não muda. (5) Número vazio na semana é "Sem dados na semana", e não "Normal". | A verificação achou frases falsas ou que se contradiziam. |
| 2027-01-01 | **Defeitos repetidos, o que conta:** OS cancelada não conta; OS em aberto conta como defeito que voltou, mas não como conserto, e a frase separa os dois ("10 defeitos em 90 dias: 9 consertos feitos e 1 OS em aberto"). **Completa** a "Falha repetida" de 2026-12-18. Escolha do John no cartão. Na base de exemplo, 18 defeitos viram 15, e os 74 itens viram 71; a programação não muda. | A planilha chamava de conserto uma OS cancelada e recomendava com base nela. |
| 2027-01-01 | **"Não resolveu" só com prova (leitura do Claude, confirmada pelo John em 02/01/2027):** a ação mais comum é contada só entre as OS concluídas, e a frase e a recomendação dela só aparecem se o defeito voltou depois do fim desse conserto. Sem prova: "Procurar a causa do defeito". **Completa** o "Recomendado por defeito repetido" de 2027-01-01. | Uma troca que ainda não falhou era descrita como "Trocar não resolveu". |
| 2027-01-01 | **Textos da 3ª revisão como leigo (nenhum cálculo, recomendação ou regra muda; confirmados pelo John em 02/01/2027):** (1) "Procurar a causa do defeito" diz o motivo: as ações que não resolveram, uma a uma, ou por que ainda não dá para saber; no empate, só é citada a ação depois da qual o defeito voltou. **Substitui** a leitura (3) da linha "Textos corrigidos depois da verificação". (2) Conta sempre defeitos e, à parte, consertos feitos e OS em aberto. (3) A decisão dos defeitos conta peças. (4) A Uma a uma marca o que passa do vencimento; Preventivas diz onde cada caso se decide; Causas e custo diz o período. | Pedido do John: "resolva o que o leigo não consegue entender". |
| 2027-01-02 | **Troca que já falhou não é recomendada de novo:** se o defeito voltou depois de uma troca da peça e a ação mais comum é outra, o recomendado é "Procurar a causa do defeito", com as ações que não resolveram. Se a troca é a ação mais comum, continua "Descobrir por que a peça não dura" (leitura do Claude: já é procurar a causa). Só olha os 90 dias da lista e trocas com data do fim. **Muda** o "Recomendado por defeito repetido" de 2027-01-01. Confirmada pelo John. Na base de exemplo, mudam 2 dos 15 defeitos. | O ajuste ou a lubrificação era mais comum, e a planilha mandava trocar uma peça que já tinha sido trocada e falhado. |
| 2027-01-02 | **Base sem nenhuma corretiva:** a rotina gera as planilhas, avisa na tela e no Resumo e recomenda "Exportar as OS corretivas". Os indicadores que dependem delas aparecem como "Sem dados", e não zero: paradas, MTBF, MTTR, disponibilidade e % preventiva. Backlog e cumprimento ficam "Número a conferir". Aprovado pelo John; a lista de indicadores, inclusive a % preventiva, foi confirmada por ele em 02/01/2027. | A rotina caía com erro. E zero parada ou 100% de disponibilidade seria falso. |
| 2027-01-02 | **CSV de preventivas a abrir só com o que não precisa de conferência:** as preventivas que o Excel manda conferir (sem execução registrada numa exportação curta) saem do CSV e continuam na planilha; a tela diz quantas saíram. A programação não muda. Aprovado pelo John. A inspeção legal (NRs) sem data da última também sai, porque a planilha manda conferir o laudo antes (confirmado pelo John em 02/01/2027). **Ampliada** pela regra "Falta de dado não vira OS a abrir", abaixo. | Com 3 meses de exportação, o CSV mandava abrir 9 preventivas, e 7 podiam já estar feitas. |
| 2027-01-02 | **OS que descreve dois serviços:** entre os serviços que o texto diz que foram feitos, a troca é a ação que vale; teste, limpeza e inspeção não escondem o conserto. Nessas OS, troca só pedida ou prevista não conta ("ajustado o selo, precisa trocar" é ajuste). Com um serviço só, nada muda: "trocar selo" numa OS concluída conta como troca. Aprovado pelo John. Nenhuma classificação da base de exemplo muda. | Em "trocada a válvula, testado e liberado", a troca sumia, e a planilha recomendava trocar de novo. |
| 2027-01-02 | **Peça trocada há pouco e defeito que não voltou:** o recomendado é "Esperar mais uma semana", com a data da troca; a outra saída é procurar a causa. Pedido do John. Vale quando o último conserto concluído foi uma troca e não há defeito nem OS em aberto depois dela, sem limite de dias (confirmado pelo John em 02/01/2027). **Decisão do John:** se uma troca anterior da mesma peça já falhou nos 90 dias, não esperar: procurar a causa. Na base de exemplo, nenhum dos 15 defeitos muda. **Completa** a regra "Troca que já falhou". | A planilha mandava procurar a causa de um defeito que a troca pode ter resolvido. |
| 2027-01-02 | **Número com parada que falta não é "melhor" nem "pior":** se alguma parada da semana está sem duração ou em TAG fora do cadastro, MTBF, MTTR e disponibilidade ficam "Número a conferir", com a quantidade. Semana assim também não serve de comparação para as outras. Aprovado pelo John para a disponibilidade; MTBF, MTTR e a TAG fora do cadastro foram confirmados por ele em 02/01/2027. | A disponibilidade saía "melhor que o normal" porque faltavam horas de parada. |
| 2027-01-02 | **Inspeção legal (NRs) a vencer sem técnico disponível:** o recomendado é pedir reforço; a outra saída é combinar outra data **antes do vencimento**. Aprovado pelo John. | "Outra data" podia levar a inspeção para depois do prazo legal. |
| 2027-01-02 | **Falta de dado não vira OS a abrir (regra geral):** só vai para o CSV a preventiva que vence na semana, sem OS aberta e sem sinal de que já foi feita. Ficam na planilha, em "Conferir antes de abrir", e fora do CSV: a sem execução registrada, a atrasada sem OS e a que tem OS mal gravada depois da última execução (concluída com outro tipo; cancelada com data de fim, horas ou tempo parado; concluída na mesma máquina sem o código certo do plano). O programa diz quem **entra** no CSV, e não quem sai: um caso que ninguém previu fica fora. Motivo novo para conferir se acrescenta em `lista_da_semana` (`src/preventivas.py`), e os testes de `tests/test_falta_de_dado_nao_vira_os.py` vão do CSV de entrada ao de saída. A programação não muda: as que são para conferir continuam com lugar na semana. Pedido do John ("que ele não volte no futuro"); a atrasada foi escolha dele no cartão, e vale também para a inspeção legal (NRs): "Não usar até conferir se já foi feita". | Uma exportação sem as preventivas mandava abrir 85 OS, sem avisar. A correção anterior só cobria um dos motivos. |
| 2027-01-02 | **Exportação sem nenhuma preventiva concluída:** a tela e o Resumo avisam, e a primeira decisão é "Exportar as OS preventivas". % preventiva e aderência ficam "Sem dados"; cumprimento, "Número a conferir"; o backlog também, se nem as preventivas em aberto vieram. Aviso pedido pelo John; a lista de indicadores segue a regra da base sem corretivas e é leitura do Claude. | 0% de preventiva seria um número falso. |
| 2027-01-02 | **Referência das correções antes dos dados reais:** 852 testes; os mesmos 64 OS, 262,5 h, valor 330, 46 de 46, 15 defeitos repetidos e 71 itens. As planilhas da base de exemplo não mudam em nenhuma célula. | As correções só aparecem nos casos que a base de exemplo não tem. |
