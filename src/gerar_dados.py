"""
Fase 0 do Mini-PCM: gerador de dados sintéticos.

Cria 2 anos (104 semanas) de histórico de manutenção da planta fictícia
"Lubrificantes Serra Azul" e salva em dados/brutos/:

    equipamentos.csv, tecnicos.csv, escala.csv, plano_preventiva.csv,
    ordens_servico.csv, gabarito_descricoes.csv e gabarito.json

A semente fixa (42) garante que rodar de novo gera exatamente os mesmos dados.

Como rodar, na pasta do projeto:
    python src/gerar_dados.py
"""

import json
import unicodedata
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

# Funciona rodando "python src/gerar_dados.py" (pasta src no caminho) ou "python -m src.gerar_dados"
try:
    from src import calendario
except ModuleNotFoundError:
    import calendario

# ===========================================================================
# 1. CONFIGURAÇÕES GERAIS
# ===========================================================================

SEMENTE = 42

# Pasta do projeto = uma pasta acima de src/. Funciona em qualquer computador.
RAIZ = Path(__file__).resolve().parent.parent
PASTA_BRUTOS = RAIZ / "dados" / "brutos"

# Período simulado: de segunda 16/12/2024 a domingo 13/12/2026 (104 semanas).
# DATA_CORTE é o momento em que "tiramos a foto" do sistema: o que não
# terminou até ali aparece como aberto, programado ou em execução.
DATA_INICIO = pd.Timestamp("2024-12-16 00:00")
DATA_CORTE = pd.Timestamp("2026-12-14 00:00")
UMA_HORA = pd.Timedelta(hours=1)
HORAS_PERIODO = (DATA_CORTE - DATA_INICIO) / UMA_HORA  # 17.472 horas corridas
# Horário da planta: src/configuracao.py. Com 24 h todos os dias, 104 x 168 = 17.472 h
HORAS_OPERACAO_PERIODO = calendario.horas_de_operacao_entre(DATA_INICIO, DATA_CORTE)

# Formato dos CSVs no padrão do Excel em português:
# ponto e vírgula separando colunas e vírgula como separador decimal.
# "utf-8-sig" faz o Excel reconhecer os acentos.
FORMATO_CSV = {
    "sep": ";",
    "decimal": ",",
    "encoding": "utf-8-sig",
    "index": False,
    "date_format": "%Y-%m-%d %H:%M",
}

# Ordem das colunas do ordens_servico.csv (igual ao CLAUDE.md)
COLUNAS_OS = [
    "numero_os", "tag", "tipo", "id_plano", "prioridade", "especialidade", "descricao",
    "data_abertura", "data_programada", "data_inicio", "data_fim",
    "horas_estimadas", "horas_reais", "executantes", "status", "parada_equipamento",
    "tempo_parado_h", "causa_falha", "custo_material",
]

# ===========================================================================
# 2. A PLANTA: equipamentos, parâmetros de falha e técnicos
# ===========================================================================

# (tag, descrição, tipo, área, criticidade)
LISTA_EQUIPAMENTOS = [
    ("TQ-101", "Tanque de óleo básico 1", "tanque", "Recebimento e tancagem", "B"),
    ("TQ-102", "Tanque de óleo básico 2", "tanque", "Recebimento e tancagem", "B"),
    ("TQ-103", "Tanque de óleo básico 3", "tanque", "Recebimento e tancagem", "C"),
    ("TQ-104", "Tanque de óleo básico 4", "tanque", "Recebimento e tancagem", "C"),
    ("TQ-105", "Tanque de aditivos 1", "tanque", "Recebimento e tancagem", "C"),
    ("TQ-106", "Tanque de aditivos 2", "tanque", "Recebimento e tancagem", "C"),
    ("B-101", "Bomba de transferência 1", "bomba", "Recebimento e tancagem", "A"),
    ("B-102", "Bomba de transferência 2", "bomba", "Recebimento e tancagem", "A"),
    ("B-103", "Bomba de transferência 3", "bomba", "Recebimento e tancagem", "B"),
    ("B-104", "Bomba de transferência 4", "bomba", "Recebimento e tancagem", "B"),
    ("M-201", "Misturador 1", "misturador", "Mistura", "A"),
    ("M-202", "Misturador 2", "misturador", "Mistura", "A"),
    ("M-203", "Misturador 3", "misturador", "Mistura", "B"),
    ("M-204", "Misturador 4", "misturador", "Mistura", "B"),
    ("P-201", "Trocador de calor 1", "trocador de calor", "Mistura", "B"),
    ("P-202", "Trocador de calor 2", "trocador de calor", "Mistura", "C"),
    ("CA-301", "Caldeira", "caldeira", "Utilidades", "A"),
    ("C-301", "Compressor de ar 1", "compressor", "Utilidades", "A"),
    ("C-302", "Compressor de ar 2 (reserva)", "compressor", "Utilidades", "B"),
    ("TR-301", "Torre de resfriamento", "torre de resfriamento", "Utilidades", "B"),
    ("EV-401", "Envasadora 1", "envasadora", "Envase", "A"),
    ("EV-402", "Envasadora 2", "envasadora", "Envase", "A"),
    ("EV-403", "Envasadora 3", "envasadora", "Envase", "B"),
    ("ES-401", "Esteira transportadora 1", "esteira", "Envase", "B"),
    ("ES-402", "Esteira transportadora 2", "esteira", "Envase", "B"),
    ("ES-403", "Esteira transportadora 3", "esteira", "Envase", "C"),
    ("RT-401", "Rotuladora", "rotuladora", "Envase", "B"),
    ("EM-501", "Empilhadeira elétrica", "empilhadeira", "Expedição", "B"),
    ("PA-501", "Paletizadora", "paletizadora", "Expedição", "B"),
]

# Parâmetros "verdadeiros" de cada tipo de equipamento.
#   mtbf_h: tempo médio entre falhas, escrito em horas corridas (24 h x 7 dias).
#           O sorteio usa o valor convertido para horas de operação (ver mtbf_operacao).
#   reparo_mediana_h: metade dos reparos dura menos que isso
#   apelido: como o técnico chama o equipamento na descrição da OS
PARAMETROS_TIPO = {
    "tanque": {"mtbf_h": 8760, "reparo_mediana_h": 6.0, "apelido": "tanque"},
    "bomba": {"mtbf_h": 1100, "reparo_mediana_h": 4.0, "apelido": "bomba"},
    "misturador": {"mtbf_h": 2000, "reparo_mediana_h": 5.0, "apelido": "misturador"},
    "trocador de calor": {"mtbf_h": 4000, "reparo_mediana_h": 6.0, "apelido": "trocador"},
    "caldeira": {"mtbf_h": 3000, "reparo_mediana_h": 8.0, "apelido": "caldeira"},
    "compressor": {"mtbf_h": 1500, "reparo_mediana_h": 4.0, "apelido": "compressor"},
    "torre de resfriamento": {"mtbf_h": 4000, "reparo_mediana_h": 6.0, "apelido": "torre"},
    "envasadora": {"mtbf_h": 700, "reparo_mediana_h": 3.0, "apelido": "envasadora"},
    "esteira": {"mtbf_h": 1500, "reparo_mediana_h": 2.0, "apelido": "esteira"},
    "rotuladora": {"mtbf_h": 900, "reparo_mediana_h": 2.0, "apelido": "rotuladora"},
    "empilhadeira": {"mtbf_h": 2000, "reparo_mediana_h": 3.0, "apelido": "empilhadeira"},
    "paletizadora": {"mtbf_h": 1200, "reparo_mediana_h": 3.0, "apelido": "paletizadora"},
}

# Decisão D2 (2026-12-20): o MTBF é contado em horas de operação. O parâmetro acima está em
# horas corridas e é multiplicado pela parte da semana em que a planta opera: 168/168 na
# planta 24 h, 96/168 com 2 turnos de segunda a sábado. Assim o número de falhas por semana
# fica parecido com qualquer calendário.
FATOR_OPERACAO = calendario.HORAS_POR_SEMANA / 168


def mtbf_operacao(tipo):
    """MTBF do tipo, em horas de operação (o valor que o sorteio usa)."""
    return round(PARAMETROS_TIPO[tipo]["mtbf_h"] * FATOR_OPERACAO, 1)


# Espalhamento do tempo de reparo (lognormal). Com 0,8 a maioria dos
# reparos é curta e alguns poucos são bem longos.
SIGMA_REPARO = 0.8

# Componentes de cada tipo: (nome, gênero). O gênero define "no"/"na"
# e "trocado"/"trocada" na descrição.
COMPONENTES = {
    "tanque": [("válvula de fundo", "a"), ("sensor de nível", "o"), ("respiro", "o"), ("boca de visita", "a")],
    "bomba": [("selo mecânico", "o"), ("rolamento", "o"), ("acoplamento", "o"), ("motor", "o"), ("impelidor", "o")],
    "misturador": [("agitador", "o"), ("redutor", "o"), ("motor", "o"), ("rolamento", "o"), ("selo mecânico", "o")],
    "trocador de calor": [("gaxeta", "a"), ("válvula de controle", "a"), ("sensor de temperatura", "o")],
    "caldeira": [("queimador", "o"), ("bomba de alimentação", "a"), ("pressostato", "o"), ("válvula de segurança", "a")],
    "compressor": [("unidade compressora", "a"), ("filtro de ar", "o"), ("válvula de alívio", "a"), ("motor", "o"), ("correia", "a")],
    "torre de resfriamento": [("ventilador", "o"), ("bomba de recirculação", "a"), ("boia", "a"), ("motor", "o")],
    "envasadora": [("bico de envase", "o"), ("sensor de presença", "o"), ("cilindro pneumático", "o"), ("válvula dosadora", "a")],
    "esteira": [("correia", "a"), ("rolete", "o"), ("motor", "o"), ("redutor", "o")],
    "rotuladora": [("cabeçote", "o"), ("sensor de etiqueta", "o"), ("rolo", "o"), ("motor de passo", "o")],
    "empilhadeira": [("bateria", "a"), ("garfo", "o"), ("cilindro hidráulico", "o"), ("freio", "o"), ("pneu", "o")],
    "paletizadora": [("garra", "a"), ("sensor", "o"), ("motor", "o"), ("cilindro pneumático", "o")],
}

# Causas de falha e a chance de cada uma
CAUSAS = ["desgaste", "lubrificação", "operação", "elétrica", "desconhecida"]
PESOS_CAUSAS = [0.35, 0.15, 0.15, 0.20, 0.15]

# Que especialidade atende cada causa (sorteia uma da lista)
ESPECIALIDADE_POR_CAUSA = {
    "desgaste": ["mecânica"],
    "lubrificação": ["lubrificação", "mecânica"],
    "operação": ["mecânica", "instrumentação"],
    "elétrica": ["elétrica"],
    "desconhecida": ["mecânica", "elétrica", "instrumentação"],
}

# Prioridade conforme a criticidade: (opções, chances)
PRIORIDADE_FALHA = {  # corretiva que parou o equipamento
    "A": ([1, 2], [0.7, 0.3]),
    "B": ([1, 2, 3], [0.2, 0.6, 0.2]),
    "C": ([2, 3], [0.4, 0.6]),
}
PRIORIDADE_SEM_PARADA = {  # corretiva sem parada (defeito que dá para esperar)
    "A": ([2, 3], [0.5, 0.5]),
    "B": ([2, 3, 4], [0.2, 0.5, 0.3]),
    "C": ([3, 4], [0.5, 0.5]),
}
# Espera média (dias) entre abrir e programar uma corretiva sem parada.
# Prioridade baixa espera muito: é isso que forma o backlog.
ESPERA_MEDIA_DIAS = {2: 2, 3: 20, 4: 60}

# Defeitos sem parada acontecem com mais frequência que as falhas:
# o intervalo médio entre eles é o MTBF dividido por este número.
DEFEITOS_POR_FALHA = 5

# Preventiva com 3 h ou mais exige parar o equipamento
HORAS_PARA_PARAR = 3.0

# (tipo de equipamento, tarefa) marcados com S na coluna "inspeção legal (NRs)". É só um exemplo, para a planta
# fictícia mostrar a função: numa empresa, quem define isso é o Profissional Habilitado
INSPECOES_LEGAIS = {
    ("caldeira", "Inspeção de rotina da caldeira"), ("caldeira", "Teste da válvula de segurança e pressostato"),
    ("compressor", "Inspeção de correias e válvulas"), ("empilhadeira", "Inspeção de garfos e freios"),
}

# Planos de preventiva por tipo: (tarefa, especialidade, periodicidade_dias, horas_estimadas)
PLANOS_POR_TIPO = {
    "tanque": [
        ("Inspeção visual de costado e válvulas", "mecânica", 90, 2.0),
        ("Calibração do sensor de nível", "instrumentação", 180, 2.0),
    ],
    "bomba": [
        ("Inspeção sensitiva (ruído, vibração e temperatura)", "mecânica", 7, 0.5),
        ("Lubrificação de mancais", "lubrificação", 15, 1.0),
        ("Inspeção de selo e acoplamento", "mecânica", 30, 2.0),
        ("Medição de corrente e isolação do motor", "elétrica", 90, 2.0),
    ],
    "misturador": [
        ("Inspeção sensitiva (ruído, vibração e temperatura)", "mecânica", 7, 1.0),
        ("Lubrificação geral", "lubrificação", 15, 1.0),
        ("Inspeção de agitador e selo", "mecânica", 30, 3.0),
        ("Reaperto de conexões do painel", "elétrica", 90, 2.0),
        ("Troca de óleo do redutor", "lubrificação", 180, 4.0),
    ],
    "trocador de calor": [
        ("Inspeção de vazamentos", "mecânica", 30, 1.0),
        ("Limpeza das placas", "mecânica", 180, 8.0),
        ("Calibração do sensor de temperatura", "instrumentação", 180, 2.0),
    ],
    "caldeira": [
        ("Inspeção de rotina da caldeira", "mecânica", 7, 2.0),
        ("Inspeção do queimador", "mecânica", 30, 3.0),
        ("Teste da válvula de segurança e pressostato", "instrumentação", 90, 3.0),
        ("Limpeza de tubos", "mecânica", 180, 12.0),
    ],
    "compressor": [
        ("Inspeção sensitiva (ruído, vibração e temperatura)", "mecânica", 7, 0.5),
        ("Inspeção de correias e válvulas", "mecânica", 30, 2.0),
        ("Troca de filtro de ar e óleo", "lubrificação", 60, 2.0),
    ],
    "torre de resfriamento": [
        ("Inspeção do ventilador", "mecânica", 30, 2.0),
        ("Limpeza da bacia", "mecânica", 90, 6.0),
    ],
    "envasadora": [
        ("Limpeza e ajuste dos bicos", "mecânica", 7, 2.0),
        ("Lubrificação geral", "lubrificação", 15, 1.0),
        ("Calibração das válvulas dosadoras", "instrumentação", 30, 3.0),
        ("Reaperto de conexões do painel", "elétrica", 90, 2.0),
    ],
    "esteira": [
        ("Inspeção de correia e roletes", "mecânica", 30, 1.0),
        ("Lubrificação de mancais", "lubrificação", 30, 1.0),
    ],
    "rotuladora": [
        ("Ajuste e limpeza do cabeçote", "mecânica", 15, 2.0),
        ("Inspeção de sensores", "instrumentação", 60, 1.0),
    ],
    "empilhadeira": [
        ("Inspeção de garfos e freios", "mecânica", 30, 2.0),
        ("Manutenção da bateria", "elétrica", 15, 1.0),
    ],
    "paletizadora": [
        ("Lubrificação geral", "lubrificação", 30, 1.0),
        ("Inspeção de garras e cilindros", "mecânica", 30, 2.0),
    ],
}

# Preditiva: só nos equipamentos A e B. Vibração apenas nos que giram.
TIPOS_ROTATIVOS = ["bomba", "misturador", "compressor", "envasadora"]

# Técnicos fictícios: (nome, especialidade, turno)
# Cada técnico: nome, especialidade, turno (1 = dia, 7h às 19h; 2 = noite, 19h às 7h) e turma.
# Escala 12 x 36: 12 h de trabalho e 36 h de folga, ou seja, dia sim, dia não. As turmas se alternam.
# A dupla da mesma especialidade fica na mesma turma, para poder trabalhar junta.
LISTA_TECNICOS = [
    ("Carlos Mendes", "mecânica", 1, "A"),
    ("Paulo Teixeira", "mecânica", 1, "A"),
    ("Marcos Lima", "mecânica", 2, "A"),
    ("Diego Martins", "mecânica", 2, "B"),
    ("Ana Ribeiro", "elétrica", 1, "B"),
    ("Roberto Alves", "elétrica", 2, "B"),
    ("Fernanda Souza", "elétrica", 1, "B"),
    ("Juliana Costa", "instrumentação", 1, "A"),
    ("Rafael Nunes", "instrumentação", 2, "A"),
    ("Luciana Prado", "lubrificação", 1, "B"),
]
HORAS_DO_TURNO = 12
HORAS_SEMANA = 42        # média do 12 x 36: 48 h numa semana, 36 h na outra
DIAS_DE_ESCALA = 28      # quatro semanas a partir da DATA_CORTE

# Abreviações que os técnicos costumam usar
ABREVIACOES = {
    "mecânico": "mec.",
    "rolamento": "rolam.",
    "trocado": "troc.",
    "trocada": "troc.",
    "substituído": "subst.",
    "válvula": "valv.",
    "motor": "mot.",
    "sensor": "sens.",
    "lubrificado": "lubrif.",
    "Lubrificação": "Lubrif.",
    "bomba": "bba",
    "Inspeção": "Insp.",
}

# Textos que não dizem nada (defeito proposital)
DESCRICOES_INUTEIS = ["feito", "ok", "manutenção", "Feito.", "OK", "realizado", "serviço executado"]


# ===========================================================================
# 3. FUNÇÕES PEQUENAS DE APOIO
# ===========================================================================

def horas(valor):
    """Converte um número de horas em intervalo de tempo do pandas."""
    return pd.Timedelta(hours=float(valor))


def escolher(lista, rng):
    """Sorteia um item da lista, todos com a mesma chance."""
    return lista[rng.integers(len(lista))]


def escolher_com_peso(opcoes, pesos, rng):
    """Sorteia um item da lista respeitando as chances (pesos) de cada um."""
    return opcoes[int(rng.choice(len(opcoes), p=pesos))]


def remover_acentos(texto):
    """'manutenção' -> 'manutencao'. Muita gente digita sem acento."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(letra for letra in decomposto if not unicodedata.combining(letra))


def trocar_letras(texto, rng):
    """Simula erro de digitação: inverte duas letras vizinhas de uma palavra."""
    palavras = texto.split(" ")
    candidatas = [i for i, p in enumerate(palavras) if len(p) > 4]
    if not candidatas:
        return texto
    i = escolher(candidatas, rng)
    p = palavras[i]
    j = int(rng.integers(len(p) - 1))
    palavras[i] = p[:j] + p[j + 1] + p[j] + p[j + 2:]
    return " ".join(palavras)


def baguncar_texto(texto, rng):
    """Deixa a descrição com cara de texto real: abreviações, sem acento, erros."""
    for palavra, abreviacao in ABREVIACOES.items():
        if palavra in texto and rng.random() < 0.3:
            texto = texto.replace(palavra, abreviacao)
    if rng.random() < 0.3:
        texto = remover_acentos(texto)
    if rng.random() < 0.05:
        texto = trocar_letras(texto, rng)
    if rng.random() < 0.2:
        texto = texto.upper()
    return texto


def no_horario(momento):
    """Leva o momento para dentro do horário da planta (muda só se ela fecha à noite ou no domingo)."""
    return calendario.proximo_horario_de_operacao(momento).floor("min")


def terminar(inicio, horas_de_trabalho):
    """Fim de um trabalho planejado: ele para nas horas em que a planta está fechada."""
    return calendario.avancar_horas_de_operacao(inicio, horas_de_trabalho).floor("min")


def dia_util(vencimento):
    """Vencimento no domingo passa para segunda se a planta não trabalha no domingo."""
    if vencimento.weekday() >= calendario.DIAS_DE_OPERACAO:
        return vencimento + pd.Timedelta(days=7 - vencimento.weekday())
    return vencimento


def status_no_corte(inicio, fim, programada, rng):
    """Define o status da OS olhando a 'foto' tirada na DATA_CORTE.

    - Já terminou: Concluída.
    - Começou e não terminou: Em execução.
    - Não começou, mas está na programação dos próximos 7 dias: Programada.
    - Não começou e não está programada: Aberta ou Aguardando peça.
    """
    if fim < DATA_CORTE:
        return "Concluída"
    if inicio < DATA_CORTE:
        return "Em execução"
    if programada < DATA_CORTE + pd.Timedelta(days=7):
        return "Programada"
    return escolher_com_peso(["Aberta", "Aguardando peça"], [0.75, 0.25], rng)


def aplicar_status(os_dict, status):
    """Apaga o que ainda não aconteceu: OS não concluída não tem data_fim etc."""
    os_dict["status"] = status
    if status != "Concluída":
        os_dict["data_fim"] = pd.NaT
        os_dict["horas_reais"] = np.nan
        if os_dict["parada_equipamento"] == "S":
            os_dict["tempo_parado_h"] = np.nan
    if status not in ("Concluída", "Em execução"):
        os_dict["data_inicio"] = pd.NaT
    if status in ("Aberta", "Aguardando peça"):
        os_dict["data_programada"] = pd.NaT  # ainda não entrou na programação
    return os_dict


# ===========================================================================
# 4. TABELAS DE CADASTRO
# ===========================================================================

def gerar_equipamentos(rng):
    colunas = ["tag", "descricao", "tipo", "area", "criticidade"]
    equipamentos = pd.DataFrame(LISTA_EQUIPAMENTOS, columns=colunas)
    datas = []
    for _ in range(len(equipamentos)):
        ano = int(rng.integers(2008, 2021))
        mes = int(rng.integers(1, 13))
        dia = int(rng.integers(1, 29))
        datas.append(f"{ano}-{mes:02d}-{dia:02d}")
    equipamentos["data_instalacao"] = datas
    return equipamentos


def gerar_tecnicos():
    linhas = []
    for numero, (nome, especialidade, turno, _) in enumerate(LISTA_TECNICOS, start=1):
        linhas.append({
            "id_tecnico": f"T{numero:02d}",
            "nome": nome,
            "especialidade": especialidade,
            "turno": turno,
            "horas_semana": HORAS_SEMANA,
        })
    return pd.DataFrame(linhas)


def gerar_escala():
    """Uma linha por técnico e dia: a turma A trabalha no 1º dia, a B no 2º, e assim por diante.

    O turno da noite fica inteiro no dia em que começa. Folga = 0 h.
    """
    linhas = []
    for numero, (_, _, turno, turma) in enumerate(LISTA_TECNICOS, start=1):
        for dia in range(DIAS_DE_ESCALA):
            trabalha = (dia % 2 == 0) == (turma == "A")
            linhas.append({
                "id_tecnico": f"T{numero:02d}",
                "data": f"{DATA_CORTE + pd.Timedelta(days=dia):%Y-%m-%d}",
                "horas": HORAS_DO_TURNO if trabalha else 0,
                "turno": turno,
            })
    return pd.DataFrame(linhas)


def gerar_plano_preventiva(equipamentos):
    linhas = []
    for eq in equipamentos.itertuples():
        for tarefa, especialidade, periodicidade, horas_est in PLANOS_POR_TIPO[eq.tipo]:
            linhas.append({
                "id_plano": f"PP-{len(linhas) + 1:03d}",
                "tag": eq.tag,
                "tarefa": tarefa,
                "especialidade": especialidade,
                "periodicidade_dias": periodicidade,
                "horas_estimadas": horas_est,
                "inspeção legal (NRs)": "S" if (eq.tipo, tarefa) in INSPECOES_LEGAIS else "N",
            })
    return pd.DataFrame(linhas)


def gerar_rotas_preditivas(equipamentos):
    """Rotas de preditiva. Usam o mesmo formato do plano, mas não vão para o CSV."""
    linhas = []
    for eq in equipamentos.itertuples():
        if eq.criticidade == "C":
            continue
        if eq.tipo in TIPOS_ROTATIVOS:
            linhas.append({"tag": eq.tag, "tarefa": "Análise de vibração",
                           "especialidade": "instrumentação",
                           "periodicidade_dias": 30, "horas_estimadas": 1.0})
        linhas.append({"tag": eq.tag, "tarefa": "Termografia do painel elétrico",
                       "especialidade": "elétrica",
                       "periodicidade_dias": 90, "horas_estimadas": 1.0})
    return pd.DataFrame(linhas)


# ===========================================================================
# 5. DESCRIÇÕES DAS OS
# ===========================================================================

# Gabarito da Fase 4: nome padronizado do problema e da ação de cada trecho da descrição.
# Não usa sorteio nenhum: só traduz o que já foi sorteado.
PROBLEMA_DO_SINTOMA = {
    "vazando": "vazamento", "com ruído": "ruído", "vibrando": "vibração", "com folga": "folga",
    "aquecendo": "aquecimento", "rangendo": "ruído",
    "travad": "travamento", "desalinhad": "desalinhamento", "danificad": "dano",
    "não liga": "não liga", "desarmando o disjuntor": "desarme do disjuntor",
    "com mau contato no painel": "mau contato",
    "parou sem motivo aparente": "parada sem causa aparente", "com falha intermitente": "falha intermitente",
    "apresentando alarme": "alarme",
}
# Ação elétrica: (ação padronizada, componente que ela revela)
ACAO_ELETRICA = {
    "refeita conexão": ("reparo de conexão", "conexão elétrica"),
    "trocado contator": ("troca", "contator"),
    "reapertados bornes do painel": ("reaperto", "bornes do painel"),
}
ACAO_DESCONHECIDA = {
    "resetado e liberado": "reset", "feito teste e liberado": "teste",
    "inspecionado sem anormalidade": "inspeção",
}
COLUNAS_VERDADE = ["verdade_componente", "verdade_problema", "verdade_acao"]


def descricao_corretiva(tipo, tag, causa, rng):
    """Monta 'equipamento + TAG + sintoma + componente + ação', como um técnico escreveria.

    Devolve (texto, verdade): verdade é o componente, problema e ação que o texto
    descreve, para conferir o classificador da Fase 4.
    """
    apelido = PARAMETROS_TIPO[tipo]["apelido"]
    componente, genero = escolher(COMPONENTES[tipo], rng)
    prep = "no" if genero == "o" else "na"

    if causa == "desgaste":
        sintoma = escolher(["vazando", "com ruído", "vibrando", "com folga"], rng)
        acao = escolher([f"trocad{genero} {componente}", f"substituíd{genero} {componente}"], rng)
        texto = f"{apelido} {tag} {sintoma} {prep} {componente}, {acao}"
        verdade = (componente, PROBLEMA_DO_SINTOMA[sintoma], "troca")
    elif causa == "lubrificação":
        sintoma = escolher(["aquecendo", "rangendo", "com ruído"], rng)
        texto = f"{apelido} {tag} {sintoma} {prep} {componente}, lubrificad{genero} e liberado"
        verdade = (componente, PROBLEMA_DO_SINTOMA[sintoma], "lubrificação")
    elif causa == "operação":
        raiz = escolher(["travad", "desalinhad", "danificad"], rng)
        sintoma = raiz + genero
        texto = f"{apelido} {tag} com {componente} {sintoma} por erro de operação, ajustado e liberado"
        verdade = (componente, PROBLEMA_DO_SINTOMA[raiz], "ajuste")
    elif causa == "elétrica":
        sintoma = escolher(["não liga", "desarmando o disjuntor", "com mau contato no painel"], rng)
        acao = escolher(["refeita conexão", "trocado contator", "reapertados bornes do painel"], rng)
        texto = f"{apelido} {tag} {sintoma}, {acao}"
        acao_padrao, componente_eletrico = ACAO_ELETRICA[acao]
        verdade = (componente_eletrico, PROBLEMA_DO_SINTOMA[sintoma], acao_padrao)
    else:  # desconhecida: o texto não diz qual componente
        sintoma = escolher(["parou sem motivo aparente", "com falha intermitente", "apresentando alarme"], rng)
        acao = escolher(["resetado e liberado", "feito teste e liberado", "inspecionado sem anormalidade"], rng)
        texto = f"{apelido} {tag} {sintoma}, {acao}"
        verdade = ("", PROBLEMA_DO_SINTOMA[sintoma], ACAO_DESCONHECIDA[acao])

    return baguncar_texto(texto, rng), dict(zip(COLUNAS_VERDADE, verdade))


def descricao_melhoria(tipo, tag, rng):
    componente, genero = escolher(COMPONENTES[tipo], rng)
    prep = "no" if genero == "o" else "na"
    modelos = [
        f"instalar proteção {prep} {componente} - {tag}",
        f"adequação NR-12 {tag}",
        f"trocar {componente} por modelo mais robusto - {tag}",
        f"instalar sensor de monitoramento {prep} {componente} - {tag}",
    ]
    return baguncar_texto(escolher(modelos, rng), rng)


# ===========================================================================
# 6. GERAÇÃO DAS ORDENS DE SERVIÇO
# ===========================================================================

def os_periodica(plano, tipo_os, abertura, programada, rng):
    """Uma OS de preventiva ou preditiva, gerada a partir de um plano."""
    # 85% no prazo (até 2 dias antes, ou no dia); 15% com 1 a 15 dias de atraso
    if rng.random() < 0.85:
        dias = int(rng.integers(-2, 1))
    else:
        dias = int(rng.integers(1, 16))
    inicio = no_horario(programada + pd.Timedelta(days=dias) + horas(rng.uniform(0, 8)))
    inicio = max(inicio, abertura)

    horas_reais = round(plano.horas_estimadas * rng.uniform(0.8, 1.3), 2)
    fim = terminar(inicio, horas_reais)   # 1 técnico: duração = homem-hora

    # Tarefas longas exigem parar o equipamento
    parada = "S" if plano.horas_estimadas >= HORAS_PARA_PARAR else "N"
    tempo_parado = round((fim - inicio) / UMA_HORA, 2) if parada == "S" else 0.0

    if tipo_os == "Preditiva" or rng.random() < 0.5:
        custo = 0.0
    else:
        custo = round(rng.lognormal(np.log(80), 0.7), 2)

    sufixo = escolher(["", " ok", " - realizado conforme plano", " sem anormalidades"], rng)
    os_dict = {
        "tag": plano.tag,
        "tipo": tipo_os,
        # Número do plano que gerou a OS (as rotas de preditiva não têm)
        "id_plano": getattr(plano, "id_plano", None),
        "prioridade": 3,
        "especialidade": plano.especialidade,
        "descricao": baguncar_texto(f"{plano.tarefa} {plano.tag}{sufixo}", rng),
        "data_abertura": abertura,
        "data_programada": programada,
        "data_inicio": inicio,
        "data_fim": fim,
        "horas_estimadas": plano.horas_estimadas,
        "horas_reais": horas_reais,
        "executantes": 1,
        "parada_equipamento": parada,
        "tempo_parado_h": tempo_parado,
        "causa_falha": None,
        "custo_material": custo,
    }
    status = status_no_corte(inicio, fim, programada, rng)
    return aplicar_status(os_dict, status)


def gerar_os_periodicas(planos, tipo_os, rng):
    """Percorre o calendário de cada plano e cria uma OS em cada vencimento."""
    lista = []
    for plano in planos.itertuples():
        periodo = pd.Timedelta(days=int(plano.periodicidade_dias))
        # O primeiro vencimento cai num dia sorteado do primeiro ciclo, às 07:00
        dia_inicial = int(rng.integers(0, plano.periodicidade_dias))
        vencimento = DATA_INICIO + pd.Timedelta(days=dia_inicial, hours=7)
        # A OS é aberta 7 dias antes do vencimento; só entra se abriu antes do corte
        while vencimento < DATA_CORTE + pd.Timedelta(days=7):
            abertura = max(vencimento - pd.Timedelta(days=7), DATA_INICIO)
            lista.append(os_periodica(plano, tipo_os, abertura, dia_util(vencimento), rng))
            vencimento = vencimento + periodo
    return lista


def os_falha(eq, momento, parado_h, rng):
    """Uma corretiva que parou o equipamento (isto é uma FALHA)."""
    abertura = momento.floor("min")
    fim = (momento + horas(parado_h)).floor("min")
    # O técnico chega depois de 5% a 25% do tempo parado
    inicio = (abertura + horas(parado_h * rng.uniform(0.05, 0.25))).floor("min")

    n_tecnicos = escolher_com_peso([1, 2], [0.6, 0.4], rng)
    horas_reais = round((fim - inicio) / UMA_HORA * n_tecnicos, 2)
    horas_estimadas = max(0.5, round(horas_reais * rng.uniform(0.7, 1.3) * 2) / 2)

    causa = escolher_com_peso(CAUSAS, PESOS_CAUSAS, rng)
    prioridades, pesos = PRIORIDADE_FALHA[eq.criticidade]
    # A ordem dos sorteios não muda: prioridade, especialidade e depois a descrição
    prioridade = escolher_com_peso(prioridades, pesos, rng)
    especialidade = escolher(ESPECIALIDADE_POR_CAUSA[causa], rng)
    descricao, verdade = descricao_corretiva(eq.tipo, eq.tag, causa, rng)
    os_dict = {
        "tag": eq.tag,
        "tipo": "Corretiva",
        "prioridade": prioridade,
        "especialidade": especialidade,
        "descricao": descricao,
        **verdade,
        "data_abertura": abertura,
        "data_programada": abertura,  # emergência: programada na hora
        "data_inicio": inicio,
        "data_fim": fim,
        "horas_estimadas": horas_estimadas,
        "horas_reais": horas_reais,
        "executantes": n_tecnicos,
        "parada_equipamento": "S",
        "tempo_parado_h": round((fim - abertura) / UMA_HORA, 2),
        "causa_falha": causa,
        "custo_material": round(rng.lognormal(np.log(400), 0.9), 2),
    }
    status = status_no_corte(inicio, fim, abertura, rng)
    # Tempo parado "verdadeiro", contado só até a data de corte (vai para o gabarito).
    # Decisão D3: nos indicadores conta só a parte dentro do horário de operação.
    parado_ate_corte = calendario.horas_de_operacao_entre(abertura, min(fim, DATA_CORTE))
    return aplicar_status(os_dict, status), parado_ate_corte


def gerar_corretivas_com_parada(equipamentos, rng):
    """Sorteia as falhas de cada equipamento ao longo do período.

    Depois de cada reparo, o tempo até a próxima falha é sorteado por uma
    distribuição exponencial com média = MTBF do tipo, em HORAS DE OPERAÇÃO:
    a planta fechada não desgasta o equipamento. O relógio
    de operação (src/calendario.py) converte isso em dia e hora.
    A duração do reparo é sorteada por uma lognormal, em horas de relógio:
    uma emergência pode atravessar a noite.
    """
    lista_os = []
    falhas = []
    for eq in equipamentos.itertuples():
        parametros = PARAMETROS_TIPO[eq.tipo]
        relogio = calendario.relogio_de_operacao(DATA_INICIO)
        while True:
            relogio = relogio + rng.exponential(mtbf_operacao(eq.tipo))
            momento = calendario.momento_do_relogio(relogio)
            if momento >= DATA_CORTE:
                break
            parado_h = rng.lognormal(np.log(parametros["reparo_mediana_h"]), SIGMA_REPARO)
            os_dict, parado_ate_corte = os_falha(eq, momento, parado_h, rng)
            lista_os.append(os_dict)
            falhas.append({"tag": eq.tag, "tipo": eq.tipo, "parado_ate_corte_h": parado_ate_corte})
            # O equipamento volta a operar depois do reparo; o relógio segue dali
            relogio = calendario.relogio_de_operacao(momento + horas(parado_h))
    return lista_os, falhas


def os_sem_parada(eq, momento, rng):
    """Corretiva de um defeito que não parou o equipamento (não conta como falha)."""
    abertura = momento.floor("min")
    prioridades, pesos = PRIORIDADE_SEM_PARADA[eq.criticidade]
    prioridade = escolher_com_peso(prioridades, pesos, rng)

    espera_dias = rng.exponential(ESPERA_MEDIA_DIAS[prioridade])
    programada = no_horario((abertura + pd.Timedelta(days=espera_dias)).ceil("h"))
    inicio = no_horario(programada + horas(rng.uniform(0, 4)))
    duracao = rng.lognormal(np.log(4.0), 0.6)
    fim = terminar(inicio, duracao)
    n_tecnicos = escolher_com_peso([1, 2], [0.5, 0.5], rng)
    horas_reais = round(duracao * n_tecnicos, 2)

    causa = escolher_com_peso(CAUSAS, PESOS_CAUSAS, rng)
    especialidade = escolher(ESPECIALIDADE_POR_CAUSA[causa], rng)
    descricao, verdade = descricao_corretiva(eq.tipo, eq.tag, causa, rng)
    os_dict = {
        "tag": eq.tag,
        "tipo": "Corretiva",
        "prioridade": prioridade,
        "especialidade": especialidade,
        "descricao": descricao,
        **verdade,
        "data_abertura": abertura,
        "data_programada": programada,
        "data_inicio": inicio,
        "data_fim": fim,
        "horas_estimadas": max(0.5, round(horas_reais * rng.uniform(0.7, 1.3) * 2) / 2),
        "horas_reais": horas_reais,
        "executantes": n_tecnicos,
        "parada_equipamento": "N",
        "tempo_parado_h": 0.0,
        "causa_falha": causa,
        "custo_material": round(rng.lognormal(np.log(150), 1.0), 2),
    }
    status = status_no_corte(inicio, fim, programada, rng)
    return aplicar_status(os_dict, status)


def gerar_corretivas_sem_parada(equipamentos, rng):
    """Defeitos menores, que não param o equipamento: cerca de 5 por falha."""
    lista = []
    for eq in equipamentos.itertuples():
        intervalo_medio = mtbf_operacao(eq.tipo) / DEFEITOS_POR_FALHA
        relogio = calendario.relogio_de_operacao(DATA_INICIO)
        while True:
            # O defeito é notado com a planta operando (horas de operação)
            relogio = relogio + rng.exponential(intervalo_medio)
            momento = calendario.momento_do_relogio(relogio)
            if momento >= DATA_CORTE:
                break
            lista.append(os_sem_parada(eq, momento, rng))
    return lista


def gerar_melhorias(equipamentos, rng, quantidade=120):
    """OS de melhoria espalhadas pelo período: longas, sem parada, baixa prioridade."""
    lista = []
    for _ in range(quantidade):
        eq = equipamentos.iloc[int(rng.integers(len(equipamentos)))]
        abertura = no_horario(DATA_INICIO + horas(rng.uniform(0, HORAS_PERIODO)))
        programada = no_horario((abertura + pd.Timedelta(days=rng.exponential(90))).ceil("h"))
        inicio = no_horario(programada + horas(rng.uniform(0, 4)))
        duracao = rng.uniform(6, 24)
        fim = terminar(inicio, duracao)
        horas_reais = round(duracao * 2, 2)  # sempre 2 técnicos
        os_dict = {
            "tag": eq.tag,
            "tipo": "Melhoria",
            "prioridade": 4,
            "especialidade": escolher(["mecânica", "elétrica", "instrumentação"], rng),
            "descricao": descricao_melhoria(eq.tipo, eq.tag, rng),
            "data_abertura": abertura,
            "data_programada": programada,
            "data_inicio": inicio,
            "data_fim": fim,
            "horas_estimadas": max(0.5, round(horas_reais * rng.uniform(0.8, 1.2) * 2) / 2),
            "horas_reais": horas_reais,
            "executantes": 2,
            "parada_equipamento": "N",
            "tempo_parado_h": 0.0,
            "causa_falha": None,
            "custo_material": round(rng.lognormal(np.log(2000), 0.6), 2),
        }
        status = status_no_corte(inicio, fim, programada, rng)
        lista.append(aplicar_status(os_dict, status))
    return lista


def numerar_os(lista_os):
    """Ordena pela data de abertura e dá um número sequencial a cada OS."""
    tabela = pd.DataFrame(lista_os)
    tabela = tabela.sort_values(["data_abertura", "tag"]).reset_index(drop=True)
    tabela["numero_os"] = range(10001, 10001 + len(tabela))
    # As colunas de verdade acompanham a tabela, mas não vão para o CSV das OS
    return tabela[COLUNAS_OS + COLUNAS_VERDADE]


def cancelar_algumas(tabela, rng, fracao=0.02):
    """Cancela 2% das OS sem parada: nunca foram executadas."""
    tabela = tabela.copy()
    candidatas = tabela.index[(tabela["parada_equipamento"] == "N") & (tabela["status"] == "Concluída")]
    quantidade = int(len(tabela) * fracao)
    escolhidas = rng.choice(np.asarray(candidatas), size=quantidade, replace=False)
    tabela.loc[escolhidas, "status"] = "Cancelada"
    tabela.loc[escolhidas, ["data_inicio", "data_fim"]] = pd.NaT
    tabela.loc[escolhidas, "horas_reais"] = np.nan
    tabela.loc[escolhidas, "custo_material"] = 0.0
    return tabela


# ===========================================================================
# 7. DEFEITOS PROPOSITAIS (para treinar a limpeza na Fase 1)
# ===========================================================================

def sortear(indices, fracao, rng):
    """Sorteia uma fração das linhas, sem repetir."""
    tamanho = max(1, round(len(indices) * fracao))
    escolhidas = rng.choice(np.asarray(indices), size=tamanho, replace=False)
    return pd.Index(np.sort(escolhidas))


def registrar(tabela, indices):
    """Resumo de um defeito para o gabarito: quantidade e números das OS."""
    numeros = [int(n) for n in tabela.loc[indices, "numero_os"]]
    return {"quantidade": len(numeros), "numeros_os": numeros}


def variar_tag(tag, rng):
    """'B-101' vira 'B101', 'b-101 ', ' B-101' ou 'b101'."""
    variantes = [tag.replace("-", ""), tag.lower() + " ", " " + tag, tag.lower().replace("-", "")]
    return escolher(variantes, rng)


def inserir_defeitos(tabela, rng):
    tabela = tabela.copy()
    defeitos = {}
    concluidas = tabela.index[tabela["status"] == "Concluída"]

    # 1. TAG escrita de formas diferentes (5% das OS)
    idx = sortear(tabela.index, 0.05, rng)
    for i in idx:
        tabela.at[i, "tag"] = variar_tag(tabela.at[i, "tag"], rng)
    defeitos["tag_mal_escrita"] = registrar(tabela, idx)

    # 2. data_fim antes de data_inicio: as duas datas foram digitadas trocadas (0,5%)
    com_duracao = concluidas[tabela.loc[concluidas, "data_fim"] > tabela.loc[concluidas, "data_inicio"]]
    idx = sortear(com_duracao, 0.005, rng)
    inicio_original = tabela.loc[idx, "data_inicio"].to_numpy()
    tabela.loc[idx, "data_inicio"] = tabela.loc[idx, "data_fim"].to_numpy()
    tabela.loc[idx, "data_fim"] = inicio_original
    defeitos["data_fim_antes_do_inicio"] = registrar(tabela, idx)

    # 3. horas_reais vazias em OS concluídas (2%)
    idx_vazias = sortear(concluidas, 0.02, rng)
    tabela.loc[idx_vazias, "horas_reais"] = np.nan
    defeitos["horas_reais_vazias"] = registrar(tabela, idx_vazias)

    # 4. Horas absurdas: vírgula esquecida, "8,0" virou "800" (0,3%)
    candidatas = concluidas.difference(idx_vazias)
    candidatas = candidatas[tabela.loc[candidatas, "horas_reais"] > 0]
    idx = sortear(candidatas, 0.003, rng)
    tabela.loc[idx, "horas_reais"] = (tabela.loc[idx, "horas_reais"] * 100).round(2)
    defeitos["horas_absurdas"] = registrar(tabela, idx)

    # 5. Descrições inúteis (3% das concluídas)
    idx = sortear(concluidas, 0.03, rng)
    for i in idx:
        tabela.at[i, "descricao"] = escolher(DESCRICOES_INUTEIS, rng)
    defeitos["descricao_inutil"] = registrar(tabela, idx)

    # 6. OS duplicadas: a mesma linha aparece duas vezes (1%). Fica por último
    #    para a cópia ser idêntica à original, inclusive nos outros defeitos.
    idx = sortear(tabela.index, 0.01, rng)
    defeitos["os_duplicadas"] = registrar(tabela, idx)
    tabela = pd.concat([tabela, tabela.loc[idx]])
    tabela = tabela.sort_values("numero_os", kind="stable").reset_index(drop=True)

    return tabela, defeitos


# ===========================================================================
# 8. GABARITO
# ===========================================================================

def montar_gabarito(equipamentos, falhas, os_sem_defeitos, os_final, defeitos):
    falhas = pd.DataFrame(falhas)
    qtd_por_tipo = equipamentos["tipo"].value_counts()

    por_tipo = {}
    for tipo, parametros in PARAMETROS_TIPO.items():
        n_equip = int(qtd_por_tipo.get(tipo, 0))
        do_tipo = falhas[falhas["tipo"] == tipo]
        n_falhas = len(do_tipo)
        parado = float(do_tipo["parado_ate_corte_h"].sum())
        mtbf_realizado = (n_equip * HORAS_OPERACAO_PERIODO - parado) / n_falhas if n_falhas else None
        mttr_realizado = parado / n_falhas if n_falhas else None
        por_tipo[tipo] = {
            "equipamentos": n_equip,
            "mtbf_verdadeiro_h": mtbf_operacao(tipo),
            "mtbf_original_horas_corridas": parametros["mtbf_h"],
            "reparo_mediana_h": parametros["reparo_mediana_h"],
            "mttr_teorico_h": round(parametros["reparo_mediana_h"] * float(np.exp(SIGMA_REPARO ** 2 / 2)), 2),
            "falhas_geradas": n_falhas,
            "mtbf_realizado_h": round(mtbf_realizado, 1) if n_falhas else None,
            "mttr_realizado_h": round(mttr_realizado, 2) if n_falhas else None,
        }

    def contar(coluna):
        return {str(k): int(v) for k, v in os_sem_defeitos[coluna].value_counts().items()}

    return {
        "descricao": "Valores verdadeiros usados para gerar os dados. Serve para conferir a limpeza e os indicadores.",
        "semente": SEMENTE,
        "periodo": {
            "inicio": str(DATA_INICIO),
            "data_corte": str(DATA_CORTE),
            "horas_periodo": HORAS_OPERACAO_PERIODO,
            "horas_corridas_periodo": HORAS_PERIODO,
            "base_de_tempo": (f"horas de operação ({calendario.DIAS_DE_OPERACAO} dias por semana, das {calendario.HORA_INICIO}h "
                              f"às {calendario.HORA_FIM}h = {calendario.HORAS_POR_SEMANA:g} h por semana)"),
        },
        "observacoes": [
            "MTBF e MTTR são por equipamento; aqui aparecem agregados por tipo.",
            "mtbf_verdadeiro_h é o parâmetro do sorteio, em horas de operação "
            f"(mtbf_original_horas_corridas x {calendario.HORAS_POR_SEMANA:g}/168).",
            "mtbf_realizado_h é o que de fato saiu, pela fórmula do CLAUDE.md: confere a limpeza, não o método.",
            "mttr_realizado_h conta só o tempo parado dentro do horário de operação (decisão D3).",
            "mttr_teorico_h é a média da lognormal em horas de relógio: mediana x exp(sigma^2 / 2), com sigma = 0,8.",
            "Falha = OS corretiva com parada_equipamento = S. Preventivas longas também param o equipamento, mas não são falhas.",
            "Falhas ainda abertas na data de corte contam o tempo parado só até o corte.",
        ],
        "por_tipo_de_equipamento": por_tipo,
        "contagens": {
            "os_sem_duplicadas": len(os_sem_defeitos),
            "linhas_no_csv": len(os_final),
            "por_tipo_de_os": contar("tipo"),
            "por_status": contar("status"),
        },
        "defeitos_inseridos": defeitos,
    }


def montar_gabarito_descricoes(os_sem_defeitos, defeitos):
    """Componente, problema e ação verdadeiros de cada corretiva (Fase 4).

    Corretivas cuja descrição virou texto inútil ('feito', 'ok') ficam marcadas:
    não dá para classificar o que o texto não diz.
    """
    corretivas = os_sem_defeitos[os_sem_defeitos["tipo"] == "Corretiva"]
    tabela = corretivas[["numero_os"] + COLUNAS_VERDADE].copy()
    tabela.columns = ["numero_os", "componente", "problema", "acao"]
    inuteis = set(defeitos["descricao_inutil"]["numeros_os"])
    tabela["descricao_inutil"] = tabela["numero_os"].isin(inuteis).map({True: "S", False: "N"})
    return tabela.reset_index(drop=True)


# ===========================================================================
# 9. PROGRAMA PRINCIPAL
# ===========================================================================

def arquivos_diferentes(nova, atual):
    """Arquivos que já existem em 'atual' com conteúdo diferente do que seria gerado."""
    def conteudo(caminho):
        return caminho.read_bytes().replace(b"\r\n", b"\n")   # o Git pode trocar o fim de linha

    return [arquivo.name for arquivo in sorted(nova.iterdir())
            if (atual / arquivo.name).exists() and conteudo(arquivo) != conteudo(atual / arquivo.name)]


def gravar_sem_perder(nova, atual, sobrescrever=False):
    """Copia os arquivos gerados, mas para se for apagar dados que não são os de exemplo."""
    diferentes = arquivos_diferentes(nova, atual)
    if diferentes and not sobrescrever:
        raise SystemExit(f"PAREI: {', '.join(diferentes)} em {atual} não são os dados de exemplo. Podem ser dados "
                         "reais. Nada foi alterado. Para trocar mesmo assim, use --sobrescrever.")
    atual.mkdir(parents=True, exist_ok=True)
    for arquivo in nova.iterdir():
        shutil.copyfile(arquivo, atual / arquivo.name)


def main(sobrescrever=False):
    # Um único gerador de números aleatórios para tudo, com semente fixa
    rng = np.random.default_rng(SEMENTE)

    equipamentos = gerar_equipamentos(rng)
    tecnicos = gerar_tecnicos()
    escala = gerar_escala()
    plano = gerar_plano_preventiva(equipamentos)
    rotas_preditivas = gerar_rotas_preditivas(equipamentos)

    lista_os = []
    lista_os += gerar_os_periodicas(plano, "Preventiva", rng)
    lista_os += gerar_os_periodicas(rotas_preditivas, "Preditiva", rng)
    corretivas, falhas = gerar_corretivas_com_parada(equipamentos, rng)
    lista_os += corretivas
    lista_os += gerar_corretivas_sem_parada(equipamentos, rng)
    lista_os += gerar_melhorias(equipamentos, rng)

    os_sem_defeitos = cancelar_algumas(numerar_os(lista_os), rng)
    os_final, defeitos = inserir_defeitos(os_sem_defeitos, rng)
    gabarito = montar_gabarito(equipamentos, falhas, os_sem_defeitos, os_final, defeitos)
    gabarito_descricoes = montar_gabarito_descricoes(os_sem_defeitos, defeitos)

    # Grava primeiro numa pasta temporária, para comparar antes de tocar em dados/brutos/
    with tempfile.TemporaryDirectory() as temporaria:
        nova = Path(temporaria)
        equipamentos.to_csv(nova / "equipamentos.csv", **FORMATO_CSV)
        tecnicos.to_csv(nova / "tecnicos.csv", **FORMATO_CSV)
        escala.to_csv(nova / "escala.csv", **FORMATO_CSV)
        plano.to_csv(nova / "plano_preventiva.csv", **FORMATO_CSV)
        os_final[COLUNAS_OS].to_csv(nova / "ordens_servico.csv", **FORMATO_CSV)
        gabarito_descricoes.to_csv(nova / "gabarito_descricoes.csv", **FORMATO_CSV)
        with open(nova / "gabarito.json", "w", encoding="utf-8") as arquivo:
            json.dump(gabarito, arquivo, ensure_ascii=False, indent=2)
        gravar_sem_perder(nova, PASTA_BRUTOS, sobrescrever)

    # Resumo na tela
    print(f"Arquivos salvos em: {PASTA_BRUTOS}")
    print(f"  equipamentos.csv      {len(equipamentos):>5} linhas")
    print(f"  tecnicos.csv          {len(tecnicos):>5} linhas")
    print(f"  escala.csv            {len(escala):>5} linhas")
    print(f"  plano_preventiva.csv  {len(plano):>5} linhas")
    print(f"  ordens_servico.csv    {len(os_final):>5} linhas "
          f"({len(os_sem_defeitos)} OS + {len(os_final) - len(os_sem_defeitos)} duplicadas)")
    print("\nOS por tipo:")
    for tipo, qtd in gabarito["contagens"]["por_tipo_de_os"].items():
        print(f"  {tipo:<12} {qtd:>5}")
    print("\nDefeitos inseridos de propósito:")
    for nome, info in defeitos.items():
        print(f"  {nome:<26} {info['quantidade']:>4}")


if __name__ == "__main__":
    main(sobrescrever="--sobrescrever" in sys.argv)
