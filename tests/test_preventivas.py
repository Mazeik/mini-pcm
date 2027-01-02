"""
Testes do gerador de preventivas, com datas calculadas à mão.

Referência de todos os testes: segunda-feira, 03/02/2025 00:00.
A semana analisada vai de 03/02 a 09/02/2025.
"""

import numpy as np
import pandas as pd

from src import preventivas as prev

REFERENCIA = pd.Timestamp("2025-02-03 00:00")


def montar_plano(linhas):
    padrao = {"tag": "B-101", "tarefa": "Tarefa", "especialidade": "mecânica",
              "periodicidade_dias": 30, "horas_estimadas": 1.0}
    return pd.DataFrame([{**padrao, **linha} for linha in linhas])


def montar_os(linhas):
    padrao = {"numero_os": 0, "tipo": "Preventiva", "status": "Concluída",
              "id_plano": "PP-001", "data_fim": pd.NaT}
    # columns=... garante as colunas mesmo quando a lista de OS vem vazia
    tabela = pd.DataFrame([{**padrao, "numero_os": 100 + i, **linha} for i, linha in enumerate(linhas)],
                          columns=list(padrao))
    tabela["data_fim"] = pd.to_datetime(tabela["data_fim"])
    return tabela


def test_plano_aparece_no_dia_certo():
    # Última execução 10/01/2025 às 15h, periodicidade 30 dias -> vence 09/02/2025.
    # 09/02 está dentro da semana de 03/02 a 09/02: situação "Vencendo".
    plano = montar_plano([{"id_plano": "PP-001", "periodicidade_dias": 30}])
    os_ = montar_os([{"data_fim": "2025-01-10 15:00"}])
    lista = prev.lista_da_semana(plano, os_, REFERENCIA)

    assert len(lista) == 1
    assert lista.loc[0, "vencimento"] == pd.Timestamp("2025-02-09")
    assert lista.loc[0, "situacao"] == "Vencendo"
    assert np.isnan(lista.loc[0, "dias_atraso"])


def test_atraso_em_dias():
    # Última execução 20/01/2025, periodicidade 7 -> venceu 27/01. Em 03/02: 7 dias de atraso.
    plano = montar_plano([{"id_plano": "PP-001", "periodicidade_dias": 7}])
    os_ = montar_os([{"data_fim": "2025-01-20 09:30"}])
    lista = prev.lista_da_semana(plano, os_, REFERENCIA)

    assert lista.loc[0, "situacao"] == "Atrasada"
    assert lista.loc[0, "dias_atraso"] == 7


def test_ultima_execucao_ignora_cancelada_aberta_e_outro_plano():
    # Só conta a OS 100 (concluída em 15/01). Próximo vencimento: 15/01 + 15 = 30/01 -> 4 dias de atraso.
    plano = montar_plano([{"id_plano": "PP-001", "periodicidade_dias": 15}])
    os_ = montar_os([
        {"data_fim": "2025-01-15 10:00"},                                 # vale
        {"data_fim": "2025-01-01 10:00"},                                 # mais antiga
        {"status": "Cancelada", "data_fim": "2025-01-25 10:00"},           # cancelada
        {"tipo": "Corretiva", "data_fim": "2025-01-28 10:00"},             # não é preventiva
        {"id_plano": "PP-002", "data_fim": "2025-01-29 10:00"},            # outro plano
    ])
    lista = prev.lista_da_semana(plano, os_, REFERENCIA)

    assert lista.loc[0, "ultima_execucao"] == pd.Timestamp("2025-01-15 10:00")
    assert lista.loc[0, "dias_atraso"] == 4


def test_limites_da_semana():
    # Vence no primeiro dia (03/02): Vencendo, não atrasada.
    # Vence no dia seguinte ao fim da semana (10/02): Em dia, fora da lista.
    plano = montar_plano([
        {"id_plano": "PP-001", "periodicidade_dias": 10},   # 24/01 + 10 = 03/02
        {"id_plano": "PP-002", "periodicidade_dias": 17},   # 24/01 + 17 = 10/02
    ])
    os_ = montar_os([
        {"id_plano": "PP-001", "data_fim": "2025-01-24 08:00"},
        {"id_plano": "PP-002", "data_fim": "2025-01-24 08:00"},
    ])
    lista = prev.lista_da_semana(plano, os_, REFERENCIA)

    assert list(lista["id_plano"]) == ["PP-001"]
    assert lista.loc[0, "situacao"] == "Vencendo"


def test_plano_sem_execucao():
    plano = montar_plano([{"id_plano": "PP-009"}])
    lista = prev.lista_da_semana(plano, montar_os([]), REFERENCIA)
    assert lista.loc[0, "situacao"] == "Sem execução registrada"


def test_os_aberta_entra_na_lista_mas_nao_no_csv():
    # PP-001 venceu e já tem a OS 101 programada: aparece na lista, mas não vira OS nova.
    # PP-002 venceu e não tem OS: vira OS programada para o primeiro dia da semana, às 7h.
    plano = montar_plano([
        {"id_plano": "PP-001", "periodicidade_dias": 7},
        {"id_plano": "PP-002", "periodicidade_dias": 7, "tag": "B-102"},
    ])
    os_ = montar_os([
        {"id_plano": "PP-001", "data_fim": "2025-01-20 10:00"},
        {"id_plano": "PP-001", "status": "Programada"},
        {"id_plano": "PP-002", "data_fim": "2025-01-20 10:00"},
    ])
    lista = prev.lista_da_semana(plano, os_, REFERENCIA)
    abrir = prev.os_para_abrir(lista, REFERENCIA)

    assert lista.set_index("id_plano").loc["PP-001", "os_aberta"] == 101
    assert list(abrir["id_plano"]) == ["PP-002"]
    assert abrir.loc[0, "data_programada"] == pd.Timestamp("2025-02-03 07:00")


def test_horas_por_especialidade():
    # Mecânica: 2 h atrasada + 1 h vencendo = 3 h, para 44 h de capacidade -> 6,8%.
    # Elétrica: nada na semana -> 0 h.
    lista = pd.DataFrame({
        "especialidade": ["mecânica", "mecânica"],
        "situacao": ["Atrasada", "Vencendo"],
        "horas_estimadas": [2.0, 1.0],
    })
    capacidade = pd.Series({"elétrica": 44, "mecânica": 44})
    horas = prev.horas_por_especialidade(lista, capacidade).set_index("especialidade")

    assert horas.loc["mecânica", "horas_necessarias"] == 3.0
    assert horas.loc["mecânica", "ocupacao"] == 3 / 44
    assert horas.loc["elétrica", "horas_necessarias"] == 0


def test_vencimento_no_domingo_vai_para_o_sabado():
    # Última execução 10/01, 30 dias -> vence domingo 09/02. A OS é sugerida para sábado 08/02.
    plano = montar_plano([{"id_plano": "PP-001"}])
    lista = prev.lista_da_semana(plano, montar_os([{"data_fim": "2025-01-10 15:00"}]), REFERENCIA)
    abrir = prev.os_para_abrir(lista, REFERENCIA)
    assert abrir.loc[0, "data_programada"] == pd.Timestamp("2025-02-08 07:00")


def test_observacao_na_preventiva_com_os_ainda_no_prazo():
    plano = montar_plano([{"id_plano": "PP-001", "periodicidade_dias": 7},
                          {"id_plano": "PP-002", "periodicidade_dias": 7}])
    os_ = montar_os([{"id_plano": "PP-001", "data_fim": "2025-01-24"},
                     {"id_plano": "PP-002", "data_fim": "2025-01-24"}])
    lista = prev.lista_da_semana(plano, os_, REFERENCIA, planos_no_prazo={"PP-001"}).set_index("id_plano")
    assert "ainda no prazo" in lista.loc["PP-001", "observacao"]
    assert lista.loc["PP-002", "observacao"] == prev.ATRASADA          # regra de 02/01/2027; antes era ""


def test_observacao_na_preventiva_com_os_prometida_para_depois():
    plano = montar_plano([{"id_plano": "PP-001", "periodicidade_dias": 7}])
    os_ = montar_os([{"id_plano": "PP-001", "data_fim": "2025-01-24"}])
    lista = prev.lista_da_semana(plano, os_, REFERENCIA, planos_depois={"PP-001"})
    assert lista.loc[0, "observacao"] == "OS prometida para depois desta semana"


def test_concluida_sem_data_fim_nao_abre_outra_os():
    # Os dois planos venceram. PP-001 tem uma OS mais nova, concluída sem data: pode já estar feita.
    # Em PP-002 a OS sem data é mais antiga que a última execução: não muda nada.
    plano = montar_plano([{"id_plano": "PP-001", "periodicidade_dias": 7},
                          {"id_plano": "PP-002", "periodicidade_dias": 7}])
    os_ = montar_os([
        {"id_plano": "PP-001", "data_fim": "2025-01-20"}, {"id_plano": "PP-001", "data_fim": None},
        {"id_plano": "PP-002", "data_fim": "2025-01-20"}, {"id_plano": "PP-002", "data_fim": None},
    ])
    os_["data_fim"] = pd.to_datetime(os_["data_fim"])
    os_["data_programada"] = pd.to_datetime(["2025-01-20", "2025-01-27", "2025-01-20", "2025-01-06"])
    os_["data_abertura"] = os_["data_programada"]
    lista = prev.lista_da_semana(plano, os_, REFERENCIA)
    assert len(lista) == 2   # os dois continuam na lista
    aviso = lista.set_index("id_plano").loc["PP-001", "observacao"]
    assert aviso.startswith(prev.SEM_DATA_FIM) and ".0" not in aviso
    assert list(prev.os_para_abrir(lista, REFERENCIA)["id_plano"]) == ["PP-002"]
