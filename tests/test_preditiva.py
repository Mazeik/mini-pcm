"""Testes da preditiva (Fase 5): contas feitas à mão em bases pequenas."""

import math

import pandas as pd
import pytest

from src import preditiva as pr


def test_criar_variaveis():
    # Torque 40 Nm a 1.500 rpm: 1.500 x 2pi / 60 = 157,08 rad/s -> 40 x 157,08 = 6.283,2 W
    # Desgaste 100 min x 40 Nm = 4.000 min.Nm. Diferença de temperatura: 310 - 300 = 10 K.
    dados = pd.DataFrame({"temp_ar_k": [300.0], "temp_processo_k": [310.0], "rotacao_rpm": [1500],
                          "torque_nm": [40.0], "desgaste_min": [100]})
    linha = pr.criar_variaveis(dados).iloc[0]

    assert linha["dif_temperatura_k"] == pytest.approx(10.0)
    assert linha["potencia_w"] == pytest.approx(40 * 1500 * 2 * math.pi / 60)
    assert linha["potencia_w"] == pytest.approx(6283.2, abs=0.1)
    assert linha["esforco_min_nm"] == pytest.approx(4000.0)


def test_marcar_inconsistencias():
    # 1: falha com modo (ok); 2: falha sem modo; 3: modo RNF sem falha; 4: nada (ok)
    dados = pd.DataFrame({
        "falha": [1, 1, 0, 0],
        "TWF": [0, 0, 0, 0], "HDF": [1, 0, 0, 0], "PWF": [0, 0, 0, 0],
        "OSF": [0, 0, 0, 0], "RNF": [0, 0, 1, 0],
    })
    marcadas = pr.marcar_inconsistencias(dados)

    assert list(marcadas["falha_sem_modo"]) == [False, True, False, False]
    assert list(marcadas["modo_sem_falha"]) == [False, False, True, False]
    assert len(marcadas) == 4   # marca, não exclui


def test_simplificar_fica_com_o_limite_mais_apertado():
    condicoes = [("potencia_w", "<=", 9004.5), ("potencia_w", "<=", 3496.1), ("tipo_num", ">", 0.5)]
    assert pr.simplificar(condicoes) == "potencia_w <= 3,496.1 e produto tipo M ou H"


def test_arvore_aprende_regra_simples_e_avalia():
    # Falha sempre que esforço > 10.000. A árvore deve achar um limite entre 9.000 e 11.000.
    treino = pd.DataFrame({"esforco_min_nm": [1000, 5000, 9000, 11000, 12000, 15000],
                           "falha": [0, 0, 0, 1, 1, 1]})
    modelo = pr.treinar(treino, ["esforco_min_nm"], profundidade=1)

    regras = pr.regras_de_alerta(modelo, ["esforco_min_nm"])
    assert list(regras["regra"]) == ["esforco_min_nm > 10,000.0"]
    assert (regras.loc[0, "casos_treino"], regras.loc[0, "falhas_treino"]) == (3, 3)

    # Teste: 2 falhas reais (12.000 pega; 8.000 perdida) e 1 alarme falso (10.500 sem falha)
    teste = pd.DataFrame({"esforco_min_nm": [2000, 8000, 10500, 12000], "falha": [0, 1, 0, 1]})
    resultado = pr.avaliar(modelo, teste, ["esforco_min_nm"])
    assert (resultado["falhas_pegas"], resultado["falhas_perdidas"]) == (1, 1)
    assert (resultado["alarmes"], resultado["alarmes_falsos"]) == (2, 1)
    assert resultado["pct_falhas_pegas"] == 0.5
    assert resultado["pct_alarmes_certos"] == 0.5


def test_peso_extra_pega_mais_falhas_mas_gera_mais_alarmes_falsos():
    # É a razão de a versão entregue não usar peso extra; o número do README sai daqui.
    dados = pr.criar_variaveis(pr.marcar_inconsistencias(pr.ler_ai4i()))
    treino, teste = pr.separar(dados)
    variaveis = pr.VARIAVEIS_ORIGINAIS + pr.VARIAVEIS_ENGENHARIA
    sem_peso = pr.avaliar(pr.treinar(treino, variaveis), teste, variaveis)
    com_peso = pr.avaliar(pr.treinar(treino, variaveis, peso_nas_falhas=True), teste, variaveis)
    assert com_peso["falhas_pegas"] >= sem_peso["falhas_pegas"]
    assert com_peso["alarmes_falsos"] > sem_peso["alarmes_falsos"]
