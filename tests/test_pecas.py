"""Falta de peça e inspeção (NRs) sem OS, passo 4, 31/12/2026: um bloco por critério de aceite aprovado pelo John.

Semana dos testes: segunda 03/02/2025 a domingo 09/02/2025, com a exportação na própria segunda.
"""

import numpy as np
import pandas as pd
import pytest

from src import inspecoes, pecas, preventivas
from src import programacao as prog
from tests.test_dados_ruins import rodar as rodar_rotina, texto_da_aba  # noqa: F401  (rodar_rotina é uma fixture)
from tests.test_escala import SEGUNDA, VERSOES, dia, montar_tecnicos, pela_escala, programar
from tests.test_inspecoes import EQUIPAMENTOS, feita, montar_os, montar_plano

PECA = {"status": "Aguardando peça"}
COMUM = {**PECA, "tipo": "Corretiva", "id_plano": None}
TODO_DIA = [12, 12, 12, 12, 12, 0, 0]   # o limite é 60 h por semana
ABRIR = "Abrir OS de inspeção legal (NRs)"
FALTA = "Aguardando peça"
PRAZO = "Inspeção legal (NRs) fora do prazo"
VENCIDA = "Inspeção legal (NRs) vencida"
DESCONHECIDA = "Inspeção legal (NRs) com vencimento desconhecido"

# As 9 OS da base fictícia, contadas à mão no arquivo original: número, abertura e horas
NOVE = {14107: 14.5, 14490: 49, 14699: 6.5, 14973: 43, 15072: 6, 15310: 6.5, 15386: 6, 15395: 22, 15409: 4.5}


def decidir(plano, os_, exportacao=SEGUNDA, jornada=TODO_DIA, versao=prog.programar_otimizado):
    """O caminho do main.py, do plano até 'Para decidir'. Devolve (tabela, candidatas, por_dia)."""
    for coluna, padrao in {"parada_equipamento": "N", "tempo_parado_h": np.nan}.items():
        os_[coluna] = os_[coluna].where(os_[coluna].notna(), padrao) if coluna in os_.columns else padrao
    capacidade = pela_escala(montar_tecnicos({}, {"especialidade": "elétrica"}), T01=jornada, T02=TODO_DIA)
    vencimentos = inspecoes.tabela_de_vencimentos(plano, os_, exportacao)
    lista = preventivas.lista_da_semana(plano, os_, SEGUNDA)
    novas = preventivas.os_para_abrir(lista, SEGUNDA, prog.dias_com_equipe(capacidade, SEGUNDA))
    candidatas = prog.montar_candidatas(os_, novas, EQUIPAMENTOS, SEGUNDA, exportacao, True,
                                        dict(zip(vencimentos["id_plano"], vencimentos["vencimento"])))
    por_dia, nao, avisos = programar(candidatas, capacidade, versao)
    itens = inspecoes.itens_para_decidir(plano, os_, candidatas, por_dia, nao, capacidade, prog.JORNADA_DIA, SEGUNDA,
                                         exportacao, EQUIPAMENTOS)
    abrir = inspecoes.os_para_abrir(plano, os_, exportacao, EQUIPAMENTOS,
                                    {*candidatas.loc[candidatas["status"] == "Nova", "id_plano"], *itens["id_plano"]})
    falta = pecas.lista_para_cobrar(os_, plano, EQUIPAMENTOS, SEGUNDA, exportacao, itens["linha_da_peca"].dropna())
    return prog.para_decidir(candidatas, nao, avisos, inspecoes=itens, ordenadas=[abrir, falta]), candidatas, por_dia


def decidir_itens(plano, os_):
    """Só os itens das inspeções, sem nada programado."""
    capacidade = pela_escala(montar_tecnicos({}), T01=TODO_DIA)
    _, candidatas, _ = decidir(plano, os_)
    vazio = pd.DataFrame(columns=["id_tecnico", "numero_os", "data", "horas"])
    return inspecoes.itens_para_decidir(plano, os_, candidatas, vazio, pd.DataFrame(columns=["numero_os", "motivo"]),
                                        capacidade, prog.JORNADA_DIA, SEGUNDA, SEGUNDA, EQUIPAMENTOS)


def com_colunas(linhas):
    """montar_os com parada_equipamento e tempo_parado_h de cada linha."""
    tabela = montar_os(*linhas)
    for coluna in ["parada_equipamento", "tempo_parado_h"]:
        tabela[coluna] = pd.Series([linha.get(coluna) for linha in linhas], dtype=object)
    tabela["tempo_parado_h"] = pd.to_numeric(tabela["tempo_parado_h"])
    return tabela


def numeros(tabela, assunto):
    return tabela.loc[tabela["assunto"] == assunto, "numero_os"].tolist()


SEM_LEGAL = montar_plano({"inspecao_legal": "N"})


# --- Critério 1: toda OS aguardando peça aparece, com equipamento, prioridade e idade -----------------------------

def test_criterio_1_aparece_com_equipamento_prioridade_e_idade():
    tabela, _, _ = decidir(SEM_LEGAL, montar_os({**COMUM, "tag": "B-101", "prioridade": 4, "data_abertura": dia(-40)}))
    item = tabela.iloc[0]
    assert (item["assunto"], item["numero_os"], item["tag"], item["prioridade"], item["idade_dias"]) == (
        FALTA, "100", "B-101", 4, 40)
    assert "aberta em 25/12/2024" in item["detalhe"]


def test_criterio_1_dado_incompleto_nao_some_da_lista():
    # Sem horas, TAG fora do cadastro, prometida para depois da semana, número repetido e aberta depois da segunda
    os_ = montar_os({**COMUM, "horas_estimadas": np.nan}, {**COMUM, "tag": "X-999", "executantes": np.nan},
                    {**COMUM, "data_programada": dia(30)}, {**COMUM, "numero_os": 7}, {**COMUM, "numero_os": 7},
                    {**COMUM, "data_abertura": dia(1)})
    tabela, _, _ = decidir(SEM_LEGAL, os_, exportacao=dia(2))
    assert sorted(numeros(tabela, FALTA)) == ["100", "101", "102", "105", "7", "7"]
    assert tabela.set_index("numero_os").loc["105", "idade_dias"] == 0      # nunca negativa


def test_criterio_1_nenhuma_os_sem_peca():
    tabela, _, _ = decidir(SEM_LEGAL, montar_os({"status": "Concluída", "data_fim": dia(-3)}))
    assert FALTA not in set(tabela["assunto"])
    assert pecas.resumo(montar_os({"status": "Aberta"}), SEGUNDA) == ""


# --- Critério 2: inspeção (NRs) com prazo apertado, equipamento parado, prioridade e idade -------------------------

def test_criterio_2_ordem():
    plano = montar_plano({}, {"periodicidade_dias": 60})
    os_ = com_colunas([
        feita(15),                                                             # PP-001 vence em 15 dias
        {"id_plano": "PP-002", "data_fim": dia(-15)},                          # PP-002 vence em 45 dias
        {**COMUM, "prioridade": 4, "data_abertura": dia(-10)},                 # 102
        {**COMUM, "prioridade": 4, "data_abertura": dia(-90)},                 # 103: mais antiga que a 102
        {**COMUM, "prioridade": 2},                                            # 104
        {**COMUM, "prioridade": 4, "parada_equipamento": "S"},                 # 105: parado
        {**COMUM, "prioridade": 1, "parada_equipamento": "S", "tempo_parado_h": 5},   # 106: já voltou a funcionar
        {**PECA, "prioridade": 4},                                             # 107: inspeção em 15 dias
        {**PECA, "prioridade": 3, "id_plano": "PP-002"},                       # 108: inspeção longe, conta como comum
    ])
    tabela, _, _ = decidir(plano, os_)
    assert numeros(tabela, FALTA) == ["107", "105", "106", "104", "108", "103", "102"]
    detalhes = tabela.set_index("numero_os")["detalhe"]
    assert "inspeção legal (NRs) do plano PP-001, vencimento em 18/02/2025" in detalhes["107"]
    assert "equipamento parado" in detalhes["105"] and "equipamento parado" not in detalhes["106"]


@pytest.mark.parametrize("vence, primeira", [(21, "101"), (22, "102")])
def test_criterio_2_prazo_apertado_vai_ate_21_dias(vence, primeira):
    os_ = montar_os(feita(vence), {**PECA, "prioridade": 4}, {**COMUM, "prioridade": 2})
    assert numeros(decidir(montar_plano({}), os_)[0], FALTA)[0] == primeira


def test_criterio_2_preventiva_que_para_o_equipamento_nao_e_equipamento_parado():
    os_ = com_colunas([{**COMUM, "tipo": "Preventiva", "parada_equipamento": "S"}, {**COMUM, "parada_equipamento": "S"}])
    assert pecas.equipamento_parado(os_).tolist() == [False, True]


# --- Critério 3: quantidade e horas no Resumo ----------------------------------------------------------------------

def test_criterio_3_frase_do_resumo():
    os_ = com_colunas([{**COMUM, "horas_estimadas": 6.5, "parada_equipamento": "S"}, {**COMUM, "horas_estimadas": np.nan},
                       {**COMUM, "horas_estimadas": 4, "data_abertura": dia(-50)}, {"status": "Aberta", "horas_estimadas": 99}])
    assert pecas.resumo(os_, SEGUNDA) == (
        "3 OS e 10,5 h de serviço (homem-hora) paradas em 03/02/2025; a mais antiga foi aberta em 15/12/2024; "
        "1 com o equipamento parado; 1 sem horas previstas, que somam zero")


# --- Critério 4: continua fora da programação ----------------------------------------------------------------------

@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_4_fora_da_programacao(versao):
    os_ = montar_os({**COMUM, "prioridade": 1}, {"status": "Aberta", "tipo": "Corretiva", "id_plano": None})
    _, candidatas, por_dia = decidir(SEM_LEGAL, os_, versao=versao)
    assert "100" not in set(candidatas["numero_os"]) | set(por_dia["numero_os"]) and "101" in set(por_dia["numero_os"])


# --- Critério 5: inspeção (NRs) que vence em até 21 dias e não tem OS ----------------------------------------------

@pytest.mark.parametrize("vence, aparece", [(7, True), (21, True), (22, False)])
def test_criterio_5_abrir_os(vence, aparece):
    tabela, _, _ = decidir(montar_plano({}), montar_os(feita(vence)))
    assert (ABRIR in set(tabela["assunto"])) == aparece
    if aparece:
        assert f"em {vence} dias, sem OS aberta: abrir OS" in tabela.iloc[0]["detalhe"]


def test_criterio_5_a_da_semana_ja_esta_nas_preventivas_novas():
    tabela, _, _ = decidir(montar_plano({}), montar_os(feita(4)))
    assert list(tabela["assunto"]) == ["Abrir preventiva no sistema"]
    assert "inspeção legal (NRs) nova da semana" in tabela.iloc[0]["detalhe"]


@pytest.mark.parametrize("status", preventivas.STATUS_ABERTOS)
def test_criterio_5_com_os_aberta_nao_manda_abrir_outra(status):
    os_ = montar_os(feita(15), {"status": status, "data_programada": dia(10)})
    assert ABRIR not in set(decidir(montar_plano({}), os_)[0]["assunto"])


def test_criterio_5_concluida_sem_data_pede_para_conferir_antes():
    os_ = montar_os(feita(15), {"status": "Concluída", "data_programada": dia(-2)})
    item = decidir(montar_plano({}), os_)[0].iloc[0]
    assert item["assunto"] == ABRIR and "conferir antes a OS 101, concluída sem data de fim" in item["detalhe"]


def test_criterio_5_plano_comum_nao_entra():
    assert decidir(SEM_LEGAL, montar_os(feita(15)))[0].empty


# --- Critério 6: a mesma OS não aparece duas vezes pelo mesmo motivo -----------------------------------------------

def test_criterio_6_inspecao_sem_peca_que_vence_na_semana_aparece_so_no_topo():
    # A 102 tem o mesmo número da 101 por erro de cadastro: é outra OS e não pode sumir
    os_ = montar_os(feita(2), PECA, {**COMUM, "numero_os": 101})
    tabela, _, _ = decidir(montar_plano({}), os_)
    assert list(tabela["assunto"]) == [PRAZO, FALTA]
    assert "OS 101 aguardando peça" in tabela.loc[0, "detalhe"] and tabela.loc[1, "tipo"] == "Corretiva"


@pytest.mark.parametrize("aberta, jornada", [
    ({"status": "Programada", "data_programada": dia(1), "horas_estimadas": 6}, [0, 4, 0, 0, 0, 0, 0]),   # Dividir em etapas
    ({"status": "Programada", "data_programada": dia(1)}, [0] * 7),                                       # Data prometida não cabe
    ({"status": "Aberta", "prioridade": 2}, [0] * 7),                                                     # Urgente fora da semana
    ({"status": "Aberta", "horas_estimadas": np.nan}, TODO_DIA),                                          # Estimar horas da OS
    ({"status": "Aberta", "executantes": 2}, TODO_DIA),                                                   # Sem técnicos suficientes
])
def test_criterio_6_inspecao_que_nao_coube_aparece_so_no_topo(aberta, jornada):
    tabela, _, _ = decidir(montar_plano({}), montar_os(feita(2), aberta), jornada=jornada)
    assert list(tabela["assunto"]) == [PRAZO] and "não coube na semana: " in tabela.loc[0, "detalhe"]


def test_criterio_6_promessa_que_nao_cabe_por_falta_de_horas():
    # Caso visto na verificação do passo 3: a outra prometida, mais urgente, ocupa a semana
    outra = {"status": "Programada", "data_programada": dia(1), "horas_estimadas": 8, "prioridade": 2, "tipo": "Corretiva",
             "id_plano": None}
    tabela, _, _ = decidir(montar_plano({}), montar_os(feita(2), {"status": "Programada", "data_programada": dia(1)}, outra),
                           jornada=[0, 8, 0, 0, 0, 0, 0])
    assert numeros(tabela, PRAZO) == ["101"] and "Data prometida não cabe" not in set(tabela["assunto"])
    assert "sem horas para manter a data prometida" in tabela.loc[0, "detalhe"]


def test_criterio_6_motivo_diferente_continua():
    # A OS parada há mais tempo, com falha nova no mesmo equipamento, tem duas decisões: fechar a antiga e cobrar a peça
    os_ = com_colunas([{**COMUM, "parada_equipamento": "S", "data_abertura": dia(-20)}])
    falta = pecas.lista_para_cobrar(os_, SEM_LEGAL, EQUIPAMENTOS, SEGUNDA, SEGUNDA)
    paradas = falta.assign(assunto="Parada aberta com falha nova", detalhe="falha nova na OS 200")
    _, candidatas, _ = decidir(SEM_LEGAL, montar_os({"status": "Aberta"}))
    vazio = pd.DataFrame(columns=["numero_os", "motivo"])
    tabela = prog.para_decidir(candidatas, vazio, pd.DataFrame(columns=["assunto", "numero_os", "detalhe"]), paradas,
                               ordenadas=[falta])
    assert list(tabela["assunto"]) == ["Parada aberta com falha nova", FALTA]


# Erro achado na verificação do PR 7: a comparação só pelo número tirava da lista outra OS com o mesmo número

@pytest.mark.parametrize("da_inspecao", [
    PECA,                                                              # sem peça
    {"status": "Programada", "data_programada": dia(9)},               # prometida para depois da semana
    {"status": "Concluída", "data_programada": dia(-1)},               # concluída sem data de fim
])
@pytest.mark.parametrize("comum, jornada, assunto", [
    ({"status": "Aberta"}, [0] * 7, "Fica para a próxima semana"),
    ({"status": "Aberta", "prioridade": 2}, [0] * 7, "Urgente fora da semana"),
    ({"status": "Programada", "data_programada": dia(1)}, [0] * 7, "Data prometida não cabe"),
    ({"status": "Aberta", "horas_estimadas": 30, "executantes": 1}, [4, 0, 0, 0, 0, 0, 0], "Dividir em etapas"),
])
def test_erro_numero_repetido_nao_esconde_outra_os(da_inspecao, comum, jornada, assunto):
    os_ = montar_os(feita(3), {**da_inspecao, "numero_os": 15410},
                    {"tipo": "Corretiva", "id_plano": None, "tag": "B-101", "numero_os": 15410, **comum})
    tabela, _, _ = decidir(montar_plano({}), os_, jornada=jornada)
    assert numeros(tabela, PRAZO) == ["15410"] and numeros(tabela, assunto) == ["15410"]
    assert tabela.loc[tabela["assunto"] == assunto, "tag"].tolist() == ["B-101"]


def test_erro_numero_repetido_preventiva_que_mudou_de_dia():
    # O aviso é da OS 7, que está na programação; a inspeção 7 está sem peça
    os_ = montar_os(feita(3), {**PECA, "numero_os": 7}, {**COMUM, "status": "Aberta", "numero_os": 7})
    _, candidatas, _ = decidir(montar_plano({}), os_)
    itens = decidir_itens(montar_plano({}), os_)
    avisos = pd.DataFrame([{"assunto": "Preventiva mudou de dia", "numero_os": "7", "detalhe": "x"}])
    tabela = prog.para_decidir(candidatas, pd.DataFrame(columns=["numero_os", "motivo"]), avisos, inspecoes=itens)
    assert list(tabela["assunto"]) == [PRAZO, "Preventiva mudou de dia"]


def test_erro_inspecao_que_nao_coube_nao_perde_o_motivo():
    # Há uma OS do plano concluída sem data (é o que o topo diz) e outra que não coube: são dois motivos
    os_ = montar_os(feita(3), {"status": "Concluída", "data_programada": dia(-1)}, {"status": "Aberta"})
    tabela, _, _ = decidir(montar_plano({}), os_, jornada=[0] * 7)
    assert list(tabela["assunto"]) == [PRAZO, "Fica para a próxima semana"]


# --- Ajuste pedido pelo John em 31/12/2026: as vencidas em assunto próprio -------------------------------------------

@pytest.mark.parametrize("vence, assunto", [(-1, VENCIDA), (0, PRAZO), (None, DESCONHECIDA)])
@pytest.mark.parametrize("situacao", [PECA, {"status": "Programada", "data_programada": dia(9)}])
def test_ajuste_assunto_de_cada_inspecao(vence, assunto, situacao):
    # Vence no dia da exportação = ainda não venceu
    historico = {"tipo": "Corretiva", "id_plano": None, "data_fim": dia(-5)} if vence is None else feita(vence)
    tabela, _, _ = decidir(montar_plano({}), montar_os(historico, situacao))
    assert numeros(tabela, assunto) == ["101"] and len(tabela) == 1


def test_ajuste_vencidas_primeiro_e_desconhecidas_por_ultimo():
    plano = montar_plano({}, {}, {}, {})
    os_ = montar_os(feita(3), feita(-2, id_plano="PP-002"), feita(-9, id_plano="PP-003"),
                    *({**PECA, "id_plano": f"PP-00{i}"} for i in range(1, 5)))
    tabela, _, _ = decidir(plano, os_)
    assert list(tabela["assunto"]) == [VENCIDA, VENCIDA, PRAZO, DESCONHECIDA]
    assert ["PP-003" in tabela.loc[0, "detalhe"], "PP-002" in tabela.loc[1, "detalhe"]] == [True, True]   # a mais atrasada antes


def test_ajuste_vencida_aparece_mesmo_programada_para_antes_do_vencimento():
    # Exportação na quarta para programar a semana atual: venceu na terça, e a programação começa na segunda
    tabela, _, por_dia = decidir(montar_plano({}), montar_os(feita(1), {"status": "Aberta"}), exportacao=dia(2))
    assert list(por_dia["dia"]) == ["Seg"] and numeros(tabela, VENCIDA) == ["101"]


def test_ajuste_segunda_os_sem_peca_da_vencida_diz_que_venceu():
    tabela, _, _ = decidir(montar_plano({}), montar_os(feita(-3), PECA, PECA))
    assert list(tabela["assunto"]) == [VENCIDA, FALTA] and "venceu em 31/01/2025" in tabela.loc[1, "detalhe"]


# --- Critério 7 e a rotina inteira: a programação não muda, e cada item novo tem explicação -------------------------

def test_criterio_7_base_ficticia(rodar_rotina):
    abas, saida = rodar_rotina()
    assert "64 OS, 262.5 h" in saida and "46 de 46" in saida
    assert "Itens para decidir: 71 (46 na aba 'Uma a uma'" in saida      # 74 - 3 defeitos que só se repetiam com OS canceladas
    assert "9 serviços parados por falta de peça (158,0 h)" in texto_da_aba(abas, "Decidir")
    linhas = [linha for linha in abas["Uma a uma"] if "Cobrar a compra" in linha]
    assert [int(linha[-2]) for linha in linhas] == list(NOVE)     # todas P4 e sem parada: da mais antiga para a mais nova
    assert sum(NOVE.values()) == 158
    assert "9 serviços parados por falta de peça (158,0 h)" in texto_da_aba(abas, "Resumo")
    programadas = texto_da_aba(abas, "Quem faz o quê")
    assert not any(str(numero) in programadas for numero in NOVE)
    assert "sem OS aberta" not in texto_da_aba(abas, "Uma a uma")      # a mais próxima sem OS vence em 24 dias


def test_rotina_inteira_com_inspecao_sem_os_e_sem_peca(rodar_rotina):
    # PP-060 passa a vencer em 07/01 - 5 dias = 02/01 (19 dias); a OS da caldeira (15376) fica sem peça
    def sem_peca(os_):
        os_.loc[os_["numero_os"] == 15376, "status"] = FALTA
        return os_

    def mais_curta(plano):
        plano.loc[plano["id_plano"] == "PP-060", "periodicidade_dias"] = 25
        return plano
    abas, saida = rodar_rotina(sem_peca, mudar_plano=mais_curta)
    texto = texto_da_aba(abas, "Uma a uma")
    assert "Vence em 02/01/2027 e ainda não tem OS aberta | Abrir a OS no sistema" in texto
    da_caldeira = [linha for linha in abas["Uma a uma"] if 15376 in linha or "15376" in linha]      # uma vez só, no topo
    assert len(da_caldeira) == 1 and da_caldeira[0][2:4] == ["Vence na terça 15/12. A OS 15376 está esperando peça",
                                                             "Cobrar a compra da peça"]
    assert "10 OS e 160,0 h" in saida and f"{FALTA}: 9" in saida
