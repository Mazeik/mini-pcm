"""Variantes de erro que o GERADOR NÃO PRODUZ, para testar a limpeza fora do que ela foi feita para pegar.

Por que existe: as regras da limpeza foram escritas para os defeitos que o próprio gerador insere
(TAG sem hífen, minúscula, espaço nas pontas; horas multiplicadas por 100; descrições como "feito").
Acertar 100% neles prova que a limpeza não estraga os dados, mas não prova que ela funciona em dados
reais. Aqui estão erros plausíveis de digitação que não existem nos dados sintéticos.

Os casos que a limpeza atual NÃO resolve estão marcados com xfail: o teste continua passando (com o
aviso de "falha esperada") e documenta a limitação. Se alguém corrigir a limpeza, o teste vira XPASS e
quebra de propósito (strict=True), para o README ser atualizado junto.
"""

import numpy as np
import pandas as pd
import pytest

from src import limpeza

TAGS_VALIDAS = ["B-101", "TQ-101", "EV-402"]


def lacuna(motivo):
    """Marca um caso como limitação conhecida da limpeza."""
    return pytest.mark.xfail(reason=motivo, strict=True)


# ---------------------------------------------------------------------------
# TAG
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("digitado, esperado", [
    ("B101\t", "B-101"),                                        # tabulação no fim
    ("b-101\u00a0", "B-101"),                                   # espaço "invisível" do Excel
    ("eV402", "EV-402"),                                        # maiúscula e minúscula misturadas
    pytest.param("B 101", "B-101", marks=lacuna("espaço no meio da TAG não é tratado")),
    pytest.param("B_101", "B-101", marks=lacuna("sublinhado no lugar do hífen não é tratado")),
    pytest.param("b.101", "B-101", marks=lacuna("ponto no lugar do hífen não é tratado")),
    pytest.param("B--101", "B-101", marks=lacuna("hífen duplo não é tratado")),
    pytest.param("TQ 101", "TQ-101", marks=lacuna("espaço no meio da TAG não é tratado")),
])
def test_tag_variantes(digitado, esperado):
    tabela = pd.DataFrame({"numero_os": [1], "tag": [digitado]})
    resultado = limpeza.padronizar_tags(tabela, TAGS_VALIDAS, [])
    assert resultado.loc[0, "tag"] == esperado


def test_tag_que_nao_existe_e_marcada_e_nao_inventada():
    # B-999 não está no cadastro: a limpeza não pode "adivinhar" outro equipamento
    tabela = pd.DataFrame({"numero_os": [1], "tag": ["b999"]})
    resultado = limpeza.padronizar_tags(tabela, TAGS_VALIDAS, [])
    assert resultado.loc[0, "tag"] == "B-999"
    assert bool(resultado.loc[0, "tag_desconhecida"])


# ---------------------------------------------------------------------------
# Duplicadas
# ---------------------------------------------------------------------------

def test_mesmo_numero_com_conteudo_diferente_e_marcado_e_nao_removido():
    # Mesma OS digitada duas vezes, com um espaço a mais na descrição: não é "linha idêntica",
    # então não pode ser removida sozinha, mas as duas precisam ficar marcadas para alguém decidir.
    tabela = pd.DataFrame({"numero_os": [7, 7, 8], "descricao": ["troca de selo", "troca de selo ", "outra"]})
    resultado, removidas = limpeza.remover_duplicadas(tabela, [])
    assert len(removidas) == 0
    assert list(resultado["numero_os_repetido"]) == [True, True, False]


# ---------------------------------------------------------------------------
# Horas
# ---------------------------------------------------------------------------

def horas_absurdas(reais, estimadas):
    tabela = pd.DataFrame({"numero_os": [1], "horas_reais": [reais], "horas_estimadas": [estimadas]})
    return bool(limpeza.marcar_horas_absurdas(tabela, []).loc[0, "horas_absurdas"])


@pytest.mark.parametrize("reais, estimadas, esperado", [
    (4.9, 1.0, False),            # logo abaixo do limite de 5x
    (5.1, 1.0, True),             # logo acima
    (10.0, 0.5, True),            # estimativa pequena, 20x
    (3.0, np.nan, False),         # sem estimativa: não dá para julgar, e não pode quebrar
    pytest.param(-3.0, 2.0, True, marks=lacuna("horas reais negativas não são marcadas")),
    pytest.param(1000.0, 250.0, True, marks=lacuna("só a razão conta: 1.000 h numa OS de 250 h estimadas passa")),
])
def test_horas_absurdas_variantes(reais, estimadas, esperado):
    assert horas_absurdas(reais, estimadas) is esperado


@lacuna("OS concluída com 0 h reais não é marcada (só o campo vazio é)")
def test_concluida_com_horas_zero_deveria_ser_marcada():
    tabela = pd.DataFrame({"numero_os": [1], "status": ["Concluída"], "horas_reais": [0.0]})
    resultado = limpeza.marcar_horas_vazias(tabela, [])
    assert bool(resultado.loc[0, "horas_vazias"])


# ---------------------------------------------------------------------------
# Descrição sem informação
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("descricao, esperado", [
    ("ok.", True),                   # pontuação
    ("OK!!!", True),
    ("Feito.", True),
    ("Manutenção", True),            # acento e maiúscula
    ("Serviço executado", True),
    ("-", True),                     # muito curta
    ("n/a", True),
    ("...", True),
    (np.nan, True),                  # campo vazio
    ("troca de selo mecânico da B-101", False),   # descrição boa não pode ser marcada
    pytest.param("ver OS anterior", True, marks=lacuna("remissão a outra OS não é reconhecida como inútil")),
    pytest.param("sem descrição", True, marks=lacuna("só as palavras da lista e textos curtos são reconhecidos")),
    pytest.param("feito ok", True, marks=lacuna("combinação de duas palavras da lista não é reconhecida")),
])
def test_descricao_inutil_variantes(descricao, esperado):
    tabela = pd.DataFrame({"numero_os": [1], "descricao": [descricao]})
    resultado = limpeza.marcar_descricoes_inuteis(tabela, [])
    assert bool(resultado.loc[0, "descricao_inutil"]) is esperado


# ---------------------------------------------------------------------------
# Datas
# ---------------------------------------------------------------------------

def test_data_fim_igual_ao_inicio_nao_e_trocada():
    momento = pd.Timestamp("2026-03-02 08:00")
    tabela = pd.DataFrame({"numero_os": [1], "data_inicio": [momento], "data_fim": [momento]})
    resultado = limpeza.corrigir_datas_invertidas(tabela, [])
    assert not bool(resultado.loc[0, "datas_invertidas"])


def test_data_fim_vazia_nao_quebra_a_correcao():
    tabela = pd.DataFrame({"numero_os": [1], "data_inicio": [pd.Timestamp("2026-03-02 08:00")], "data_fim": [pd.NaT]})
    resultado = limpeza.corrigir_datas_invertidas(tabela, [])
    assert not bool(resultado.loc[0, "datas_invertidas"])
