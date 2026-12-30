"""
Calendário de operação da planta Serra Azul (decisão D1, 2026-12-20).

O horário vem de src/configuracao.py. Desde 30/12/2026 a planta fictícia opera 24 h, todos os
dias: 168 h por semana, e hora de operação é igual a hora de relógio. Com 2 turnos de segunda a
sábado (06:00 às 22:00), são 96 h por semana, e a noite e o domingo saem da conta.

Duas contas são usadas no projeto:
  - horas_de_operacao_entre(inicio, fim): quantas horas de operação existem
    entre dois momentos (indicadores: MTBF, disponibilidade);
  - avancar_horas_de_operacao(momento, horas): que dia e hora será depois de
    'horas' de operação (gerador: falhas só acontecem com a planta rodando).

A ideia é um "relógio de operação": contamos as horas de operação desde uma
segunda-feira de referência. A diferença entre dois momentos nesse relógio é
o tempo de operação entre eles.
"""

import math

import pandas as pd

# Os horários ficam em src/configuracao.py (o 'except' é para "python src/gerar_dados.py")
try:
    from src.configuracao import DIAS_DE_OPERACAO, FERIADOS, HORA_FIM, HORA_INICIO
except ModuleNotFoundError:
    from configuracao import DIAS_DE_OPERACAO, FERIADOS, HORA_FIM, HORA_INICIO

HORAS_POR_DIA = HORA_FIM - HORA_INICIO               # 16
HORAS_POR_SEMANA = HORAS_POR_DIA * DIAS_DE_OPERACAO  # 96

# Uma segunda-feira qualquer, bem antes dos dados, para começar a contar
REFERENCIA = pd.Timestamp("2000-01-03 00:00")
UM_DIA = pd.Timedelta(days=1)
UMA_HORA = pd.Timedelta(hours=1)

DIAS_FERIADOS = sorted({pd.to_datetime(dia, format="%Y-%m-%d") for dia in FERIADOS})


def sempre_em_operacao():
    """True na planta que opera 24 h por dia, 7 dias por semana."""
    return HORAS_POR_SEMANA == 168


def eh_feriado(dia):
    """True se a planta não opera nesse dia por ser feriado."""
    return pd.Timestamp(dia).normalize() in DIAS_FERIADOS


def relogio_de_operacao(momento):
    """Horas de operação acumuladas desde a REFERENCIA até 'momento'."""
    dias_corridos = (momento - REFERENCIA) / UM_DIA
    semanas = math.floor(dias_corridos / 7)
    dia_da_semana = math.floor(dias_corridos - semanas * 7)   # 0 = segunda
    hora_do_dia = (dias_corridos - semanas * 7 - dia_da_semana) * 24

    horas = semanas * HORAS_POR_SEMANA
    if dia_da_semana >= DIAS_DE_OPERACAO:          # domingo: a semana já fechou
        return horas + HORAS_POR_SEMANA
    horas += dia_da_semana * HORAS_POR_DIA          # dias inteiros já passados
    # Parte do dia de hoje: só conta entre 06:00 e 22:00
    return horas + min(max(hora_do_dia - HORA_INICIO, 0), HORAS_POR_DIA)


def horas_de_operacao_entre(inicio, fim):
    """Horas de operação entre 'inicio' e 'fim' (0 se o fim vier antes)."""
    if pd.isna(inicio) or pd.isna(fim):
        return float("nan")
    horas = max(relogio_de_operacao(fim) - relogio_de_operacao(inicio), 0.0)
    # Desconta o pedaço de cada feriado que cai entre os dois momentos
    for feriado in DIAS_FERIADOS:
        comeco, final = max(inicio, feriado), min(fim, feriado + UM_DIA)
        if comeco < final:
            horas -= relogio_de_operacao(final) - relogio_de_operacao(comeco)
    return max(horas, 0.0)


def momento_do_relogio(horas):
    """Conta inversa: o dia e a hora em que o relógio de operação marca 'horas'."""
    semanas = math.floor(horas / HORAS_POR_SEMANA)
    resto = horas - semanas * HORAS_POR_SEMANA
    dia = min(math.floor(resto / HORAS_POR_DIA), DIAS_DE_OPERACAO - 1)
    hora = resto - dia * HORAS_POR_DIA
    return REFERENCIA + pd.Timedelta(days=semanas * 7 + dia, hours=HORA_INICIO + hora)


def avancar_horas_de_operacao(momento, horas):
    """Momento depois de 'horas' de operação, contadas a partir de 'momento'.

    Ex.: sábado 20:00 + 5 h de operação = segunda 09:00 (2 h no sábado e 3 h na segunda).
    """
    return momento_do_relogio(relogio_de_operacao(momento) + horas)


def em_operacao(momento):
    """True se a planta está operando nesse momento."""
    return momento.weekday() < DIAS_DE_OPERACAO and HORA_INICIO <= momento.hour < HORA_FIM


def proximo_horario_de_operacao(momento):
    """O próprio momento, se a planta está operando; senão, o próximo início de turno."""
    if em_operacao(momento):
        return momento
    return avancar_horas_de_operacao(momento, 0)


def horas_de_operacao_series(inicios, fins):
    """horas_de_operacao_entre linha a linha, para colunas do pandas."""
    return pd.Series([horas_de_operacao_entre(i, f) for i, f in zip(inicios, fins)],
                     index=inicios.index, dtype=float)
