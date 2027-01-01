"""Histórico de manutenções: contas refeitas à mão e dados de entrada ruins."""

import numpy as np
import openpyxl
import pandas as pd
import pytest

from src import historico, indicadores, limpeza, relatorio, travas

INICIO = pd.Timestamp("2026-12-07")   # segunda-feira
FIM = pd.Timestamp("2026-12-14")
EQUIPAMENTOS = pd.DataFrame({"tag": ["B-101", "B-102", "TQ-101"], "descricao": ["Bomba 1", "Bomba 2", "Tanque 1"],
                             "tipo": ["bomba", "bomba", "tanque"], "criticidade": ["A", "B", "C"]})

# Falha concluída: parou terça às 8h, por 4 h, por desgaste, com R$ 100 de material
FALHA = {"tag": "B-101", "tipo": "Corretiva", "id_plano": None, "prioridade": 1, "especialidade": "mecânica",
         "descricao": "B-101 vazando no selo, trocado selo", "data_abertura": "2026-12-08 08:00",
         "data_programada": None, "data_inicio": "2026-12-08 08:30", "data_fim": "2026-12-08 12:00",
         "horas_estimadas": 4.0, "horas_reais": 4.0, "status": "Concluída", "parada_equipamento": "S",
         "tempo_parado_h": 4.0, "causa_falha": "desgaste", "custo_material": 100.0}
PREVENTIVA = {**FALHA, "tipo": "Preventiva", "id_plano": "PP-001", "prioridade": 3, "parada_equipamento": "N",
              "data_programada": "2026-12-08 07:00", "tempo_parado_h": 0.0, "causa_falha": None,
              "custo_material": 0.0}


def montar(*linhas, fim=FIM):
    """Passa as OS pela limpeza de verdade e monta o histórico. Devolve (histórico, tratada, removidas)."""
    tabela = pd.DataFrame([{"numero_os": i, **linha} for i, linha in enumerate(linhas, start=1)])
    for coluna in limpeza.COLUNAS_DATA:
        tabela[coluna] = pd.to_datetime(tabela[coluna])
    tratada, removidas, _ = limpeza.limpar_os(tabela, EQUIPAMENTOS["tag"], ["PP-001"], FIM)
    ranking = indicadores.indicadores_por_equipamento(tratada, EQUIPAMENTOS, INICIO, fim)
    return historico.montar(tratada, EQUIPAMENTOS, ranking, INICIO, fim), tratada, removidas


def ficha_de(resultado, tag):
    return resultado["ficha"].set_index("tag").loc[tag]


# ---------------------------------------------------------------------------
# Contas à mão
# ---------------------------------------------------------------------------

@pytest.mark.usefixtures("planta_2_turnos")   # a conta à mão supõe 96 h por semana
def test_ficha_com_conta_a_mao():
    """B-101: paradas de 4 h (desgaste) e 6 h (elétrica) numa semana de 96 h de operação."""
    resultado, _, _ = montar(
        FALHA,
        {**FALHA, "data_abertura": "2026-12-10 08:00", "data_inicio": "2026-12-10 08:00",
         "data_fim": "2026-12-10 15:00", "tempo_parado_h": 6.0, "causa_falha": "elétrica", "custo_material": 50.5},
        PREVENTIVA)
    ficha = ficha_de(resultado, "B-101")
    assert ficha["falhas"] == 2
    assert ficha["tempo_parado_h"] == pytest.approx(10)
    assert ficha["mtbf_h"] == pytest.approx((96 - 10) / 2)
    assert ficha["mttr_h"] == pytest.approx(5)
    assert ficha["principal_causa"] == "elétrica"
    assert ficha["pct_principal"] == pytest.approx(0.6)
    assert ficha["custo_material"] == pytest.approx(150.5)
    assert (ficha["total_os"], ficha["custo_zero"], ficha["custo_vazio"]) == (3, 1, 0)


@pytest.mark.usefixtures("planta_2_turnos")   # a conta à mão supõe 96 h por semana
def test_ficha_usa_os_mesmos_numeros_do_relatorio():
    resultado, tratada, _ = montar(FALHA, {**FALHA, "tag": "B-102", "data_abertura": "2026-12-12 20:00",
                                           "data_inicio": "2026-12-12 20:00", "data_fim": "2026-12-14 09:00",
                                           "tempo_parado_h": 36.0})
    ranking = indicadores.indicadores_por_equipamento(tratada, EQUIPAMENTOS, INICIO, FIM)
    colunas = ["tag", "falhas", "tempo_parado_h", "mtbf_h", "mttr_h"]
    pd.testing.assert_frame_equal(resultado["ficha"][colunas].sort_values("tag").reset_index(drop=True),
                                  ranking[colunas])
    assert ficha_de(resultado, "B-102")["tempo_parado_h"] == pytest.approx(2)   # sábado das 20h às 22h


def test_equipamento_sem_os_aparece_na_ficha():
    ficha = ficha_de(montar(FALHA)[0], "TQ-101")
    assert (ficha["falhas"], ficha["total_os"], ficha["custo_material"]) == (0, 0, 0)
    assert ficha["principal_causa"] == "sem falhas"


def test_pareto_de_causas_ordena_e_acumula():
    resultado, _, _ = montar(FALHA, {**FALHA, "tag": "B-102", "tempo_parado_h": 1.0, "causa_falha": "operação"})
    causas = resultado["causas"]
    assert list(causas["causa_falha"]) == ["desgaste", "operação"]
    assert list(causas["pct_total"]) == pytest.approx([0.8, 0.2])
    assert list(causas["pct_acumulado"]) == pytest.approx([0.8, 1.0])


def test_pareto_de_custo_ordena_e_separa_o_que_esta_em_aberto():
    aberta = {**FALHA, "tag": "B-102", "status": "Aguardando peça", "data_fim": None, "horas_reais": None,
              "custo_material": 300.0}
    custos = montar(FALHA, aberta)[0]["custos"]
    assert list(custos["tag"]) == ["B-102", "B-101"]
    assert list(custos["custo_em_aberto"]) == [300, 0]
    assert list(custos["pct_acumulado"]) == pytest.approx([0.75, 1.0])


def test_linha_do_tempo_em_ordem_de_data_por_equipamento():
    depois = {**FALHA, "data_abertura": "2026-12-09 08:00", "data_inicio": "2026-12-09 08:00",
              "data_fim": "2026-12-09 12:00"}
    linha = montar({**FALHA, "tag": "B-102"}, depois, FALHA)[0]["linha_do_tempo"]
    assert list(linha["numero_os"]) == [3, 2, 1]


# ---------------------------------------------------------------------------
# Causa: vazia, desconhecida e com outra grafia
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("digitada, esperada", [
    ("Desgaste ", "desgaste"), ("ELETRICA", "elétrica"), ("Lubrificacao", "lubrificação"), ("operação", "operação"),
    ("Desconhecida", "desconhecida"), (None, "não informada"), (np.nan, "não informada"), ("  ", "não informada"),
    ("-", "não informada"), ("N/A", "não informada"), (" Fadiga  Térmica ", "fadiga térmica")])
def test_grafia_da_causa(digitada, esperada):
    assert historico.padronizar_causa(pd.Series([digitada], dtype=object))[0] == esperada


def test_causa_nova_com_duas_grafias_fica_numa_linha_so():
    assert historico.padronizar_causa(pd.Series(["Vibração", "VIBRACAO"])).nunique() == 1


def test_causa_vazia_e_desconhecida_aparecem_com_a_quantidade():
    sem_parada = {**FALHA, "parada_equipamento": "N", "tempo_parado_h": 0.0, "causa_falha": None}
    causas = montar({**FALHA, "causa_falha": None}, {**FALHA, "tag": "B-102", "causa_falha": "desconhecida"},
                    sem_parada)[0]["causas"].set_index("causa_falha")
    assert causas.loc["não informada", ["falhas", "corretivas"]].tolist() == [1, 2]
    assert causas.loc["desconhecida", ["falhas", "corretivas"]].tolist() == [1, 1]


def test_causa_so_de_corretiva_sem_parada_nao_some():
    sem_parada = {**FALHA, "parada_equipamento": "N", "tempo_parado_h": 0.0, "causa_falha": "operação"}
    causas = montar(FALHA, sem_parada)[0]["causas"].set_index("causa_falha")
    assert causas.loc["operação", ["falhas", "corretivas"]].tolist() == [0, 1]


@pytest.mark.parametrize("segunda, esperada", [
    ("desgaste", "desgaste"), (None, "desgaste"), ("elétrica", "mais de uma causa")])
def test_duas_os_da_mesma_parada_contam_uma_vez(segunda, esperada):
    """As paradas se sobrepõem (8h às 12h e 10h às 14h): uma falha só, de 6 h (decisão D4)."""
    outra = {**FALHA, "data_abertura": "2026-12-08 10:00", "data_inicio": "2026-12-08 10:00",
             "data_fim": "2026-12-08 14:00", "causa_falha": segunda}
    causas = montar(FALHA, outra)[0]["causas"].set_index("causa_falha")
    assert causas.loc[esperada, "falhas"] == 1
    assert causas.loc[esperada, "tempo_parado_h"] == pytest.approx(6)
    assert causas["falhas"].sum() == 1


@pytest.mark.parametrize("tempo", [0.0, None])
def test_falha_sem_duracao_conta_sem_horas(tempo):
    resultado, _, _ = montar({**FALHA, "tempo_parado_h": tempo})
    causa = resultado["causas"].iloc[0]
    assert (causa["causa_falha"], causa["falhas"], causa["falhas_sem_duracao"]) == ("desgaste", 1, 1)
    assert causa["tempo_parado_h"] == 0
    assert pd.isna(causa["pct_total"])            # sem horas não há percentual, nem divisão por zero
    assert ficha_de(resultado, "B-101")["principal_causa"] == "desgaste"


# ---------------------------------------------------------------------------
# Custo: zero, vazio e situação da OS
# ---------------------------------------------------------------------------

def test_custo_zero_e_vazio_sao_contados_a_parte():
    resultado, _, _ = montar(FALHA, {**FALHA, "custo_material": 0.0}, {**FALHA, "custo_material": None})
    total = resultado["custo_status"].iloc[-1]
    assert (total["status"], total["total_os"], total["custo_material"]) == ("Total", 3, 100)
    assert (total["custo_zero"], total["custo_vazio"]) == (1, 1)


def test_nenhum_custo_preenchido_nao_quebra():
    resultado, _, _ = montar({**FALHA, "custo_material": None}, {**PREVENTIVA, "custo_material": None})
    assert resultado["custo_status"].iloc[-1]["custo_vazio"] == 2
    assert resultado["custos"]["pct_total"].isna().all()


def test_custo_com_ponto_decimal_vira_numero():
    resultado, _, _ = montar({**FALHA, "custo_material": "8.5"}, {**FALHA, "custo_material": "1.234,50"})
    assert resultado["custo_status"].iloc[-1]["custo_material"] == pytest.approx(1243)


# ---------------------------------------------------------------------------
# OS repetida, TAG, datas e colunas
# ---------------------------------------------------------------------------

def test_os_repetida_conta_uma_vez():
    identica = {**FALHA, "numero_os": 7}
    resultado, _, removidas = montar(identica, identica)
    assert (len(resultado["linha_do_tempo"]), len(removidas)) == (1, 1)
    assert ficha_de(resultado, "B-101")["custo_material"] == 100


def test_numero_repetido_com_conteudo_diferente_e_avisado():
    linha = montar({**FALHA, "numero_os": 7}, {**PREVENTIVA, "numero_os": 7})[0]["linha_do_tempo"]
    assert list(linha["observacao"]) == ["número de OS repetido"] * 2


def test_tag_com_outra_grafia_fica_na_mesma_ficha():
    assert ficha_de(montar(FALHA, {**PREVENTIVA, "tag": "b101 "})[0], "B-101")["total_os"] == 2


@pytest.mark.parametrize("digitada, mostrada", [("ZZ-999", "ZZ-999"), (None, "(sem TAG)")])
def test_tag_fora_do_cadastro_nao_perde_os_nem_custo(digitada, mostrada):
    resultado, _, _ = montar(FALHA, {**FALHA, "tag": digitada, "custo_material": 40.0})
    ficha = ficha_de(resultado, mostrada)
    assert (ficha["total_os"], ficha["custo_material"]) == (1, 40)
    assert ficha["descricao"] == "fora do cadastro de equipamentos"
    assert pd.isna(ficha["falhas"])               # sem cadastro não há indicador, como no relatório
    assert resultado["falhas_fora_do_cadastro"] == 1
    assert "TAG fora do cadastro" in set(resultado["linha_do_tempo"]["observacao"])


def test_os_sem_data_de_abertura_vai_para_o_fim_com_aviso():
    linha = montar({**FALHA, "data_abertura": None}, FALHA)[0]["linha_do_tempo"]
    assert list(linha["numero_os"]) == [2, 1]
    assert linha.iloc[-1]["observacao"] == "sem data de abertura"


def test_os_aberta_depois_do_periodo_entra_no_custo_e_e_avisada():
    """Exportação na quarta: a OS de segunda não está na semana do relatório, mas já existe."""
    nova = {**FALHA, "data_abertura": "2026-12-14 08:00", "data_inicio": "2026-12-14 08:00",
            "data_fim": "2026-12-14 12:00"}
    resultado, _, _ = montar(FALHA, nova)
    ficha = ficha_de(resultado, "B-101")
    assert (ficha["falhas"], ficha["total_os"], ficha["custo_material"]) == (1, 2, 200)
    assert resultado["depois_do_periodo"] == 1
    assert "depois do período" in resultado["linha_do_tempo"].iloc[-1]["observacao"]


@pytest.mark.parametrize("data", ["31/02/2026", "ontem", "2026-13-01"])
def test_data_invalida_para_a_rotina(data):
    with pytest.raises(limpeza.ErroDeDados, match="data que não consigo ler"):
        limpeza.converter_datas(pd.Series([data], name="data_abertura"), "ordens_servico.csv")


@pytest.mark.parametrize("coluna", ["causa_falha", "custo_material"])
def test_coluna_faltando_para_a_rotina(coluna):
    with pytest.raises(limpeza.ErroDeDados, match=coluna):
        historico.conferir_colunas(pd.DataFrame([FALHA]).drop(columns=coluna))


def test_base_sem_nenhuma_os_para_a_rotina():
    with pytest.raises(limpeza.ErroDeDados, match="nenhuma OS"):
        travas.conferir_os_bruta(pd.DataFrame(columns=["numero_os"]))


def test_total_que_nao_fecha_para_a_rotina():
    resultado, tratada, _ = montar(FALHA, PREVENTIVA)
    ranking = indicadores.indicadores_por_equipamento(tratada, EQUIPAMENTOS, INICIO, FIM)
    resultado["linha_do_tempo"] = resultado["linha_do_tempo"].iloc[1:]
    with pytest.raises(ValueError, match="linha do tempo"):
        historico.conferir_totais(resultado, tratada, ranking)


# ---------------------------------------------------------------------------
# O arquivo Excel
# ---------------------------------------------------------------------------

def test_excel_tem_tres_abas_filtro_e_formula_so_no_contador(tmp_path):
    resultado, _, _ = montar({**FALHA, "descricao": "=1+1"}, PREVENTIVA)
    caminho = tmp_path / "historico.xlsx"
    relatorio.gerar_historico(caminho, resultado)
    livro = openpyxl.load_workbook(caminho)
    assert livro.sheetnames == ["Equipamentos", "Causas e custo", "Linha do tempo"]
    linha_do_tempo = livro["Linha do tempo"]
    assert linha_do_tempo["B4"].value == "Equipamento"
    assert linha_do_tempo.auto_filter.ref == f"B4:{linha_do_tempo.cell(6, linha_do_tempo.max_column).coordinate}"
    assert "f" not in {c.data_type for linha in linha_do_tempo.iter_rows() for c in linha}
    # 01/01/2027: o John liberou fórmulas só nas listas e nos contadores
    formulas = [c.value for ws in livro for linha in ws.iter_rows() for c in linha if c.data_type == "f"]
    assert all("Decididas" in formula for formula in formulas) and len(formulas) == 1


def test_excel_de_base_sem_nenhuma_falha(tmp_path):
    resultado, _, _ = montar(PREVENTIVA)
    assert resultado["causas"].empty
    relatorio.gerar_historico(tmp_path / "historico.xlsx", resultado)


def test_numero_no_formato_brasileiro():
    assert relatorio.numero_br(1010323.15, 2) == "1.010.323,15"
