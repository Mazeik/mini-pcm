# Roteiro para usar o projeto numa empresa

O repositório é um modelo com dados fictícios. Para usar com dados reais, siga as etapas na ordem.

> **Bloqueio em aberto (30/12/2026):** não use os indicadores nem a lista de preventivas para decidir com dados reais. Os seis casos conhecidos que mudam o resultado têm aviso, conferido pela verificação independente (OS cancelada com serviço feito, tipo que contradiz o código do plano, data impossível, OS sem horas previstas, datas sem hora e exportação curta): o número continua errado até o dado ser corrigido na origem. Detalhes em [revisoes.md](revisoes.md).

## 1. Autorização

- [ ] Gestor e TI aprovaram, por escrito, o uso da ferramenta e dos dados.
- [ ] Ficou combinado onde a pasta vai ficar e quem pode abrir e editar (só quem precisa).
- [ ] Ficou combinado por quanto tempo guardar as planilhas, que têm dados de técnicos (LGPD).
- [ ] Ferramentas de IA só leem dados reais se a empresa autorizar. Sem isso, desenvolva com os dados fictícios.

## 2. Cópia separada

- [ ] Baixe o ZIP do repositório (não use `git clone`: a cópia continuaria ligada ao repositório público).
- [ ] Na cópia, apague `src/gerar_dados.py`, `tests/test_adaptacao.py` e `tests/test_planta_24h.py` (usam o gerador) e o conteúdo de `dados/brutos/`, `dados/tratados/` e `saidas/`.
- [ ] Instale as bibliotecas como no README.

## 3. Entender a exportação

Compare com a lista de colunas da seção 5 do `CLAUDE.md` e responda:

- [ ] Quais são os nomes das colunas? → `COLUNAS_DA_EMPRESA`
- [ ] Quais status, tipos, prioridades e especialidades existem? → `VALORES_DA_EMPRESA`
- [ ] A OS preventiva guarda o número do plano (`id_plano`)? Sem ele, a ferramenta não sabe a última execução.
- [ ] O equipamento parado e o tempo de parada são preenchidos? Sem eles, MTBF e MTTR não valem.
- [ ] As horas são homem-hora (somando os técnicos) ou horas de relógio? O projeto espera homem-hora.
- [ ] A exportação traz **todas** as OS, sem filtro de área, status ou período curto? Ela precisa cobrir pelo menos a maior periodicidade dos planos (preventiva anual = mais de 1 ano de OS).
- [ ] As OS **em aberto** vieram todas, sem limite de data? Exporte-as à parte se o histórico for curto: sem as antigas, o backlog sai menor que o real.
- [ ] A planta opera em que horário? Opera 24 h, todos os dias: `HORA_INICIO = 0`, `HORA_FIM = 24`, `DIAS_DE_OPERACAO = 7`.
- [ ] Qual é a escala de cada técnico, com folgas e turno da noite? → `dados/brutos/escala.csv` ([como preencher](planta-24h.md)). Pergunte também quantas horas por turno são de intervalo e de passagem de turno.
- [ ] Quais planos são inspeção obrigatória por lei (caldeira e vaso de pressão da NR-13, por exemplo)? A lista e os prazos vêm do **Profissional Habilitado** da empresa, não do programa. → coluna `inspeção legal (NRs)` em `plano_preventiva.csv`, com S ou N em todos os planos. A inspeção ganha prioridade quando vence em até 21 dias, já venceu ou não tem vencimento conhecido; o prazo se ajusta em `DIAS_PRIORIDADE_LEGAL`. Se o sistema já tiver essa coluna com outro nome, converta para `inspecao_legal` em `COLUNAS_DA_EMPRESA`.
- [ ] As inspeções legais têm a data da última execução na base? Sem ela, aparecem como "Vencimento desconhecido". Confira a aba "Inspeções legais (NRs)" com os laudos antes de confiar nela.
- [ ] Que código o sistema grava na OS sem plano? O TOTVS Protheus grava `000000` nas corretivas. → `CODIGOS_SEM_PLANO`
- [ ] As datas vêm **com hora**? Só com o dia, o MTTR fica errado numa planta que fecha à noite, e numa planta 24 h as falhas do mesmo dia viram uma só.
- [ ] O histórico tem mais de 10 anos? Aumente `ANOS_ABERTURA_MAXIMO`, senão as OS mais antigas viram aviso.

Tudo isso se ajusta em `src/configuracao.py`, junto com turnos, feriados, pesos, reserva de horas, `MOSTRAR_NOMES` e os limites das travas. Troque também `NOME_PLANTA` e deixe `AVISO_DADOS = ""`.

## 4. Conferir uma semana passada

- [ ] Rode com `--foto` numa semana que você já fechou à mão.
- [ ] Compare falhas, backlog e preventivas vencidas com os seus números. Explique cada diferença antes de seguir.
- [ ] Confira à mão 20 descrições na aba "O que mais quebra" e acrescente as palavras que faltam em `src/classificador.py`.

## 5. Piloto de 4 semanas

A ferramenta roda ao lado do processo atual, que continua valendo. Toda semana, anote:

| | Semana 1 | Semana 2 | Semana 3 | Semana 4 |
|---|---|---|---|---|
| Tempo à mão (min) | | | | |
| Tempo revisando a ferramenta (min) | | | | |
| OS programadas que você mudou | | | | |
| Preventivas sugeridas por engano | | | | |
| Indicadores diferentes dos seus | | | | |

- [ ] Só passe a depender dela depois de 2 semanas seguidas sem diferença que você não saiba explicar.
- [ ] Mesmo depois, revise o CSV de preventivas antes de abrir as OS no sistema.

## 6. Rotina e problemas

Agende como no README, sem `--mesmo-assim`, com um usuário comum (não administrador). Toda segunda:

1. Atualize as horas de cada técnico em `tecnicos.csv` (férias = 0) e confira se `escala.csv` tem a semana que será programada.
2. Abra a pasta `saidas/`. Se existir **`ATENCAO_A_ROTINA_PAROU.txt`**, os arquivos podem ser de uma execução anterior: leia o motivo.
3. Confira a data do arquivo e comece pela aba "Para decidir".

| Situação | O que fazer |
|---|---|
| Valor impossível | corrigir no sistema de origem e exportar de novo |
| Dado suspeito | conferir; se estiver certo, rodar com `--mesmo-assim` |
| "FALHA no programa" | nenhum relatório foi trocado; o detalhe está em `saidas/execucoes.log` |
| "a execução anterior não terminou" | a janela foi fechada, o computador foi desligado ou a rotina ainda está rodando; se não estiver, rodar de novo e conferir a data dos arquivos |
| Rodei de novo e perdi anotações | a versão anterior está em `saidas/anteriores/` |
| A ferramenta ficou indisponível | voltar ao processo manual, que precisa continuar documentado |

A pasta `anteriores/` não é limpa sozinha. Apague as versões antigas conforme o prazo combinado na etapa 1.
