# Mini-PCM

Automação de tarefas de **Planejamento e Controle de Manutenção (PCM)** para uma planta industrial fictícia, a *Lubrificantes Serra Azul*, com Python e pandas.

> Todos os dados são **100% sintéticos**, gerados por um script com semente fixa. Nenhuma empresa real está envolvida.

**Princípio do projeto: liberar tempo do programador de PCM.** Cada automação existe para tirar trabalho manual de quem planeja e programa a manutenção, para que ele gaste o tempo decidindo, e não copiando, conferindo e montando planilhas.

## 1. Problema

O programador de PCM repete, toda semana, uma rotina manual antes de poder tomar qualquer decisão:

1. **Arrumar os dados**: exportar as ordens de serviço (OS) do sistema, corrigir TAGs digitadas de formas diferentes, apagar OS duplicadas e caçar horas lançadas erradas.
2. **Montar os indicadores**: MTBF, MTTR, disponibilidade, backlog, aderência à preventiva e cumprimento da programação, numa planilha.
3. **Controlar as preventivas**: descobrir, plano a plano, o que venceu e o que vai vencer, e abrir as OS que faltam sem duplicar as que já existem.
4. **Programar a semana**: decidir qual técnico faz qual OS, conferindo especialidade, horas disponíveis e prioridade, e distribuir tudo pelos dias.
5. **Descobrir o que mais quebra**: ler as descrições livres das corretivas ("BBA B-102 VAZANDO NO SELO MEC., TROC. SELO") para achar as falhas que se repetem.

São horas por semana de trabalho repetitivo, que depende de quem faz e em que os erros de digitação passam despercebidos. Sobra pouco tempo para a parte que só ele pode fazer: analisar, negociar paradas com a produção e decidir o que fica para depois.

## 2. Solução

Um comando (`python main.py`) faz a rotina inteira e entrega ao programador só o que precisa da decisão dele:

```
dados brutos (CSV) -> limpeza -> indicadores -> preventivas -> programação -> relatórios Excel
```

| Tarefa do programador | Antes, à mão | Agora | O que continua sendo decisão dele |
|---|---|---|---|
| Arrumar os dados | corrigir TAG por TAG, procurar duplicadas e horas erradas | a limpeza corrige ou marca tudo e registra no log | corrigir na origem só os problemas **novos da semana** |
| Indicadores da semana | montar a planilha e os gráficos | relatório pronto com 12 semanas de tendência | interpretar e agir sobre os piores equipamentos |
| Preventivas | conferir plano a plano o vencimento | lista de atrasadas e vencendo + CSV de OS a abrir | aprovar a abertura das OS e negociar paradas |
| Programação | encaixar OS por técnico e por dia | semana montada, **mantendo as datas que ele já prometeu**, sem violar restrições | resolver os itens da aba "Para decidir" |
| O que mais quebra | ler descrição por descrição | cada corretiva vira componente + problema + ação; falhas repetidas listadas | analisar a causa das falhas repetidas |

Na segunda-feira, o programador abre **um arquivo** (`programacao_AAAA-SS.xlsx`) e começa pela aba **"Para decidir"**, que reúne só o que a ferramenta não resolve: OS grandes demais para um técnico, datas prometidas que precisaram mudar, preventivas a abrir no sistema, OS que ficam para a próxima semana, quantas falhas repetidas pedem análise e quantos problemas de dados novos há para corrigir.

- **Limpeza** ([src/limpeza.py](src/limpeza.py)): padroniza TAGs, remove duplicadas, corrige datas trocadas e **marca** (sem excluir) horas absurdas, horas vazias e descrições sem informação. Cada regra fica registrada num log.
- **Indicadores** ([src/indicadores.py](src/indicadores.py)): uma função por indicador, testada com exemplos calculados à mão ([tests/](tests/)).
- **Preventivas** ([src/preventivas.py](src/preventivas.py)): cruza o plano de preventiva com a última execução de cada plano e lista o que está atrasado e o que vence na próxima semana, com as horas por especialidade. Gera um CSV pronto para virar OS, sem duplicar OS que já estão abertas.
- **Programação semanal** ([src/programacao.py](src/programacao.py)): põe primeiro as OS já prometidas, no dia prometido, e preenche o resto das horas com uma otimização (`pulp`). Uma regra simples roda junto, só para comparação. Gera a aba "Para decidir", a programação por técnico e por dia.
- **Classificador de texto** ([src/classificador.py](src/classificador.py)): transforma a descrição livre de cada corretiva em componente + problema + ação, por regras (abreviações, sinônimos e erros de digitação), e lista as falhas repetidas.
- **Relatório** ([src/relatorio.py](src/relatorio.py)): Excel com 8 abas (Resumo, Equipamentos, O que mais quebra, Backlog, Preventivas, Qualidade dos dados da semana, Qualidade histórico e Log), com gráficos de tendência e ranking.
- **Execução sem susto**: se um relatório estiver aberto no Excel na hora da execução agendada, o arquivo novo é salvo com a hora no nome e um aviso aparece, em vez de a rotina parar.

## 3. Resultado

Com um comando, o programador recebe a semana pronta: relatório de indicadores, preventivas a abrir e programação dos técnicos. O que sobra para ele são as decisões listadas na tabela acima.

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

### Programação semanal: o que chega pronto e o que fica para o programador

Semana 2026-51 ([saidas/programacao_2026-51.xlsx](saidas/programacao_2026-51.xlsx)): 78 OS candidatas (591,5 h estimadas) para 10 técnicos com 35,2 h programáveis cada (80% de 44 h). Não cabe tudo, então alguém precisa escolher. **Antes, essa escolha e o encaixe de cada OS por técnico e por dia eram feitos à mão pelo programador; agora a semana chega montada e conferida contra as restrições** (especialidade, horas do técnico, OS aguardando peça) a cada execução.

**As datas que ele já prometeu são mantidas.** As 46 OS com status "Programada" (145 h) entram primeiro, no dia combinado, antes de qualquer outra. Só 14 delas precisaram de ajuste, e cada ajuste vai para a aba "Para decidir" com o motivo:

- 5 tinham data que já passou: foram para a segunda-feira;
- 6 caíam no domingo, quando a planta não trabalha: foram para o sábado;
- as demais começam um dia depois (dia já cheio) ou foram adiantadas para terminar dentro da semana.

**O que sobra para ele decidir** (aba "Para decidir"): 26 itens, mais 10 problemas de dados novos da semana.

| Assunto | Itens |
|---|---:|
| Dividir em etapas (melhorias de 45 a 47 h, maiores que a semana de um técnico) | 3 |
| Data prometida ajustada | 14 |
| Abrir preventiva nova no sistema | 2 |
| Fica para a próxima semana (todas prioridade 4) | 7 |
| Corrigir dados no sistema de origem (relatório, aba Qualidade dos dados) | 10 |

**Regra simples x otimização.** Depois das OS prometidas, o resto das horas é preenchido de duas formas. A otimização é a versão entregue; a regra simples aparece só na aba Comparação.

| | Versão 1: regra simples | Versão 2: otimização (`pulp`), entregue |
|---|---:|---:|
| Como decide | ordena por prioridade, criticidade e idade; dá cada OS ao técnico mais livre | escolhe o conjunto de OS de maior valor que cabe nas horas que sobraram |
| OS prometidas mantidas | 46 de 46 | 46 de 46 |
| OS programadas | 66 | 68 |
| Horas programadas | 288,5 h | 294,5 h |
| Valor programado | 289 (92,6%) | 292 (93,6%) |
| OS prioridade 1 e 2 | 3 de 3 | 3 de 3 |
| OS que voltam para o programador decidir | 12 | 10 |

Valor da OS = peso da prioridade (P1=8 ... P4=1) × peso da criticidade (A=3, B=2, C=1).

**Por que a otimização é a entregue:** ela devolve menos OS para o programador resolver e encaixa mais horas. A regra simples é mais fácil de explicar ("urgente primeiro, equipamento crítico primeiro, mais antiga primeiro"), mas "dar ao técnico mais livre" espalha as OS pequenas e deixa buracos que nenhuma OS grande preenche: é o problema clássico de "encher caixas" (*bin packing*). Num caso pequeno montado nos testes, a diferença aparece inteira: com um técnico de 10 h e as OS A (10 h, valor 12), B e C (5 h, valor 8 cada), a regra pega A e para (valor 12), e a otimização pega B + C (valor 16).

Com as datas prometidas fixas, a diferença entre as duas diminui (antes da revisão, a otimização encaixava 25 h a mais; agora, 6 h), porque quase metade das horas já tem dia marcado.

**Perguntas que a programação levanta e só o programador (ou a gestão) responde:** a lubrificação (T10) fica com 37% de ocupação, porque só há 13 h de lubrificação em aberto, e a regra "só a própria especialidade" impede que essas horas ajudem a mecânica. A melhoria de 34,5 h da EV-403 não cabe em nenhum eletricista depois das OS prometidas: dividir em etapas ou passar para a semana seguinte é escolha dele.

### O que mais quebra: classificador de texto das OS

O técnico escreve do jeito dele: `BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC.`, `rotuladora RT-401 aquecendo no orlo, lburif. e liberado`. **Antes, para saber o que mais quebra, o programador lia essas descrições uma a uma.** Agora cada corretiva vira três campos padronizados, e a aba "O que mais quebra" do relatório lista as **falhas repetidas**: mesmo equipamento e mesmo componente com 3 ou mais corretivas em 90 dias.

Nos 90 dias até 13/12/2026 são **18 falhas repetidas**, que entram na aba "Para decidir" como "Analisar falha repetida". A primeira é a válvula dosadora da EV-401: 10 corretivas, 3 delas com parada.

Como o classificador lê o texto (versão por regras):

1. normaliza: minúsculas, sem acento, sem pontuação;
2. expande abreviações (`rolam.` → rolamento, `bba` → bomba);
3. corrige erros de digitação: duas letras vizinhas invertidas (`orlo` → rolo) e palavras muito parecidas;
4. procura cada categoria num dicionário de sinônimos (`barulho`, `rangendo` → ruído). O componente é procurado no texto inteiro; problema e ação, só depois da TAG, para o nome do equipamento não ser lido como ação.

| Conferência | OS | Acerto nos 3 campos |
|---|---:|---:|
| Gabarito do gerador (todas as corretivas com descrição útil) | 1.740 | 100% |
| 12 frases escritas à mão, com palavras que o gerador não usa (antes de ampliar o dicionário) | 12 | 3 de 12 |
| As mesmas 12 frases, depois de ampliar o dicionário | 12 | 11 de 12 |

**Onde a versão por regras erra (e por que o 100% não basta):**

- **O gabarito é generoso.** O gerador monta as descrições com as mesmas listas de palavras que o dicionário conhece, então 100% mostra que as regras tratam bem abreviação, maiúscula, falta de acento e erro de digitação, mas não que elas entendem qualquer texto.
- **Palavra nova não é reconhecida.** Nas frases escritas à mão, *entupido*, *rasgada*, *sem pressão*, *engraxado*, *balanceado* e *mancal* passaram em branco até serem acrescentadas ao dicionário. Numa planta real, o dicionário cresce assim, uma palavra por vez: esse é o custo de manter a versão por regras.
- **A correção de digitação pode inventar.** *queimado* chegou a virar *queimador* (um componente da caldeira) antes de *queimado* entrar no dicionário como problema.
- **Frase sem verbo conhecido fica sem problema.** Em "garra não fecha", nenhuma palavra indica o problema.
- **39 corretivas dos últimos 90 dias não citam o componente** ("parou sem motivo aparente, resetado"). O classificador não inventa: deixa em branco e conta à parte.

A versão com IA (modelo de linguagem por API) ficou de fora por decisão do projeto. Ela seria o próximo passo natural para as palavras novas que o dicionário não conhece.

### Preditiva (Fase 5, opcional): estudo com a base pública AI4I 2020

> **Atenção:** a AI4I 2020 é uma base **sintética** e muito usada em cursos de aprendizado de máquina. **Não é da planta Serra Azul** e não entra na rotina semanal: é um estudo. Fonte: *AI4I 2020 Predictive Maintenance Dataset*, UCI Machine Learning Repository, DOI [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C), licença CC BY 4.0 (arquivo em `dados/externos/`).

São 10.000 processos de uma máquina, com temperatura do ar e do processo, rotação, torque e desgaste da ferramenta, e 339 falhas (3,4%) em 5 modos. Uma **árvore de decisão** aprende quando alertar e devolve **regras em português**, que o programador entende e pode usar para antecipar uma OS. Um modelo caixa-preta daria só uma nota de risco.

**A lição principal: conhecimento de engenharia vale mais que o algoritmo.** Com as leituras cruas, a árvore pega 39% das falhas. Com três variáveis que um engenheiro calcularia (diferença de temperatura, potência = torque × rotação e esforço = desgaste × torque), pega 84%, com quase nenhum alarme falso:

| Teste (30% da base, que o modelo não viu) | Falhas pegas | Alarmes falsos | Alarmes certos |
|---|---:|---:|---:|
| Leituras dos sensores | 40 de 102 (39%) | 17 | 70% |
| Leituras + variáveis de engenharia | **86 de 102 (84%)** | **4** | **96%** |

Dar peso extra às falhas pegaria 6 a mais, mas com 137 alarmes falsos: cada um é uma inspeção programada à toa. Por isso a versão entregue não usa esse peso.

**A árvore redescobriu as regras reais.** A página da base publica as regras que geraram as falhas, e elas servem de gabarito:

| Modo de falha | Regra real | Limite que a árvore achou | Pegas no teste |
|---|---|---|---:|
| Dissipação de calor | diferença < 8,6 K e rotação < 1.380 rpm | ≤ 8,7 K e ≤ 1.381 rpm | 42 de 42 |
| Potência | < 3.500 W ou > 9.000 W | ≤ 3.496 W ou > 9.005 W | 22 de 23 |
| Sobrecarga | esforço > 11.000 (L), 12.000 (M), 13.000 (H) min·Nm | > 10.999 (L) e ~12.892 (M/H) | 25 de 27 |
| Desgaste da ferramenta | troca sorteada entre 200 e 240 min | não virou alerta | 1 de 13 |
| Aleatória | 0,1% por processo | impossível de prever | 0 de 6 |

**Onde ela erra e o que isso ensina ao programador:** a falha por desgaste da ferramenta acontece num ponto sorteado entre 200 e 240 min; não há sinal para prever o momento exato. Esse caso não se resolve com preditiva, e sim com **preventiva**: trocar a ferramenta antes de 200 min, como os planos da Fase 2. A falha aleatória, por definição, nenhum modelo pega.

A base tem 27 linhas incoerentes (9 falhas sem modo marcado e 18 com modo marcado sem falha). Seguindo a regra do projeto, foram **marcadas, não excluídas**. Também há diferenças entre a página e o arquivo: 46 falhas de desgaste no arquivo (a página fala em 120) e tipos L/M/H em 60/30/10% (a página diz 50/30/20%).

O resultado sai em `saidas/preditiva_ai4i.xlsx`: resultado, regras de alerta, regras reais x árvore e a árvore completa.

## 4. Como rodar

Requer Python 3.12 no Windows.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python src\gerar_dados.py   # gera os dados (só na primeira vez)
.venv\Scripts\python main.py              # limpa, calcula e gera o relatório
.venv\Scripts\python -m pytest            # roda os testes
.venv\Scripts\python -m src.preditiva     # Fase 5 (opcional): estudo de preditiva na base AI4I 2020
```

O programador começa por `saidas/programacao_AAAA-SS.xlsx` (aba "Para decidir"). O relatório de indicadores sai em `saidas/relatorio_pcm_AAAA-SS.xlsx`, a lista de preventivas a abrir em `saidas/preventivas_para_abrir_AAAA-SS.csv` e os dados tratados em `dados/tratados/`. O terminal mostra primeiro um resumo para o programador e, no fim, a conferência técnica (comparação das versões e com o gabarito).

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

- **Medir o tempo economizado**: cronometrar a rotina manual de uma semana e comparar com o tempo de revisão das saídas, para trocar "horas por semana" por um número.
- **Classificador com IA**: comparar com a versão por regras nas descrições com palavras novas.
- **Preditiva com dados da planta**: as regras de alerta só ajudam o programador de verdade com sensores dos equipamentos da Serra Azul; a AI4I mostra o método, não a planta.
