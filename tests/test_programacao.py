"""Testes do programador semanal: restrições e casos calculados à mão."""

import pandas as pd
import pytest

from src import programacao as prog

SEGUNDA = pd.Timestamp("2025-02-03 00:00")


def montar_candidatas(linhas):
    """Candidatas prontas, com o valor calculado pelos pesos do módulo."""
    padrao = {"tag": "B-101", "tipo": "Corretiva", "prioridade": 3, "criticidade": "B",
              "especialidade": "mecânica", "status": "Aberta", "idade_dias": 0,
              "horas_estimadas": 1.0, "descricao": "teste"}
    tabela = pd.DataFrame([{**padrao, **linha} for linha in linhas])
    tabela["valor"] = (tabela["prioridade"].map(prog.PESO_PRIORIDADE)
                       * tabela["criticidade"].map(prog.PESO_CRITICIDADE))
    return tabela


def montar_tecnicos(linhas):
    padrao = {"nome": "Fulano", "especialidade": "mecânica", "capacidade_h": 10.0}
    return pd.DataFrame([{**padrao, **linha} for linha in linhas])


def test_candidatas_excluem_aguardando_peca_e_incluem_novas():
    # Entram: Aberta, Programada, Em execução e a preventiva nova.
    # Ficam de fora: Aguardando peça, Concluída e Cancelada.
    os_ = pd.DataFrame({
        "numero_os": [1, 2, 3, 4, 5, 6],
        "status": ["Aberta", "Programada", "Em execução", "Aguardando peça", "Concluída", "Cancelada"],
        "tag": "B-101", "tipo": "Corretiva", "prioridade": 2, "especialidade": "mecânica",
        "descricao": "x", "horas_estimadas": 1.0,
        "data_abertura": pd.Timestamp("2025-01-24 00:00"),
    })
    novas = pd.DataFrame({"tag": ["B-101"], "tipo": ["Preventiva"], "prioridade": [3],
                          "especialidade": ["mecânica"], "descricao": ["prev"], "horas_estimadas": [2.0]})
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})

    candidatas = prog.montar_candidatas(os_, novas, equipamentos, SEGUNDA).set_index("numero_os")

    assert list(candidatas.index) == ["1", "2", "3", "NOVA-1"]
    assert candidatas.loc["1", "valor"] == 4 * 3        # prioridade 2 x criticidade A
    assert candidatas.loc["1", "idade_dias"] == 10      # de 24/01 a 03/02
    assert candidatas.loc["NOVA-1", "valor"] == 2 * 3   # prioridade 3 x criticidade A


def test_regra_atende_primeiro_a_prioridade():
    # Só cabe uma OS de 8 h no técnico de 10 h. A prioridade 1 ganha, mesmo sendo a mais nova.
    candidatas = montar_candidatas([
        {"numero_os": "A", "prioridade": 3, "idade_dias": 60, "horas_estimadas": 8},
        {"numero_os": "B", "prioridade": 1, "idade_dias": 0, "horas_estimadas": 8},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}])
    alocadas, nao = prog.programar_por_regra(candidatas, tecnicos)

    assert list(alocadas["numero_os"]) == ["B"]
    assert nao.set_index("numero_os").loc["A", "motivo"] == "sem horas livres na especialidade"


def test_regra_escolhe_o_tecnico_mais_livre():
    # OS 1 (6 h) vai para T01 (empate, o primeiro). Depois T01 tem 4 h e T02 tem 10 h:
    # a OS 2 vai para T02.
    candidatas = montar_candidatas([
        {"numero_os": "1", "horas_estimadas": 6},
        {"numero_os": "2", "horas_estimadas": 3},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}, {"id_tecnico": "T02"}])
    alocadas, _ = prog.programar_por_regra(candidatas, tecnicos)

    assert dict(zip(alocadas["numero_os"], alocadas["id_tecnico"])) == {"1": "T01", "2": "T02"}


def test_especialidade_errada_e_os_grande_nao_sao_programadas():
    candidatas = montar_candidatas([
        {"numero_os": "E", "especialidade": "elétrica"},   # não há eletricista
        {"numero_os": "G", "horas_estimadas": 12},          # maior que 10 h
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}])

    for programar in (prog.programar_por_regra, prog.programar_otimizado):
        alocadas, nao = programar(candidatas, tecnicos)
        motivos = nao.set_index("numero_os")["motivo"]
        assert alocadas.empty
        assert motivos["E"] == "nenhum técnico da especialidade"
        assert motivos["G"] == "maior que a semana de um técnico: dividir em etapas"


def test_otimizacao_ganha_da_regra_quando_a_regra_trava():
    # Técnico com 10 h. Todas prioridade 2.
    #   A: criticidade A, 10 h, valor 4 x 3 = 12
    #   B e C: criticidade B, 5 h cada, valor 4 x 2 = 8 cada
    # Regra: A vem primeiro (criticidade A) e ocupa as 10 h -> valor 12.
    # Otimização: B + C cabem juntas -> valor 16.
    candidatas = montar_candidatas([
        {"numero_os": "A", "prioridade": 2, "criticidade": "A", "horas_estimadas": 10},
        {"numero_os": "B", "prioridade": 2, "criticidade": "B", "horas_estimadas": 5},
        {"numero_os": "C", "prioridade": 2, "criticidade": "B", "horas_estimadas": 5},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}])

    regra, _ = prog.programar_por_regra(candidatas, tecnicos)
    otimo, _ = prog.programar_otimizado(candidatas, tecnicos)
    valor = dict(zip(candidatas["numero_os"], candidatas["valor"]))

    assert sorted(regra["numero_os"]) == ["A"]
    assert sum(valor[n] for n in regra["numero_os"]) == 12
    assert sorted(otimo["numero_os"]) == ["B", "C"]
    assert sum(valor[n] for n in otimo["numero_os"]) == 16


def test_nenhuma_versao_viola_as_restricoes():
    candidatas = montar_candidatas([
        {"numero_os": str(i), "especialidade": esp, "horas_estimadas": h, "prioridade": p}
        for i, (esp, h, p) in enumerate([
            ("mecânica", 4, 1), ("mecânica", 7, 2), ("mecânica", 3, 3), ("mecânica", 6, 4),
            ("elétrica", 5, 2), ("elétrica", 8, 3), ("elétrica", 2, 1),
        ])
    ])
    tecnicos = montar_tecnicos([
        {"id_tecnico": "T01"}, {"id_tecnico": "T02"},
        {"id_tecnico": "T03", "especialidade": "elétrica"},
    ])
    for programar in (prog.programar_por_regra, prog.programar_otimizado):
        alocadas, _ = programar(candidatas, tecnicos)
        assert prog.verificar_restricoes(alocadas, candidatas, tecnicos) == []


def test_verificacao_encontra_violacoes():
    candidatas = montar_candidatas([
        {"numero_os": "1", "horas_estimadas": 8},
        {"numero_os": "2", "horas_estimadas": 8},
        {"numero_os": "3", "especialidade": "elétrica"},
        {"numero_os": "4", "status": "Aguardando peça"},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}, {"id_tecnico": "T02"}])
    alocadas = pd.DataFrame({
        "numero_os": ["1", "2", "3", "4", "4"],
        "id_tecnico": ["T01", "T01", "T02", "T02", "T01"],
    })
    problemas = prog.verificar_restricoes(alocadas, candidatas, tecnicos)

    assert any("especialidade elétrica" in p for p in problemas)       # OS 3
    assert any("aguardando peça" in p for p in problemas)              # OS 4
    assert any("mais de um técnico" in p for p in problemas)           # OS 4 duas vezes
    assert any(p.startswith("Técnico T01") for p in problemas)         # 8 + 8 + 1 > 10


def test_distribuir_por_dia():
    # Capacidade 35,2 h: 6,4 h de segunda a sexta e 3,2 h no sábado.
    # OS 1 (10 h): 6,4 h na segunda e 3,6 h na terça.
    # OS 2 (3 h): 2,8 h na terça (completa o dia) e 0,2 h na quarta.
    detalhe = pd.DataFrame({
        "id_tecnico": ["T01", "T01"], "numero_os": ["1", "2"], "tag": "B-101",
        "horas_estimadas": [10.0, 3.0], "descricao": "x",
    })
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2}])
    por_dia = prog.distribuir_por_dia(detalhe, tecnicos, SEGUNDA)

    esperado = [("Seg", "1", 6.4), ("Ter", "1", 3.6), ("Ter", "2", 2.8), ("Qua", "2", 0.2)]
    obtido = list(zip(por_dia["dia"], por_dia["numero_os"], por_dia["horas"]))
    assert [(d, n) for d, n, _ in obtido] == [(d, n) for d, n, _ in esperado]
    assert [h for _, _, h in obtido] == pytest.approx([h for _, _, h in esperado])
    assert por_dia["data"].iloc[-1] == pd.Timestamp("2025-02-05")
