"""Calendários usados nos testes: cada conta à mão supõe um deles, seja qual for o de configuracao.py."""

import pytest

from src import calendario


def usar_calendario(monkeypatch, hora_inicio, hora_fim, dias):
    monkeypatch.setattr(calendario, "HORA_INICIO", hora_inicio)
    monkeypatch.setattr(calendario, "HORA_FIM", hora_fim)
    monkeypatch.setattr(calendario, "DIAS_DE_OPERACAO", dias)
    monkeypatch.setattr(calendario, "HORAS_POR_DIA", hora_fim - hora_inicio)
    monkeypatch.setattr(calendario, "HORAS_POR_SEMANA", (hora_fim - hora_inicio) * dias)


@pytest.fixture
def planta_2_turnos(monkeypatch):
    """Segunda a sábado, das 06h às 22h: 96 h por semana."""
    usar_calendario(monkeypatch, 6, 22, 6)


@pytest.fixture
def planta_24h(monkeypatch):
    """Todos os dias, 24 h: 168 h por semana."""
    usar_calendario(monkeypatch, 0, 24, 7)
