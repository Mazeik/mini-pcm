"""Testes do classificador de texto das OS: cada caso foi conferido à mão."""

from pathlib import Path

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


# ---------------------------------------------------------------------------
# Frases novas, escritas à mão (medida de generalização)
# ---------------------------------------------------------------------------

def test_conferir_frases_novas_calcula_o_acerto(tmp_path):
    # Duas frases: na primeira a resposta é a que o classificador dá; na segunda, uma errada de propósito.
    frase_certa = "bomba B-101 vazando no selo, trocado selo mecanico"
    previsto = cl.classificar(frase_certa)
    arquivo = tmp_path / "frases.csv"
    pd.DataFrame([
        {"descricao": frase_certa, **previsto},
        {"descricao": frase_certa, "componente": "componente que nao existe",
         "problema": previsto["problema"], "acao": previsto["acao"]},
    ]).to_csv(arquivo, sep=";", index=False, encoding="utf-8-sig")

    acerto, erros = cl.conferir_frases_novas(arquivo)
    por_campo = acerto.set_index("campo")
    assert por_campo.loc["componente", "acerto"] == pytest.approx(0.5)
    assert por_campo.loc["problema", "acerto"] == pytest.approx(1.0)
    assert por_campo.loc["os três campos", "acertos"] == 1
    assert len(erros) == 1


def test_arquivo_de_frases_novas_vazio_nao_tem_medida(tmp_path):
    arquivo = tmp_path / "vazio.csv"
    arquivo.write_text("descricao;componente;problema;acao\n", encoding="utf-8-sig")
    assert cl.conferir_frases_novas(arquivo) is None


def test_frases_novas_do_projeto():
    # Quando o John preencher tests/dados/frases_novas.csv, este teste mostra o acerto (sem exigir um valor).
    resultado = cl.conferir_frases_novas(Path(__file__).parent / "dados" / "frases_novas.csv")
    if resultado is None:
        pytest.skip("tests/dados/frases_novas.csv está vazio: ainda não há medida em texto novo")
    acerto, _ = resultado
    print("\n", acerto.to_string(index=False))
    assert acerto["frases"].iloc[0] >= 1
