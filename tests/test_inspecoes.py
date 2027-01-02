"""Inspeções legais (NRs), passo 3, 30/12/2026: um bloco por critério de aceite aprovado pelo John.

Semana dos testes: segunda 03/02/2025 a domingo 09/02/2025, com a exportação na própria segunda.
"""

import re

import numpy as np
import pandas as pd
import pytest

from src import inspecoes, limpeza, preventivas
from src import programacao as prog
from tests.test_dados_ruins import rodar as rodar_rotina, texto_da_aba  # noqa: F401  (rodar_rotina é uma fixture)
from tests.test_escala import (DIA_NAO_DIA_SIM, DIA_SIM_DIA_NAO, SEGUNDA, VERSOES, dia, montar_candidatas,
                               montar_tecnicos, pela_escala, programar)

LEGAL = {"tipo": "Preventiva", "inspecao_legal": True, "legal_da_semana": True, "id_plano": "PP-001"}
EQUIPAMENTOS = pd.DataFrame({"tag": ["CA-301", "B-101"], "criticidade": ["A", "B"]})


def montar_plano(*linhas):
    padrao = {"tag": "CA-301", "tarefa": "Inspeção", "especialidade": "mecânica", "periodicidade_dias": 30,
              "horas_estimadas": 2.0, "inspecao_legal": "S"}
    return pd.DataFrame([{**padrao, "id_plano": f"PP-{i:03d}", **linha} for i, linha in enumerate(linhas, start=1)])


def montar_os(*linhas):
    padrao = {"tag": "CA-301", "tipo": "Preventiva", "status": "Concluída", "id_plano": "PP-001", "prioridade": 3,
              "especialidade": "mecânica", "descricao": "x", "horas_estimadas": 2.0, "executantes": 1,
              "data_abertura": dia(-20), "data_programada": pd.NaT, "data_fim": pd.NaT}
    tabela = pd.DataFrame([{**padrao, "numero_os": 100 + i, **linha} for i, linha in enumerate(linhas)],
                          columns=["numero_os", *padrao])
    for coluna in ["data_abertura", "data_programada", "data_fim"]:
        tabela[coluna] = pd.to_datetime(tabela[coluna])
    return tabela


def rodar(plano, os_, capacidade, versao=prog.programar_otimizado, exportacao=SEGUNDA):
    """O caminho do main.py, do plano até 'Para decidir'. Devolve (por_dia, tabela de Para decidir, candidatas)."""
    vencimentos = inspecoes.tabela_de_vencimentos(plano, os_, exportacao)
    lista = preventivas.lista_da_semana(plano, os_, SEGUNDA)
    novas = preventivas.os_para_abrir(lista, SEGUNDA, prog.dias_com_equipe(capacidade, SEGUNDA))
    candidatas = prog.montar_candidatas(os_, novas, EQUIPAMENTOS, SEGUNDA, exportacao, True,
                                        dict(zip(vencimentos["id_plano"], vencimentos["vencimento"])))
    por_dia, nao, avisos = programar(candidatas, capacidade, versao)
    itens = inspecoes.itens_para_decidir(plano, os_, candidatas, por_dia, nao, capacidade, prog.JORNADA_DIA, SEGUNDA,
                                         exportacao, EQUIPAMENTOS)
    return por_dia, prog.para_decidir(candidatas, nao, avisos, inspecoes=itens), candidatas


def feita(vence, **mudanca):
    """OS concluída 30 dias antes do vencimento pedido (dia 0 = segunda da semana)."""
    return {"data_fim": dia(vence - 30) + pd.Timedelta(hours=10), **mudanca}


# --- Critério 1: coluna S/N; sem ela, funciona e avisa ------------------------------------------------------------

@pytest.mark.parametrize("nome", ["inspeção legal (NRs)", "Inspecao Legal (NRs)", "INSPEÇÃO LEGAL", "inspecao_legal"])
def test_criterio_1_nome_da_coluna(nome):
    plano = limpeza.padronizar_inspecao_legal(pd.DataFrame({"id_plano": ["A", "B", "C", "D"], nome: ["s", " Sim ", "NÃO", None]}))
    assert plano["inspecao_legal"].where(plano["inspecao_legal"].notna(), None).tolist() == ["S", "S", "N", None]
    assert list(inspecoes.planos_legais(plano)["id_plano"]) == ["A", "B"]
    assert "1 planos" in inspecoes.aviso_da_marcacao(plano) and "(D)" in inspecoes.aviso_da_marcacao(plano)


def test_criterio_1_coluna_toda_vazia_ou_toda_preenchida():
    vazia = limpeza.padronizar_inspecao_legal(pd.DataFrame({"id_plano": ["A"], "inspeção legal (NRs)": [np.nan]}))
    assert inspecoes.planos_legais(vazia).empty and inspecoes.aviso_da_marcacao(vazia)
    cheia = limpeza.padronizar_inspecao_legal(pd.DataFrame({"id_plano": ["A"], "inspeção legal (NRs)": ["N"]}))
    assert inspecoes.aviso_da_marcacao(cheia) == ""


def test_criterio_1_valor_desconhecido_para():
    with pytest.raises(limpeza.ErroDeDados, match="plano B: 'talvez'"):
        limpeza.padronizar_inspecao_legal(pd.DataFrame({"id_plano": ["A", "B"], "inspecao_legal": ["S", "talvez"]}))
    with pytest.raises(limpeza.ErroDeDados, match="mais de uma coluna"):
        limpeza.padronizar_inspecao_legal(pd.DataFrame({"inspecao_legal": ["S"], "inspeção legal (NRs)": ["N"]}))


def test_criterio_1_sem_a_coluna_a_rotina_roda_e_avisa(rodar_rotina):
    abas, saida = rodar_rotina(mudar_plano=lambda plano: plano.drop(columns="inspeção legal (NRs)"))
    assert "não tem a coluna 'inspeção legal (NRs)'" in saida
    assert "64 OS, 262.5 h" in saida                                    # critério 6: a referência
    assert "Marcar inspeções legais (NRs) nos planos" in texto_da_aba(abas, "Decidir")
    for aba in ["Resumo", "Inspeções legais (NRs)"]:
        assert "não tem a coluna 'inspeção legal (NRs)'" in texto_da_aba(abas, aba)


# --- Critério 2: antes de todas, menos P1 e prometida -----------------------------------------------------------------

@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_2_ordem_de_entrada(versao):
    # 12 h na semana e quatro OS de 6 h: cabem duas. A inspeção vale 1 (P4, C) e a P2 vale 12.
    capacidade = pela_escala(montar_tecnicos({}), T01=[12, 0, 0, 0, 0, 0, 0])
    legal = {**LEGAL, "numero_os": "L", "horas_estimadas": 6, "prioridade": 4, "criticidade": "C"}
    urgente = {"numero_os": "P2", "horas_estimadas": 6, "prioridade": 2, "criticidade": "A"}
    emergencia = {"numero_os": "P1", "horas_estimadas": 6, "prioridade": 1, "criticidade": "C"}
    prometida = {"numero_os": "F", "horas_estimadas": 6, "prioridade": 4, "criticidade": "C", "dia_fixo": 0}

    def entram(*linhas):
        return set(programar(montar_candidatas(*linhas), capacidade, versao)[0]["numero_os"])
    outra = {**urgente, "numero_os": "P2b"}
    assert entram(legal, urgente, outra) in ({"L", "P2"}, {"L", "P2b"})       # passa na frente da P2
    assert entram(legal, urgente, emergencia, prometida) == {"P1", "F"}       # mas não da P1 nem da prometida
    assert entram(legal, urgente, prometida) == {"F", "L"}


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_2_a_que_vence_na_semana_passa_na_frente_da_que_vence_depois(versao):
    capacidade = pela_escala(montar_tecnicos({}), T01=[6, 0, 0, 0, 0, 0, 0])
    longe = {**LEGAL, "numero_os": "LONGE", "horas_estimadas": 6, "criticidade": "A", "legal_da_semana": False}
    perto = {**LEGAL, "numero_os": "PERTO", "horas_estimadas": 6, "criticidade": "C", "prazo_legal": 4}
    por_dia, _, _ = programar(montar_candidatas(longe, perto), capacidade, versao)
    assert set(por_dia["numero_os"]) == {"PERTO"}


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_2_vai_para_o_tecnico_que_cumpre_o_prazo(versao):
    # Vence na segunda. T01 tem mais horas na semana, mas só trabalha a partir de terça: tem de ser T02.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=DIA_NAO_DIA_SIM, T02=[12, 0, 0, 0, 0, 0, 0])
    por_dia, _, _ = programar(montar_candidatas({**LEGAL, "numero_os": "L", "horas_estimadas": 4, "prazo_legal": 0},
                                                {"numero_os": "X", "prioridade": 2, "horas_estimadas": 10}), capacidade, versao)
    assert list(por_dia.loc[por_dia["numero_os"] == "L", "id_tecnico"]) == ["T02"]
    assert list(por_dia.loc[por_dia["numero_os"] == "L", "dia"]) == ["Seg"]


def test_criterio_2_emergencia_fica_no_dia_e_a_inspecao_troca_de_tecnico():
    # Só na segunda os dois trabalham: P1 de 4 h e inspeção de 8 h. T01 tem 8 h livres e T02, 5 h.
    # P1 com T01 deixaria a inspeção de fora; com T02, as duas cabem.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[8, 0, 0, 0, 0, 0, 0], T02=[5, 0, 0, 0, 0, 0, 0])
    por_dia, nao, _ = programar(montar_candidatas({**LEGAL, "numero_os": "L", "horas_estimadas": 8, "prazo_legal": 0},
                                                  {"numero_os": "E", "prioridade": 1, "horas_estimadas": 4}), capacidade)
    assert nao.empty and dict(zip(por_dia["numero_os"], por_dia["id_tecnico"])) == {"E": "T02", "L": "T01"}


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_2_dupla_no_mesmo_turno_e_no_prazo(versao):
    # Dupla de 8 h (4 h de cada um) que vence na quarta. T01 e T03 são da mesma turma; T02, da outra.
    capacidade = pela_escala(montar_tecnicos({}, {}, {}), T01=DIA_SIM_DIA_NAO, T02=DIA_NAO_DIA_SIM, T03=DIA_SIM_DIA_NAO)
    por_dia, _, _ = programar(montar_candidatas(
        {**LEGAL, "numero_os": "L", "horas_estimadas": 8, "executantes": 2, "prazo_legal": 2},
        {"numero_os": "D", "horas_estimadas": 80, "executantes": 2, "prioridade": 2}), capacidade, versao)
    dela = por_dia[por_dia["numero_os"] == "L"]
    assert set(dela["id_tecnico"]) == {"T01", "T03"} and dela["data"].max() <= dia(2)
    assert dela.groupby("id_tecnico")["horas"].sum().tolist() == [4, 4]


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_2_sem_escala_tambem(versao):
    # Jornada igual para todos, 44 h: 8 h por dia. Prometida ocupa a segunda; a inspeção vence na terça.
    capacidade = prog.capacidade_dos_tecnicos(montar_tecnicos({"horas_semana": 44}), 1.0)
    candidatas = montar_candidatas({"numero_os": "F", "dia_fixo": 0, "horas_estimadas": 8},
                                   {**LEGAL, "numero_os": "L", "horas_estimadas": 8, "prazo_legal": 1},
                                   {"numero_os": "X", "prioridade": 2, "criticidade": "A", "horas_estimadas": 28})
    alocadas, _ = versao(candidatas, capacidade)
    assert prog.verificar_restricoes(alocadas, candidatas, capacidade) == []
    por_dia = prog.distribuir_por_dia(prog.detalhar(alocadas, candidatas, capacidade), capacidade, SEGUNDA)
    assert list(por_dia.loc[por_dia["numero_os"] == "L", "dia"]) == ["Ter"]


# --- Critério 3: não coube até o vencimento -> topo de "Decidir", com o motivo -----------------------------------------

def primeiro_item(plano, os_, capacidade, **opcoes):
    _, decisoes, _ = rodar(plano, os_, capacidade, **opcoes)
    return decisoes.iloc[0]


def test_criterio_3_no_prazo_nao_aparece():
    por_dia, decisoes, _ = rodar(montar_plano({}), montar_os(feita(2)), pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))
    assert list(por_dia["dia"]) == ["Qua"]                       # fica no dia em que vence
    assert set(decisoes["assunto"]) == {"Abrir preventiva no sistema"}


@pytest.mark.parametrize("horas, jornada, outras, motivo", [
    (2, [0, 0, 0, 12, 0, 0, 0], [], "ninguém da especialidade trabalha até o vencimento"),
    (20, DIA_SIM_DIA_NAO, [], "precisa de 20 h de cada técnico, e a escala só dá 12 h até o vencimento"),
    (2, [12, 0, 12, 0, 0, 0, 0], [{"status": "Programada", "data_programada": dia(0), "horas_estimadas": 12,
                                  "id_plano": None, "tipo": "Corretiva"}], "já estão com OS prometidas"),
])
def test_criterio_3_programada_depois_do_vencimento(horas, jornada, outras, motivo):
    # Vence na terça e só termina depois dela
    item = primeiro_item(montar_plano({"horas_estimadas": horas}), montar_os(feita(1), *outras),
                         pela_escala(montar_tecnicos({}), T01=jornada))
    assert item["assunto"] == "Inspeção legal (NRs) fora do prazo" and item["numero_os"] == "NOVA-1"
    assert "vence em 04/02/2025; programada, termina em" in item["detalhe"] and motivo in item["detalhe"]


def test_criterio_3_nao_coube_na_semana_fica_acima_da_urgente():
    capacidade = pela_escala(montar_tecnicos({}), T01=[12, 0, 0, 0, 0, 0, 0])
    os_ = montar_os(feita(2), {"status": "Aberta", "tipo": "Corretiva", "prioridade": 1, "horas_estimadas": 11, "id_plano": None},
                    {"status": "Aberta", "tipo": "Corretiva", "prioridade": 2, "horas_estimadas": 11, "id_plano": None})
    _, decisoes, _ = rodar(montar_plano({}), os_, capacidade)
    assert list(decisoes["assunto"][:2]) == ["Inspeção legal (NRs) fora do prazo", "Urgente fora da semana"]
    assert "não coube na semana: sem horas livres na especialidade" in decisoes.loc[0, "detalhe"]
    assert "Fica para a próxima semana" not in set(decisoes["assunto"])      # a mesma OS não aparece duas vezes


@pytest.mark.parametrize("aberta, detalhe", [
    ({"status": "Aguardando peça"}, "OS 101 aguardando peça, fora da programação"),
    ({"status": "Programada", "data_programada": dia(4)}, "a data prometida (07/02) já é depois do vencimento"),
    ({"status": "Programada", "data_programada": dia(9)}, "OS prometida para 12/02/2025, depois do vencimento"),
    ({"status": "Concluída", "data_programada": dia(-1)}, "OS 101 concluída sem data de fim"),
    ({"status": "Aberta", "horas_estimadas": np.nan}, "não coube na semana: sem horas estimadas"),
])
def test_criterio_3_os_que_ja_existe(aberta, detalhe):
    item = primeiro_item(montar_plano({}), montar_os(feita(2), aberta), pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))
    assert (item["assunto"], item["numero_os"]) == ("Inspeção legal (NRs) fora do prazo", "101")
    assert detalhe in item["detalhe"]


def test_criterio_3_ja_vencida_entra_no_primeiro_dia_e_aparece():
    por_dia, decisoes, _ = rodar(montar_plano({}), montar_os(feita(-5)), pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))
    assert list(por_dia["dia"]) == ["Seg"]
    assert "venceu em 29/01/2025, há 5 dias; programada, termina em 03/02 (Seg)" in decisoes.loc[0, "detalhe"]


def test_criterio_3_vencimento_longe_so_aparece_se_a_promessa_passa_dele():
    capacidade = pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO)
    tarde = montar_os(feita(20), {"status": "Programada", "data_programada": dia(25)})
    assert "vence em 23/02/2025; OS prometida para 28/02/2025" in primeiro_item(montar_plano({}), tarde, capacidade)["detalhe"]
    cedo = montar_os(feita(20), {"status": "Programada", "data_programada": dia(15)})
    assert rodar(montar_plano({}), cedo, capacidade)[1].empty


def test_criterio_3_exportada_no_meio_da_semana():
    # Exportação na quarta (29/01), programação da segunda seguinte. A inspeção vence na sexta (31/01).
    quarta = dia(-5)
    capacidade = pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO)
    combinada = montar_os(feita(-3), {"status": "Programada", "data_programada": dia(-4)})   # prometida para quinta
    assert rodar(montar_plano({}), combinada, capacidade, exportacao=quarta)[1].empty
    item = primeiro_item(montar_plano({}), montar_os(feita(-3)), capacidade, exportacao=quarta)
    assert "vence em 31/01/2025" in item["detalhe"] and "o prazo acaba antes desta semana" in item["detalhe"]


# --- Critérios 4 e 5: relatório por prazo, e vencimento desconhecido nunca como em dia ---------------------------------------

@pytest.mark.parametrize("dias, situacao", [
    (-1, "Vencida"), (0, "Vence em até 30 dias"), (30, "Vence em até 30 dias"), (31, "Vence em 31 a 60 dias"),
    (60, "Vence em 31 a 60 dias"), (61, "Vence em 61 a 90 dias"), (90, "Vence em 61 a 90 dias"),
    (91, "Vence em mais de 90 dias"), (np.nan, "Vencimento desconhecido"),
])
def test_criterio_4_faixas(dias, situacao):
    assert inspecoes.situacao_do_prazo(dias) == situacao


def test_criterios_4_e_5_tabela_e_total():
    # PP-001 venceu há 1 dia; PP-002 vence em 45; PP-003 nunca foi feita; PP-004 só tem execução cancelada;
    # PP-005 vence em 200 dias; PP-006 não é inspeção legal
    plano = montar_plano({}, {"periodicidade_dias": 60}, {}, {}, {"periodicidade_dias": 215}, {"inspecao_legal": "N"})
    os_ = montar_os(feita(-1), {"id_plano": "PP-002", "data_fim": dia(-15)},
                    {"id_plano": "PP-004", "status": "Cancelada", "data_fim": dia(-3)},
                    {"id_plano": "PP-005", "data_fim": dia(-15)})
    tabela = inspecoes.tabela_de_vencimentos(plano, os_, SEGUNDA)
    assert list(zip(tabela["id_plano"], tabela["situacao"])) == [
        ("PP-001", "Vencida"), ("PP-003", "Vencimento desconhecido"), ("PP-004", "Vencimento desconhecido"),
        ("PP-002", "Vence em 31 a 60 dias"), ("PP-005", "Vence em mais de 90 dias")]
    assert dias_para_vencer(tabela) == [-1, None, None, 45, 200]
    resumo = inspecoes.resumo_dos_vencimentos(tabela)
    assert resumo["quantidade"].iloc[:-1].sum() == resumo["quantidade"].iloc[-1] == 5


def dias_para_vencer(tabela):
    return [None if pd.isna(v) else int(v) for v in tabela["dias_para_vencer"]]


def test_criterio_5_desconhecida_vai_para_decidir_e_entra_na_programacao():
    por_dia, decisoes, _ = rodar(montar_plano({}), montar_os({"status": "Cancelada"}),
                                 pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))
    assert decisoes.loc[0, "assunto"] == "Inspeção legal (NRs) com vencimento desconhecido"
    assert "sem data da última execução: não considerar em dia" in decisoes.loc[0, "detalhe"]
    assert list(por_dia["dia"]) == ["Seg"]


def test_criterio_5_mesmo_com_os_prometida_para_depois_ou_historico_curto():
    os_ = montar_os({"status": "Programada", "data_programada": dia(40)})
    tabela = inspecoes.tabela_de_vencimentos(montar_plano({}), os_, SEGUNDA, planos_sem_cobertura=["PP-001"])
    assert tabela.loc[0, "situacao"] == "Vencimento desconhecido" and "não cobre a periodicidade" in tabela.loc[0, "observacao"]
    item = primeiro_item(montar_plano({}), os_, pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))
    assert "vencimento desconhecido" in item["assunto"] and "OS prometida para 15/03/2025" in item["detalhe"]


def test_nenhuma_inspecao_marcada_nao_muda_nada():
    plano = montar_plano({"inspecao_legal": "N"})
    _, decisoes, candidatas = rodar(plano, montar_os(feita(2)), pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))
    assert not candidatas["inspecao_legal"].any() and "dias" not in prog.programar_otimizado(
        candidatas, pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))[0].columns
    assert not decisoes["assunto"].str.contains("NRs").any()


# --- A rotina inteira, com inspeções marcadas -----------------------------------------------------------------------------

def test_base_ficticia_tem_5_inspecoes_marcadas(rodar_rotina):
    abas, saida = rodar_rotina()
    assert "vencida: 1; vence em até 30 dias: 3; vence em 61 a 90 dias: 1; total de inspeções marcadas: 5" in saida
    assert "64 OS, 262.5 h" in saida and "46 de 46" in saida     # as duas da semana já estavam prometidas: nada muda
    # Conta à mão: PP-087 é mensal e foi feita em 12/11, então venceu em 12/12
    decidir, uma_a_uma = texto_da_aba(abas, "Decidir"), texto_da_aba(abas, "Uma a uma")
    # 31/12/2026: o John pediu as vencidas em assunto próprio. Antes, as duas eram "fora do prazo"
    assert "Inspeção legal (NRs) vencida (1)" in uma_a_uma and "Inspeção legal (NRs) fora do prazo (1)" in uma_a_uma
    assert "Inspeção legal (NRs) da empilhadeira venceu em 12/12." in decidir
    assert "Vencida há 2 dias (12/12)" in texto_da_aba(abas, "Inspeções legais (NRs)")


def test_rotina_inteira_com_caldeira_marcada(rodar_rotina):
    def marcar(plano):
        plano["inspeção legal (NRs)"] = np.where(plano["tag"] == "CA-301", "S", "N")
        return plano
    abas, saida = rodar_rotina(mudar_plano=marcar)
    assert "total de inspeções marcadas: 4" in saida and "não tem a coluna" not in saida and "46 de 46" in saida
    # Conta à mão: PP-055 é semanal e foi feita em 08/12, então vence em 15/12. A OS está prometida para 16/12.
    assert "Inspeção legal (NRs) da caldeira vence na terça 15/12, mas está marcada para quarta." in texto_da_aba(abas, "Decidir")
    # As duas: a rotina (fora do prazo) e a limpeza de tubos, que vence em 31/12 e não tem OS
    assert "2 precisam de decisão agora. As outras 2 estão em dia." in texto_da_aba(abas, "Inspeções legais (NRs)")


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_2_sem_escala_a_dupla_p1_sem_horario_comum_continua_na_frente(versao):
    # Jornada de 8 h (sábado, 4 h). F1 (26 h) enche T01 até quinta e F2 (20 h) enche T02 de quinta em diante: não sobra
    # horário comum. Sem escala, a dupla P1 (18 h de cada um) sai mesmo assim, com aviso. Sobram 6 h de T02: a
    # inspeção de 10 h não pode tomar o lugar da emergência.
    capacidade = prog.capacidade_dos_tecnicos(montar_tecnicos({"horas_semana": 44}, {"horas_semana": 44}), 1.0)
    candidatas = montar_candidatas({"numero_os": "F1", "dia_fixo": 0, "horas_estimadas": 26},
                                   {"numero_os": "F2", "dia_fixo": 3, "horas_estimadas": 20},
                                   {"numero_os": "P1", "prioridade": 1, "horas_estimadas": 36, "executantes": 2},
                                   {**LEGAL, "numero_os": "L", "horas_estimadas": 10})
    alocadas, _ = versao(candidatas, capacidade)
    assert set(alocadas["numero_os"]) == {"F1", "F2", "P1"}


# --- Correções da verificação do PR 6, 31/12/2026 ----------------------------------------------------------------------

@pytest.mark.parametrize("versao", VERSOES)
def test_erro_1_marcar_a_prometida_nao_tira_emergencia_nem_prometida(versao):
    # Segunda: T01 tem 10 h e T02, 8 h. Prometidas de 2 h (a inspeção) e de 8 h; a P1 em dupla pede 2 h de cada um.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[10, 0, 0, 0, 0, 0, 0], T02=[8, 0, 0, 0, 0, 0, 0])
    prometida = {"status": "Programada", "data_programada": dia(0)}
    comum = {"tipo": "Corretiva", "id_plano": None}
    os_ = montar_os(feita(3), {**prometida, "horas_estimadas": 2, "prioridade": 4}, {**prometida, **comum, "horas_estimadas": 8},
                    {**comum, "status": "Aberta", "horas_estimadas": 4, "executantes": 2, "prioridade": 1})
    com, sem = (rodar(montar_plano({"inspecao_legal": marca}), os_, capacidade, versao)[0] for marca in "SN")
    assert set(com["numero_os"]) == {"101", "102", "103"}
    pd.testing.assert_frame_equal(com, sem)

    # Só cabe uma das duas prometidas para segunda: continua sendo a P2, e não a inspeção P4
    os_ = montar_os(feita(6), {**prometida, "horas_estimadas": 8, "prioridade": 4},
                    {**prometida, **comum, "horas_estimadas": 8, "prioridade": 2})
    por_dia, decidir, _ = rodar(montar_plano({}), os_, pela_escala(montar_tecnicos({}), T01=[8, 0, 0, 0, 0, 0, 0]), versao)
    assert set(por_dia["numero_os"]) == {"102"}
    assert "não coube na semana" in decidir.iloc[0]["detalhe"]                 # a inspeção aparece no topo


@pytest.mark.parametrize("versao", VERSOES)
def test_erro_2_sem_escala_a_p1_que_nao_cabe_nao_atrasa_a_inspecao(versao):
    capacidade = prog.capacidade_dos_tecnicos(montar_tecnicos({"horas_semana": 44}, {"horas_semana": 44}), 1.0)
    candidatas = montar_candidatas(
        {"numero_os": "F1", "dia_fixo": 0, "horas_estimadas": 11}, {"numero_os": "F2", "dia_fixo": 1, "horas_estimadas": 19},
        {**LEGAL, "numero_os": "L", "horas_estimadas": 2, "prazo_legal": 0}, {"numero_os": "X", "horas_estimadas": 4},
        {"numero_os": "E", "prioridade": 1, "horas_estimadas": 70, "executantes": 2})     # 35 h de cada: não cabe
    alocadas, _ = versao(candidatas, capacidade)
    por_dia = prog.distribuir_por_dia(prog.detalhar(alocadas, candidatas, capacidade), capacidade, SEGUNDA)
    assert list(por_dia.loc[por_dia["numero_os"] == "L", "dia"]) == ["Seg"]


@pytest.mark.parametrize("solucoes", [0, 1, 2])
def test_erro_2_quando_o_tempo_acaba_a_inspecao_continua_no_prazo(monkeypatch, solucoes):
    # O otimizador só responde os primeiros níveis da reserva. T01 trabalha na segunda; T02, na terça.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[12, 0, 0, 0, 0, 0, 0], T02=[0, 12, 0, 0, 0, 0, 0])
    candidatas = montar_candidatas({"numero_os": "E", "prioridade": 1, "horas_estimadas": 2},
                                   {**LEGAL, "numero_os": "L", "horas_estimadas": 4, "prazo_legal": 0},
                                   {**LEGAL, "numero_os": "D", "horas_estimadas": 7, "legal_da_semana": False},
                                   {"numero_os": "X", "prioridade": 2, "horas_estimadas": 8})
    resolver, chamadas = prog.resolver, []

    def sem_tempo(modelo, *resto):
        if modelo.name == "inspecoes_legais":
            chamadas.append(1)
            if len(chamadas) > solucoes:
                return False
        return resolver(modelo, *resto)
    monkeypatch.setattr(prog, "resolver", sem_tempo)
    por_dia, _, _ = programar(candidatas, capacidade)
    assert dict(zip(por_dia["numero_os"], por_dia["dia"])) == {"E": "Seg", "L": "Seg", "D": "Ter"}


def test_erro_2_motivo_diz_quando_a_vaga_esta_com_uma_os_comum():
    capacidade = pela_escala(montar_tecnicos({}), T01=[8, 8, 0, 0, 0, 0, 0])
    candidatas = montar_candidatas({**LEGAL, "numero_os": "L", "horas_estimadas": 6, "prazo_legal": 0},
                                   {"numero_os": "X", "horas_estimadas": 6})
    por_dia = pd.DataFrame({"id_tecnico": ["T01", "T01"], "numero_os": ["X", "L"], "data": [dia(0), dia(1)], "horas": [6.0, 6.0]})

    def motivo(tabela):
        livres = inspecoes.horas_sem_as_comuns(tabela, por_dia, capacidade, prog.JORNADA_DIA, SEGUNDA)
        return inspecoes.motivo_do_atraso(next(tabela.itertuples()), dia(0), capacidade, prog.JORNADA_DIA, SEGUNDA, livres)
    assert "ocupadas por OS comuns" in motivo(candidatas)
    emergencia = prog.completar_colunas(candidatas.assign(prioridade=[3, 1]))
    assert "já estão com OS prometidas, emergências" in motivo(emergencia)


def test_erro_3_texto_do_usuario_sempre_com_nrs(rodar_rotina):
    abas, saida = rodar_rotina()
    textos = [saida, *(texto_da_aba(abas, aba) for aba in ["Resumo", "Inspeções legais (NRs)", "Preventivas", "Decidir", "Uma a uma",
                                                         "Comparação"])]
    for texto in textos:
        nomes = re.findall(r"inspe(?:ção legal|ções legais)(.{0,6})", texto, flags=re.IGNORECASE)
        assert all(depois.startswith(" (NRs)") for depois in nomes), nomes


def test_erro_4_especialidade_de_folga_a_semana_toda():
    equipe = pela_escala(montar_tecnicos({}, {"especialidade": "elétrica"}), T01=[0] * 7, T02=DIA_SIM_DIA_NAO)
    _, decidir, _ = rodar(montar_plano({}), montar_os(feita(2)), equipe)
    assert "ninguém da especialidade trabalha nesta semana" in decidir.iloc[0]["detalhe"]
    assert "Dividir em etapas" not in set(decidir["assunto"])
    # A OS comum prometida, com a mesma folga
    comum = montar_os({"status": "Programada", "data_programada": dia(1), "tipo": "Corretiva", "id_plano": None})
    _, decidir, _ = rodar(montar_plano({"inspecao_legal": "N", "tag": "B-101"}), comum, equipe)
    assert ("Data prometida não cabe", "100") in set(zip(decidir["assunto"], decidir["numero_os"]))
    # Sem escala, férias = 0 h
    ferias = prog.capacidade_dos_tecnicos(montar_tecnicos({"horas_semana": 0}))
    assert prog.motivo_impossivel(next(montar_candidatas({}).itertuples()), ferias) == prog.SEM_EQUIPE_NA_SEMANA


@pytest.mark.parametrize("versao", VERSOES)
@pytest.mark.parametrize("vence, entra", [(-3, "101"), (4, "101"), (21, "101"), (22, "102"), (300, "102"), (None, "101")])
def test_prioridade_so_ate_21_dias_vencida_ou_desconhecida(versao, vence, entra):
    # Só cabe uma: a inspeção P4 (101) ou a corretiva P2 (102)
    historico = {"tipo": "Corretiva", "id_plano": None, "data_fim": dia(-5)} if vence is None else feita(vence)
    os_ = montar_os(historico, {"status": "Aberta", "horas_estimadas": 8, "prioridade": 4},
                    {"status": "Aberta", "horas_estimadas": 8, "prioridade": 2, "tipo": "Corretiva", "id_plano": None})
    if vence == 300:
        os_["data_fim"] = os_["data_fim"] - pd.Timedelta(days=335 - 300 + 30)
    plano = montar_plano({"periodicidade_dias": 365 if vence == 300 else 30})
    por_dia, _, _ = rodar(plano, os_, pela_escala(montar_tecnicos({}), T01=[8, 0, 0, 0, 0, 0, 0]), versao)
    assert set(por_dia["numero_os"]) == {entra}


def test_prioridade_conta_do_dia_da_exportacao():
    # Exportada na quinta anterior (4 dias antes): vence 18 dias depois da segunda = 22 dias depois da exportação
    os_ = montar_os(feita(18), {"status": "Aberta"})
    capacidade = pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO)
    for exportacao, prioridade in [(SEGUNDA, True), (dia(-4), False)]:
        candidatas = rodar(montar_plano({}), os_, capacidade, exportacao=exportacao)[2]
        assert list(candidatas["ordem_de_entrada"] < prog.OUTRAS) == [prioridade]
