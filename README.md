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
| Indicadores da semana | montar a planilha e comparar | relatório pronto, que já diz se cada número foi melhor, normal ou pior que nas últimas 12 semanas | escolher por qual defeito começar |
| Preventivas | conferir plano a plano o vencimento | lista de atrasadas e vencendo + CSV de OS a abrir | conferir as que podem já ter sido feitas, aprovar a abertura das OS e negociar paradas |
| Programação | encaixar OS por técnico e por dia | semana montada, **mantendo as datas que ele já prometeu**, emergência primeiro, duplas nos mesmos dias e no mesmo turno, sem violar restrições | escolher entre o recomendado e a outra saída, na aba "Decidir" |
| Histórico de uma máquina | procurar OS por OS no sistema | as 5 máquinas que mais pararam, por quê e o que fazer, mais a linha do tempo de todas | escolher onde investigar e gastar |
| O que mais quebra | ler descrição por descrição | cada corretiva vira componente + problema + ação; falhas repetidas listadas | analisar a causa das falhas repetidas |

Na segunda-feira, o programador abre **um arquivo** (`programacao_AAAA-SS.xlsx`) e começa pela aba **"Decidir"**: poucas linhas, da mais urgente para a menos urgente, cada uma com o que está acontecendo, **o recomendado, a outra saída e uma lista para escolher**. Lá só entra o que a ferramenta não resolve: inspeções legais (NRs) vencidas ou fora do prazo, urgentes que ficaram de fora, datas prometidas e preventivas novas que precisaram mudar de dia (com o motivo), duplas sem horário comum ou em turnos diferentes, OS sem técnicos suficientes, sem horas estimadas ou com cadastro a corrigir, paradas esquecidas abertas, OS aguardando peça e inspeções legais (NRs) sem OS aberta, preventivas a abrir no sistema, OS que ficam para a próxima semana, quantas falhas repetidas pedem análise e quantos problemas de dados novos há para corrigir.

- **Calendário da planta** ([src/configuracao.py](src/configuracao.py)): a planta opera 24 h, todos os dias (168 h por semana). Os indicadores contam só as horas de operação, e outra planta pode ter outro horário. O mesmo arquivo guarda o nome da planta, os pesos, a reserva de horas e os limites.
- **Limpeza** ([src/limpeza.py](src/limpeza.py)): lê CSV em UTF-8 ou ANSI (datas `AAAA-MM-DD` ou `DD/MM/AAAA`), para com mensagem clara se faltar coluna ou houver valor que não conhece (status, tipo, número ou data), padroniza TAGs e grafias (`Sim` → `S`, `CONCLUIDA` → `Concluída`), converte números digitados com ponto, remove duplicadas, corrige datas trocadas e **marca** (sem excluir) horas absurdas, horas vazias, OS concluídas sem data de fim e descrições sem informação. Cada regra fica registrada num log.
- **Ressalvas** ([src/ressalvas.py](src/ressalvas.py)): campo vazio, zero ou contraditório que muda um indicador (tempo parado sem parada, OS em aberto com data de fim, preventiva sem plano) é marcado, sem ser corrigido, e aparece no Resumo e no terminal com a quantidade. OS cancelada com serviço feito, tipo que contradiz o código do plano e data impossível também vão, OS a OS, para as abas "Decidir" e "Uma a uma". OS em aberto sem horas previstas aparece ao lado do backlog; exportação curta (também para o backlog) e datas sem hora (também em planta 24 h) geram aviso. Só pega os casos listados no arquivo.
- **Travas de entrada** ([src/travas.py](src/travas.py)): antes de gravar qualquer arquivo, a rotina **para** se houver valor impossível (horas negativas, data depois da exportação, técnico sem horas ou com mais de 60 h, plano sem periodicidade) ou dado suspeito (exportação velha, OS que sumiram desde a última execução, TAGs fora do cadastro, preventivas sem plano, mais de 5% das OS recentes com status, tipo ou data contraditória, sem contar o que pode ser rotina normal). Só o dado suspeito pode ser liberado, com `--mesmo-assim`.
- **Indicadores** ([src/indicadores.py](src/indicadores.py)): uma função por indicador, testada com exemplos calculados à mão ([tests/](tests/)).
- **Preventivas** ([src/preventivas.py](src/preventivas.py)): cruza o plano de preventiva com a última execução de cada plano e lista o que está atrasado e o que vence na próxima semana, com as horas por especialidade. Gera um CSV pronto para virar OS, sem duplicar OS que já estão abertas e sem as preventivas que podem já ter sido feitas: falta de dado na exportação não vira OS a abrir.
- **Inspeções legais (NRs)** ([src/inspecoes.py](src/inspecoes.py)): a coluna "inspeção legal (NRs)" (S ou N) da planilha de planos marca as inspeções que a lei obriga. As vencidas, as de vencimento desconhecido e as que vencem em até 21 dias (`DIAS_PRIORIDADE_LEGAL`) entram na programação logo depois das OS prometidas e das emergências (P1); as outras disputam vaga como uma OS comum. A que não couber até o vencimento vai para o topo da aba "Decidir", com o motivo e, se houver, uma vaga antes do vencimento (o programa só sugere, não muda a programação), e uma aba do relatório lista as vencidas, as que vencem em 30, 60 e 90 dias e as de vencimento desconhecido (sem data da última execução). Sem a coluna, a rotina funciona como antes e avisa. **Quem define quais equipamentos se enquadram e os prazos é o Profissional Habilitado**, não o programa. Nos dados de exemplo há 5 planos marcados (caldeira, compressores e empilhadeira), só para mostrar a função.
- **Falta de peça** ([src/pecas.py](src/pecas.py)): a OS "Aguardando peça" continua fora da programação, mas aparece na aba "Decidir" para ser cobrada, nesta ordem: inspeção legal (NRs) com prazo apertado, equipamento parado, prioridade e idade. O Resumo mostra quantas são e quantas horas de serviço (homem-hora) esperam peça. Não há estoque, compra nem previsão de chegada: a base não tem esses dados. A inspeção legal (NRs) que vence em até 21 dias e não tem OS aberta também vai para a lista, como "abrir OS".
- **Programação semanal** ([src/programacao.py](src/programacao.py)): põe primeiro as OS já prometidas, no dia prometido, e preenche o resto das horas com uma otimização (`pulp`) que garante antes as emergências, com limite de 60 s e aviso quando não dá tempo de provar que é a melhor ([tempos com 10, 20 e 40 técnicos](docs/planta-24h.md#equipe-maior-tempo-da-programação)). Uma regra simples roda junto, só para comparação.
- **Escala dos técnicos** ([src/escala.py](src/escala.py)): `dados/brutos/escala.csv` diz as horas de cada técnico em cada dia, e a programação só usa cada um nos dias e nas horas dele, inclusive à noite e no domingo. A dupla trabalha nos dias e no turno em comum. Escala com técnico desconhecido, horas inválidas ou dia repetido para a rotina; dia que falta vira folga, com aviso. Sem o arquivo, vale uma jornada igual para todos, com aviso. Como preencher: [docs/planta-24h.md](docs/planta-24h.md).
- **Classificador de texto** ([src/classificador.py](src/classificador.py)): transforma a descrição livre de cada corretiva em componente + problema + ação, por regras (abreviações, sinônimos e erros de digitação), e lista as falhas repetidas.
- **Três planilhas, uma para cada momento** ([src/relatorio.py](src/relatorio.py)), cada uma com a sua cor:
  - **Programação** (azul), para montar a semana: **Decidir**, **Quem faz o quê** (escolha um técnico numa lista, ou "Todos"), **Horas da equipe** (quem pode pegar mais serviço e os dias livres, cheios e de folga) e **Uma a uma**, para tratar um item de um jeito diferente;
  - **Relatório** (verde), para ver como foi a semana: **Resumo**, **Onde agir primeiro** (os defeitos que se repetem), **Preventivas**, **Inspeções legais (NRs)** e **Corrigir dados**; para consulta, Serviço em aberto, 12 semanas e Dados (histórico);
  - **Histórico** (roxo), para planejar o mês: **Equipamentos**, **Causas e custo** e **Linha do tempo**.
- **O que se recomenda em cada caso** ([src/decisoes.py](src/decisoes.py) e [src/frases.py](src/frases.py)): transforma a lista de itens em poucas decisões, com frases curtas e o nome da máquina no lugar da TAG. A escolha fica só na planilha: o programa ainda não a lê de volta.
- **Visual das planilhas** ([src/visual.py](src/visual.py)): cores, tabelas e listas. Não há macro: as únicas fórmulas são as da escolha do técnico e dos contadores de decisões.
- **Histórico de manutenções** ([src/historico.py](src/historico.py)): as contas da planilha Histórico: horas paradas, principal causa e custo de cada equipamento, e a linha do tempo de todas as OS. Usa os mesmos números do relatório e para se o total de OS, de custo ou de horas não fechar com a base.
- **Execução sem susto** ([src/arquivos.py](src/arquivos.py)): os arquivos são trocados só depois que todos ficaram prontos, e a versão anterior da semana, com as anotações do programador, vai para `saidas/anteriores/`. Se um relatório estiver aberto no Excel, o novo é salvo com a hora no nome. Cada execução fica em `saidas/execucoes.log`; se a rotina parar, aparece o arquivo `saidas/ATENCAO_A_ROTINA_PAROU.txt` com o motivo. Ele já é criado no começo e some quando tudo fica pronto: se alguém fechar a janela ou desligar o computador no meio, ele continua lá, e a execução seguinte avisa que a anterior não terminou.
- **Adaptação** ([src/configuracao.py](src/configuracao.py)): nomes de colunas e valores de outro sistema, feriados e a opção de mostrar só o código dos técnicos ficam na configuração. O passo a passo está em [docs/implantacao.md](docs/implantacao.md).

## 3. Resultado

Com um comando, o programador recebe a semana pronta: relatório de indicadores, preventivas a abrir e programação dos técnicos. O que sobra para ele são as decisões listadas na tabela acima.

Relatório da semana 2026-50 ([saidas/relatorio_pcm_2026-50.xlsx](saidas/relatorio_pcm_2026-50.xlsx)), em horas de operação:

| Indicador | Semana 2026-50 | Últimas 12 semanas |
|---|---:|---:|
| Falhas | 2 | 2,3 por semana |
| MTBF da planta (h) | 2.433 | 2.084 |
| MTTR da planta (h) | 2,9 | 3,7 |
| Disponibilidade | 99,9% | 99,8% |
| Backlog (semanas) | 1,78 | 2,12 |
| % preventiva | 39,8% | 22,1% |
| Aderência à preventiva | 91,4% | 86,4% |
| Cumprimento da programação | 88,0% | 82,4% |

Estes números são da planta 24 h. Os da versão com 2 turnos, e o que explica cada mudança, estão em [docs/planta-24h.md](docs/planta-24h.md).

A coluna das 12 semanas **soma** falhas, horas e OS do período inteiro. A média de 12 MTBFs semanais engana: uma semana com 1 falha dá um MTBF enorme, e a semana sem falha some da média (numa versão antiga, isso inflava o MTBF de 12 semanas em 27%). Numa semana só há 0 a 6 falhas, então o MTBF semanal oscila muito; para tendência, vale a coluna das 12 semanas.

Os gráficos abaixo são só deste README; as planilhas não têm gráfico.

![Aderência, cumprimento e % preventiva](docs/img/aderencia_cumprimento.png)

![Ranking de horas paradas](docs/img/ranking_horas_paradas.png)

**O que os números mostram:** com os parâmetros escolhidos no gerador, a planta sai reativa: só 22% das horas das últimas 12 semanas foram para preventiva, e as envasadoras (EV-401 a EV-403) lideram o tempo parado. Isso não é uma descoberta sobre uma planta real; é o tipo de leitura que o relatório entrega ao programador.

### O que as conferências provam (e o que não provam)

O gerador guarda num gabarito os parâmetros que usou. Isso permite duas conferências diferentes do MTBF:

1. **Contra o MTBF realizado do gerador** (mesma fórmula, aplicada aos dados antes dos defeitos): a diferença é de no máximo 0,01% no MTBF e 0,17% no MTTR. Isso prova que **a limpeza não distorce os dados**. Não prova que o método acerta, porque é a mesma conta dos dois lados.
2. **Contra o parâmetro verdadeiro do sorteio**: mostra quanto erra uma estimativa de MTBF feita com poucas falhas, mesmo com a conta certa.

| Tipo | Falhas em 2 anos | MTBF calculado (h) | MTBF verdadeiro (h) | Diferença |
|---|---:|---:|---:|---:|
| envasadora | 74 | 703 | 700 | 0% |
| bomba | 61 | 1.140 | 1.100 | +4% |
| esteira | 39 | 1.342 | 1.500 | −11% |
| misturador | 32 | 2.176 | 2.000 | +9% |
| rotuladora | 27 | 645 | 900 | −28% |
| compressor | 22 | 1.580 | 1.500 | +5% |
| tanque | 14 | 7.479 | 8.760 | −15% |
| empilhadeira | 11 | 1.585 | 2.000 | −21% |
| trocador de calor | 10 | 3.485 | 4.000 | −13% |
| paletizadora | 9 | 1.938 | 1.200 | +62% |
| caldeira | 6 | 2.903 | 3.000 | −3% |
| torre de resfriamento | 6 | 2.906 | 4.000 | −27% |

**Lição:** com menos de 10 falhas, o MTBF pode errar mais de 60%, e mesmo com 10 a 30 falhas um erro de 20% a 30% é normal (num processo de falhas aleatórias, o erro típico é de cerca de 1 ÷ √falhas). Por isso, na aba Equipamentos do histórico, a máquina com menos de 10 paradas aparece com "Poucas paradas para concluir" e a recomendação é só acompanhar.

**Limpeza.** A limpeza encontrou exatamente os defeitos inseridos de propósito:

| Defeito inserido | Inseridos | Encontrados |
|---|---:|---:|
| OS duplicadas | 54 | 54 removidas |
| TAG fora do padrão | 270 OS | 274 linhas corrigidas (quatro das OS também foram duplicadas; a cópia é corrigida antes de ser removida) |
| Data de fim antes do início | 26 | 26 corrigidas |
| Horas reais absurdas | 15 | 15 marcadas |
| OS concluída sem horas | 104 | 104 marcadas |
| Descrição sem informação | 157 | 157 marcadas |

Total conferido: 5.464 linhas na entrada = 5.410 na saída + 54 duplicadas removidas.

Esses 100% são um **teste de regressão**: as regras foram escritas para os defeitos que o próprio gerador insere (o limite de 5 × as horas estimadas, por exemplo, foi calibrado no erro de vírgula esquecida, que multiplica por 100). Para medir se a limpeza generaliza, [tests/test_limpeza_variantes_novas.py](tests/test_limpeza_variantes_novas.py) tem 9 erros que o gerador **não** produz (`B 101`, `B_101`, `b.101`, `B–101`, `TQ - 103`, horas digitadas com ponto, "executado ok", "serviço realizado", "N/A"). **Antes do ajuste, a limpeza acertou 1 de 9.** Depois do ajuste, 9 de 9; esse segundo número não é teste, porque as regras foram ajustadas para esses casos.

**Preventivas da semana 2026-51** (aba Preventivas e [saidas/preventivas_para_abrir_2026-51.csv](saidas/preventivas_para_abrir_2026-51.csv)): 3 planos atrasados (o mais antigo com 9 dias) e 24 vencendo, somando 36 h de preventiva (30 h de mecânica e 6 h de lubrificação). 25 desses planos já têm OS aberta; só 2 viram OS novas.

### Programação semanal: o que chega pronto e o que fica para o programador

Semana 2026-51 ([saidas/programacao_2026-51.xlsx](saidas/programacao_2026-51.xlsx)): 78 OS candidatas para 10 técnicos em escala 12 x 36, com 38,4 h ou 28,8 h programáveis cada (80% de 4 ou de 3 turnos de 12 h). Não cabe tudo, então alguém precisa escolher. **Antes, essa escolha e o encaixe de cada OS por técnico e por dia eram feitos à mão pelo programador; agora a semana chega montada e conferida contra as restrições** (especialidade, horas e folgas do técnico, número de executantes, OS aguardando peça) a cada execução.

**As datas que ele já prometeu são mantidas.** As 46 OS com status "Programada" entram primeiro, no dia combinado, antes de qualquer outra. 15 delas precisaram de ajuste, e cada ajuste vai para a aba "Uma a uma" com o motivo: 5 tinham data que já passou e foram para a segunda-feira; 8 estavam prometidas para um dia em que faltava gente na escala, por folga da especialidade ou de um dos dois da dupla (o histórico foi gerado sem conhecer a escala); 2 começam depois porque o dia já estava cheio.

**OS de dupla.** O homem-hora (HH) da OS é dividido entre os executantes: uma melhoria de 46 HH feita por 2 técnicos ocupa 23 h de cada um, nos **mesmos dias** e, sempre que a especialidade permite, no **mesmo turno**. Antes, ela ia inteira para um técnico só e voltava como "dividir em etapas", o que era a recomendação errada.

**Envelhecimento.** A cada 4 semanas na fila, a OS sobe um nível de prioridade, até no máximo P2 (P1 continua sendo só emergência). Sem isso, uma OS de prioridade 4 nunca ganhava de outra: uma melhoria aberta havia 277 dias aparecia em "Fica para a próxima semana" toda semana. O envelhecimento não garante a vaga: nesta semana, duas melhorias elétricas de cerca de 46 HH, abertas há mais de 200 dias, já valem como P2 e mesmo assim ficam de fora, porque cada uma ocupa cerca de 23 h de cada técnica da dupla, as duas eletricistas do dia já estão com 82% e 78% das horas tomadas, e o único da noite não pode formar dupla com elas. Aí a decisão é do programador.

**O que sobra para ele decidir** (aba "Decidir"): **9 decisões**, que juntam 71 itens: 46 na aba "Uma a uma", 15 defeitos repetidos e 10 dados a corrigir.

| Assunto | Itens |
|---|---:|
| Inspeção legal (NRs) vencida: a da empilhadeira venceu há 2 dias e foi programada para segunda | 1 |
| Inspeção legal (NRs) fora do prazo: a da caldeira ainda não venceu, mas está prometida para um dia depois do vencimento | 1 |
| Aguardando peça: 158 h de serviço paradas, a mais antiga aberta desde 16/06/2026 | 9 |
| Dupla em turnos diferentes, para combinar o horário (instrumentação, que tem um técnico por turno) | 4 |
| Data prometida ajustada | 15 |
| Abrir preventiva nova no sistema | 2 |
| Fica para a próxima semana (prioridade original 3 ou 4) | 14 |
| Analisar falha repetida (relatório, aba Onde agir primeiro) | 15 |
| Corrigir dados no sistema de origem (relatório, aba Corrigir dados) | 10 |

**Regra simples x otimização.** Depois das OS prometidas, o resto das horas é preenchido de duas formas. A otimização é a versão entregue; a regra simples aparece só na aba Comparação, que fica oculta (botão direito numa aba > Reexibir).

| | Versão 1: regra simples | Versão 2: otimização (`pulp`), entregue |
|---|---:|---:|
| Como decide | ordena por prioridade (com idade), criticidade e idade; dá cada OS ao(s) técnico(s) mais livre(s) | nas horas que sobraram, garante o máximo em prioridade 1, depois em prioridade 2 e só então o maior valor total (entre a 1 e a 2 entram as inspeções legais (NRs) com prioridade) |
| OS prometidas mantidas | 46 de 46 | 46 de 46 |
| OS programadas | 64 | 64 |
| Horas programadas | 270,5 h | 262,5 h |
| Valor programado | 330 (80,9%) | 330 (80,9%) |
| OS prioridade 1 e 2 | 3 de 3 | 3 de 3 |
| OS que voltam para o programador | 14 | 14 |

Valor da OS = peso da prioridade com idade (P1=8 ... P4=1) × peso da criticidade (A=3, B=2, C=1).

**Por que a otimização é a entregue:** ela não ficou atrás da regra em nenhum teste e, quando as horas apertam, devolve menos OS para o programador resolver. **Nesta semana as duas empatam**; na base antiga, de 2 turnos, a vantagem era de 3 OS e 4 pontos de valor. A regra simples é mais fácil de explicar ("urgente primeiro, equipamento crítico primeiro, mais antiga primeiro"), mas "dar ao técnico mais livre" espalha as OS pequenas e deixa buracos que nenhuma OS grande preenche: é o problema clássico de "encher caixas" (*bin packing*). Num caso pequeno montado nos testes, a diferença aparece inteira: com um técnico de 10 h e as OS A (10 h, valor 12), B e C (5 h, valor 8 cada), a regra pega A e para (valor 12), e a otimização pega B + C (valor 16).

**Perguntas que a programação levanta e só o programador (ou a gestão) responde:** os mecânicos do dia ficam com 91% a 95% de ocupação, e os da noite com 69% a 78%, enquanto 6 OS mecânicas de dupla esperam a próxima semana. O motivo é a escala: Marcos e Diego trabalham à noite em turmas alternadas e nunca se encontram. O mesmo vale para o eletricista da noite, com 50%, enquanto 6 OS elétricas de dupla esperam. Vale a pena juntar os dois mecânicos da noite na mesma turma, mesmo deixando a outra sem mecânico, ou ter um segundo eletricista à noite?

### O que mais quebra: classificador de texto das OS

O técnico escreve do jeito dele: `BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC.`, `rotuladora RT-401 aquecendo no orlo, lburif. e liberado`. **Antes, para saber o que mais quebra, o programador lia essas descrições uma a uma.** Agora cada corretiva vira três campos padronizados, e a aba "Onde agir primeiro" do relatório lista as **falhas repetidas**: mesmo equipamento e mesmo componente com 3 ou mais corretivas em 90 dias. OS cancelada não conta; OS em aberto conta como defeito que voltou, e não como conserto feito. Nos 90 dias até 13/12/2026 são **15 falhas repetidas**, que entram na aba "Decidir" como uma decisão só: atacar as 5 piores primeiro, ou só a pior.

Como o classificador lê o texto (versão por regras):

1. normaliza: minúsculas, sem acento, sem pontuação;
2. expande abreviações (`rolam.` → rolamento, `bba` → bomba);
3. corrige erros de digitação: duas letras vizinhas invertidas (`orlo` → rolo) e palavras muito parecidas;
4. procura cada categoria num dicionário de sinônimos (`barulho`, `rangendo` → ruído). O componente e a ação são procurados **primeiro no último trecho da frase** (depois da última vírgula), onde o técnico diz o que fez: em "B-103 vazando pelo retentor do mancal, subst. retentor", o componente é o retentor;
5. quando a OS descreve mais de um serviço, a **troca** é a ação que vale, e teste ou limpeza não escondem o conserto: "trocada a válvula, testado e liberado" é troca. Nessas OS, serviço só pedido não conta: "ajustado o selo, precisa trocar" é ajuste. Com um serviço só, o pedido conta como feito, porque a OS concluída costuma trazer só o pedido ("trocar selo").

| Conferência | Frases | Acerto nos 3 campos |
|---|---:|---:|
| Gabarito do gerador (todas as corretivas com descrição útil) | 1.740 | 100% |
| 30 frases novas, no estilo de técnicos, **antes** de ajustar o dicionário | 30 | 3 de 30 (10%) |
| As mesmas 30 frases, depois de ajustar o dicionário com elas (não é teste) | 30 | 25 de 30 |

As 30 frases estão em [tests/dados/frases_novas.csv](tests/dados/frases_novas.csv), com o componente, o problema e a ação certos. Antes do ajuste, o acerto por campo foi de 50% no componente, 43% no problema e 73% na ação. **Ressalva:** as frases foram escritas pelo Claude, que já conhecia o dicionário; a medição tende a ser otimista. Uma medição mais justa usaria descrições reais ou escritas por quem nunca viu o código.

**Onde a versão por regras erra (e por que o 100% não basta):**

- **O gabarito é generoso.** O gerador monta as descrições com as mesmas listas de palavras que o dicionário conhece, então 100% mostra que as regras tratam bem abreviação, maiúscula, falta de acento e erro de digitação, mas não que elas entendem qualquer texto. O 10% das frases novas é o número de generalização.
- **Palavra nova não é reconhecida.** *Retentor*, *inversor*, *cavitando*, *calibrada*, *incrustação* e *empenado* passaram em branco até serem acrescentadas. Numa planta real, o dicionário cresce assim, uma palavra por vez: esse é o custo de manter a versão por regras.
- **A correção de digitação pode inventar.** *isolamento* virava *rolamento*, *patinando* virava *pingando* e *queimado* virava *queimador*, até essas palavras entrarem na lista de palavras comuns.
- **Peça x conjunto é ambíguo.** Em "válvula de fundo dando passagem, substituída gaxeta da haste", o técnico trocou a gaxeta, mas o planejador quer saber que a válvula falhou. 4 dos 5 erros que restam são desse tipo; o quinto é "desarmando por alta temperatura" (o problema é o aquecimento, e não o desarme).
- **Negação só antes do termo.** "sem vazamento", "não está vazando" e "não foi necessário trocar" são ignorados; "vazamento não encontrado" ainda conta como vazamento. A negação não atravessa a vírgula: em "sem vazamento, folga ou ruído", a folga ainda conta.
- **39 corretivas dos últimos 90 dias não citam o componente** ("parou sem motivo aparente, resetado"). O classificador não inventa: deixa em branco e conta à parte.

A versão com IA (modelo de linguagem por API) ficou de fora por decisão do projeto. Ela seria o próximo passo natural para as palavras novas que o dicionário não conhece.

### Histórico de manutenções

O arquivo [saidas/historico_2026-50.xlsx](saidas/historico_2026-50.xlsx) mostra o que já aconteceu com cada máquina em 2 anos: 5.410 OS, 311 falhas, 1.681,4 h paradas (em horas de operação) e R$ 1.020.205,38 de material.

| Causa da falha | Horas paradas | % acumulado | Falhas |
|---|---:|---:|---:|
| desgaste | 678,5 | 40,4% | 132 |
| elétrica | 345,3 | 60,9% | 52 |
| desconhecida | 323,2 | 80,1% | 47 |
| lubrificação | 168,4 | 90,1% | 38 |
| operação | 166,0 | 100,0% | 42 |

**Cuidados ao ler o custo:** 2.087 OS (39%) têm custo zero, e não dá para saber se não houve material ou se ninguém lançou; por isso a quantidade aparece ao lado do valor. R$ 85.329,73 são de OS ainda em aberto, e a planilha mostra essa parte separada. O custo é só de material, sem mão de obra.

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
.venv\Scripts\python main.py --foto 2026-12-14 --programar 2026-12-28   # escolhe outra semana para programar
.venv\Scripts\python -m pytest                             # roda os testes
.venv\Scripts\python -m src.preditiva                      # Fase 5 (opcional): estudo na base AI4I 2020
.venv\Scripts\python -m src.conferencia                    # confere os resultados com o gabarito do gerador
.venv\Scripts\python -m src.graficos_readme --foto 2026-12-14   # refaz os gráficos deste README
```

Nos dados de exemplo, use sempre `--foto 2026-12-14`: eles foram "exportados" nesse dia, e sem ela o programa para com "Exportação velha?".

Com a exportação do seu sistema, feita na hora, a data é a de hoje e a `--foto` não é necessária:

```powershell
.venv\Scripts\python main.py                              # relatório e programação
.venv\Scripts\python main.py --programar atual            # programa a semana de hoje, em qualquer dia
.venv\Scripts\python main.py --mesmo-assim                # segue com dados suspeitos, depois de você conferir
```

**A data da foto.** `--foto` é a data em que os dados foram exportados do sistema. O relatório mostra a última semana completa (segunda a domingo) antes dela, e a programação é da semana que começa na segunda dessa data, se a exportação foi na segunda; de terça a domingo, é a da semana seguinte, e as OS prometidas que ainda não venceram ficam de fora. OS prometida para depois da semana programada também fica fora, com a data mantida, e o terminal diz quantas são. `--programar` escolhe outra semana, e `--programar atual` usa a semana da foto em qualquer dia. Sem `--foto`, vale a data de hoje: é o uso real, com a exportação feita na hora. Os dados de exemplo foram "exportados" na segunda 14/12/2026; se a exportação parecer antiga (nenhuma OS aberta nos 7 dias antes dela), o programa para.

**Quando uma trava para a rotina.** Nada é gravado, e a mensagem diz o arquivo e a OS, o técnico ou a linha. Valor impossível se corrige no sistema de origem. Dado suspeito se confere e, se estiver certo (parada coletiva sem OS novas, por exemplo), roda-se de novo com `--mesmo-assim`. Não ponha `--mesmo-assim` na tarefa agendada: ele desliga essas travas. A comparação com a última execução só funciona a partir da segunda vez. Os limites ficam em [src/configuracao.py](src/configuracao.py).

O programador começa por `saidas/programacao_AAAA-SS.xlsx` (aba "Decidir"). O relatório da semana sai em `saidas/relatorio_pcm_AAAA-SS.xlsx`, o histórico de cada equipamento em `saidas/historico_AAAA-SS.xlsx`, a lista de preventivas a abrir em `saidas/preventivas_para_abrir_AAAA-SS.csv` e os dados tratados em `dados/tratados/`. O terminal mostra primeiro um resumo para o programador e, no fim, a comparação das duas versões da programação. A conferência com o gabarito dos dados sintéticos roda à parte (`python -m src.conferencia`).

### Agendar a execução semanal (Agendador de Tarefas do Windows)

A tarefa usa a data do dia em que roda, então só serve com uma exportação nova em `dados/brutos/` antes de cada execução. Com os dados de exemplo ela para com "Exportação velha?".

Pelo Windows PowerShell (o azul, que já vem no Windows), trocando `C:\caminho\mini-pcm` pela pasta do projeto:

```powershell
schtasks /Create /SC WEEKLY /D MON /ST 07:00 /TN "Mini-PCM relatorio semanal" /TR '\"C:\caminho\mini-pcm\.venv\Scripts\pythonw.exe\" \"C:\caminho\mini-pcm\main.py\" --programar atual'
```

Copie com as aspas como estão: as simples por fora e `\"` em cada caminho. Elas são necessárias mesmo que a pasta não tenha espaço no nome.

O `pythonw.exe` (com **w**) roda sem abrir janela, então ninguém a fecha sem querer. Por isso, nada aparece na tela: confira o resultado na pasta `saidas/`. Se o `ATENCAO_A_ROTINA_PAROU.txt` estiver lá alguns minutos depois das 7h, a rotina parou ou foi interrompida, e o texto diz o que fazer. Quem já agendou com `python.exe` roda o comando de novo e confirma a troca da tarefa. Se `saidas/execucoes.log` não tiver nenhuma linha do dia, a rotina nem começou: rode o mesmo comando no PowerShell com `python.exe` para ver o erro.

Isso roda o relatório toda segunda-feira às 7h, com a foto na própria segunda. Os caminhos do projeto são resolvidos a partir do `main.py`, então não é preciso definir a pasta de trabalho.

Pela interface: abra o **Agendador de Tarefas** > **Criar Tarefa Básica** > gatilho **Semanalmente** (segunda, 07:00) > ação **Iniciar um programa**, com o `pythonw.exe` do `.venv` em *Programa* e o caminho do `main.py`, seguido de `--programar atual`, em *Argumentos*. Nas propriedades da tarefa, marque **"Executar a tarefa o mais cedo possível após uma inicialização agendada ter sido perdida"**, para o relatório sair mesmo se o computador estiver desligado no horário. O `--programar atual` garante que, mesmo rodando na terça, saia a programação desta semana, e não a da próxima; nesse caso ela ainda distribui horas na segunda que já passou.

## 5. Premissas

- **Dados sintéticos**: 104 semanas (16/12/2024 a 13/12/2026), 29 equipamentos, 10 técnicos em escala 12 x 36 (média de 42 h por semana). Ver [src/gerar_dados.py](src/gerar_dados.py).
- **Calendário da planta**: 24 h, todos os dias (168 h por semana), com equipe de manutenção de dia e de noite. As falhas são sorteadas por distribuição exponencial em **horas de operação**, com MTBF por tipo de equipamento; os reparos, por lognormal, em horas de relógio.
- **Escala**: a turma da fictícia é uma escolha do projeto ([docs/planta-24h.md](docs/planta-24h.md)). O turno da noite conta no dia em que começa.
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

"Tempo parado em operação" conta só a parte da parada que caiu dentro do horário da planta. Na planta 24 h é a parada inteira. Numa planta que fecha às 22h, um reparo que atravessa a noite só tira produção até as 22h e depois da abertura, e o MTTR fica menor que a duração no relógio.

A falha conta no período em que a parada **começa**, e o tempo parado conta em **todos** os períodos que a parada atravessa. Por isso, numa janela curta, a disponibilidade não é exatamente MTBF ÷ (MTBF + MTTR). Uma falha concluída sem tempo parado registrado (vazio ou zero) conta como falha, mas fica fora do tempo parado e do MTTR, e aparece na aba Dados (histórico). Com uma parada assim na semana, MTBF, MTTR e disponibilidade aparecem como "Número a conferir", e não como melhor ou pior que o normal. Falha em TAG fora do cadastro não entra nos indicadores; o Resumo mostra quantas são. Quando o Resumo trouxer uma linha "ATENÇÃO, dados a conferir", o indicador citado foi calculado com os dados como vieram: corrija na origem antes de confiar nele. A falta dessa linha não garante que os dados estejam certos: ela só cobre os casos listados em [src/ressalvas.py](src/ressalvas.py).

- **Vencimento da preventiva**: dia da última execução concluída + periodicidade do plano. Atrasada = venceu antes da segunda-feira da semana; Vencendo = vence de segunda a domingo. Preventiva que vence no domingo fica no domingo, se alguém da especialidade trabalha nesse dia; senão, vai para o último dia com equipe antes dele. Se o plano já tem uma OS concluída sem data de fim, ele fica na lista com um aviso, mas não vai para o CSV: a preventiva pode já ter sido feita.
- **Falta de dado não vira OS a abrir**: só vai para o CSV a preventiva que vence na semana, sem OS aberta e sem sinal de que já foi feita. A atrasada sem OS, a sem execução registrada e a que tem uma OS mal gravada (cancelada com serviço feito, com outro tipo ou sem o código certo do plano) ficam na planilha, em "Conferir antes de abrir", com o motivo, e a tela diz quantas são. **Limite:** se faltar na exportação a própria OS aberta nos últimos dias, a preventiva que vence na semana parece sem OS, e o programa não tem como saber.
- **Exportação sem nenhuma preventiva concluída**: a rotina gera as planilhas e avisa. % preventiva e aderência aparecem como "Sem dados", e nenhuma preventiva vai para o CSV.
- **Exportação sem nenhuma corretiva**: a rotina gera as planilhas e avisa. Paradas, MTBF, MTTR, disponibilidade e % preventiva aparecem como "Sem dados", porque zero parada seria um número falso.

As decisões por trás de cada definição estão no registro de decisões do [CLAUDE.md](CLAUDE.md).

## 6. Como foi feito

Eu defini o escopo, a planta fictícia, as regras de negócio (cada uma está no registro de decisões do [CLAUDE.md](CLAUDE.md)) e conferi os resultados de cada fase. O código foi escrito com o **Claude Code**, seguindo as regras de trabalho do `CLAUDE.md`: uma fase por vez, código comentado em português, testes com contas feitas à mão, dados brutos intocáveis e nenhuma regra de negócio decidida sem a minha confirmação.

Depois das 5 fases, uma revisão do projeto inteiro encontrou problemas que mudaram os números deste README: os dados tinham serviço à noite e no domingo numa planta de 2 turnos, a média de 12 semanas do MTBF estava errada, as OS de dupla viravam "dividir em etapas" e algumas validações conferiam o código contra ele mesmo. As correções estão no histórico de commits.

O projeto é um **modelo**: a planta, os dados e as regras são fictícios de propósito, para que a estrutura (limpeza, indicadores, preventivas, programação e classificação de texto) possa ser adaptada às necessidades de uma empresa ou de uma pessoa. Cada regra de negócio está isolada numa função e registrada no `CLAUDE.md`, justamente para ser trocada.

## 7. Próximos passos

- **Bloqueio para dados reais**: OS cancelada com serviço feito, tipo que contradiz o código do plano, data impossível, datas sem hora, exportação só dos últimos meses e OS em aberto sem horas previstas dão número errado (prova em [docs/revisoes.md](docs/revisoes.md)). A rotina avisa os seis casos, sem corrigir o dado. A verificação independente conferiu os seis avisos. Até resolver, não use os indicadores nem a lista de preventivas com dados reais. O caminho previsto é medir uma exportação real e depois fazer a conciliação: cada indicador mostra quantas OS entraram, quantas ficaram fora e por quê.
- **Medir o tempo economizado**: cronometrar a rotina manual de uma semana e comparar com o tempo de revisão das saídas, para trocar "trabalho repetitivo" por um número de horas.
- **Classificador com IA**: comparar com a versão por regras nas descrições com palavras novas, de preferência descrições reais.
- **Programação mais fina**: misturar especialidades numa dupla (mecânico + lubrificador), marcar a hora de cada OS dentro do turno e descontar as horas já gastas nas OS em execução.
- **Preditiva com dados da planta**: as regras de alerta só ajudam o programador de verdade com sensores dos próprios equipamentos; a AI4I mostra o método, não a planta.
