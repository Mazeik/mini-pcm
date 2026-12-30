"""Testes do que muda de uma empresa para outra: colunas, valores, feriados e dados do gerador."""

import pandas as pd
import pytest

from src import calendario, gerar_dados, limpeza, preventivas
from src import programacao as prog

SEGUNDA = pd.Timestamp("2026-12-21")
NATAL = pd.Timestamp("2026-12-25")   # sexta-feira


@pytest.fixture
def natal(monkeypatch):
    monkeypatch.setattr(calendario, "DIAS_FERIADOS", [NATAL])


def test_colunas_da_empresa_sao_convertidas(tmp_path):
    caminho = tmp_path / "ordens_servico.csv"
    caminho.write_text("Nº da Ordem;Abertura\n10;07/12/2026 08:00\n", encoding="utf-8")
    tabela = limpeza.ler_csv(caminho, ["data_abertura"], ["numero_os", "data_abertura"],
                             {"Nº da Ordem": "numero_os", "Abertura": "data_abertura"})
    assert tabela.loc[0, "numero_os"] == 10
    assert tabela.loc[0, "data_abertura"] == pd.Timestamp("2026-12-07 08:00")


def test_conversao_que_repete_coluna_para(tmp_path):
    caminho = tmp_path / "ordens_servico.csv"
    caminho.write_text("OS;numero_os\n1;2\n", encoding="utf-8")
    with pytest.raises(limpeza.ErroDeDados, match="repetidas"):
        limpeza.ler_csv(caminho, renomear={"OS": "numero_os"})


def test_valores_da_empresa(monkeypatch):
    monkeypatch.setattr(limpeza, "VALORES_DA_EMPRESA",
                        {"status": {"Encerrada": "Concluída"}, "prioridade": {"Alta": 2},
                         "especialidade": {"Mec": "mecânica"}})
    tabela = pd.DataFrame({"numero_os": [1, 2], "status": ["ENCERRADA", "Aberta"], "prioridade": ["alta", "3"],
                           "especialidade": ["MEC", "Elétrica"]})
    resultado = limpeza.padronizar_valores(tabela, [])
    assert list(resultado["status"]) == ["Concluída", "Aberta"]
    assert list(resultado["prioridade"]) == [2, "3"]
    assert list(resultado["especialidade"]) == ["mecânica", "elétrica"]


def test_conversao_para_valor_que_nao_existe_para(monkeypatch):
    monkeypatch.setattr(limpeza, "VALORES_DA_EMPRESA", {"status": {"Encerrada": "Fechada"}})
    with pytest.raises(limpeza.ErroDeDados, match="Fechada"):
        limpeza.padronizar_valores(pd.DataFrame({"numero_os": [1], "status": ["Encerrada"]}), [])


@pytest.mark.usefixtures("planta_2_turnos")   # a conta à mão supõe 96 h por semana
def test_feriado_sai_das_horas_de_operacao(natal):
    # semana de 96 h menos as 16 h da sexta
    assert calendario.horas_de_operacao_entre(SEGUNDA, SEGUNDA + pd.Timedelta(days=7)) == 80
    # quinta 20h a sábado 8h: 2 h na quinta + 2 h no sábado
    assert calendario.horas_de_operacao_entre(pd.Timestamp("2026-12-24 20:00"), pd.Timestamp("2026-12-26 08:00")) == 4


def test_feriado_nao_recebe_os(natal):
    jornada = prog.jornada_da_semana(SEGUNDA)
    assert jornada == [8, 8, 8, 8, 0, 4]
    tecnicos = pd.DataFrame({"id_tecnico": ["T1"], "nome": ["Fulano"], "especialidade": ["mecânica"],
                             "horas_semana": [44]})
    capacidade = prog.capacidade_dos_tecnicos(tecnicos, 1.0, jornada)
    assert capacidade.loc[0, "capacidade_h"] == pytest.approx(36)
    # OS prometida para o feriado, com 4 h: vai para o sábado
    detalhe = pd.DataFrame({"numero_os": ["1"], "id_tecnico": ["T1"], "horas_por_tecnico": [4.0], "dia_fixo": [4.0],
                            "tag": ["B-101"], "descricao": ["x"], "prioridade": [3]})
    por_dia = prog.distribuir_por_dia(detalhe, capacidade, SEGUNDA, jornada)
    assert list(por_dia["dia"]) == ["Sáb"]
    avisos = prog.avisos_de_data(por_dia, pd.DataFrame({"numero_os": ["1"], "aviso_data": [""]}))
    assert "feriado" in avisos.loc[0, "detalhe"]


def test_semana_inteira_de_feriado_nao_quebra():
    assert prog.grade_vazia(0.0, [0] * 6) == [0.0] * 6


def test_preventiva_no_feriado_recua(natal, monkeypatch):
    assert preventivas.tirar_do_feriado(NATAL, SEGUNDA) == NATAL - pd.Timedelta(days=1)
    monkeypatch.setattr(calendario, "DIAS_FERIADOS", [SEGUNDA])
    assert preventivas.tirar_do_feriado(SEGUNDA, SEGUNDA) == SEGUNDA + pd.Timedelta(days=1)


def test_gerador_nao_apaga_dados_que_nao_sao_os_de_exemplo(tmp_path):
    nova, atual = tmp_path / "nova", tmp_path / "atual"
    nova.mkdir()
    atual.mkdir()
    (nova / "tecnicos.csv").write_bytes(b"exemplo\r\n")
    (atual / "tecnicos.csv").write_bytes(b"exemplo\n")
    gerar_dados.gravar_sem_perder(nova, atual)               # só muda o fim de linha: pode
    (atual / "tecnicos.csv").write_bytes(b"dados reais\n")
    with pytest.raises(SystemExit, match="tecnicos.csv"):
        gerar_dados.gravar_sem_perder(nova, atual)
    assert (atual / "tecnicos.csv").read_bytes() == b"dados reais\n"
    gerar_dados.gravar_sem_perder(nova, atual, sobrescrever=True)
    assert (atual / "tecnicos.csv").read_bytes() == b"exemplo\r\n"
