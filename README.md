# Mini-PCM

Automação de tarefas de **Planejamento e Controle de Manutenção (PCM)** para uma planta industrial fictícia, a *Lubrificantes Serra Azul*, com Python e pandas.

> Todos os dados são **100% sintéticos**, gerados por um script com semente fixa. Nenhuma empresa real está envolvida.

**Princípio do projeto: liberar tempo do programador de PCM.** Cada automação existe para tirar trabalho manual de quem planeja e programa a manutenção, para que ele gaste o tempo decidindo, e não copiando, conferindo e montando planilhas.

## 1. Problema

O programador de PCM repete, toda semana, uma rotina manual antes de poder tomar qualquer decisão:

1. **Arrumar os dados**: exportar as ordens de serviço (OS) do sistema, corrigir TAGs digitadas de formas diferentes, apagar OS duplicadas e caçar horas lançadas erradas.
2. **Montar os indicadores**: MTBF, MTTR, disponibilidade, backlog, aderência à preventiva e cumprimento da programação, numa planilha.
3. **Controlar as preventivas**: descobrir, plano a plano, o que venceu e o que vai vencer, e abrir as OS que faltam sem duplicar as que já existem.
4. **Programar a semana**: decidir qual técnico (ou dupla) faz qual OS, conferindo especialidade, horas disponíveis e prioridade, e distribuir tudo pelos dias.
5. **Descobrir o que mais quebra**: ler as descrições livres das corretivas ("BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC.") para achar as falhas que se repetem.

É trabalho repetitivo, que depende de quem faz e em que os erros de digitação passam despercebidos. Sobra pouco tempo para a parte que só ele pode fazer: analisar, negociar paradas com a produção e decidir o que fica para depois. *Quanto tempo isso leva ainda não foi medido (ver Próximos passos).*

## 2. Solução

Um comando faz a rotina inteira e entrega ao programador só o que precisa da decisão dele:

```
dados brutos (CSV) -> limpeza -> indicadores -> preventivas -> programação -> relatórios Excel
```

| Tarefa do programador | Antes, à mão | Agora | O que continua sendo decisão dele |
|---|---|---|---|
| Arrumar os dados | corrigir TAG por TAG, procurar duplicadas e horas erradas | a limpeza corrige ou marca tudo e registra no log | corrigir na origem só os problemas **novos da semana** |
| Indicadores da semana | montar a planilha e os gráficos | relatório pronto, com a semana e as 12 últimas semanas | interpretar e agir sobre os piores equipamentos |
| Preventivas | conferir plano a plano o vencimento | lista de atrasadas e vencendo + CSV de OS a abrir | aprovar a abertura das OS e negociar paradas |
| Programação | encaixar OS por técnico e por dia | semana montada, **mantendo as datas que ele já prometeu**, emergência primeiro, duplas nos mesmos dias e no mesmo turno, sem violar restrições | resolver os itens da aba "Para decidir" |
| Histórico de uma máquina | procurar OS por OS no sistema | ficha, linha do tempo, causas e custo de cada equipamento num Excel | escolher onde investigar e gastar |
| O que mais quebra | ler descrição por descrição | cada corretiva vira componente + problema + ação; falhas repetidas listadas | analisar a causa das falhas repetidas |

Na segunda-feira, o programador abre **um arquivo** (`programacao_AAAA-SS.xlsx`) e começa pela aba **"Para decidir"**, que reúne só o que a ferramenta não resolve: urgentes que ficaram de fora, datas prometidas que precisaram mudar, duplas sem horário comum ou em turnos diferentes, OS sem técnicos suficientes, sem horas estimadas ou com cadastro a corrigir, paradas esquecidas abertas, preventivas a abrir no sistema, OS que ficam para a próxima semana, quantas falhas repetidas pedem análise e quantos problemas de dados novos há para corrigir.

- **Calendário da planta** ([src/configuracao.py](src/configuracao.py)): a planta opera de segunda a sábado, das 06h às 22h (96 h por semana). Os indicadores contam só as horas de operação. O mesmo arquivo guarda o nome da planta, os pesos, a reserva de horas e os limites.
- **Limpeza** ([src/limpeza.py](src/limpeza.py)): lê CSV em UTF-8 ou ANSI (datas `AAAA-MM-DD` ou `DD/MM/AAAA`), para com mensagem clara se faltar coluna ou houver valor que não conhece (status, tipo, número ou data), padroniza TAGs e grafias (`Sim` → `S`, `CONCLUIDA` → `Concluída`), converte números digitados com ponto, remove duplicadas, corrige datas trocadas e **marca** (sem excluir) horas absurdas, horas vazias, OS concluídas sem data de fim e descrições sem informação. Cada regra fica registrada num log.
- **Ressalvas** ([src/ressalvas.py](src/ressalvas.py)): campo vazio, zero ou contraditório que muda um indicador (tempo parado sem parada, OS em aberto com data de fim, preventiva sem plano) é marcado, sem ser corrigido, e aparece no Resumo e no terminal com a quantidade. OS cancelada com serviço feito, tipo que contradiz o código do plano e data impossível também vão, OS a OS, para "Para decidir". OS em aberto sem horas previstas aparece ao lado do backlog; exportação curta e datas sem hora também geram aviso. Só pega os casos listados no arquivo.
- **Travas de entrada** ([src/travas.py](src/travas.py)): antes de gravar qualquer arquivo, a rotina **para** se houver valor impossível (horas negativas, data depois da exportação, técnico sem horas ou com mais de 60 h, plano sem periodicidade) ou dado suspeito (exportação velha, OS que sumiram desde a última execução, TAGs fora do cadastro, preventivas sem plano, mais de 5% das OS recentes com status, tipo ou data contraditória, sem contar o que pode ser rotina normal). Só o dado suspeito pode ser liberado, com `--mesmo-assim`.
- **Indicadores** ([src/indicadores.py](src/indicadores.py)): uma função por indicador, testada com exemplos calculados à mão ([tests/](tests/)).
- **Preventivas** ([src/preventivas.py](src/preventivas.py)): cruza o plano de preventiva com a última execução de cada plano e lista o que está atrasado e o que vence na próxima semana, com as horas por especialidade. Gera um CSV pronto para virar OS, sem duplicar OS que já estão abertas.
- **Programação semanal** ([src/programacao.py](src/programacao.py)): põe primeiro as OS já prometidas, no dia prometido, e preenche o resto das horas com uma otimização (`pulp`) que garante antes as emergências. Uma regra simples roda junto, só para comparação.
- **Classificador de texto** ([src/classificador.py](src/classificador.py)): transforma a descrição livre de cada corretiva em componente + problema + ação, por regras (abreviações, sinônimos e erros de digitação), e lista as falhas repetidas.
- **Relatório** ([src/relatorio.py](src/relatorio.py)): Excel com 8 abas (Resumo, Equipamentos, O que mais quebra, Backlog, Preventivas, Qualidade dos dados da semana, Qualidade histórico e Log), com gráficos de tendência e ranking.
- **Histórico de manutenções** ([src/historico.py](src/historico.py)): Excel separado com a ficha de cada equipamento (falhas, horas paradas, MTBF, MTTR, custo de material e principal causa), a linha do tempo de todas as OS, com filtro por TAG, e as causas e os custos em ordem. Usa os mesmos números do relatório e para se o total de OS, de custo ou de horas não fechar com a base.
- **Execução sem susto** ([src/arquivos.py](src/arquivos.py)): os arquivos são trocados só depois que todos ficaram prontos, e a versão anterior da semana, com as anotações do programador, vai para `saidas/anteriores/`. Se um relatório estiver aberto no Excel, o novo é salvo com a hora no nome. Cada execução fica em `saidas/execucoes.log`; se a rotina parar, aparece o arquivo `saidas/ATENCAO_A_ROTINA_PAROU.txt` com o motivo.
- **Adaptação** ([src/configuracao.py](src/configuracao.py)): nomes de colunas e valores de outro sistema, feriados e a opção de mostrar só o código dos técnicos ficam na configuração. O passo a passo está em [docs/implantacao.md](docs/implantacao.md).

## 3. Resultado

Com um comando, o programador recebe a semana pronta: relatório de indicadores, preventivas a abrir e programação dos técnicos. O que sobra para ele são as decisões listadas na tabela acima.

Relatório da semana 2026-50 ([saidas/relatorio_pcm_2026-50.xlsx](saidas/relatorio_pcm_2026-50.xlsx)), em horas de operação:

| Indicador | Semana 2026-50 | Últimas 12 semanas |
|---|---:|---:|
| Falhas | 3 | 3,8 por semana |
| MTBF da planta (h) | 923 | 738 |
| MTTR da planta (h) | 4,9 | 4,2 |
| Disponibilidade | 99,5% | 99,4% |
| Backlog (semanas) | 2,06 | 2,02 |
| % preventiva | 36,8% | 20,7% |
| Aderência à preventiva | 88,9% | 86,3% |
| Cumprimento da programação | 88,7% | 84,1% |

A coluna das 12 semanas **soma** falhas, horas e OS do período inteiro. A média de 12 MTBFs semanais engana: uma semana com 1 falha dá um MTBF enorme, e a semana sem falha some da média (na versão anterior, isso inflava o MTBF de 12 semanas em 27%). Numa semana só há 1 a 6 falhas, então o MTBF semanal oscila muito; para tendência, vale a coluna das 12 semanas.

![Aderência, cumprimento e % preventiva](docs/img/aderencia_cumprimento.png)

![Ranking de horas paradas](docs/img/ranking_horas_paradas.png)

**O que os números mostram:** com os parâmetros escolhidos no gerador, a planta sai reativa: só 21% das horas das últimas 12 semanas foram para preventiva, e as envasadoras (EV-401 a EV-403) lideram o tempo parado. Isso não é uma descoberta sobre uma planta real; é o tipo de leitura que o relatório entrega ao programador.

### O que as conferências provam (e o que não provam)

O gerador guarda num gabarito os parâmetros que usou. Isso permite duas conferências diferentes do MTBF:

1. **Contra o MTBF realizado do gerador** (mesma fórmula, aplicada aos dados antes dos defeitos): a diferença é de no máximo 0,01% no MTBF e 0,14% no MTTR. Isso prova que **a limpeza não distorce os dados**. Não prova que o método acerta, porque é a mesma conta dos dois lados.
2. **Contra o parâmetro verdadeiro do sorteio**: mostra quanto erra uma estimativa de MTBF feita com poucas falhas, mesmo com a conta certa.

| Tipo | Falhas em 2 anos | MTBF calculado (h) | MTBF verdadeiro (h) | Diferença |
|---|---:|---:|---:|---:|
| envasadora | 78 | 380 | 400 | −5% |
| bomba | 52 | 764 | 629 | +21% |
| esteira | 34 | 878 | 857 | +2% |
| misturador | 33 | 1.204 | 1.143 | +5% |
| rotuladora | 18 | 552 | 514 | +7% |
| compressor | 16 | 1.243 | 857 | +45% |
| tanque | 15 | 3.989 | 5.006 | −20% |
| caldeira | 10 | 993 | 1.714 | −42% |
| paletizadora | 9 | 1.106 | 686 | +61% |
| empilhadeira | 8 | 1.245 | 1.143 | +9% |
| torre de resfriamento | 8 | 1.242 | 2.286 | −46% |
| trocador de calor | 8 | 2.490 | 2.286 | +9% |

**Lição:** com menos de 10 falhas, o MTBF pode errar mais de 40%, e mesmo com 10 a 20 falhas o erro de ±40% ainda é normal (num processo de falhas aleatórias, o erro típico é de cerca de 1 ÷ √falhas). Por isso, a aba Equipamentos mostra a coluna **"Base do MTBF"**, com "poucas falhas" quando há menos de 10.

**Limpeza.** A limpeza encontrou exatamente os defeitos inseridos de propósito:

| Defeito inserido | Inseridos | Encontrados |
|---|---:|---:|
| OS duplicadas | 54 | 54 removidas |
| TAG fora do padrão | 270 OS | 271 linhas corrigidas (uma das OS também foi duplicada; a cópia é corrigida antes de ser removida) |
| Data de fim antes do início | 26 | 26 corrigidas |
| Horas reais absurdas | 15 | 15 marcadas |
| OS concluída sem horas | 104 | 104 marcadas |
| Descrição sem informação | 156 | 156 marcadas |

Total conferido: 5.462 linhas na entrada = 5.408 na saída + 54 duplicadas removidas.

Esses 100% são um **teste de regressão**: as regras foram escritas para os defeitos que o próprio gerador insere (o limite de 5 × as horas estimadas, por exemplo, foi calibrado no erro de vírgula esquecida, que multiplica por 100). Para medir se a limpeza generaliza, [tests/test_limpeza_variantes_novas.py](tests/test_limpeza_variantes_novas.py) tem 9 erros que o gerador **não** produz (`B 101`, `B_101`, `b.101`, `B–101`, `TQ - 103`, horas digitadas com ponto, "executado ok", "serviço realizado", "N/A"). **Antes do ajuste, a limpeza acertou 1 de 9.** Depois do ajuste, 9 de 9; esse segundo número não é teste, porque as regras foram ajustadas para esses casos.

**Preventivas da semana 2026-51** (aba Preventivas e [saidas/preventivas_para_abrir_2026-51.csv](saidas/preventivas_para_abrir_2026-51.csv)): 7 planos atrasados (o mais antigo com 23 dias) e 24 vencendo, somando 45 h de preventiva (34 h de mecânica, 6 h de lubrificação e 5 h de instrumentação). 29 desses planos já têm OS aberta; só 2 viram OS novas.

### Programação semanal: o que chega pronto e o que fica para o programador

Semana 2026-51 ([saidas/programacao_2026-51.xlsx](saidas/programacao_2026-51.xlsx)): 85 OS candidatas para 10 técnicos com 35,2 h programáveis cada (80% de 44 h). Não cabe tudo, então alguém precisa escolher. **Antes, essa escolha e o encaixe de cada OS por técnico e por dia eram feitos à mão pelo programador; agora a semana chega montada e conferida contra as restrições** (especialidade, horas do técnico, número de executantes, OS aguardando peça) a cada execução.

**As datas que ele já prometeu são mantidas.** As 45 OS com status "Programada" entram primeiro, no dia combinado, antes de qualquer outra. 13 delas precisaram de ajuste, e cada ajuste vai para a aba "Para decidir" com o motivo: 7 tinham data que já passou e foram para a segunda-feira; 6 começam depois do dia prometido porque ele já estava cheio.

**OS de dupla.** O homem-hora (HH) da OS é dividido entre os executantes: uma melhoria de 46 HH feita por 2 técnicos ocupa 23 h de cada um, nos **mesmos dias** e, sempre que a especialidade permite, no **mesmo turno**. Antes, ela ia inteira para um técnico só e voltava como "dividir em etapas", o que era a recomendação errada.

**Envelhecimento.** A cada 4 semanas na fila, a OS sobe um nível de prioridade, até no máximo P2 (P1 continua sendo só emergência). Sem isso, uma OS de prioridade 4 nunca ganhava de outra: uma melhoria aberta havia 277 dias aparecia em "Fica para a próxima semana" toda semana. O envelhecimento não garante a vaga: nesta semana, duas melhorias elétricas de cerca de 46 HH, abertas há mais de 200 dias, já valem como P2 e mesmo assim ficam de fora, porque os dois eletricistas do 1º turno estão com mais de 93% das horas tomadas e o único do 2º turno não pode formar dupla com eles. Aí a decisão é do programador.

**O que sobra para ele decidir** (aba "Para decidir"): 39 itens com lista, mais 18 falhas repetidas e 13 problemas de dados novos da semana (70 no total).

| Assunto | Itens |
|---|---:|
| Sem técnicos suficientes (corretiva de dupla em lubrificação, que só tem uma técnica) | 1 |
| Dupla em turnos diferentes, para combinar o horário (instrumentação, que tem um técnico por turno) | 4 |
| Data prometida ajustada | 13 |
| Abrir preventiva nova no sistema | 2 |
| Fica para a próxima semana (prioridade original 3 ou 4) | 19 |
| Analisar falha repetida (relatório, aba O que mais quebra) | 18 |
| Corrigir dados no sistema de origem (relatório, aba Qualidade dos dados) | 13 |

**Regra simples x otimização.** Depois das OS prometidas, o resto das horas é preenchido de duas formas. A otimização é a versão entregue; a regra simples aparece só na aba Comparação.

| | Versão 1: regra simples | Versão 2: otimização (`pulp`), entregue |
|---|---:|---:|
| Como decide | ordena por prioridade (com idade), criticidade e idade; dá cada OS ao(s) técnico(s) mais livre(s) | nas horas que sobraram, garante o máximo em prioridade 1, depois em prioridade 2 e só então o maior valor total |
| OS prometidas mantidas | 45 de 45 | 45 de 45 |
| OS programadas | 62 | 65 |
| Horas programadas | 298,5 h | 299,0 h |
| Valor programado | 346 (77,4%) | 350 (78,3%) |
| OS prioridade 1 e 2 | 1 de 1 | 1 de 1 |
| OS que voltam para o programador | 23 | 20 |

Valor da OS = peso da prioridade com idade (P1=8 ... P4=1) × peso da criticidade (A=3, B=2, C=1).

**Por que a otimização é a entregue:** ela devolve menos OS para o programador resolver. Nesta semana a vantagem é pequena (3 OS e 4 pontos de valor). A regra simples é mais fácil de explicar ("urgente primeiro, equipamento crítico primeiro, mais antiga primeiro"), mas "dar ao técnico mais livre" espalha as OS pequenas e deixa buracos que nenhuma OS grande preenche: é o problema clássico de "encher caixas" (*bin packing*). Num caso pequeno montado nos testes, a diferença aparece inteira: com um técnico de 10 h e as OS A (10 h, valor 12), B e C (5 h, valor 8 cada), a regra pega A e para (valor 12), e a otimização pega B + C (valor 16).

**Perguntas que a programação levanta e só o programador (ou a gestão) responde:** a mecânica fica com 98% a 99% de ocupação e é o gargalo da semana (12 das 19 OS que ficam para a próxima semana são mecânicas). A lubrificação fica com 40%, e a regra "só a própria especialidade" impede que essas horas ajudem a mecânica. O eletricista do 2º turno fica com 34% enquanto OS elétricas de dupla esperam: vale a pena ter um segundo eletricista nesse turno, ou mudar um turno?

### O que mais quebra: classificador de texto das OS

O técnico escreve do jeito dele: `BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC.`, `rotuladora RT-401 aquecendo no orlo, lburif. e liberado`. **Antes, para saber o que mais quebra, o programador lia essas descrições uma a uma.** Agora cada corretiva vira três campos padronizados, e a aba "O que mais quebra" do relatório lista as **falhas repetidas**: mesmo equipamento e mesmo componente com 3 ou mais corretivas em 90 dias. Nos 90 dias até 13/12/2026 são **18 falhas repetidas**, que entram na aba "Para decidir" como "Analisar falha repetida".

Como o classificador lê o texto (versão por regras):

1. normaliza: minúsculas, sem acento, sem pontuação;
2. expande abreviações (`rolam.` → rolamento, `bba` → bomba);
3. corrige erros de digitação: duas letras vizinhas invertidas (`orlo` → rolo) e palavras muito parecidas;
4. procura cada categoria num dicionário de sinônimos (`barulho`, `rangendo` → ruído). O componente e a ação são procurados **primeiro no último trecho da frase** (depois da última vírgula), onde o técnico diz o que fez: em "B-103 vazando pelo retentor do mancal, subst. retentor", o componente é o retentor.

| Conferência | Frases | Acerto nos 3 campos |
|---|---:|---:|
| Gabarito do gerador (todas as corretivas com descrição útil) | 1.719 | 100% |
| 30 frases novas, no estilo de técnicos, **antes** de ajustar o dicionário | 30 | 3 de 30 (10%) |
| As mesmas 30 frases, depois de ajustar o dicionário com elas (não é teste) | 30 | 25 de 30 |

As 30 frases estão em [tests/dados/frases_novas.csv](tests/dados/frases_novas.csv), com o componente, o problema e a ação certos. Antes do ajuste, o acerto por campo foi de 50% no componente, 43% no problema e 73% na ação. **Ressalva:** as frases foram escritas pelo Claude, que já conhecia o dicionário; a medição tende a ser otimista. Uma medição mais justa usaria descrições reais ou escritas por quem nunca viu o código.

**Onde a versão por regras erra (e por que o 100% não basta):**

- **O gabarito é generoso.** O gerador monta as descrições com as mesmas listas de palavras que o dicionário conhece, então 100% mostra que as regras tratam bem abreviação, maiúscula, falta de acento e erro de digitação, mas não que elas entendem qualquer texto. O 10% das frases novas é o número de generalização.
- **Palavra nova não é reconhecida.** *Retentor*, *inversor*, *cavitando*, *calibrada*, *incrustação* e *empenado* passaram em branco até serem acrescentadas. Numa planta real, o dicionário cresce assim, uma palavra por vez: esse é o custo de manter a versão por regras.
- **A correção de digitação pode inventar.** *isolamento* virava *rolamento*, *patinando* virava *pingando* e *queimado* virava *queimador*, até essas palavras entrarem na lista de palavras comuns.
- **Peça x conjunto é ambíguo.** Em "válvula de fundo dando passagem, substituída gaxeta da haste", o técnico trocou a gaxeta, mas o planejador quer saber que a válvula falhou. 4 dos 5 erros que restam são desse tipo; o quinto é "desarmando por alta temperatura" (o problema é o aquecimento, e não o desarme).
- **Negação só antes do termo.** "sem vazamento", "não está vazando" e "não foi necessário trocar" são ignorados; "vazamento não encontrado" ainda conta como vazamento. A negação não atravessa a vírgula: em "sem vazamento, folga ou ruído", a folga ainda conta.
- **33 corretivas dos últimos 90 dias não citam o componente** ("parou sem motivo aparente, resetado"). O classificador não inventa: deixa em branco e conta à parte.

A versão com IA (modelo de linguagem por API) ficou de fora por decisão do projeto. Ela seria o próximo passo natural para as palavras novas que o dicionário não conhece.

### Histórico de manutenções

O arquivo [saidas/historico_2026-50.xlsx](saidas/historico_2026-50.xlsx) mostra o que já aconteceu com cada máquina em 2 anos: 5.408 OS, 289 falhas, 1.201,6 h paradas (em horas de operação) e R$ 1.010.323,15 de material.

| Causa da falha | Horas paradas | % acumulado | Falhas |
|---|---:|---:|---:|
| desgaste | 515,0 | 42,9% | 112 |
| lubrificação | 212,1 | 60,5% | 52 |
| elétrica | 209,4 | 77,9% | 54 |
| operação | 133,5 | 89,0% | 37 |
| desconhecida | 131,6 | 100,0% | 34 |

**Cuidados ao ler o custo:** 2.103 OS (39%) têm custo zero, e não dá para saber se não houve material ou se ninguém lançou; por isso a quantidade aparece ao lado do valor. R$ 83.323,54 são de OS ainda em aberto, e a planilha mostra essa parte separada. O custo é só de material, sem mão de obra.

### Preditiva (Fase 5, opcional): estudo com a base pública AI4I 2020

> **Atenção:** a AI4I 2020 é uma base **sintética** e muito usada em cursos de aprendizado de máquina. **Não é da planta Serra Azul** e não entra na rotina semanal: é um estudo. Fonte: *AI4I 2020 Predictive Maintenance Dataset*, UCI Machine Learning Repository, DOI [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C), licença CC BY 4.0 (arquivo em `dados/externos/`).

São 10.000 processos de uma máquina, com temperatura do ar e do processo, rotação, torque e desgaste da ferramenta, e 339 falhas (3,4%) em 5 modos. Uma **árvore de decisão** aprende quando alertar e devolve **regras em português**, que o programador entende e pode usar para antecipar uma OS. Um modelo caixa-preta daria só uma nota de risco.

**A lição: conhecendo a física da falha, uma árvore simples recupera as regras.** A página da base publica as regras que geraram as falhas, e as três variáveis acrescentadas (diferença de temperatura, potência = torque × rotação e esforço = desgaste × torque) foram escolhidas a partir delas. Com as leituras cruas, a árvore pega 39% das falhas; com essas variáveis, pega 84%. Numa planta real não há essa "cola": as variáveis certas vêm do conhecimento de engenharia sobre como cada equipamento falha.

| Teste (30% da base, que o modelo não viu) | Falhas pegas | Alarmes falsos | Alarmes certos |
|---|---:|---:|---:|
| Leituras dos sensores | 40 de 102 (39%) | 17 | 70% |
| Leituras + variáveis de engenharia (entregue) | **86 de 102 (84%)** | **4** | **96%** |
| Engenharia + peso extra para falhas (não entregue) | 92 de 102 (90%) | 137 | 40% |

Dar peso extra às falhas pega 6 a mais, mas com 137 alarmes falsos: cada um é uma inspeção programada à toa. Por isso a versão entregue não usa esse peso. As três versões saem do mesmo comando (`python -m src.preditiva`).

**A árvore redescobriu as regras reais:**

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

Requer Python 3.12 ou mais novo, no Windows.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python src\gerar_dados.py                    # gera os dados (só na primeira vez)
.venv\Scripts\python main.py --foto 2026-12-14             # limpa, calcula e gera os relatórios
.venv\Scripts\python main.py --programar 2026-12-28         # escolhe outra semana para programar
.venv\Scripts\python main.py --programar atual              # a semana de hoje, em qualquer dia
.venv\Scripts\python main.py --mesmo-assim                 # segue com dados suspeitos, depois de você conferir
.venv\Scripts\python -m pytest                             # roda os testes
.venv\Scripts\python -m src.preditiva                      # Fase 5 (opcional): estudo na base AI4I 2020
.venv\Scripts\python -m src.conferencia                    # confere os resultados com o gabarito do gerador
.venv\Scripts\python -m src.graficos_readme --foto 2026-12-14   # refaz os gráficos deste README
```

**A data da foto.** `--foto` é a data em que os dados foram exportados do sistema. O relatório mostra a última semana completa (segunda a domingo) antes dela, e a programação é da semana que começa na segunda dessa data, se a exportação foi na segunda; de terça a domingo, é a da semana seguinte, e as OS prometidas que ainda não venceram ficam de fora. OS prometida para depois da semana programada também fica fora, com a data mantida, e o terminal diz quantas são. `--programar` escolhe outra semana, e `--programar atual` usa a semana da foto em qualquer dia. Sem `--foto`, vale a data de hoje: é o uso real, com a exportação feita na hora. Os dados de exemplo foram "exportados" na segunda 14/12/2026; se a exportação parecer antiga (nenhuma OS aberta nos 7 dias antes dela), o programa para.

**Quando uma trava para a rotina.** Nada é gravado, e a mensagem diz o arquivo e a OS, o técnico ou a linha. Valor impossível se corrige no sistema de origem. Dado suspeito se confere e, se estiver certo (parada coletiva sem OS novas, por exemplo), roda-se de novo com `--mesmo-assim`. Não ponha `--mesmo-assim` na tarefa agendada: ele desliga essas travas. A comparação com a última execução só funciona a partir da segunda vez. Os limites ficam em [src/configuracao.py](src/configuracao.py).

O programador começa por `saidas/programacao_AAAA-SS.xlsx` (aba "Para decidir"). O relatório de indicadores sai em `saidas/relatorio_pcm_AAAA-SS.xlsx`, o histórico de cada equipamento em `saidas/historico_AAAA-SS.xlsx`, a lista de preventivas a abrir em `saidas/preventivas_para_abrir_AAAA-SS.csv` e os dados tratados em `dados/tratados/`. O terminal mostra primeiro um resumo para o programador e, no fim, a comparação das duas versões da programação. A conferência com o gabarito dos dados sintéticos roda à parte (`python -m src.conferencia`).

### Agendar a execução semanal (Agendador de Tarefas do Windows)

Pelo PowerShell, trocando `C:\caminho\mini-pcm` pela pasta do projeto:

```powershell
schtasks /Create /SC WEEKLY /D MON /ST 07:00 /TN "Mini-PCM relatorio semanal" /TR "\"C:\caminho\mini-pcm\.venv\Scripts\python.exe\" \"C:\caminho\mini-pcm\main.py\" --programar atual"
```

Isso roda o relatório toda segunda-feira às 7h, com a foto na própria segunda. Os caminhos do projeto são resolvidos a partir do `main.py`, então não é preciso definir a pasta de trabalho.

Pela interface: abra o **Agendador de Tarefas** > **Criar Tarefa Básica** > gatilho **Semanalmente** (segunda, 07:00) > ação **Iniciar um programa**, com o `python.exe` do `.venv` em *Programa* e o caminho do `main.py`, seguido de `--programar atual`, em *Argumentos*. Nas propriedades da tarefa, marque **"Executar a tarefa o mais cedo possível após uma inicialização agendada ter sido perdida"**, para o relatório sair mesmo se o computador estiver desligado no horário. O `--programar atual` garante que, mesmo rodando na terça, saia a programação desta semana, e não a da próxima; nesse caso ela ainda distribui horas na segunda que já passou.

## 5. Premissas

- **Dados sintéticos**: 104 semanas (16/12/2024 a 13/12/2026), 29 equipamentos, 10 técnicos de 44 h/semana. Ver [src/gerar_dados.py](src/gerar_dados.py).
- **Calendário da planta**: segunda a sábado, das 06h às 22h (2 turnos, 96 h por semana); domingo parado. As falhas são sorteadas por distribuição exponencial em **horas de operação** (a planta parada não desgasta o equipamento), com MTBF por tipo de equipamento; os reparos de emergência, por lognormal, em horas de relógio (podem atravessar a noite). O trabalho planejado acontece só no horário da planta.
- **Executantes**: cada OS tem 1 ou 2 executantes. As horas estimadas e reais são homem-hora (HH); numa dupla, cada técnico faz metade. Se esse número faltar, a OS conta como de 1 técnico e o programa avisa quantas são.
- **Definições dos indicadores**:

| Indicador | Fórmula |
|---|---|
| Falha | Parada registrada em OS corretiva (cancelada não conta); paradas sobrepostas do mesmo equipamento são uma só |
| MTBF (h) | (horas de operação do período − tempo parado em operação) ÷ nº de falhas |
| MTTR (h) | tempo parado em operação das falhas iniciadas no período ÷ essas falhas (só as de duração conhecida) |
| Disponibilidade | (horas de operação − tempo parado em operação) ÷ horas de operação |
| Backlog (semanas) | horas estimadas das OS não concluídas ÷ capacidade semanal da equipe |
| % preventiva | horas em preventiva ÷ horas executadas (sem horas absurdas) |
| Aderência à preventiva | preventivas concluídas até o dia programado ÷ preventivas vencidas |
| Cumprimento da programação | OS programadas e concluídas na semana ÷ OS programadas (sem emergências) |

"Tempo parado em operação" conta só a parte da parada que caiu dentro do horário da planta: um reparo que atravessa a noite só tirou produção até as 22h e depois das 6h. Por isso o MTTR daqui é menor que a duração do reparo no relógio.

A falha conta no período em que a parada **começa**, e o tempo parado conta em **todos** os períodos que a parada atravessa. Por isso, numa janela curta, a disponibilidade não é exatamente MTBF ÷ (MTBF + MTTR). Uma falha concluída sem tempo parado registrado (vazio ou zero) conta como falha, mas fica fora do tempo parado e do MTTR, e aparece na aba Qualidade. Falha em TAG fora do cadastro não entra nos indicadores; o Resumo mostra quantas são. Quando o Resumo trouxer uma linha "ATENÇÃO, dados a conferir", o indicador citado foi calculado com os dados como vieram: corrija na origem antes de confiar nele. A falta dessa linha não garante que os dados estejam certos: ela só cobre os casos listados em [src/ressalvas.py](src/ressalvas.py).

- **Vencimento da preventiva**: dia da última execução concluída + periodicidade do plano. Atrasada = venceu antes da segunda-feira da semana; Vencendo = vence de segunda a domingo. Preventiva que vence no domingo é sugerida para o sábado anterior. Se o plano já tem uma OS concluída sem data de fim, ele fica na lista com um aviso, mas não vai para o CSV: a preventiva pode já ter sido feita.

As decisões por trás de cada definição estão no registro de decisões do [CLAUDE.md](CLAUDE.md).

## 6. Como foi feito

Eu defini o escopo, a planta fictícia, as regras de negócio (cada uma está no registro de decisões do [CLAUDE.md](CLAUDE.md)) e conferi os resultados de cada fase. O código foi escrito com o **Claude Code**, seguindo as regras de trabalho do `CLAUDE.md`: uma fase por vez, código comentado em português, testes com contas feitas à mão, dados brutos intocáveis e nenhuma regra de negócio decidida sem a minha confirmação.

Depois das 5 fases, uma revisão do projeto inteiro encontrou problemas que mudaram os números deste README: a planta operava 24 h por dia nos dados, a média de 12 semanas do MTBF estava errada, as OS de dupla viravam "dividir em etapas" e algumas validações conferiam o código contra ele mesmo. As correções estão no histórico de commits.

O projeto é um **modelo**: a planta, os dados e as regras são fictícios de propósito, para que a estrutura (limpeza, indicadores, preventivas, programação e classificação de texto) possa ser adaptada às necessidades de uma empresa ou de uma pessoa. Cada regra de negócio está isolada numa função e registrada no `CLAUDE.md`, justamente para ser trocada.

## 7. Próximos passos

- **Bloqueio para dados reais**: OS cancelada com serviço feito, tipo que contradiz o código do plano, data impossível, datas sem hora, exportação só dos últimos meses e OS em aberto sem horas previstas dão número errado (prova em [docs/revisoes.md](docs/revisoes.md)). A rotina agora avisa esses casos, sem corrigir o dado, e a verificação independente confirmou os avisos. Dois continuam em aberto, porque ainda passam sem aviso em parte das situações: datas sem hora em planta que opera 24 h por dia, e backlog menor quando a exportação é curta. Até resolver, não use os indicadores nem a lista de preventivas com dados reais. O caminho previsto é medir uma exportação real e depois fazer a conciliação: cada indicador mostra quantas OS entraram, quantas ficaram fora e por quê.
- **Medir o tempo economizado**: cronometrar a rotina manual de uma semana e comparar com o tempo de revisão das saídas, para trocar "trabalho repetitivo" por um número de horas.
- **Classificador com IA**: comparar com a versão por regras nas descrições com palavras novas, de preferência descrições reais.
- **Programação mais fina**: misturar especialidades numa dupla (mecânico + lubrificador), distribuir as OS dentro do horário do turno de cada técnico e descontar as horas já gastas nas OS em execução.
- **Preditiva com dados da planta**: as regras de alerta só ajudam o programador de verdade com sensores dos próprios equipamentos; a AI4I mostra o método, não a planta.
