"""Testes do programador semanal: restrições e casos calculados à mão."""

import pandas as pd
import pytest

from src import programacao as prog

SEGUNDA = pd.Timestamp("2025-02-03 00:00")


def montar_candidatas(linhas):
    """Candidatas prontas, com o valor calculado pelos pesos do módulo."""
    padrao = {"tag": "B-101", "tipo": "Corretiva", "prioridade": 3, "criticidade": "B",
              "especialidade": "mecânica", "status": "Aberta", "idade_dias": 0,
              "horas_estimadas": 1.0, "descricao": "teste", "dia_fixo": float("nan"), "aviso_data": "",
              "executantes": 1}
    tabela = pd.DataFrame([{**padrao, **linha} for linha in linhas])
    # valor, prioridade com idade e horas por técnico, calculados pelo próprio módulo
    return prog.completar_colunas(tabela)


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
        "data_abertura": pd.Timestamp("2025-01-24 00:00"), "data_programada": pd.NaT,
    })
    novas = pd.DataFrame({"tag": ["B-101"], "tipo": ["Preventiva"], "prioridade": [3],
                          "especialidade": ["mecânica"], "descricao": ["prev"], "horas_estimadas": [2.0],
                          "data_programada": [SEGUNDA + pd.Timedelta(hours=7)]})
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})

    candidatas = prog.montar_candidatas(os_, novas, equipamentos, SEGUNDA).set_index("numero_os")

    assert list(candidatas.index) == ["1", "2", "3", "NOVA-1"]
    assert candidatas.loc["1", "valor"] == 4 * 3        # prioridade 2 x criticidade A
    assert candidatas.loc["1", "idade_dias"] == 10      # de 24/01 a 03/02
    assert candidatas.loc["NOVA-1", "valor"] == 2 * 3   # prioridade 3 x criticidade A


def test_dia_prometido_das_os_programadas():
    # Semana começa na segunda 03/02/2025.
    #   1: prometida para quarta 05/02 -> dia 2, sem aviso
    #   2: prometida para 27/01 (já passou) -> segunda (dia 0), com aviso
    #   3: prometida para domingo 09/02 -> sábado (dia 5), com aviso
    #   4: Aberta, sem data -> a ferramenta escolhe (vazio)
    candidatas = pd.DataFrame({
        "status": ["Programada", "Programada", "Programada", "Aberta"],
        "data_programada": pd.to_datetime(["2025-02-05 14:00", "2025-01-27 07:00", "2025-02-09 07:00", None]),
    })
    dia, aviso = prog.dia_prometido(candidatas, SEGUNDA)

    assert list(dia[:3]) == [2, 0, 5]
    assert pd.isna(dia[3])
    assert aviso[0] == "" and aviso[3] == ""
    assert "27/01" in aviso[1] and "segunda" in aviso[1]
    assert "domingo" in aviso[2] and "sábado" in aviso[2]


def test_os_prometida_entra_mesmo_valendo_menos():
    # Técnico de 10 h. F foi prometida (vale 1, 6 h); A está solta e vale 24 (6 h).
    # As duas não cabem juntas. Nas duas versões, a prometida é mantida e A fica de fora.
    candidatas = montar_candidatas([
        {"numero_os": "F", "prioridade": 4, "criticidade": "C", "horas_estimadas": 6, "dia_fixo": 0},
        {"numero_os": "A", "prioridade": 1, "criticidade": "A", "horas_estimadas": 6},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}])

    for programar in (prog.programar_por_regra, prog.programar_otimizado):
        alocadas, nao = programar(candidatas, tecnicos)
        assert list(alocadas["numero_os"]) == ["F"]
        assert list(nao["numero_os"]) == ["A"]


def test_encaixar_adianta_quando_nao_cabe_ate_sabado():
    # Grade de 35,2 h: 6,4 h por dia e 3,2 h no sábado.
    # 5 h prometidas para sábado: 3,2 h no sábado e 1,8 h na sexta.
    livre = prog.grade_vazia(35.2)
    pedacos = prog.encaixar(livre, 5, dia_inicial=5)

    assert [d for d, _ in pedacos] == [4, 5]
    assert [h for _, h in pedacos] == pytest.approx([1.8, 3.2])
    assert prog.encaixar(livre, 100) is None   # não cabe na semana


def test_distribuir_poe_prometida_no_dia_e_avisa_quando_adianta():
    # Técnico de 35,2 h.
    #   P (3 h) prometida para quarta: fica na quarta.
    #   S (5 h) prometida para sábado: 3,2 h no sábado + 1,8 h na sexta -> aviso de adiantada.
    #   L (10 h) solta: ocupa os primeiros horários livres, 6,4 h na segunda e 3,6 h na terça.
    detalhe = pd.DataFrame({
        "id_tecnico": "T01", "numero_os": ["L", "P", "S"], "tag": "B-101",
        "horas_estimadas": [10.0, 3.0, 5.0], "descricao": "x", "dia_fixo": [float("nan"), 2, 5],
    })
    detalhe["horas_por_tecnico"] = detalhe["horas_estimadas"]
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2}])
    por_dia = prog.distribuir_por_dia(detalhe, tecnicos, SEGUNDA)

    obtido = list(zip(por_dia["dia"], por_dia["numero_os"]))
    assert obtido == [("Seg", "L"), ("Ter", "L"), ("Qua", "P"), ("Sex", "S"), ("Sáb", "S")]

    candidatas = montar_candidatas([{"numero_os": n} for n in ["L", "P", "S"]])
    avisos = prog.avisos_de_data(por_dia, candidatas).set_index("numero_os")["detalhe"]
    assert list(avisos.index) == ["S"]
    assert avisos["S"].startswith("adiantada para 07/02")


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
    assert any("precisa de 1" in p for p in problemas)                 # OS 4 com dois técnicos
    assert any(p.startswith("Técnico T01") for p in problemas)         # 8 + 8 + 1 > 10


def test_distribuir_por_dia():
    # Capacidade 35,2 h: 6,4 h de segunda a sexta e 3,2 h no sábado.
    # OS 1 (10 h): 6,4 h na segunda e 3,6 h na terça.
    # OS 2 (3 h): 2,8 h na terça (completa o dia) e 0,2 h na quarta.
    detalhe = pd.DataFrame({
        "id_tecnico": ["T01", "T01"], "numero_os": ["1", "2"], "tag": "B-101",
        "horas_estimadas": [10.0, 3.0], "descricao": "x", "dia_fixo": float("nan"),
    })
    detalhe["horas_por_tecnico"] = detalhe["horas_estimadas"]
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2}])
    por_dia = prog.distribuir_por_dia(detalhe, tecnicos, SEGUNDA)

    esperado = [("Seg", "1", 6.4), ("Ter", "1", 3.6), ("Ter", "2", 2.8), ("Qua", "2", 0.2)]
    obtido = list(zip(por_dia["dia"], por_dia["numero_os"], por_dia["horas"]))
    assert [(d, n) for d, n, _ in obtido] == [(d, n) for d, n, _ in esperado]
    assert [h for _, _, h in obtido] == pytest.approx([h for _, _, h in esperado])
    assert por_dia["data"].iloc[-1] == pd.Timestamp("2025-02-05")


# ---------------------------------------------------------------------------
# Dupla e envelhecimento (decisões de 2026-12-20)
# ---------------------------------------------------------------------------

def test_prioridade_sobe_com_a_idade():
    # A cada 28 dias na fila, sobe 1 nível, até P2. P1 e P2 não mudam.
    assert prog.prioridade_com_idade(4, 27) == 4
    assert prog.prioridade_com_idade(4, 28) == 3
    assert prog.prioridade_com_idade(4, 56) == 2
    assert prog.prioridade_com_idade(4, 277) == 2      # nunca vira emergência
    assert prog.prioridade_com_idade(3, 30) == 2
    assert prog.prioridade_com_idade(1, 300) == 1


def test_os_antiga_ganha_da_nova_de_mesma_prioridade():
    # Técnico de 10 h, duas OS P4 de 8 h. A de 60 dias vale como P2 (4 x 2 = 8); a nova vale 1 x 2 = 2.
    candidatas = montar_candidatas([
        {"numero_os": "NOVA", "prioridade": 4, "idade_dias": 1, "horas_estimadas": 8},
        {"numero_os": "VELHA", "prioridade": 4, "idade_dias": 60, "horas_estimadas": 8},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}])
    for programar in (prog.programar_por_regra, prog.programar_otimizado):
        alocadas, _ = programar(candidatas, tecnicos)
        assert list(alocadas["numero_os"]) == ["VELHA"]


def test_dupla_vai_para_dois_tecnicos_com_metade_das_horas():
    # Melhoria de 16 HH feita por 2 técnicos: 8 h para cada um. Com 1 técnico só (16 h > 10 h)
    # ela ficaria fora como "dividir em etapas"; em dupla, cabe.
    candidatas = montar_candidatas([{"numero_os": "D", "horas_estimadas": 16, "executantes": 2}])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}, {"id_tecnico": "T02"}])
    for programar in (prog.programar_por_regra, prog.programar_otimizado):
        alocadas, nao = programar(candidatas, tecnicos)
        assert sorted(alocadas["id_tecnico"]) == ["T01", "T02"]
        assert nao.empty
        assert prog.verificar_restricoes(alocadas, candidatas, tecnicos) == []


def test_dupla_sem_segundo_tecnico_fica_fora_com_motivo():
    candidatas = montar_candidatas([{"numero_os": "D", "horas_estimadas": 4, "executantes": 2}])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}])
    for programar in (prog.programar_por_regra, prog.programar_otimizado):
        alocadas, nao = programar(candidatas, tecnicos)
        assert alocadas.empty
        assert nao.loc[0, "motivo"] == "precisa de 2 técnicos e a especialidade só tem 1"


def test_dupla_trabalha_nos_mesmos_dias():
    # T01 tem a OS A prometida para segunda (6,4 h: o dia inteiro). A dupla D (8 HH = 4 h para
    # cada um) não pode começar na segunda: o horário comum começa na terça, 4 h para os dois.
    detalhe = pd.DataFrame({
        "id_tecnico": ["T01", "T01", "T02"], "numero_os": ["A", "D", "D"], "tag": "B-101",
        "horas_estimadas": [6.4, 8.0, 8.0], "horas_por_tecnico": [6.4, 4.0, 4.0],
        "descricao": "x", "dia_fixo": [0, float("nan"), float("nan")],
    })
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2},
                                {"id_tecnico": "T02", "capacidade_h": 35.2}])
    por_dia = prog.distribuir_por_dia(detalhe, tecnicos, SEGUNDA)
    dupla = por_dia[por_dia["numero_os"] == "D"]
    assert list(zip(dupla["id_tecnico"], dupla["dia"], dupla["horas"])) == [("T01", "Ter", 4.0), ("T02", "Ter", 4.0)]


# ---------------------------------------------------------------------------
# Dado faltando não pode sumir nem travar (Etapa 1 das correções)
# ---------------------------------------------------------------------------

def os_abertas(linhas):
    """OS como saem da limpeza, para passar pelo montar_candidatas."""
    padrao = {"tag": "B-101", "tipo": "Corretiva", "prioridade": 3, "especialidade": "mecânica",
              "status": "Aberta", "descricao": "x", "horas_estimadas": 2.0,
              "data_abertura": pd.Timestamp("2025-01-24"), "data_programada": pd.NaT}
    return pd.DataFrame([{**padrao, **linha} for linha in linhas])


def programar_tudo(os_, programar):
    """Do montar_candidatas até a distribuição por dia e a lista de decisões."""
    novas = pd.DataFrame(columns=["tag", "tipo", "prioridade", "especialidade", "descricao",
                                  "horas_estimadas", "data_programada"]).astype({"data_programada": "datetime64[ns]"})
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2}])
    candidatas = prog.montar_candidatas(os_, novas, equipamentos, SEGUNDA)
    alocadas, nao = programar(candidatas, tecnicos)
    assert prog.verificar_restricoes(alocadas, candidatas, tecnicos) == []
    por_dia = prog.distribuir_por_dia(prog.detalhar(alocadas, candidatas, tecnicos), tecnicos, SEGUNDA)
    # toda OS alocada precisa aparecer em algum dia
    assert set(por_dia["numero_os"]) == set(alocadas["numero_os"])
    decisoes = prog.para_decidir(candidatas, nao, prog.avisos_de_data(por_dia, candidatas))
    return candidatas, alocadas, decisoes


VERSOES = [prog.programar_por_regra, prog.programar_otimizado]


@pytest.mark.parametrize("programar", VERSOES)
@pytest.mark.parametrize("status", ["Aberta", "Programada"])
@pytest.mark.parametrize("horas", [float("nan"), 0.0])
def test_os_sem_horas_vai_para_decidir(programar, status, horas):
    # A Programada ainda tem data já passada: não pode dizer que foi "colocada na segunda"
    os_ = os_abertas([{"numero_os": 1, "status": status, "horas_estimadas": horas,
                       "data_programada": pd.Timestamp("2025-01-27")}])
    _, alocadas, decisoes = programar_tudo(os_, programar)

    assert alocadas.empty
    assert list(decisoes["assunto"]) == ["Estimar horas da OS"]
    assert decisoes.loc[0, "detalhe"] == "sem horas estimadas"


@pytest.mark.parametrize("programar", VERSOES)
def test_tag_fora_do_cadastro_e_programada_com_aviso(programar):
    candidatas, alocadas, decisoes = programar_tudo(os_abertas([{"numero_os": 1, "tag": "XX-9"}]), programar)

    assert candidatas.loc[0, "criticidade"] == "B"
    assert list(alocadas["numero_os"]) == ["1"]
    assert list(decisoes["assunto"]) == ["Conferir TAG no cadastro"]


@pytest.mark.parametrize("programar", VERSOES)
def test_numero_repetido_programa_as_duas_linhas(programar):
    os_ = os_abertas([{"numero_os": 15064, "horas_estimadas": 2.0},
                      {"numero_os": 15064, "horas_estimadas": 3.0},
                      {"numero_os": 15065}])
    candidatas, alocadas, _ = programar_tudo(os_, programar)

    assert list(candidatas["numero_os"]) == ["15064/1", "15064/2", "15065"]
    assert sorted(alocadas["numero_os"]) == ["15064/1", "15064/2", "15065"]


def test_verificacao_recusa_os_sem_horas():
    candidatas = montar_candidatas([{"numero_os": "1", "horas_estimadas": float("nan")}])
    alocadas = pd.DataFrame({"numero_os": ["1"], "id_tecnico": ["T01"]})
    problemas = prog.verificar_restricoes(alocadas, candidatas, montar_tecnicos([{"id_tecnico": "T01"}]))
    assert problemas == ["OS 1: programada sem horas estimadas"]


# ---------------------------------------------------------------------------
# Emergência primeiro e dupla no mesmo turno (Etapa 3 das correções)
# ---------------------------------------------------------------------------

def test_emergencia_vale_mais_que_muitas_os_pequenas():
    # Técnico de 35,2 h, tudo criticidade A.
    #   P1 de 30 h vale 8 x 3 = 24. Cinco P3 de 7 h valem 5 x (2 x 3) = 30, e não cabem junto com ela.
    #   Somando valor, ganhariam as P3. Por níveis, entra só a P1 (sobram 5,2 h).
    candidatas = montar_candidatas(
        [{"numero_os": "E", "prioridade": 1, "criticidade": "A", "horas_estimadas": 30}]
        + [{"numero_os": str(i), "prioridade": 3, "criticidade": "A", "horas_estimadas": 7} for i in range(5)])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2}])
    alocadas, _ = prog.programar_otimizado(candidatas, tecnicos)
    assert list(alocadas["numero_os"]) == ["E"]


def test_p4_antiga_nao_tira_a_p1():
    # P4 de 60 dias em equipamento A vale como P2: 4 x 3 = 12. P1 em equipamento C vale 8 x 1 = 8.
    # Só cabe uma: entra a P1, porque o nível usa a prioridade ORIGINAL.
    candidatas = montar_candidatas([
        {"numero_os": "VELHA", "prioridade": 4, "criticidade": "A", "idade_dias": 60, "horas_estimadas": 8},
        {"numero_os": "E", "prioridade": 1, "criticidade": "C", "horas_estimadas": 8},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01"}])
    for programar in VERSOES:
        alocadas, _ = programar(candidatas, tecnicos)
        assert list(alocadas["numero_os"]) == ["E"]


@pytest.mark.parametrize("programar", VERSOES)
@pytest.mark.parametrize("dia_fixo", [float("nan"), 0])
def test_dupla_prefere_o_mesmo_turno(programar, dia_fixo):
    # T02 é o mais livre (30 h), mas está sozinho no 2º turno. A dupla vai para T01 e T03.
    candidatas = montar_candidatas([{"numero_os": "D", "horas_estimadas": 8, "executantes": 2,
                                     "dia_fixo": dia_fixo}])
    tecnicos = montar_tecnicos([
        {"id_tecnico": "T01", "turno": 1, "capacidade_h": 35.2},
        {"id_tecnico": "T02", "turno": 2, "capacidade_h": 70.0},
        {"id_tecnico": "T03", "turno": 1, "capacidade_h": 35.2},
    ])
    alocadas, _ = programar(candidatas, tecnicos)
    assert sorted(alocadas["id_tecnico"]) == ["T01", "T03"]


@pytest.mark.parametrize("programar", VERSOES)
def test_um_tecnico_por_turno_programa_a_dupla_e_avisa(programar):
    candidatas = montar_candidatas([{"numero_os": "D", "horas_estimadas": 4, "executantes": 2}])
    tecnicos = montar_tecnicos([{"id_tecnico": "T08", "turno": 1}, {"id_tecnico": "T09", "turno": 2}])
    alocadas, nao = programar(candidatas, tecnicos)
    assert sorted(alocadas["id_tecnico"]) == ["T08", "T09"]

    por_dia = prog.distribuir_por_dia(prog.detalhar(alocadas, candidatas, tecnicos), tecnicos, SEGUNDA)
    avisos = prog.avisos_de_data(por_dia, candidatas, tecnicos)
    decisoes = prog.para_decidir(candidatas, nao, avisos)
    assert list(decisoes["assunto"]) == ["Dupla em turnos diferentes"]
    assert "T09 no 2º turno" in decisoes.loc[0, "detalhe"]


# ---------------------------------------------------------------------------
# Revisão da parada 1
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("programar", VERSOES)
def test_emergencia_comeca_na_segunda_antes_das_duplas(programar):
    # Uma P1 de 6 h e quatro duplas P3 (6 h para cada técnico), 2 técnicos de 35,2 h: cabe tudo.
    # A P1 ocupa a segunda (6,4 h livres); antes, as duplas passavam na frente e ela caía na quinta.
    candidatas = montar_candidatas(
        [{"numero_os": "E", "prioridade": 1, "horas_estimadas": 6}]
        + [{"numero_os": f"D{i}", "horas_estimadas": 12, "executantes": 2} for i in range(4)])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2},
                                {"id_tecnico": "T02", "capacidade_h": 35.2}])
    alocadas, nao = programar(candidatas, tecnicos)
    assert nao.empty
    por_dia = prog.distribuir_por_dia(prog.detalhar(alocadas, candidatas, tecnicos), tecnicos, SEGUNDA)
    assert list(por_dia.loc[por_dia["numero_os"] == "E", "dia"]) == ["Seg"]


@pytest.mark.parametrize("programar", VERSOES)
def test_colega_de_ferias_nao_impede_a_dupla(programar):
    # T03 é do turno do T01, mas está com 0 h na semana. A dupla sai com T01 e T02, com aviso.
    candidatas = montar_candidatas([{"numero_os": "D", "horas_estimadas": 8, "executantes": 2}])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "turno": 1}, {"id_tecnico": "T02", "turno": 2},
                                {"id_tecnico": "T03", "turno": 1, "capacidade_h": 0.0}])
    alocadas, _ = programar(candidatas, tecnicos)
    assert sorted(alocadas["id_tecnico"]) == ["T01", "T02"]
    assert prog.verificar_restricoes(alocadas, candidatas, tecnicos, exigir_mesmo_turno=True) == []


def test_dupla_sem_horas_no_turno_tem_motivo_proprio():
    # T01 e T02 (turno 1) têm 10 h. A dupla P2 usa 8 h de cada um; a P3 precisa de 4 h de cada um
    # e não cabe com eles. T03 está livre, mas é do turno 2: a otimização não mistura.
    candidatas = montar_candidatas([
        {"numero_os": "A", "prioridade": 2, "horas_estimadas": 16, "executantes": 2},
        {"numero_os": "B", "prioridade": 3, "horas_estimadas": 8, "executantes": 2},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "turno": 1}, {"id_tecnico": "T02", "turno": 1},
                                {"id_tecnico": "T03", "turno": 2}])
    alocadas, nao = prog.programar_otimizado(candidatas, tecnicos)
    assert set(alocadas["numero_os"]) == {"A"}
    assert nao.loc[0, "motivo"] == prog.SEM_DUPLA_NO_TURNO


def test_verificacao_acusa_dupla_mista_evitavel():
    # T01 e T02 são do mesmo turno: juntar T01 com T03 era evitável.
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "turno": 1}, {"id_tecnico": "T02", "turno": 1},
                                {"id_tecnico": "T03", "turno": 2}])
    alocadas = pd.DataFrame({"numero_os": ["D", "D"], "id_tecnico": ["T01", "T03"]})
    solta = montar_candidatas([{"numero_os": "D", "executantes": 2}])
    problemas = prog.verificar_restricoes(alocadas, solta, tecnicos, exigir_mesmo_turno=True)
    assert problemas == ["OS D: dupla em turnos diferentes, e um turno só daria conta"]

    # Na OS prometida a mista é a última opção permitida: gera aviso, não violação
    prometida = montar_candidatas([{"numero_os": "D", "executantes": 2, "dia_fixo": 0}])
    assert prog.verificar_restricoes(alocadas, prometida, tecnicos, exigir_mesmo_turno=True) == []


@pytest.mark.parametrize("programar", VERSOES)
def test_prometida_individual_tenta_o_outro_tecnico(programar):
    # Capacidade 35,2 h (sábado: 3,2 h). Prometidas:
    #   F1: 29 h na segunda -> T01 fica com 6,2 h na semana, 3,2 h delas no sábado.
    #   F2: 1 h no sábado -> os dois empatam no sábado e fica com o T01, primeiro da lista (sobram 5,2 h).
    #   F3: 1,5 h no sábado -> T02 (3,2 h livres no dia); sobram 1,7 h no sábado e 33,7 h na semana.
    #   F4: 12 h no sábado -> o mais livre no dia é o T01 (2,2 h), mas ele só tem 5,2 h na semana.
    #       Tem de ir para o T02.
    candidatas = montar_candidatas([
        {"numero_os": "F1", "horas_estimadas": 29, "dia_fixo": 0},
        {"numero_os": "F2", "horas_estimadas": 1, "dia_fixo": 5, "prioridade": 2},
        {"numero_os": "F3", "horas_estimadas": 1.5, "dia_fixo": 5},
        {"numero_os": "F4", "horas_estimadas": 12, "dia_fixo": 5, "prioridade": 4},
    ])
    tecnicos = montar_tecnicos([{"id_tecnico": "T01", "capacidade_h": 35.2},
                                {"id_tecnico": "T02", "capacidade_h": 35.2}])
    alocadas, nao = programar(candidatas, tecnicos)
    assert nao.empty
    assert dict(zip(alocadas["numero_os"], alocadas["id_tecnico"])) == {
        "F1": "T01", "F2": "T01", "F3": "T02", "F4": "T02"}


@pytest.mark.parametrize("programar", VERSOES)
def test_urgente_grande_demais_aparece_como_urgente(programar):
    # P1 de 40 h não cabe na semana de ninguém: é urgente, e o motivo continua no detalhe.
    # A P3 de 40 h continua em "Dividir em etapas".
    _, _, decisoes = programar_tudo(os_abertas([
        {"numero_os": 1, "prioridade": 1, "horas_estimadas": 40.0},
        {"numero_os": 2, "prioridade": 3, "horas_estimadas": 40.0},
    ]), programar)
    assert list(decisoes["assunto"]) == ["Urgente fora da semana", "Dividir em etapas"]
    assert decisoes.loc[0, "detalhe"] == prog.DIVIDIR


def test_numero_repetido_e_explicado_no_para_decidir():
    os_ = os_abertas([{"numero_os": 15064}, {"numero_os": 15064}, {"numero_os": 15065}])
    _, _, decisoes = programar_tudo(os_, prog.programar_otimizado)
    assert list(decisoes["numero_os"]) == ["15064/1", "15064/2"]
    assert set(decisoes["assunto"]) == {"Número de OS repetido"}


def test_parada_esquecida_aberta_aparece_no_para_decidir():
    # OS 1 está 'Aguardando peça' (não é candidata) e a bomba falhou de novo na OS 2.
    os_ = os_abertas([
        {"numero_os": 1, "status": "Aguardando peça", "parada_equipamento": "S", "tempo_parado_h": float("nan")},
        {"numero_os": 2, "status": "Concluída", "parada_equipamento": "S", "tempo_parado_h": 2.0,
         "data_abertura": pd.Timestamp("2025-01-28")},
        {"numero_os": 3, "parada_equipamento": "N", "tempo_parado_h": 0.0},
    ])
    candidatas, _, _ = programar_tudo(os_, prog.programar_otimizado)
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})
    paradas = prog.paradas_para_conferir(os_, equipamentos, SEGUNDA)

    vazio = pd.DataFrame(columns=["numero_os", "motivo"])
    sem_avisos = pd.DataFrame(columns=["assunto", "numero_os", "detalhe"])
    decisoes = prog.para_decidir(candidatas, vazio, sem_avisos, paradas)
    assert list(decisoes["assunto"]) == ["Parada aberta com falha nova"]
    assert decisoes.loc[0, "numero_os"] == "1" and decisoes.loc[0, "criticidade"] == "A"


# ---------------------------------------------------------------------------
# Semana programada (Etapa 5 das correções)
# ---------------------------------------------------------------------------

def test_prometida_ainda_no_prazo_fica_fora():
    # Exportação na sexta 31/01; programando a semana de 03/02.
    #   1: prometida sexta 31/01 e 2: sábado 01/02 -> ainda no prazo, fora.
    #   3: prometida quinta 30/01 -> já passou: entra na segunda, com aviso.
    #   4: prometida para 04/02 -> entra normalmente. 5: Aberta com data no sábado -> entra.
    os_ = os_abertas([
        {"numero_os": 1, "status": "Programada", "data_programada": pd.Timestamp("2025-01-31 07:00")},
        {"numero_os": 2, "status": "Programada", "data_programada": pd.Timestamp("2025-02-01 07:00")},
        {"numero_os": 3, "status": "Programada", "data_programada": pd.Timestamp("2025-01-30 07:00")},
        {"numero_os": 4, "status": "Programada", "data_programada": pd.Timestamp("2025-02-04 07:00")},
        {"numero_os": 5, "data_programada": pd.Timestamp("2025-02-01 07:00")},
    ])
    novas = pd.DataFrame(columns=["tag", "tipo", "prioridade", "especialidade", "descricao",
                                  "horas_estimadas", "data_programada"]).astype({"data_programada": "datetime64[ns]"})
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})
    candidatas = prog.montar_candidatas(os_, novas, equipamentos, SEGUNDA, pd.Timestamp("2025-01-31 15:00"))

    assert list(candidatas["numero_os"]) == ["3", "4", "5"]
    assert "já passou" in candidatas.set_index("numero_os").loc["3", "aviso_data"]


# ---------------------------------------------------------------------------
# Revisão da parada 2
# ---------------------------------------------------------------------------

def test_prometida_para_outra_semana_nao_e_puxada():
    # Semana de 03/02 a 09/02. 1: domingo 09/02 -> entra (vai para sábado).
    # 2: segunda 10/02 e 3: 20/03 -> ficam fora, com a data mantida. 4: Aberta com data em março -> entra.
    os_ = os_abertas([
        {"numero_os": 1, "status": "Programada", "data_programada": pd.Timestamp("2025-02-09 07:00")},
        {"numero_os": 2, "status": "Programada", "data_programada": pd.Timestamp("2025-02-10 00:00")},
        {"numero_os": 3, "status": "Programada", "data_programada": pd.Timestamp("2025-03-20 07:00")},
        {"numero_os": 4, "data_programada": pd.Timestamp("2025-03-20 07:00")},
    ])
    candidatas, alocadas, _ = programar_tudo(os_, prog.programar_otimizado)
    assert list(candidatas["numero_os"]) == ["1", "4"]
    assert set(alocadas["numero_os"]) == {"1", "4"}


def test_pesos_com_casa_decimal(monkeypatch):
    # P1 em equipamento A vale 2,5 x 3 = 7,5. Arredondar para 8 deixava o nível seguinte sem solução.
    monkeypatch.setitem(prog.PESO_PRIORIDADE, 1, 2.5)
    candidatas = montar_candidatas([{"numero_os": "E", "prioridade": 1, "criticidade": "A", "horas_estimadas": 2},
                                    {"numero_os": "B", "prioridade": 3, "criticidade": "A", "horas_estimadas": 2}])
    alocadas, _ = prog.programar_otimizado(candidatas, montar_tecnicos([{"id_tecnico": "T01"}]))
    assert set(alocadas["numero_os"]) == {"E", "B"}


@pytest.mark.parametrize("executantes, esperado", [([2, None, 0], [False, True, True]), (None, [True, True, True])])
def test_sem_executantes_conta_como_um_e_e_marcada(executantes, esperado):
    # Coluna com vazio e zero, e depois sem a coluna
    os_ = os_abertas([{"numero_os": n} for n in (1, 2, 3)])
    if executantes is not None:
        os_["executantes"] = executantes
    novas = pd.DataFrame(columns=["tag", "tipo", "prioridade", "especialidade", "descricao",
                                  "horas_estimadas", "data_programada"]).astype({"data_programada": "datetime64[ns]"})
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})
    candidatas = prog.montar_candidatas(os_, novas, equipamentos, SEGUNDA)
    assert list(candidatas["sem_executantes"]) == esperado
    assert list(candidatas["executantes"]) == [1 if vazio else 2 for vazio in esperado]
