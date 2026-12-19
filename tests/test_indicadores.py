"""
Testes dos indicadores: tabelas pequenas com o resultado calculado à mão.

Rodar na pasta do projeto:  pytest
"""

import numpy as np
import pandas as pd
import pytest

from src import indicadores as ind

# Todas as datas dos testes partem de uma segunda-feira, 06/01/2025 00:00
T0 = pd.Timestamp("2025-01-06 00:00")


def t(horas):
    """Momento T0 + 'horas' horas."""
    return T0 + pd.Timedelta(hours=horas)


# Valores padrão de uma OS; cada teste só informa o que importa para ele
PADRAO = {
    "numero_os": 0,
    "tag": "B-101",
    "tipo": "Corretiva",
    "prioridade": 3,
    "status": "Concluída",
    "parada_equipamento": "N",
    "tempo_parado_h": 0.0,
    "data_abertura": t(0),
    "data_programada": pd.NaT,
    "data_inicio": pd.NaT,
    "data_fim": pd.NaT,
    "horas_estimadas": 1.0,
    "horas_reais": 1.0,
    "horas_absurdas": False,
}


def montar_os(linhas):
    """Cria a tabela de OS completando cada linha com os valores padrão."""
    tabela = pd.DataFrame([{**PADRAO, "numero_os": i + 1, **linha} for i, linha in enumerate(linhas)])
    for coluna in ["data_abertura", "data_programada", "data_inicio", "data_fim"]:
        tabela[coluna] = pd.to_datetime(tabela[coluna])
    return tabela


EQUIPAMENTOS = pd.DataFrame({
    "tag": ["B-101", "B-102"],
    "descricao": ["Bomba 1", "Bomba 2"],
    "tipo": ["bomba", "bomba"],
    "criticidade": ["A", "B"],
})


# ---------------------------------------------------------------------------
# Falha
# ---------------------------------------------------------------------------

def test_falha_e_so_corretiva_com_parada():
    os_ = montar_os([
        {"tipo": "Corretiva", "parada_equipamento": "S"},   # falha
        {"tipo": "Corretiva", "parada_equipamento": "N"},   # defeito sem parada: não é falha
        {"tipo": "Preventiva", "parada_equipamento": "S"},  # parada planejada: não é falha
        {"tipo": "Corretiva", "parada_equipamento": "S", "data_abertura": t(200)},  # fora da janela
        {"tipo": "Corretiva", "parada_equipamento": "S", "data_abertura": t(50)},   # falha
    ])
    falhas = ind.filtrar_falhas(os_, t(0), t(100))
    assert list(falhas["numero_os"]) == [1, 5]


# ---------------------------------------------------------------------------
# MTBF, MTTR e disponibilidade
# ---------------------------------------------------------------------------

def test_mtbf_mttr_disponibilidade():
    # Janela: a semana de segunda 06/01/2025 a segunda 13/01/2025 = 6 dias x 16 h = 96 h de operação.
    # B-101 teve 2 falhas:
    #  - terça 20h, reparo de 6 h de relógio (até quarta 02h): só 20h-22h está no horário = 2 h
    #    (atravessa a noite)
    #  - sábado 20h, reparo de 18 h de relógio (até domingo 14h): só 20h-22h de sábado = 2 h
    #    (atravessa o domingo)
    # Tempo parado em operação = 2 + 2 = 4 h.
    # MTBF = (96 - 4) / 2 = 46 h ; MTTR = 4 / 2 = 2 h
    # Disponibilidade = 92 / 96 = 0,9583, que é igual a 46 / (46 + 2)
    # B-102 não falhou: MTBF e MTTR vazios, disponibilidade 100%.
    os_ = montar_os([
        {"parada_equipamento": "S", "tempo_parado_h": 6.0, "data_abertura": T0 + pd.Timedelta(days=1, hours=20)},
        {"parada_equipamento": "S", "tempo_parado_h": 18.0, "data_abertura": T0 + pd.Timedelta(days=5, hours=20)},
        {"parada_equipamento": "N", "data_abertura": t(30)},                       # sem parada: não é falha
        {"tipo": "Preventiva", "parada_equipamento": "S", "tempo_parado_h": 3.0,   # parada planejada: não é falha
         "data_abertura": t(40)},
        {"tag": "B-102", "parada_equipamento": "N", "data_abertura": t(20)},
    ])
    fim = T0 + pd.Timedelta(days=7)
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, T0, fim).set_index("tag")

    assert tabela.loc["B-101", "falhas"] == 2
    assert tabela.loc["B-101", "tempo_parado_h"] == pytest.approx(4.0)
    assert tabela.loc["B-101", "mtbf_h"] == pytest.approx(46.0)
    assert tabela.loc["B-101", "mttr_h"] == pytest.approx(2.0)
    assert tabela.loc["B-101", "disponibilidade"] == pytest.approx(92 / 96)

    assert tabela.loc["B-102", "falhas"] == 0
    assert np.isnan(tabela.loc["B-102", "mtbf_h"])
    assert tabela.loc["B-102", "disponibilidade"] == pytest.approx(1.0)


def test_falha_aberta_conta_ate_o_fim_da_janela():
    # Mesma semana (96 h de operação), que termina na segunda 13/01 00h.
    # B-101: falha aberta sábado 18h, sem tempo parado. Conta até o fim da janela:
    #   sábado 18h-22h = 4 h (o domingo não conta). MTTR = 4 h ; MTBF = (96 - 4) / 1 = 92 h
    # B-102: falha de sábado 20h que durou 48 h de relógio (iria até segunda 20h).
    #   É cortada no fim da janela: sábado 20h-22h = 2 h. MTTR = 2 h ; MTBF = (96 - 2) / 1 = 94 h
    sabado = T0 + pd.Timedelta(days=5)
    os_ = montar_os([
        {"parada_equipamento": "S", "tempo_parado_h": np.nan, "status": "Em execução",
         "data_abertura": sabado + pd.Timedelta(hours=18)},
        {"tag": "B-102", "parada_equipamento": "S", "tempo_parado_h": 48.0,
         "data_abertura": sabado + pd.Timedelta(hours=20)},
    ])
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, T0, T0 + pd.Timedelta(days=7)).set_index("tag")
    assert tabela.loc["B-101", "mttr_h"] == pytest.approx(4.0)
    assert tabela.loc["B-101", "mtbf_h"] == pytest.approx(92.0)
    assert tabela.loc["B-102", "mttr_h"] == pytest.approx(2.0)
    assert tabela.loc["B-102", "mtbf_h"] == pytest.approx(94.0)


def test_falha_no_horario_conta_o_reparo_inteiro():
    # Falha na quarta 08h com reparo de 10 h (até 18h): tudo dentro do turno, conta as 10 h.
    # MTTR = 10 h ; MTBF = (96 - 10) / 1 = 86 h
    os_ = montar_os([{"parada_equipamento": "S", "tempo_parado_h": 10.0,
                      "data_abertura": T0 + pd.Timedelta(days=2, hours=8)}])
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, T0, T0 + pd.Timedelta(days=7)).set_index("tag")
    assert tabela.loc["B-101", "mttr_h"] == pytest.approx(10.0)
    assert tabela.loc["B-101", "mtbf_h"] == pytest.approx(86.0)


def test_horas_operacao_do_periodo():
    # Uma semana = 96 h de operação (e não 168 h de relógio)
    fim = T0 + pd.Timedelta(days=7)
    assert ind.horas_operacao_entre(T0, fim) == pytest.approx(96.0)
    assert ind.horas_entre(T0, fim) == pytest.approx(168.0)


def test_resumo_por_tipo_soma_as_horas_dos_equipamentos():
    # 2 bombas x 96 h de operação = 192 h. Uma falha de 10 h na B-101 (quarta 08h às 18h, dentro do turno).
    # MTBF do tipo = (192 - 10) / 1 = 182 h ; disponibilidade = 182 / 192 = 0,9479
    os_ = montar_os([{"parada_equipamento": "S", "tempo_parado_h": 10.0,
                      "data_abertura": T0 + pd.Timedelta(days=2, hours=8)}])
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, T0, T0 + pd.Timedelta(days=7))
    por_tipo = ind.indicadores_por_tipo(tabela, 96).set_index("tipo")
    assert por_tipo.loc["bomba", "mtbf_h"] == pytest.approx(182.0)
    assert por_tipo.loc["bomba", "disponibilidade"] == pytest.approx(182 / 192)


# ---------------------------------------------------------------------------
# Backlog
# ---------------------------------------------------------------------------

def test_backlog_em_semanas():
    # Momento = 100 h. Capacidade = 15 h por semana.
    # Abertas no momento: OS 1 (10 h) e OS 2 (20 h, só terminou depois) = 30 h
    # Backlog = 30 / 15 = 2,0 semanas
    os_ = montar_os([
        {"horas_estimadas": 10, "status": "Aberta", "data_abertura": t(10)},
        {"horas_estimadas": 20, "data_abertura": t(20), "data_fim": t(150)},
        {"horas_estimadas": 5, "data_abertura": t(30), "data_fim": t(40)},     # terminou antes
        {"horas_estimadas": 8, "status": "Cancelada", "data_abertura": t(30)},  # cancelada
        {"horas_estimadas": 7, "status": "Aberta", "data_abertura": t(120)},    # abriu depois
    ])
    assert ind.backlog_semanas(os_, 15, t(100)) == pytest.approx(2.0)


# ---------------------------------------------------------------------------
# % preventiva
# ---------------------------------------------------------------------------

def test_percentual_preventiva():
    # Concluídas na janela [0, 100): preventiva 6 h + corretiva 3 h = 9 h
    # % preventiva = 6 / 9 = 0,667
    os_ = montar_os([
        {"tipo": "Preventiva", "horas_reais": 6.0, "data_fim": t(10)},
        {"tipo": "Corretiva", "horas_reais": 3.0, "data_fim": t(20)},
        {"tipo": "Preventiva", "horas_reais": 600.0, "horas_absurdas": True, "data_fim": t(30)},  # marcada
        {"tipo": "Preventiva", "horas_reais": np.nan, "data_fim": t(40)},   # sem horas
        {"tipo": "Corretiva", "horas_reais": 10.0, "data_fim": t(150)},     # fora da janela
        {"tipo": "Preventiva", "horas_reais": 2.0, "status": "Em execução", "data_fim": pd.NaT},
    ])
    assert ind.percentual_preventiva(os_, t(0), t(100)) == pytest.approx(6 / 9)


# ---------------------------------------------------------------------------
# Aderência à preventiva
# ---------------------------------------------------------------------------

def test_aderencia_preventiva():
    # Programadas na janela de 7 dias (0 a 168 h), sem contar a cancelada: OS 1, 2, 3 e 6.
    # No prazo: OS 1 (mesmo dia, mais tarde) e OS 6 (2 dias antes). Aderência = 2 / 4 = 0,5
    prev = {"tipo": "Preventiva"}
    os_ = montar_os([
        {**prev, "data_programada": t(31), "data_fim": t(40)},                     # dia 2, concluída dia 2
        {**prev, "data_programada": t(31), "data_fim": t(50)},                     # concluída dia 3: atraso
        {**prev, "data_programada": t(55), "status": "Programada"},                 # não concluída
        {**prev, "data_programada": t(55), "status": "Cancelada"},                  # fora do denominador
        {**prev, "data_programada": t(200), "data_fim": t(200)},                   # fora da janela
        {**prev, "data_programada": t(103), "data_fim": t(55)},                    # 2 dias antes
    ])
    assert ind.aderencia_preventiva(os_, t(0), t(168)) == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# Cumprimento da programação
# ---------------------------------------------------------------------------

def test_cumprimento_programacao():
    # Programadas na janela [0, 168), sem prioridade 1 e sem cancelada: OS 1, 2 e 4.
    # Concluída na janela: só a OS 1. Cumprimento = 1 / 3
    os_ = montar_os([
        {"data_programada": t(10), "data_fim": t(12)},
        {"data_programada": t(150), "data_fim": t(170)},                        # terminou na outra semana
        {"prioridade": 1, "data_programada": t(20), "data_fim": t(25)},         # emergência: fora
        {"data_programada": t(30), "status": "Programada"},                      # não executada
        {"data_programada": t(40), "status": "Cancelada"},                       # cancelada: fora
        {"data_programada": t(300), "data_fim": t(301)},                        # fora da janela
    ])
    assert ind.cumprimento_programacao(os_, t(0), t(168)) == pytest.approx(1 / 3)


# ---------------------------------------------------------------------------
# Semana do relatório
# ---------------------------------------------------------------------------

def test_fim_da_ultima_semana_e_rotulo():
    # Última abertura num domingo (12/01/2025) -> a semana termina na segunda 13/01
    os_ = montar_os([{"data_abertura": pd.Timestamp("2025-01-12 15:30")}])
    fim = ind.fim_da_ultima_semana(os_)
    assert fim == pd.Timestamp("2025-01-13 00:00")
    assert ind.rotulo_semana(fim - pd.Timedelta(days=7)) == "2025-02"


# ---------------------------------------------------------------------------
# Base do MTBF (poucas falhas)
# ---------------------------------------------------------------------------

def test_base_do_mtbf():
    # 0 falhas: sem falhas ; 1 a 9: pouco confiável ; 10 ou mais: ok
    falhas = pd.Series([0, 1, 9, 10, 25])
    assert list(ind.base_do_mtbf(falhas)) == [
        ind.BASE_SEM_FALHAS, ind.BASE_POUCAS_FALHAS, ind.BASE_POUCAS_FALHAS,
        ind.BASE_CONFIAVEL, ind.BASE_CONFIAVEL,
    ]


def test_tabela_por_equipamento_traz_a_base_do_mtbf():
    os_ = montar_os([{"parada_equipamento": "S", "tempo_parado_h": 2.0,
                      "data_abertura": T0 + pd.Timedelta(days=1, hours=8)}])
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, T0, T0 + pd.Timedelta(days=7)).set_index("tag")
    assert tabela.loc["B-101", "base_mtbf"] == ind.BASE_POUCAS_FALHAS   # 1 falha
    assert tabela.loc["B-102", "base_mtbf"] == ind.BASE_SEM_FALHAS      # nenhuma
