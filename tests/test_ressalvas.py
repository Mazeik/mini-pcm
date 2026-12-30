"""Conferência de entrada: campo vazio, zero, contraditório ou com outra grafia.

Cada teste nasceu de um caso da revisão de 30/12/2026 em que o indicador mudava sem aviso.
"""

import numpy as np
import pandas as pd
import pytest

from src import indicadores as ind
from src import limpeza, preventivas, ressalvas, travas

INICIO = pd.Timestamp("2026-12-07")      # segunda-feira da semana do relatório
FIM = pd.Timestamp("2026-12-14")
EXPORTACAO = pd.Timestamp("2026-12-14 08:00")
EQUIPAMENTOS = pd.DataFrame({"tag": ["B-101", "B-102"], "descricao": ["Bomba 1", "Bomba 2"],
                             "tipo": ["bomba", "bomba"], "criticidade": ["A", "B"]})

# Uma falha concluída sem nenhum problema: parou terça às 8h, por 4 h
FALHA = {"numero_os": 1, "tag": "B-101", "tipo": "Corretiva", "id_plano": None, "prioridade": 1,
         "especialidade": "mecânica", "descricao": "B-101 vazando no selo, trocado selo",
         "data_abertura": "2026-12-08 08:00", "data_programada": None, "data_inicio": "2026-12-08 08:30",
         "data_fim": "2026-12-08 12:00", "horas_estimadas": 4.0, "horas_reais": 4.0, "status": "Concluída",
         "parada_equipamento": "S", "tempo_parado_h": 4.0}
PREVENTIVA = {**FALHA, "numero_os": 2, "tipo": "Preventiva", "id_plano": "PP-001", "prioridade": 3,
              "data_programada": "2026-12-08 07:00", "parada_equipamento": "N", "tempo_parado_h": 0.0}


def limpar(*linhas, planos=("PP-001",)):
    tabela = pd.DataFrame([{**linha, "numero_os": i} for i, linha in enumerate(linhas, start=1)])
    for coluna in limpeza.COLUNAS_DATA:
        tabela[coluna] = pd.to_datetime(tabela[coluna])
    tratada, removidas, _ = limpeza.limpar_os(tabela, EQUIPAMENTOS["tag"], list(planos), EXPORTACAO)
    limpeza.problemas_para_correcao(tratada, removidas)   # a aba Qualidade não pode quebrar
    return tratada


def avisos(tratada):
    """{coluna de marcação: quantidade na semana}, só do que apareceu."""
    return {c: n for c, n in ressalvas.contar(tratada, INICIO, FIM).items() if n}


def test_os_sem_problema_nao_gera_aviso():
    assert avisos(limpar(FALHA, PREVENTIVA)) == {}
    assert ressalvas.textos(limpar(FALHA, PREVENTIVA), INICIO, FIM, INICIO) == []


def test_dados_limpos_nao_derrubam_a_rotina():
    """Sem nenhuma hora absurda, montar a aba Qualidade dava erro e nada era gravado."""
    tratada, removidas = limpar(FALHA, PREVENTIVA), limpar(FALHA).iloc[:0]
    assert limpeza.problemas_para_correcao(tratada, removidas).empty


# Cada linha: o que muda na OS e a marcação esperada
@pytest.mark.parametrize("base, mudanca, marcacao", [
    (FALHA, {"data_abertura": None}, "sem_data_abertura"),                                # erro 1
    (FALHA, {"data_abertura": None, "data_inicio": None, "data_fim": None}, "sem_data_abertura"),
    (FALHA, {"parada_equipamento": "N"}, "parada_contraditoria"),                         # erro 2
    (FALHA, {"parada_equipamento": None}, "parada_contraditoria"),
    (FALHA, {"parada_equipamento": None, "tempo_parado_h": 0.0}, "parada_vazia"),
    (FALHA, {"tempo_parado_h": 400.0}, "parada_longa_demais"),                            # erro 3
    (FALHA, {"tempo_parado_h": 400.0, "data_fim": None, "status": "Em execução"}, "parada_longa_demais"),
    (FALHA, {"horas_estimadas": np.nan, "horas_reais": 800.0}, "horas_sem_estimativa"),   # erro 4
    (FALHA, {"horas_estimadas": 0.0}, "horas_sem_estimativa"),
    (PREVENTIVA, {"data_programada": None}, "sem_data_programada"),                       # erro 5
    (PREVENTIVA, {"status": "Aberta"}, "aberta_com_data_fim"),                            # erro 6
    (PREVENTIVA, {"id_plano": None}, "plano_desconhecido"),                               # erro 7
    (PREVENTIVA, {"id_plano": "PP-999"}, "plano_desconhecido"),
    (PREVENTIVA, {"prioridade": None}, "sem_prioridade"),                                 # erro 9
    (PREVENTIVA, {"data_abertura": "2026-12-10 08:00"}, "fim_antes_da_abertura"),
])
def test_problema_aparece_no_resumo(base, mudanca, marcacao):
    tratada = limpar({**base, **mudanca})
    assert avisos(tratada).get(marcacao) == 1
    assert len(ressalvas.textos(tratada, INICIO, FIM, INICIO)) >= 1


@pytest.mark.parametrize("status", ["Aberta", "Aguardando peça"])
def test_preventiva_ainda_nao_programada_e_normal(status):
    """Ainda não foi programada: não é erro de dado."""
    aberta = {**PREVENTIVA, "status": status, "data_programada": None, "data_inicio": None, "data_fim": None}
    assert avisos(limpar(aberta)) == {}


@pytest.mark.parametrize("horas", [np.nan, 0.0])
def test_horas_reais_vazias_ou_zero_sao_marcadas(horas):
    assert limpar({**FALHA, "horas_reais": horas})["horas_vazias"].tolist() == [True]


@pytest.mark.parametrize("coluna", ["status", "tipo"])
def test_status_ou_tipo_vazio_para_a_rotina(coluna):
    with pytest.raises(limpeza.ErroDeDados, match=coluna):
        limpar({**FALHA, coluna: None})


def test_concluida_sem_data_de_fim_e_marcada():
    assert limpar({**PREVENTIVA, "data_fim": None})["sem_data_fim"].tolist() == [True]


def test_estimativa_zero_vale_como_vazia():
    """Zero vezes 5 é zero: toda OS com estimativa zero saía da conta como absurda."""
    tratada = limpar({**FALHA, "horas_estimadas": 0.0}, PREVENTIVA)
    assert not tratada["horas_absurdas"].any()
    assert ind.percentual_preventiva(tratada, INICIO, FIM) == 0.5   # 4 h de 8 h


def test_os_aberta_com_data_fim_continua_no_backlog_e_nao_conta_como_cumprida():
    tratada = limpar({**PREVENTIVA, "status": "Aberta"}, PREVENTIVA)
    assert ind.backlog_semanas(tratada, 40, FIM) == pytest.approx(0.1)        # 4 h ÷ 40 h
    assert ind.contar_cumprimento(tratada, INICIO, FIM) == (1, 2)
    assert ind.aderencia_preventiva(tratada, INICIO, FIM) == 0.5


def test_falha_sem_tag_entra_na_nota_de_fora_do_cadastro():
    tratada = limpar({**FALHA, "tag": None})
    assert ind.falhas_com_ressalva(tratada, EQUIPAMENTOS, INICIO, FIM)["fora_do_cadastro"] == 1


def test_os_sem_especialidade_aparece_no_backlog():
    aberta = {**PREVENTIVA, "status": "Aberta", "data_inicio": None, "data_fim": None, "especialidade": None}
    lista = ind.lista_backlog(limpar(aberta), FIM)
    tabela = ind.backlog_por_especialidade(lista, pd.Series({"mecânica": 40.0}))
    assert tabela["Total (h)"].sum() == 4
    assert tabela.loc[0, "especialidade"] == "(sem especialidade)"
    assert pd.isna(tabela.loc[0, "Backlog (semanas)"])   # sem capacidade não há divisão


def test_prioridade_desconhecida_para_tambem_na_concluida():
    with pytest.raises(limpeza.ErroDeDados, match="Emergência"):
        limpeza.validar_os_abertas(limpar({**FALHA, "prioridade": "Emergência"}))
    # cancelada não entra em nenhuma conta
    limpeza.validar_os_abertas(limpar({**FALHA, "prioridade": "Emergência", "status": "Cancelada"}))


# ---------------------------------------------------------------------------
# Grafia: OS, planos e cadastro
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("digitado", ["pp-001", "PP-001 ", "PP001", "pp 001"])
def test_codigo_do_plano_com_outra_grafia(digitado):
    tratada = limpar({**PREVENTIVA, "id_plano": digitado})
    assert list(tratada["id_plano"]) == ["PP-001"]
    plano = pd.DataFrame({"id_plano": ["PP-001"], "tag": ["B-101"], "tarefa": ["x"], "especialidade": ["mecânica"],
                          "periodicidade_dias": [90], "horas_estimadas": [1.0]})
    assert preventivas.lista_da_semana(plano, tratada, FIM).empty   # executado em 08/12: em dia


def test_codigo_do_plano_numerico():
    """Com vazios, o pandas lê 13 como 13.0: tem de casar com o 13 do plano."""
    tratada = limpar({**PREVENTIVA, "id_plano": 13.0}, {**FALHA, "id_plano": np.nan}, planos=(13, 14))
    assert tratada.loc[0, "id_plano"] == 13
    assert avisos(tratada) == {}


def test_planos_que_so_diferem_na_grafia_param():
    plano = pd.DataFrame({"id_plano": ["PP-1", "pp1"], "periodicidade_dias": [30.0, 30.0], "horas_estimadas": [1.0, 1.0]})
    with pytest.raises(limpeza.ErroDeDados, match="pp1"):
        travas.conferir_plano(plano)


def test_muitas_preventivas_sem_plano_param_a_rotina():
    """Sem o plano, a rotina mandava abrir uma preventiva nova para cada plano."""
    tratada = limpar({**PREVENTIVA, "id_plano": None})
    with pytest.raises(limpeza.ErroDeDados, match="plano"):
        travas.conferir_suspeitas(tratada, EXPORTACAO, [])
    assert len(travas.conferir_suspeitas(tratada, EXPORTACAO, [], liberar=True)) == 1


def test_cadastro_com_outra_grafia_de_tag():
    cadastro = EQUIPAMENTOS.assign(tag=["b101 ", "B 102"])
    assert list(limpeza.validar_cadastro(cadastro)["tag"]) == ["B-101", "B-102"]


@pytest.mark.parametrize("tags, mensagem", [(["B-101", "b101"], "repetida"), (["B-101", None], "vazia")])
def test_cadastro_com_tag_repetida_ou_vazia_para(tags, mensagem):
    with pytest.raises(limpeza.ErroDeDados, match=mensagem):
        limpeza.validar_cadastro(EQUIPAMENTOS.assign(tag=tags))
