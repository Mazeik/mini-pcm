"""Calendário de operação da planta fictícia.

A planta funciona de segunda a sábado, das 06h às 22h (2 turnos de 8 h),
ou seja, 16 h por dia e 96 h por semana. Domingo é parado.
Este é o único lugar do projeto onde essa regra está escrita: o gerador de
dados e os indicadores usam as funções daqui.

Ideia central: contar "horas de operação acumuladas" desde uma segunda-feira
de referência. Com esse contador, três perguntas ficam simples:
  - quantas horas de operação existem entre duas datas? (uma subtração)
  - que dia e hora é daqui a N horas de operação? (a conta no sentido inverso)
  - este momento está dentro do horário de operação?

O turno é um intervalo "aberto no fim": 22:00 já é fora do horário e conta
como 06:00 do dia seguinte.
"""

import numpy as np
import pandas as pd

HORA_INICIO_TURNO = 6      # a planta abre às 06h
HORA_FIM_TURNO = 22        # e fecha às 22h
DIAS_POR_SEMANA = 6        # segunda (0) a sábado (5)

HORAS_POR_DIA = HORA_FIM_TURNO - HORA_INICIO_TURNO      # 16
HORAS_OPERACAO_SEMANA = HORAS_POR_DIA * DIAS_POR_SEMANA  # 96
HORAS_CORRIDAS_SEMANA = 24 * 7                           # 168

# Qualquer segunda-feira serve de referência; esta é a primeira do período simulado.
REFERENCIA = pd.Timestamp("2024-12-16 00:00")
UMA_HORA = pd.Timedelta(hours=1)


def horas_acumuladas(momento):
    """Horas de operação desde a REFERENCIA até o momento (aceita Timestamp ou Series).

    Passo a passo, para um momento qualquer:
      1. quantas horas corridas se passaram desde a segunda de referência;
      2. quantas semanas inteiras isso dá (cada uma vale 96 h de operação);
      3. em que dia da semana (0 = segunda ... 6 = domingo) e em que hora do dia cai o resto;
      4. dias da semana anteriores valem 16 h cada; no dia de hoje vale só o que já passou
         do turno (da hora 6 até a hora 22); o domingo não soma nada.
    """
    corridas = (momento - REFERENCIA) / UMA_HORA
    semanas = np.floor(corridas / HORAS_CORRIDAS_SEMANA)
    resto = corridas - semanas * HORAS_CORRIDAS_SEMANA
    dia = np.floor(resto / 24)
    hora = resto - dia * 24
    dias_inteiros = np.minimum(dia, DIAS_POR_SEMANA)
    no_dia = np.clip(hora - HORA_INICIO_TURNO, 0, HORAS_POR_DIA)
    no_dia = np.where(dia < DIAS_POR_SEMANA, no_dia, 0)
    return semanas * HORAS_OPERACAO_SEMANA + dias_inteiros * HORAS_POR_DIA + no_dia


def horas_de_operacao_entre(inicio, fim):
    """Horas de operação entre dois momentos. Aceita Timestamp ou Series."""
    horas = horas_acumuladas(fim) - horas_acumuladas(inicio)
    return float(horas) if np.ndim(horas) == 0 else horas


def somar_horas_operacao(inicio, horas):
    """Momento em que se completam `horas` de operação a partir de `inicio`.

    Se `inicio` estiver fora do horário (noite ou domingo), a contagem começa
    na próxima abertura. Com horas = 0, devolve a próxima abertura.
    """
    alvo = float(horas_acumuladas(inicio)) + float(horas)
    semanas = np.floor(alvo / HORAS_OPERACAO_SEMANA)
    resto = alvo - semanas * HORAS_OPERACAO_SEMANA
    dia = np.floor(resto / HORAS_POR_DIA)
    hora = HORA_INICIO_TURNO + (resto - dia * HORAS_POR_DIA)
    return REFERENCIA + pd.Timedelta(days=float(semanas * 7 + dia), hours=float(hora))


def proximo_momento_operacao(momento):
    """O próprio momento, se a planta estiver operando; senão, a próxima abertura."""
    return somar_horas_operacao(momento, 0.0)


def ultimo_momento_operacao(momento):
    """O próprio momento, se a planta estiver operando; senão, o último minuto de operação antes dele.

    É o espelho de proximo_momento_operacao: em vez de esperar a próxima abertura,
    volta para o fechamento anterior (sábado à noite vira sábado 21:59).
    """
    if em_operacao(momento):
        return momento
    return somar_horas_operacao(momento, -1 / 60)


def em_operacao(momento):
    """True se a planta está operando no momento (segunda a sábado, 06h às 22h)."""
    hora = momento.hour + momento.minute / 60 + momento.second / 3600
    return momento.weekday() < DIAS_POR_SEMANA and HORA_INICIO_TURNO <= hora < HORA_FIM_TURNO
