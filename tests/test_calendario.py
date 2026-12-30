"""Testes do calendário de operação (seg a sáb, 06:00 às 22:00). Contas feitas à mão."""

import pandas as pd
import pytest

from src import calendario as cal

# As contas à mão supõem a planta de 2 turnos, seja qual for a de configuracao.py (30/12/2026).
# A planta 24 h está em test_escala.py, critério 1.
pytestmark = pytest.mark.usefixtures("planta_2_turnos")

# Segunda-feira, 06/01/2025
SEG = pd.Timestamp("2025-01-06")


def em(dias, hora, minuto=0):
    """SEG + 'dias' dias, na hora indicada."""
    return SEG + pd.Timedelta(days=dias, hours=hora, minutes=minuto)


def test_intervalo_dentro_do_turno():
    # Segunda das 08:00 às 12:30 = 4,5 h, tudo dentro do horário
    assert cal.horas_de_operacao_entre(em(0, 8), em(0, 12, 30)) == pytest.approx(4.5)


def test_intervalo_que_atravessa_a_noite():
    # Terça 20:00 até quarta 08:00: 2 h na terça (20-22) + 2 h na quarta (06-08) = 4 h
    assert cal.horas_de_operacao_entre(em(1, 20), em(2, 8)) == pytest.approx(4.0)


def test_intervalo_que_atravessa_o_domingo():
    # Sábado 18:00 até segunda 10:00: 4 h no sábado + 0 no domingo + 4 h na segunda = 8 h
    assert cal.horas_de_operacao_entre(em(5, 18), em(7, 10)) == pytest.approx(8.0)


def test_semana_inteira_tem_96_horas():
    assert cal.horas_de_operacao_entre(SEG, SEG + pd.Timedelta(days=7)) == pytest.approx(96.0)


def test_fora_do_horario_nao_conta():
    # Domingo inteiro e madrugada de segunda (00:00 às 06:00): zero
    assert cal.horas_de_operacao_entre(em(6, 0), em(7, 6)) == pytest.approx(0.0)


def test_avancar_horas_de_operacao():
    # Sábado 20:00 + 5 h de operação: 2 h no sábado e 3 h na segunda -> segunda 09:00
    assert cal.avancar_horas_de_operacao(em(5, 20), 5) == em(7, 9)
    # Domingo 10:00 + 0 h: vai para o próximo início de turno, segunda 06:00
    assert cal.avancar_horas_de_operacao(em(6, 10), 0) == em(7, 6)


def test_proximo_horario_de_operacao():
    assert cal.proximo_horario_de_operacao(em(2, 10)) == em(2, 10)     # quarta 10:00: já opera
    assert cal.proximo_horario_de_operacao(em(2, 23)) == em(3, 6)      # quarta 23:00 -> quinta 06:00
    assert cal.proximo_horario_de_operacao(em(6, 12)) == em(7, 6)      # domingo -> segunda 06:00
