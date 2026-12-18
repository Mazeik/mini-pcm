"""Testes das regras de limpeza mais importantes."""

import numpy as np
import pandas as pd

from src import limpeza


def test_padronizar_tags():
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3, 4, 5, 6],
        "tag": ["B101", "b-101 ", " B-101", "b101", "TQ-101", "XX-9"],
    })
    log = []
    resultado = limpeza.padronizar_tags(tabela, ["B-101", "TQ-101"], log)

    assert list(resultado["tag"]) == ["B-101", "B-101", "B-101", "B-101", "TQ-101", "XX-9"]
    assert list(resultado["tag_corrigida"]) == [True, True, True, True, False, False]
    assert list(resultado["tag_desconhecida"]) == [False, False, False, False, False, True]
    assert log[0]["linhas_afetadas"] == 4


def test_remover_duplicadas_mantem_a_primeira():
    tabela = pd.DataFrame({"numero_os": [1, 2, 2, 3], "tag": ["B-101", "B-102", "B-102", "B-103"]})
    resultado, removidas = limpeza.remover_duplicadas(tabela, [])
    assert list(resultado["numero_os"]) == [1, 2, 3]
    assert len(removidas) == 1


def test_corrigir_datas_invertidas():
    tabela = pd.DataFrame({
        "numero_os": [1, 2],
        "data_inicio": pd.to_datetime(["2025-01-06 10:00", "2025-01-06 08:00"]),
        "data_fim": pd.to_datetime(["2025-01-06 08:00", "2025-01-06 09:00"]),
    })
    resultado = limpeza.corrigir_datas_invertidas(tabela, [])
    assert resultado.loc[0, "data_inicio"] == pd.Timestamp("2025-01-06 08:00")
    assert resultado.loc[0, "data_fim"] == pd.Timestamp("2025-01-06 10:00")
    assert list(resultado["datas_invertidas"]) == [True, False]


def test_marcar_horas_absurdas():
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3],
        "horas_estimadas": [2.0, 2.0, 2.0],
        "horas_reais": [2.5, 200.0, np.nan],
    })
    resultado = limpeza.marcar_horas_absurdas(tabela, [])
    assert list(resultado["horas_absurdas"]) == [False, True, False]


def test_marcar_descricoes_inuteis():
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3, 4],
        "descricao": ["Feito.", "MANUTENÇÃO", "bomba B-101 vazando no selo, trocado selo", "ok"],
    })
    resultado = limpeza.marcar_descricoes_inuteis(tabela, [])
    assert list(resultado["descricao_inutil"]) == [True, True, False, True]
