# Mini-PCM

Automação de tarefas de **Planejamento e Controle de Manutenção (PCM)** para uma planta industrial fictícia, a *Lubrificantes Serra Azul*, com Python e pandas.

> Todos os dados são **100% sintéticos**, gerados por um script com semente fixa. Nenhuma empresa real está envolvida.

> Projeto de portfólio feito **com o Claude Code** (o [CLAUDE.md](CLAUDE.md) com as regras de trabalho e o histórico de commits estão no repositório). A seção [Como foi feito](#6-como-foi-feito) diz o que foi decisão minha e o que foi escrito pela ferramenta.

**Princípio do projeto: liberar tempo do programador de PCM.** Cada automação existe para tirar trabalho manual de quem planeja e programa a manutenção, para que ele gaste o tempo decidindo, e não copiando, conferindo e montando planilhas.

## 1. Problema

O programador de PCM repete, toda semana, uma rotina manual antes de poder tomar qualquer decisão:

1. **Arrumar os dados**: exportar as ordens de serviço (OS) do sistema, corrigir TAGs digitadas de formas diferentes, apagar OS duplicadas e caçar horas lançadas erradas.
2. **Montar os indicadores**: MTBF, MTTR, disponibilidade, backlog, aderência à preventiva e cumprimento da programação, numa planilha.
3. **Controlar as preventivas**: descobrir, plano a plano, o que venceu e o que vai vencer, e abrir as OS que faltam sem duplicar as que já existem.
4. **Programar a semana**: decidir qual técnico faz qual OS, conferindo especialidade, horas disponíveis e prioridade, e distribuir tudo pelos dias.
5. **Descobrir o que mais quebra**: ler as descrições livres das corretivas ("BBA B-102 VAZANDO NO SELO MEC., TROC. SELO") para achar as falhas que se repetem.

É trabalho repetitivo, que depende de quem faz, e em que erros de digitação passam despercebidos. Sobra pouco tempo para a parte que só ele pode fazer: analisar, negociar paradas com a produção e decidir o que fica para depois. **Não medi quanto tempo isso leva**: é o primeiro item dos [próximos passos](#7-próximos-passos).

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

Relatório da semana 2026-50 ([saidas/relatorio_pcm_2026-50.xlsx](saidas/relatorio_pcm_2026-50.xlsx)). A planta opera de segunda a sábado, das 6h às 22h (96 h por semana), e MTBF, MTTR e disponibilidade usam **horas de operação**:

| Indicador | Semana 2026-50 | Média de 12 semanas |
|---|---:|---:|
| Falhas | 3 | 3,8 |
| MTBF da planta (h) | 923 | 873 |
| MTTR da planta (h) | 4,9 | 4,5 |
| Disponibilidade | 99,5% | 99,5% |
| Backlog (semanas) | 2,13 | 2,06 |
| % preventiva | 30,3% | 21,1% |
| Aderência à preventiva | 88,9% | 85,5% |
| Cumprimento da programação | 81,8% | 77,3% |

![Aderência, cumprimento e % preventiva](docs/img/aderencia_cumprimento.png)

![Ranking de horas paradas](docs/img/ranking_horas_paradas.png)

(Os gráficos são refeitos por `python -m src.graficos` a partir do relatório.)

**Como ler estes números: eles devolvem o que o gerador colocou nos dados.** A planta parece "reativa" (só 21% das horas, em média, vão para preventiva) porque, no gerador, uma preventiva leva cerca de 2 h, uma corretiva cerca de 8,6 h e uma melhoria cerca de 31 h; as envasadoras (EV-401 a EV-403) lideram o tempo parado porque têm o menor MTBF sorteado (400 h). Numa planta real isso seria um achado; aqui mostra que o relatório enxerga o que está nos dados, não que a planta é assim. O mesmo vale para a disponibilidade de 99,5%: ela é alta porque os MTBF sorteados (400 a 5.000 h) são muito maiores que os reparos (2 a 6 h). Não é uma observação sobre plantas reais.

### Os indicadores conferem com a verdade? Duas conferências, que provam coisas diferentes

O gerador guarda um gabarito com dois valores por tipo de equipamento: o MTBF **realizado** (a mesma fórmula aplicada aos dados limpos, que o gerador conhece) e o MTBF **verdadeiro** (o parâmetro sorteado, em horas de operação).

1. **Calculado x realizado: prova que a limpeza e o cálculo não distorcem.** A diferença máxima é de 0,18% (o MTTR da esteira, 2,83 contra 2,84: arredondamento do gabarito, que guarda duas casas decimais).
2. **Calculado x verdadeiro: mostra o erro de estimar com poucas falhas.** Aqui a diferença chega a 61%, e não é defeito do cálculo: com 9 falhas, a média amostral de uma exponencial varia muito.

| Tipo | Falhas | MTBF calculado (h) | MTBF verdadeiro (h) | Diferença | Base |
|---|---:|---:|---:|---:|---|
| envasadora | 78 | 380 | 400 | -5% | ok |
| bomba | 52 | 764 | 629 | +21% | ok |
| esteira | 34 | 878 | 857 | +2% | ok |
| misturador | 33 | 1.204 | 1.143 | +5% | ok |
| rotuladora | 18 | 552 | 514 | +7% | ok |
| compressor | 16 | 1.243 | 857 | +45% | ok |
| tanque | 15 | 3.989 | 5.006 | -20% | ok |
| caldeira | 10 | 993 | 1.714 | -42% | ok |
| paletizadora | 9 | 1.106 | 686 | +61% | pouco confiável |
| empilhadeira | 8 | 1.245 | 1.143 | +9% | pouco confiável |
| torre de resfriamento | 8 | 1.242 | 2.286 | -46% | pouco confiável |
| trocador de calor | 8 | 2.490 | 2.286 | +9% | pouco confiável |

O relatório marca como **"pouco confiável" o MTBF com menos de 10 falhas** (coluna "Base do MTBF" na aba Equipamentos). A tabela mostra o limite desse aviso: "ok" não é garantia. O compressor (16 falhas) erra 45% e a caldeira (10 falhas), 42%. Dez falhas é um corte prático, não uma prova de precisão.

### A limpeza encontra os defeitos inseridos

O gerador insere defeitos de propósito, e a limpeza os encontra todos:

| Defeito inserido | Inseridos | Encontrados |
|---|---:|---:|
| OS duplicadas | 54 | 54 removidas |
| TAG fora do padrão | 270 | 271 corrigidas (a 271ª é a cópia duplicada de uma OS com TAG errada, removida depois) |
| Data de fim antes do início | 26 | 26 corrigidas |
| Horas reais absurdas | 15 | 15 marcadas |
| OS concluída sem horas | 104 | 104 marcadas |
| Descrição sem informação | 156 | 156 marcadas |

Total conferido: 5.462 linhas na entrada = 5.408 na saída + 54 duplicadas removidas.

**O que esse 100% prova e o que não prova.** A limpeza foi escrita olhando os defeitos que o gerador cria, então acertar todos é um **teste de regressão** (avisa se algo quebrar), não uma prova de que ela aguenta dados reais. Para testar o que o gerador não produz, há 32 variantes novas em [tests/test_limpeza_variantes_novas.py](tests/test_limpeza_variantes_novas.py): **21 passam e 11 são limitações conhecidas**, registradas como `xfail` (o teste documenta a falha e avisa quando ela for corrigida). As 11: TAG com espaço no meio, sublinhado, ponto ou hífen duplo; horas negativas; 1.000 h sobre uma estimativa de 250 h (abaixo do corte de 5x); 0 h numa OS concluída; e descrições como "ver OS anterior", "sem descrição" e "feito ok". Esses números foram medidos antes de mexer na limpeza e a limpeza não foi alterada depois.

**Preventivas da semana 2026-51** (aba Preventivas e [saidas/preventivas_para_abrir_2026-51.csv](saidas/preventivas_para_abrir_2026-51.csv)): 7 planos atrasados (o mais antigo com 9 dias) e 23 vencendo, somando 42 h de preventiva (32 h de mecânica, 7 h de lubrificação e 3 h de instrumentação). 27 desses planos já têm OS aberta; só 3 viram OS novas.

### Programação semanal: o que chega pronto e o que fica para o programador

Semana 2026-51 ([saidas/programacao_2026-51.xlsx](saidas/programacao_2026-51.xlsx)): 83 OS candidatas (733 h estimadas) para 10 técnicos com 35,2 h programáveis cada (80% de 44 h, 352 h no total). Não cabe tudo, então alguém precisa escolher. **Antes, essa escolha e o encaixe de cada OS por técnico e por dia eram feitos à mão pelo programador; agora a semana chega montada e conferida contra as restrições** (especialidade, horas do técnico, OS aguardando peça) a cada execução. Saíram 65 OS programadas, 300,5 h.

**As datas que ele já prometeu são mantidas.** As 42 OS com status "Programada" (147,5 h) entram primeiro, no dia combinado, antes de qualquer outra. Só 10 precisaram de ajuste, e cada ajuste vai para a aba "Para decidir" com o motivo:

- 7 tinham data que já passou: foram para a segunda-feira;
- 2 começam um dia depois do prometido (dia já cheio);
- 1 foi adiantada para terminar dentro da semana.

Nenhuma data prometida cai no domingo, porque os dados seguem o calendário da planta (segunda a sábado).

**O que sobra para ele decidir: 58 itens**, 31 na aba "Para decidir" e mais 27 em duas abas do relatório (falhas repetidas e problemas de dados novos).

| Assunto | Itens |
|---|---:|
| Dividir em etapas (melhorias elétricas de 45,5 a 47 h, maiores que a semana de um técnico) | 3 |
| Data prometida ajustada | 10 |
| Abrir preventiva nova no sistema | 3 |
| Fica para a próxima semana (12 de prioridade 4 e 3 de prioridade 3) | 15 |
| Analisar falha repetida (relatório, aba O que mais quebra) | 18 |
| Corrigir dados no sistema de origem (relatório, aba Qualidade dos dados) | 9 |

**Regra simples x otimização.** Depois das OS prometidas, o resto das horas é preenchido de duas formas. A otimização é a versão entregue; a regra simples aparece só na aba Comparação.

| | Versão 1: regra simples | Versão 2: otimização (`pulp`), entregue |
|---|---|---|
| Como decide | ordena por prioridade, criticidade e idade; dá cada OS ao técnico mais livre | escolhe o conjunto de OS de maior valor que cabe nas horas que sobraram |

Valor da OS = peso da prioridade (P1=8 ... P4=1) × peso da criticidade (A=3, B=2, C=1).

**Nesta semana, as duas dão o mesmo resultado** (65 OS, 300,5 h, valor 283 de 325 possíveis, 18 OS devolvidas ao programador). Como esta semana sozinha não diz qual é melhor, o estudo [src/comparacao_sorteios.py](src/comparacao_sorteios.py) refaz a comparação com 12 sorteios dos dados (a semente do projeto e mais 11), programando a semana seguinte de cada um:

- a otimização nunca perde no valor programado: **ganha em 11 dos 12 sorteios e empata em 1** (justamente o da semente 42, o do projeto);
- o ganho é pequeno em valor (média de +3,7 pontos sobre 335, cerca de 1%), mas maior em horas encaixadas (média de +19 h por semana, até +38 h) e em OS devolvidas ao programador (1,4 a menos, até 3 a menos);
- a tabela completa está em [saidas/comparacao_sorteios.csv](saidas/comparacao_sorteios.csv).

**Por que a otimização é a entregue:** ela nunca programa menos valor, encaixa mais horas e devolve menos OS para o programador resolver. A regra simples é mais fácil de explicar ("urgente primeiro, equipamento crítico primeiro, mais antiga primeiro"), mas "dar ao técnico mais livre" espalha as OS pequenas e deixa buracos que nenhuma OS grande preenche: é o problema clássico de "encher caixas" (*bin packing*). Num caso pequeno montado nos testes, a diferença aparece inteira: com um técnico de 10 h e as OS A (10 h, valor 12), B e C (5 h, valor 8 cada), a regra pega A e para (valor 12), e a otimização pega B + C (valor 16). A vantagem real é modesta, então o argumento mais forte para a otimização é o de não perder, não o de ganhar muito.

**Perguntas que a programação levanta e só o programador (ou a gestão) responde:** a lubrificação (T10) fica com 53% de ocupação, porque quase não há OS de lubrificação em aberto (17,5 h no backlog), e a regra "só a própria especialidade" impede que essas horas ajudem a mecânica. As três melhorias elétricas de 45,5 a 47 h não cabem na semana de nenhum eletricista: dividir em etapas ou passar para a semana seguinte é escolha dele.

### O que mais quebra: classificador de texto das OS

O técnico escreve do jeito dele: `BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC.`, `rotuladora RT-401 aquecendo no orlo, lburif. e liberado`. **Antes, para saber o que mais quebra, o programador lia essas descrições uma a uma.** Agora cada corretiva vira três campos padronizados, e a aba "O que mais quebra" do relatório lista as **falhas repetidas**: mesmo equipamento e mesmo componente com 3 ou mais corretivas em 90 dias.

Nos 90 dias até 13/12/2026 são **18 falhas repetidas**, que entram nos itens para decidir como "Analisar falha repetida". A primeira é o sensor de presença da EV-402: 9 corretivas, 4 delas com parada.

Como o classificador lê o texto (versão por regras):

1. normaliza: minúsculas, sem acento, sem pontuação;
2. expande abreviações (`rolam.` → rolamento, `bba` → bomba);
3. corrige erros de digitação: duas letras vizinhas invertidas (`orlo` → rolo) e palavras muito parecidas;
4. procura cada categoria num dicionário de sinônimos (`barulho`, `rangendo` → ruído). O componente é procurado no texto inteiro; problema e ação, só depois da TAG, para o nome do equipamento não ser lido como ação.

| Conferência | OS | Acerto nos 3 campos |
|---|---:|---:|
| Gabarito do gerador (todas as corretivas com descrição útil) | 1.728 | 100% (**não mede texto novo**, veja abaixo) |
| Frases novas, escritas por uma pessoa sem olhar o dicionário | 0 | **sem medida ainda** |

**Não há, até aqui, uma medida do classificador em texto que ele não viu.** O 100% do gabarito não serve para isso: o gerador monta as descrições com as mesmas listas de palavras que o dicionário conhece. Ele mostra que as regras tratam bem abreviação, maiúscula, falta de acento e erro de digitação, não que entendem qualquer texto. Já existe a função que mede o acerto em frases novas e um arquivo vazio para recebê-las ([tests/dados/LEIA-ME.md](tests/dados/LEIA-ME.md) explica como preencher: 30 frases, escritas antes de olhar o dicionário). Numa tentativa informal anterior, com 12 frases escritas à mão, o dicionário deixou passar várias palavras; elas foram acrescentadas depois e, como as mesmas frases ampliaram o dicionário, o acerto posterior não vale como medida e não aparece aqui.

**Onde a versão por regras erra:**

- **Palavra nova não é reconhecida.** Nas frases da tentativa informal, *entupido*, *rasgada*, *sem pressão*, *engraxado*, *balanceado* e *mancal* passaram em branco até serem acrescentadas ao dicionário. Numa planta real, o dicionário cresce assim, uma palavra por vez: esse é o custo de manter a versão por regras.
- **A correção de digitação pode inventar.** *queimado* chegou a virar *queimador* (um componente da caldeira) antes de *queimado* entrar no dicionário como problema.
- **Frase sem verbo conhecido fica sem problema.** Em "garra não fecha", nenhuma palavra indica o problema.
- **33 corretivas dos últimos 90 dias não citam o componente** ("parou sem motivo aparente, resetado"). O classificador não inventa: deixa em branco e conta à parte.

A versão com IA (modelo de linguagem por API) ficou de fora por decisão do projeto. Ela seria o próximo passo natural para as palavras novas que o dicionário não conhece.

### Preditiva (Fase 5, opcional): estudo com a base pública AI4I 2020

> **Atenção:** a AI4I 2020 é uma base **sintética** e muito usada em cursos de aprendizado de máquina. **Não é da planta Serra Azul** e não entra na rotina semanal: é um estudo. Fonte: *AI4I 2020 Predictive Maintenance Dataset*, UCI Machine Learning Repository, DOI [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C), licença CC BY 4.0 (arquivo em `dados/externos/`).

São 10.000 processos de uma máquina, com temperatura do ar e do processo, rotação, torque e desgaste da ferramenta, e 339 falhas (3,4%) em 5 modos. Uma **árvore de decisão** aprende quando alertar e devolve **regras em português**, que o programador entende e pode usar para antecipar uma OS. Um modelo caixa-preta daria só uma nota de risco.

**A lição principal, com ressalva: conhecendo a física da falha, uma árvore simples recupera as regras.** Com as leituras cruas, a árvore pega 39% das falhas. Com três variáveis que um engenheiro calcularia (diferença de temperatura, potência = torque × rotação e esforço = desgaste × torque), pega 84%, com quase nenhum alarme falso. A ressalva: a base é sintética e foi gerada justamente por regras sobre essas grandezas, então era de se esperar que elas funcionassem. Em dados reais não há essa garantia.


| Teste (30% da base, que o modelo não viu) | Falhas pegas | Alarmes falsos | Alarmes certos |
|---|---:|---:|---:|
| Leituras dos sensores | 40 de 102 (39%) | 17 | 70% |
| Leituras + variáveis de engenharia | **86 de 102 (84%)** | **4** | **96%** |

Dar peso extra às falhas pegaria 6 a mais (92 em vez de 86), mas com 137 alarmes falsos em vez de 4: cada um é uma inspeção programada à toa. Por isso a versão entregue não usa esse peso. Esses números saem do próprio código (`python -m src.preditiva` calcula as duas versões e mostra as duas linhas).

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
.venv\Scripts\python -m src.graficos      # refaz os gráficos do README (depois do main.py)
.venv\Scripts\python -m src.comparacao_sorteios  # estudo: regra simples x otimização em 12 sorteios (cerca de 1 min)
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
- **Calendário da planta** ([src/calendario.py](src/calendario.py)): segunda a sábado, das 6h às 22h (2 turnos de 8 h, 96 h por semana); domingo parado. O gerador respeita esse calendário: as OS são abertas e executadas dentro do horário. A exceção são as corretivas de emergência, que podem começar e terminar fora dele. Um vencimento de preventiva no domingo vai para o sábado (se estava no prazo) ou para a segunda (se já estava atrasada).
- **Definições dos indicadores** (em horas de operação):

| Indicador | Fórmula |
|---|---|
| Falha | OS corretiva com parada do equipamento |
| MTBF (h) | (horas de operação do período − tempo parado em operação) ÷ nº de falhas |
| MTTR (h) | tempo parado em operação ÷ nº de falhas |
| Disponibilidade | (horas de operação do período − tempo parado em operação) ÷ horas de operação do período |
| Backlog (semanas) | horas estimadas das OS não concluídas ÷ capacidade semanal da equipe |
| % preventiva | horas em preventiva ÷ horas executadas (sem horas absurdas) |
| Aderência à preventiva | preventivas concluídas até o dia programado ÷ preventivas vencidas |
| Cumprimento da programação | OS programadas e concluídas na semana ÷ OS programadas (sem emergências) |

- **Tempo parado**: nos indicadores conta só a parte que cai dentro do horário de operação, porque só ela tirou produção. O `tempo_parado_h` do CSV guarda o tempo de relógio do reparo.
- **MTBF com menos de 10 falhas** é marcado como "pouco confiável" (veja a tabela de conferência na seção 3).
- **Vencimento da preventiva**: dia da última execução concluída + periodicidade do plano. Atrasada = venceu antes da segunda-feira da semana; Vencendo = vence de segunda a domingo.

**O que este projeto não prova:**

- Que os resultados valem para uma planta real. Os dados são sintéticos e vários resultados (ranking de equipamentos, % preventiva, disponibilidade de 99,5%) são consequência dos parâmetros do gerador.
- Que a limpeza e o classificador aguentam texto e dados reais. Os acertos de 100% contra o gabarito são testes de regressão; a medida honesta em texto novo ainda não existe.
- Que a otimização compensa muito. Em 12 sorteios, ela nunca perde, mas ganha pouco em valor.

As decisões por trás de cada definição estão no registro de decisões do [CLAUDE.md](CLAUDE.md).

## 6. Como foi feito

> **[JOHN: revisar esta seção antes de publicar. O texto foi escrito a partir do registro de decisões do CLAUDE.md e do histórico do repositório. Onde aparecer [JOHN: ...], falta informação que só você tem. Troque pelo que for verdade ou apague a frase.]**

**O que foi decisão minha.** Eu defini o escopo (uma planta fictícia, cinco fases, só o que tira trabalho do programador de PCM), o princípio do projeto (liberar tempo do programador, e não otimizar a carga dos técnicos) e as regras de trabalho do [CLAUDE.md](CLAUDE.md). As regras de negócio do [registro de decisões](CLAUDE.md#12-registro-de-decisões) foram decididas ou confirmadas por mim, entre elas: a definição de falha repetida (3 ou mais corretivas em 90 dias), não fazer a versão do classificador com IA, medir o classificador contra o gabarito do gerador, o calendário da planta (segunda a sábado, das 6h às 22h), a contagem do tempo parado só dentro do horário de operação, o aviso de MTBF com menos de 10 falhas e o momento de tornar o repositório público.

**O que foi escrito com o Claude Code.** O código, os testes e este README foram escritos com o Claude Code, seguindo as regras do `CLAUDE.md` (uma fase por vez, explicar antes de escrever, código simples e comentado em português, conferir totais, commits pequenos). Por isso o `CLAUDE.md` está no repositório e o histórico de commits mostra as fases. Eu conferia as saídas contra o gabarito e decidia as regras de negócio. [JOHN: diga quais trechos do código você consegue explicar sem ajuda e quais ainda não.]

**O que a revisão corrigiu.** Depois de terminar as fases 0 a 5, o projeto passou por uma revisão crítica, e esta versão corrige o que ela achou:

1. **Os dados ignoravam o calendário da planta.** A planta opera 6 dias por semana em 2 turnos, mas o gerador criava e executava OS em todos os horários, inclusive de madrugada e aos domingos. O MTBF e a disponibilidade usavam horas corridas (168 h por semana), o que inflava o MTBF em cerca de 75% e dava 99,9% de disponibilidade. Agora o gerador, a limpeza e os indicadores usam o calendário e as horas de operação.
2. **Havia testes circulares apresentados como prova.** O MTBF "batia com a verdade" (0,17%), mas só contra o que o próprio gerador calculava, e o classificador acertava "11 de 12" frases que tinham servido para ampliar o dicionário. Agora o README separa o que cada conferência prova (seção 3) e deixa claro que não há medida do classificador em texto novo.
3. **O README não dizia que o código foi escrito com o Claude Code.** Agora diz, no topo e nesta seção.

A revisão também achou ajustes menores: o total de itens para decidir no terminal (26) não batia com o Excel (54); agora o terminal soma os seis assuntos, e o número sai dos dados; a tabela do README não trazia as falhas repetidas; a afirmação "a planta é reativa" era consequência dos parâmetros do gerador, não um achado; e o número dos 137 alarmes falsos do peso extra não era calculado em lugar nenhum do código.

**O que aprendi.** [JOHN: 2 a 3 frases, nas suas palavras. Sugestões de assunto: o que mudou no seu jeito de usar pandas; por que o calendário da planta muda um indicador; a diferença entre testar contra os dados que você mesmo gerou e testar contra dados novos.]

**O que eu faria diferente.** [JOHN: 1 a 2 frases. Um ponto que já aparece no histórico: começar pelo calendário da planta antes de gerar os dados, em vez de descobrir na revisão.]

## 7. Próximos passos

- **Medir o tempo economizado**: cronometrar a rotina manual de uma semana e comparar com o tempo de revisão das saídas, para trocar "horas por semana" por um número.
- **Medir o classificador em texto novo**: escrever as 30 frases de [tests/dados/LEIA-ME.md](tests/dados/LEIA-ME.md) sem olhar o dicionário e anotar o acerto da primeira vez.
- **Classificador com IA**: comparar com a versão por regras nas descrições com palavras novas.
- **Dados mais realistas**: sortear parâmetros de falha que deem disponibilidades mais baixas e comparar com a literatura, para o relatório ter números menos "fáceis".
- **Preditiva com dados da planta**: as regras de alerta só ajudam o programador de verdade com sensores dos equipamentos da Serra Azul; a AI4I mostra o método, não a planta.
