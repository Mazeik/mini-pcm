"""Testes das travas de entrada: cada uma nasceu de um cenário que passava em silêncio."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import escala, limpeza, travas

EXPORTACAO = pd.Timestamp("2026-12-14 08:00")
BRUTOS = Path(__file__).resolve().parent.parent / "dados" / "brutos"


def tabela_os(**mudancas):
    """Três OS boas; 'mudancas' troca colunas inteiras."""
    colunas = {
        "numero_os": [1, 2, 3], "tag": ["B-101"] * 3, "status": ["Concluída", "Aberta", "Programada"],
        "data_abertura": pd.to_datetime(["2026-12-01", "2026-12-10", "2026-12-14"]),
        "data_programada": pd.to_datetime(["2026-12-02", None, "2027-01-20"]),
        "data_inicio": pd.to_datetime(["2026-12-02", None, None]),
        "data_fim": pd.to_datetime(["2026-12-02", None, None]),
        "horas_estimadas": [4.0, 8.0, 66.0], "horas_reais": [5.0, np.nan, np.nan],
        "tempo_parado_h": [0.0, np.nan, np.nan], "tag_desconhecida": [False] * 3,
    }
    return pd.DataFrame({**colunas, **mudancas})


def tecnicos(horas, codigos=("T1", "T2")):
    return pd.DataFrame({"id_tecnico": list(codigos), "horas_semana": horas})


def plano(dias=30.0, horas=2.0, codigos=("P1", "P2")):
    return pd.DataFrame({"id_plano": list(codigos), "periodicidade_dias": [30.0, dias],
                         "horas_estimadas": [1.0, horas]})


def test_dados_bons_passam():
    travas.conferir_tecnicos(tecnicos([44, 0]))   # 0 = férias
    travas.conferir_plano(plano())
    travas.conferir_os_bruta(tabela_os())
    travas.conferir_valores_os(tabela_os(), EXPORTACAO)   # data programada futura é normal
    assert travas.conferir_suspeitas(tabela_os(), EXPORTACAO, ["1", "2"]) == []


@pytest.mark.parametrize("horas", [np.nan, -44, 440])
def test_horas_do_tecnico_impossiveis_param(horas):
    with pytest.raises(limpeza.ErroDeDados, match="T2"):
        travas.conferir_tecnicos(tecnicos([44, horas]))


def test_tecnicos_repetidos_ausentes_ou_sem_horas_param():
    with pytest.raises(limpeza.ErroDeDados, match="repetido: T1"):
        travas.conferir_tecnicos(tecnicos([44, 44], ["T1", "T1"]))
    with pytest.raises(limpeza.ErroDeDados, match="nenhum técnico"):
        travas.conferir_tecnicos(tecnicos([44, 44]).iloc[:0])
    with pytest.raises(limpeza.ErroDeDados, match="nenhum técnico tem horas"):
        travas.conferir_tecnicos(tecnicos([0, 0]))


@pytest.mark.parametrize("ruim", [{"dias": 0}, {"dias": np.nan}, {"horas": -1}, {"codigos": ("P2", "P2")}])
def test_plano_impossivel_para(ruim):
    with pytest.raises(limpeza.ErroDeDados, match="P2"):
        travas.conferir_plano(plano(**ruim))


def test_os_sem_numero_ou_arquivo_vazio_param():
    with pytest.raises(limpeza.ErroDeDados, match="linha 3"):
        travas.conferir_os_bruta(tabela_os(numero_os=[1, None, 3]))
    with pytest.raises(limpeza.ErroDeDados, match="nenhuma OS"):
        travas.conferir_os_bruta(tabela_os().iloc[:0])


@pytest.mark.parametrize("coluna, valores", [
    ("horas_estimadas", [4, -8, 2]),
    ("horas_estimadas", [4, 9999, 2]),
    ("tempo_parado_h", [0, -500, 0]),
    ("executantes", [1, 1.5, np.nan]),
    ("data_abertura", pd.to_datetime(["2026-12-01", "2062-12-01", "2026-12-10"])),
    ("data_abertura", pd.to_datetime(["2026-12-01", "2026-12-15", "2026-12-10"])),
])
def test_valor_impossivel_na_os_para(coluna, valores):
    with pytest.raises(limpeza.ErroDeDados, match="OS 2"):
        travas.conferir_valores_os(tabela_os(**{coluna: valores}), EXPORTACAO)


def test_exportacao_velha():
    # OS mais nova: 14/12. Em 21/12 são 7 dias (passa); em 22/12, 8 dias (suspeita)
    assert travas.suspeita_de_exportacao_velha(tabela_os(), pd.Timestamp("2026-12-21 09:00")) == []
    assert "14/12/2026" in travas.suspeita_de_exportacao_velha(tabela_os(), pd.Timestamp("2026-12-22"))[0]


def test_os_sumidas_compara_com_a_ultima_execucao():
    os_ = pd.DataFrame({"numero_os": range(1, 96)})           # 1 a 95
    cem = [str(n) for n in range(1, 101)]                     # sumiram 5 de 100: no limite, passa
    assert travas.suspeita_de_os_sumidas(os_, cem) == []
    assert "6 das 100" in travas.suspeita_de_os_sumidas(os_.iloc[1:], cem)[0]
    assert travas.suspeita_de_os_sumidas(os_, []) == []       # primeira execução


def test_tag_fora_do_cadastro_so_conta_as_recentes():
    fora = tabela_os(tag_desconhecida=[False, True, True])
    assert "2 das 3" in travas.suspeita_de_cadastro(fora, EXPORTACAO)[0]
    antigas = tabela_os(tag_desconhecida=[True, False, False],
                        data_abertura=pd.to_datetime(["2025-01-10", "2026-12-10", "2026-12-11"]))
    assert travas.suspeita_de_cadastro(antigas, EXPORTACAO) == []


def test_mesmo_assim_libera_suspeita(capsys):
    fora = tabela_os(tag_desconhecida=[True] * 3)
    with pytest.raises(limpeza.ErroDeDados, match="--mesmo-assim"):
        travas.conferir_suspeitas(fora, EXPORTACAO, [])
    assert len(travas.conferir_suspeitas(fora, EXPORTACAO, [], liberar=True)) == 1
    assert "AVISO" in capsys.readouterr().out


def test_numeros_anteriores_lidos_do_arquivo_gravado(tmp_path):
    caminho = tmp_path / "tratadas.csv"
    assert len(travas.ler_numeros_anteriores(caminho)) == 0
    tabela_os().to_csv(caminho, **limpeza.FORMATO_CSV)
    assert list(travas.ler_numeros_anteriores(caminho)) == ["1", "2", "3"]


def test_arquivo_ausente_tem_mensagem_clara(tmp_path):
    with pytest.raises(limpeza.ErroDeDados, match="não achei o arquivo"):
        limpeza.ler_csv(tmp_path / "ordens_servico.csv")


@pytest.fixture
def entrada(tmp_path):
    """Cópia dos dados de exemplo, para estragar um arquivo por vez."""
    pasta = tmp_path / "brutos"
    shutil.copytree(BRUTOS, pasta)
    return pasta


OBRIGATORIOS = ["ordens_servico.csv", "equipamentos.csv", "tecnicos.csv", "plano_preventiva.csv"]


@pytest.mark.parametrize("nome", OBRIGATORIOS)
def test_arquivo_ausente_diz_o_que_fazer(entrada, nome):
    (entrada / nome).unlink()
    with pytest.raises(limpeza.ErroDeDados) as erro:
        limpeza.ler_dados(entrada)
    mensagem = str(erro.value)
    assert f"não achei o arquivo {entrada / nome}" in mensagem
    assert "exporte" in mensagem and "rode de novo" in mensagem
    assert mensagem.count(nome) == 2   # no caminho e no nome exato que o arquivo deve ter


@pytest.mark.parametrize("conteudo", [b"", b"\xef\xbb\xbf", b"\r\n\r\n"], ids=["0 bytes", "só BOM", "linhas em branco"])
@pytest.mark.parametrize("nome", OBRIGATORIOS)
def test_arquivo_vazio_diz_qual_e_e_o_que_fazer(entrada, nome, conteudo):
    (entrada / nome).write_bytes(conteudo)
    with pytest.raises(limpeza.ErroDeDados, match=f"^{nome}: o arquivo está vazio") as erro:
        limpeza.ler_dados(entrada)
    assert "exporte" in str(erro.value) and "rode de novo" in str(erro.value)


def test_escala_vazia_diz_o_que_fazer(entrada):
    """A escala não vem do sistema: é preenchida à mão, e a rotina roda sem ela."""
    (entrada / "escala.csv").write_bytes(b"")
    with pytest.raises(limpeza.ErroDeDados, match="^escala.csv: o arquivo está vazio") as erro:
        escala.ler(entrada)
    assert "tire o arquivo da pasta" in str(erro.value)


def test_cadastro_e_plano_so_com_cabecalho_param(entrada):
    """O cadastro sem linhas sugeria --mesmo-assim, e o plano sem linhas dava erro em inglês."""
    for nome, falta in [("equipamentos.csv", "nenhum equipamento"), ("plano_preventiva.csv", "nenhum plano")]:
        original = (entrada / nome).read_bytes()
        (entrada / nome).write_bytes(original.splitlines(keepends=True)[0])
        with pytest.raises(limpeza.ErroDeDados, match=f"^{nome}: o arquivo não tem {falta}"):
            _, _, lido, _ = limpeza.ler_dados(entrada)
            travas.conferir_plano(lido)
        (entrada / nome).write_bytes(original)


def test_arquivo_da_ultima_execucao_vazio_diz_o_que_fazer(tmp_path):
    caminho = tmp_path / "ordens_servico_tratadas.csv"
    caminho.write_bytes(b"")
    with pytest.raises(limpeza.ErroDeDados, match="^ordens_servico_tratadas.csv: o arquivo está vazio") as erro:
        travas.ler_numeros_anteriores(caminho)
    assert "apague" in str(erro.value)
