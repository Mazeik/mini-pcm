"""
O que muda de uma planta para outra, num lugar só.

Para usar o projeto com outros dados, ajuste os valores aqui. As regras estão
explicadas no registro de decisões do CLAUDE.md (seção 12).
"""

# --- A planta ---------------------------------------------------------------
NOME_PLANTA = "Lubrificantes Serra Azul (fictícia)"
NOME_CURTO = "Serra Azul"
AVISO_DADOS = "Dados 100% sintéticos."   # aparece no relatório; deixe "" para dados reais

# --- Calendário de operação --------------------------------------------------
HORA_INICIO = 0          # planta 24 h: 0 e 24. Dois turnos: 6 e 22
HORA_FIM = 24
DIAS_DE_OPERACAO = 7     # 7 = todo dia, 6 = segunda a sábado

# Dias em que a planta NÃO opera, no formato "AAAA-MM-DD". Ex.: ["2026-12-25", "2027-01-01"]
# Com escala.csv, a folga da equipe vem da escala: o feriado só sai das horas de operação
FERIADOS = []

# --- Dados de outro sistema --------------------------------------------------
# Nome da coluna na exportação -> nome usado no projeto. Ex.:
#   {"ordens_servico": {"Nº da Ordem": "numero_os", "Equipamento": "tag"}}
# A coluna "inspeção legal (NRs)" dos planos se chama inspecao_legal aqui
COLUNAS_DA_EMPRESA = {"equipamentos": {}, "tecnicos": {}, "plano_preventiva": {}, "ordens_servico": {},
                      "escala": {}}

# Valor na exportação -> valor usado no projeto. Maiúsculas e acentos não importam. Ex.:
#   {"status": {"Encerrada": "Concluída"}, "prioridade": {"Alta": 2}}
VALORES_DA_EMPRESA = {"status": {}, "tipo": {}, "parada_equipamento": {}, "especialidade": {}, "prioridade": {},
                      "inspecao_legal": {}}

# False = os relatórios mostram só o código do técnico (LGPD: usar só o dado necessário)
MOSTRAR_NOMES = True

# Código que o sistema grava na OS que NÃO tem plano (o TOTVS Protheus usa 000000 nas corretivas).
# Vazio e só zeros já valem como sem plano; hífens, espaços e maiúsculas não importam
CODIGOS_SEM_PLANO = ["000000", "N/A", "ND", "NAN", "NONE", "NULL", "NENHUM", "SEM PLANO"]

# --- Programação -------------------------------------------------------------
# Quem trabalha em que dia vem de dados/brutos/escala.csv (src/escala.py). Sem esse arquivo, vale a
# jornada abaixo, igual para todos: horas de um técnico, de segunda a sábado (um 7º valor = domingo)
JORNADA_DIA = [8, 8, 8, 8, 8, 4]
FRACAO_PROGRAMAVEL = 0.8             # o resto fica de reserva para emergências
SEGUNDOS_DA_OTIMIZACAO = 60          # tempo máximo para escolher as OS; se acabar, vale a melhor achada, com aviso
PESO_PRIORIDADE = {1: 8, 2: 4, 3: 2, 4: 1}
PESO_CRITICIDADE = {"A": 3, "B": 2, "C": 1}
DIAS_POR_NIVEL = 28                  # envelhecimento: sobe 1 nível de prioridade
PRIORIDADE_MAXIMA_POR_IDADE = 2      # P1 é só emergência
DIAS_PRIORIDADE_LEGAL = 21           # inspeção legal (NRs) só passa na frente se vence nesse prazo
CRITICIDADE_PROVISORIA = "B"         # para TAG fora do cadastro

# --- Limites -----------------------------------------------------------------
LIMITE_HORAS = 5              # horas reais acima de 5x a estimativa = absurdo
MINIMO_FALHAS_MTBF = 10       # menos que isso: "poucas falhas"
JANELA_REPETICAO_DIAS = 90    # falha repetida: mesmo equipamento e componente...
MINIMO_REPETICOES = 3         # ...com essa quantidade de corretivas na janela

# --- O que aparece nas planilhas (src/relatorio.py) ----------------------------
# Limites aceitos em 01/01/2027. Mudam só o que aparece, e não a programação nem os indicadores
HORAS_LIVRES_DO_DIA = 1       # menos que isso de horas livres no dia (já sem a reserva): "cheio"
HORAS_PARA_PEGAR_SERVICO = 5  # na semana: quem tem isso ou mais entra no quadro "quem pode pegar mais serviço"
SEMANAS_COMPARADAS = 12       # o "normal" do Resumo vem das últimas 12 semanas...
SEMANAS_EXTREMAS = 2          # ...e "melhor" ou "pior" é estar entre as 2 melhores ou as 2 piores delas
PRIMEIROS_DA_LISTA = 5        # defeitos e equipamentos à vista; os outros ficam recolhidos

# --- Travas de entrada (src/travas.py) ---------------------------------------
HORAS_SEMANA_MAXIMA = 60      # por técnico; 0 = férias
HORAS_OS_MAXIMA = 500         # HH estimadas de uma OS em aberto
DIAS_SEM_OS_NOVA = 7          # nenhuma OS aberta nesse prazo = exportação velha?
LIMITE_OS_SUMIDAS = 0.05      # fração das OS da última execução que pode sumir
SEMANAS_CONFERIR_TAG = 12     # só as OS recentes contam na conferência de TAG
LIMITE_TAG_DESCONHECIDA = 0.05
LIMITE_PLANO_DESCONHECIDO = 0.05   # preventivas recentes sem plano reconhecido
LIMITE_CONTRADICOES = 0.05         # OS recentes com status, tipo ou data que não pode ser

# --- Datas impossíveis (src/ressalvas.py), contadas a partir do dia da exportação ---
# Limites sugeridos, sem dado real por trás: ajustar depois de medir uma exportação
ANOS_PROGRAMADA_MAXIMO = 1    # data programada mais à frente que isso (ou que a maior periodicidade dos planos) é aviso
ANOS_ABERTURA_MAXIMO = 10     # abertura mais antiga que isso é aviso (aumente se o histórico for maior)

# --- Exportação que pode ter deixado OS em aberto antigas de fora (src/ressalvas.py) ---
# Limites sugeridos, sem dado real por trás. O backlog ganha aviso em qualquer um dos dois casos:
DIAS_MINIMOS_DO_BACKLOG = 350   # a exportação cobre menos que isso (cerca de 1 ano)
FILA_PERTO_DO_CORTE = 0.8       # a OS em aberto mais antiga tem pelo menos 80% da idade da exportação
