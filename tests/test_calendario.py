"""Testes do calendário da planta: segunda a sábado, 06h às 22h (96 h por semana).

Datas usadas: 14/12/2026 é segunda-feira, 19/12/2026 é sábado, 20/12/2026 é domingo.
Todas as contas foram feitas à mão e estão nos comentários.
"""

import pandas as pd
import pytest

from src import calendario as cal

T = pd.Timestamp


def test_semana_tem_96_horas():
    # Segunda 00:00 até a segunda seguinte 00:00: 6 dias x 16 h = 96 h
    assert cal.horas_de_operacao_entre(T("2026-12-14 00:00"), T("2026-12-21 00:00")) == 96


@pytest.mark.parametrize("inicio, fim, esperado", [
    # Dentro do turno: 08h às 12h = 4 h
    ("2026-12-14 08:00", "2026-12-14 12:00", 4),
    # Atravessa a noite: segunda 20h às 22h (2 h) + terça 06h às 08h (2 h) = 4 h
    ("2026-12-14 20:00", "2026-12-15 08:00", 4),
    # Atravessa o domingo: sábado 20h às 22h (2 h) + domingo (0 h) + segunda 06h às 08h (2 h) = 4 h
    ("2026-12-19 20:00", "2026-12-21 08:00", 4),
    # Só noite e domingo: nenhuma hora de operação
    ("2026-12-19 22:00", "2026-12-21 06:00", 0),
    # Dia inteiro de operação: 06h às 22h = 16 h
    ("2026-12-16 00:00", "2026-12-17 00:00", 16),
])
def test_horas_de_operacao_entre(inicio, fim, esperado):
    assert cal.horas_de_operacao_entre(T(inicio), T(fim)) == pytest.approx(esperado)


def test_horas_de_operacao_entre_aceita_series():
    inicios = pd.Series([T("2026-12-14 08:00"), T("2026-12-19 20:00")])
    fins = pd.Series([T("2026-12-14 12:00"), T("2026-12-21 08:00")])
    assert cal.horas_de_operacao_entre(inicios, fins).tolist() == pytest.approx([4, 4])


@pytest.mark.parametrize("inicio, horas, esperado", [
    # Dentro do dia: 08h + 3 h = 11h
    ("2026-12-14 08:00", 3, "2026-12-14 11:00"),
    # Atravessa a noite: segunda 20h + 5 h = 2 h até as 22h + 3 h na terça = terça 09h
    ("2026-12-14 20:00", 5, "2026-12-15 09:00"),
    # Atravessa o domingo: sábado 20h + 5 h = 2 h até as 22h + 3 h na segunda = segunda 09h
    ("2026-12-19 20:00", 5, "2026-12-21 09:00"),
    # Um dia inteiro de operação (16 h) a partir da abertura: abre de novo no dia seguinte
    ("2026-12-14 06:00", 16, "2026-12-15 06:00"),
    # Começando fora do horário, a contagem começa na próxima abertura: domingo 10h + 2 h = segunda 08h
    ("2026-12-20 10:00", 2, "2026-12-21 08:00"),
])
def test_somar_horas_operacao(inicio, horas, esperado):
    assert cal.somar_horas_operacao(T(inicio), horas) == T(esperado)


@pytest.mark.parametrize("momento, esperado", [
    ("2026-12-14 10:00", "2026-12-14 10:00"),   # operando: não muda
    ("2026-12-15 03:00", "2026-12-15 06:00"),   # madrugada: espera abrir
    ("2026-12-15 22:00", "2026-12-16 06:00"),   # 22:00 já é fora do horário
    ("2026-12-19 23:00", "2026-12-21 06:00"),   # sábado à noite: pula o domingo
    ("2026-12-20 10:00", "2026-12-21 06:00"),   # domingo: segunda de manhã
])
def test_proximo_momento_operacao(momento, esperado):
    assert cal.proximo_momento_operacao(T(momento)) == T(esperado)


@pytest.mark.parametrize("momento, esperado", [
    ("2026-12-14 10:00", "2026-12-14 10:00"),   # operando: não muda
    ("2026-12-15 03:00", "2026-12-14 21:59"),   # madrugada: volta para o último minuto da véspera
    ("2026-12-20 10:00", "2026-12-19 21:59"),   # domingo: volta para o sábado, 21:59
    ("2026-12-21 05:00", "2026-12-19 21:59"),   # segunda antes de abrir: também volta para o sábado
])
def test_ultimo_momento_operacao(momento, esperado):
    assert cal.ultimo_momento_operacao(T(momento)) == T(esperado)


@pytest.mark.parametrize("momento, esperado", [
    ("2026-12-14 06:00", True),     # abre às 06h
    ("2026-12-14 21:59", True),
    ("2026-12-14 22:00", False),    # fecha às 22h
    ("2026-12-14 05:59", False),
    ("2026-12-19 12:00", True),     # sábado opera
    ("2026-12-20 12:00", False),    # domingo não
])
def test_em_operacao(momento, esperado):
    assert cal.em_operacao(T(momento)) is esperado


def test_ida_e_volta():
    # Somar N horas e contar de novo as horas entre as duas datas dá N
    inicio = T("2026-12-17 13:30")
    for horas in (0.5, 7, 40, 250.25):
        fim = cal.somar_horas_operacao(inicio, horas)
        assert cal.em_operacao(fim)
        assert cal.horas_de_operacao_entre(inicio, fim) == pytest.approx(horas)
