"""Testes do classificador de texto das OS: cada caso foi conferido à mão."""

import pandas as pd
import pytest

from src import classificador as cl


@pytest.mark.parametrize("descricao, esperado", [
    # Maiúsculas, abreviações e pontuação
    ("BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC.", ("selo mecânico", "vazamento", "troca")),
    # Duas letras vizinhas invertidas: 'orlo' = rolo, 'lburif' = lubrif
    ("rotuladora RT-401 aquecendo no orlo, lburif. e liberado", ("rolo", "aquecimento", "lubrificação")),
    # 'troc.r' é o trocador abreviado (nome do equipamento), não a ação 'troca'
    ("troc.r P-202 apresentando alarme, resetado e liberado", ("", "alarme", "reset")),
    # O termo mais comprido ganha: 'motor de passo', não 'motor'
    ("rotuladora RT-401 com folga no motor de passo, trocado motor de passo", ("motor de passo", "folga", "troca")),
    # Componente citado antes da TAG; 'queimado' não pode virar 'queimador'
    ("Motor do misturador M-201 queimado, rebobinado", ("motor", "queima", "recuperação")),
    # Componente elétrico aparece na ação; 'contato' não é 'contator'
    ("ESTEIRA ES-401 COM MAU CONTATO NO PAINEL, TROCADO CONTATOR", ("contator", "mau contato", "troca")),
    # Sem acento e sinônimo ('barulho' = ruído)
    ("bomba B-101 com barulho no rolamento, substituido", ("rolamento", "ruído", "troca")),
    # Dois componentes: vale o do último trecho, onde o técnico diz o que fez
    ("B-103 com vazamento pelo retentor do mancal LA, subst. retentor", ("retentor", "vazamento", "troca")),
    # 'sensor' no fim, 'sensor de presença' antes: fica o mais específico
    ("EV-403 sensor de presença nao detecta frasco, ajustado posição do sensor",
     ("sensor de presença", "falha de leitura", "ajuste")),
    # 'isolamento' não pode virar 'rolamento' pela correção de digitação
    ("M-204 motor desarmando termico, medido isolamento ok", ("motor", "desarme do disjuntor", "")),
    # Texto que não diz nada
    ("feito", ("", "", "")),
])
def test_classificar(descricao, esperado):
    resultado = cl.classificar(descricao)
    assert (resultado["componente"], resultado["problema"], resultado["acao"]) == esperado


def test_letras_trocadas():
    assert cl.letras_trocadas("orlo", "rolo")
    assert cl.letras_trocadas("usbst", "subst")
    assert not cl.letras_trocadas("rolo", "rolo")        # igual não é erro
    assert not cl.letras_trocadas("trocr", "troca")      # letra diferente, não invertida
    assert not cl.letras_trocadas("olro", "rolo")        # letras não vizinhas


def test_classificar_os_so_corretivas_e_ignora_descricao_inutil():
    os_ = pd.DataFrame({
        "numero_os": [1, 2, 3],
        "tipo": ["Corretiva", "Corretiva", "Preventiva"],
        "descricao": ["bomba B-101 vazando no selo, trocado selo", "feito", "Lubrificação de mancais B-101"],
        "descricao_inutil": [False, True, False],
    })
    classificadas = cl.classificar_os(os_).set_index("numero_os")

    assert list(classificadas.index) == [1, 2]                 # preventiva fica de fora
    assert classificadas.loc[1, "componente"] == "selo mecânico"
    assert classificadas.loc[2, ["componente", "problema", "acao"]].tolist() == ["", "", ""]


def test_comparar_com_gabarito():
    # 3 OS úteis: a 1 acerta tudo, a 2 erra só a ação. A 3 tem descrição inútil e não entra.
    classificadas = pd.DataFrame({
        "numero_os": [1, 2, 3], "descricao": ["a", "b", "c"],
        "componente": ["motor", "selo mecânico", ""], "problema": ["ruído", "vazamento", ""],
        "acao": ["troca", "ajuste", ""],
    })
    gabarito = pd.DataFrame({
        "numero_os": [1, 2, 3], "componente": ["motor", "selo mecânico", "rolo"],
        "problema": ["ruído", "vazamento", "folga"], "acao": ["troca", "troca", "troca"],
        "descricao_inutil": ["N", "N", "S"],
    })
    acerto, erros = cl.comparar_com_gabarito(classificadas, gabarito)
    acerto = acerto.set_index("campo")["acerto"]

    assert acerto["componente"] == 1.0
    assert acerto["acao"] == 0.5
    assert acerto["os três campos"] == 0.5
    assert list(erros["numero_os"]) == [2]


def test_o_que_mais_quebra():
    # Janela de 90 dias até 01/04/2025 (começa em 01/01/2025).
    #   B-101 selo: 3 corretivas na janela (1 parou, 4 h) + 1 antiga fora da janela -> repetida
    #   B-101 motor: 1 corretiva -> não repetida
    #   M-201 sem componente no texto -> só entra na contagem 'sem componente'
    fim = pd.Timestamp("2025-04-01")
    classificadas = pd.DataFrame({
        "numero_os": [1, 2, 3, 4, 5, 6],
        "tag": ["B-101", "B-101", "B-101", "B-101", "B-101", "M-201"],
        "componente": ["selo mecânico"] * 4 + ["motor", ""],
        "problema": ["vazamento", "vazamento", "ruído", "vazamento", "ruído", "alarme"],
        "acao": ["troca"] * 5 + ["reset"],
        "parada_equipamento": ["S", "N", "N", "S", "N", "S"],
        "tempo_parado_h": [4.0, 0.0, 0.0, 9.0, 0.0, 2.0],
        "data_abertura": pd.to_datetime(["2025-01-10", "2025-02-10", "2025-03-10", "2024-11-01",
                                         "2025-03-20", "2025-03-25"]),
    })
    tabela, sem_componente = cl.o_que_mais_quebra(classificadas, fim)

    selo = tabela.iloc[0]
    assert (selo["tag"], selo["componente"]) == ("B-101", "selo mecânico")
    assert (selo["corretivas"], selo["falhas"], selo["tempo_parado_h"]) == (3, 1, 4.0)
    assert (selo["problema"], selo["repetida"]) == ("vazamento", "Sim")
    assert selo["ultima"] == pd.Timestamp("2025-03-10")
    assert tabela.iloc[1]["repetida"] == "Não"
    assert len(tabela) == 2
    assert sem_componente == 1


def test_conferir_frases_novas():
    # As 30 frases escritas no estilo de técnicos (tests/dados/frases_novas.csv)
    acerto, tabela = cl.conferir_frases_novas()
    assert len(tabela) == 30
    assert list(acerto["campo"]) == ["componente", "problema", "acao", "os três campos"]


# ---------------------------------------------------------------------------
# Negação (Etapa 4 das correções)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("descricao, problema, acao", [
    ("Inspecionada bomba B-101, sem vazamento", "", ""),
    ("B-101 sem ruido e vibracao", "", ""),
    ("B-102 não apresenta folga, lubrificado", "", "lubrificação"),
    ("Verificado selo B-101, nao foi necessario trocar rolamento", "", ""),
    # termos que começam com negação são problemas de verdade
    ("C-301 sem pressao, trocada valvula de alivio", "perda de pressão", "troca"),
    ("M-201 nao liga, trocado motor", "não liga", "troca"),
    # a negação só vale para o termo logo depois dela
    ("B-101 sem ruido, vazando no redutor", "vazamento", ""),
    # 'e' não leva a negação do problema para a ação
    ("B-101 sem ruido e lubrificado", "", "lubrificação"),
    # a primeira ocorrência está negada, a segunda não
    ("B-101 sem vazamento ontem, hoje vazamento no selo", "vazamento", ""),
])
def test_negacao(descricao, problema, acao):
    resultado = cl.classificar(descricao)
    assert (resultado["problema"], resultado["acao"]) == (problema, acao)


def test_negacao_nao_vale_para_o_componente():
    # "sem folga no rolamento" ainda fala do rolamento
    assert cl.classificar("B-101 sem folga no rolamento")["componente"] == "rolamento"


@pytest.mark.parametrize("descricao, problema, acao", [
    ("B-101 não está vazando", "", ""),
    ("B-101 não havia vazamento", "", ""),
    ("Inspecionada B-101, não foi encontrado vazamento", "", ""),
    ("B-101 não apresentou mais vazamento", "", ""),
    ("B-101 não está vazando e vibrando", "", ""),
    ("B-101 não precisa trocar rolamento", "", ""),
    ("B-101 precisa trocar selo", "", "troca"),
    # o segundo termo tem outra forma: não herda a negação
    ("B-101 sem ruido e vazando no selo", "vazamento", ""),
    ("B-101 sem lubrificacao e trocado rolamento", "", "troca"),
    # a negação não atravessa a vírgula
    ("B-101 causa não encontrada, vazamento no selo", "vazamento", ""),
    # vírgula no meio da palavra é erro de digitação, não separador
    ("EV-401 não lig,a refeita conexão", "não liga", "reparo de conexão"),
])
def test_negacao_revisao_parada_2(descricao, problema, acao):
    resultado = cl.classificar(descricao)
    assert (resultado["problema"], resultado["acao"]) == (problema, acao)
