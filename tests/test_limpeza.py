"""Testes das regras de limpeza mais importantes."""

import argparse

import numpy as np
import pandas as pd
import pytest

from src import limpeza


def test_padronizar_tags():
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3, 4, 5, 6],
        "tag": ["B101", "b-101 ", " B-101", "b101", "TQ-101", "XX-9"],
    })
    log = []
    resultado = limpeza.padronizar_tags(tabela, ["B-101", "TQ-101"], log)

    assert list(resultado["tag"]) == ["B-101", "B-101", "B-101", "B-101", "TQ-101", "XX-9"]
    assert list(resultado["tag_corrigida"]) == [True, True, True, True, False, False]
    assert list(resultado["tag_desconhecida"]) == [False, False, False, False, False, True]
    assert log[0]["linhas_afetadas"] == 4


def test_remover_duplicadas_mantem_a_primeira():
    tabela = pd.DataFrame({"numero_os": [1, 2, 2, 3], "tag": ["B-101", "B-102", "B-102", "B-103"]})
    resultado, removidas = limpeza.remover_duplicadas(tabela, [])
    assert list(resultado["numero_os"]) == [1, 2, 3]
    assert len(removidas) == 1


def test_corrigir_datas_invertidas():
    tabela = pd.DataFrame({
        "numero_os": [1, 2],
        "data_inicio": pd.to_datetime(["2025-01-06 10:00", "2025-01-06 08:00"]),
        "data_fim": pd.to_datetime(["2025-01-06 08:00", "2025-01-06 09:00"]),
    })
    resultado = limpeza.corrigir_datas_invertidas(tabela, [])
    assert resultado.loc[0, "data_inicio"] == pd.Timestamp("2025-01-06 08:00")
    assert resultado.loc[0, "data_fim"] == pd.Timestamp("2025-01-06 10:00")
    assert list(resultado["datas_invertidas"]) == [True, False]


def test_marcar_horas_absurdas():
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3],
        "horas_estimadas": [2.0, 2.0, 2.0],
        "horas_reais": [2.5, 200.0, np.nan],
    })
    resultado = limpeza.marcar_horas_absurdas(tabela, [])
    assert list(resultado["horas_absurdas"]) == [False, True, False]


def test_marcar_descricoes_inuteis():
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3, 4],
        "descricao": ["Feito.", "MANUTENÇÃO", "bomba B-101 vazando no selo, trocado selo", "ok"],
    })
    resultado = limpeza.marcar_descricoes_inuteis(tabela, [])
    assert list(resultado["descricao_inutil"]) == [True, True, False, True]


def test_problemas_novos_so_da_semana():
    # Semana de 03/02 a 09/02/2025.
    #   1: aberta na semana -> novo
    #   2: aberta antes, concluída na semana -> novo
    #   3: aberta e concluída antes -> já apareceu em relatório passado
    #   4: aberta depois da semana -> fica para o próximo relatório
    problemas = pd.DataFrame({
        "numero_os": [1, 2, 3, 4],
        "data_abertura": pd.to_datetime(["2025-02-04", "2025-01-20", "2025-01-10", "2025-02-10"]),
        "data_fim": pd.to_datetime([None, "2025-02-08", "2025-01-12", None]),
    })
    novos = limpeza.problemas_novos(problemas, pd.Timestamp("2025-02-03"), pd.Timestamp("2025-02-10"))
    assert list(novos["numero_os"]) == [1, 2]


def test_marcar_sem_horas_estimadas_aparece_na_aba_qualidade():
    # Só conta OS que ainda vai ser feita: a 3 (concluída) e a 4 (cancelada) não.
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3, 4, 5],
        "status": ["Aberta", "Programada", "Concluída", "Cancelada", "Aberta"],
        "horas_estimadas": [np.nan, 0.0, np.nan, 0.0, 2.0],
    })
    resultado = limpeza.marcar_sem_horas_estimadas(tabela, [])
    assert list(resultado["sem_horas_estimadas"]) == [True, True, False, False, False]

    marcadas = [coluna for coluna, _ in limpeza.MARCACOES]
    assert "sem_horas_estimadas" in marcadas and "numero_os_repetido" in marcadas


def test_marcar_paradas_sem_duracao():
    # 1: falha concluída sem tempo parado -> marca. 2: tempo zero vale como vazio -> marca.
    # 3: tempo preenchido, 4: não parou (N) e 5: ainda aberta -> não marca.
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3, 4, 5],
        "tipo": "Corretiva",
        "parada_equipamento": ["S", "S", "S", "N", "S"],
        "status": ["Concluída", "Concluída", "Concluída", "Concluída", "Aberta"],
        "tempo_parado_h": [np.nan, 0.0, 2.0, 0.0, np.nan],
    })
    resultado = limpeza.marcar_paradas_sem_duracao(tabela, [])
    assert list(resultado["parada_sem_duracao"]) == [True, True, False, False, False]
    assert "parada_sem_duracao" in [coluna for coluna, _ in limpeza.MARCACOES]


# ---------------------------------------------------------------------------
# Arquivo que não veio do gerador (Etapa 6 das correções)
# ---------------------------------------------------------------------------

def test_le_ansi_e_datas_brasileiras(tmp_path):
    # ANSI (cp1252) com acento; 03/04/2026 é 3 de abril, não 4 de março
    arquivo = tmp_path / "os.csv"
    arquivo.write_bytes("descricao;data\nmanutenção;03/04/2026 07:30\nx;2026-04-03\ny;\n".encode("cp1252"))
    tabela = limpeza.ler_csv(arquivo, ["data"])
    assert tabela.loc[0, "descricao"] == "manutenção"
    assert tabela.loc[0, "data"] == pd.Timestamp("2026-04-03 07:30")
    assert tabela.loc[1, "data"] == pd.Timestamp("2026-04-03")
    assert pd.isna(tabela.loc[2, "data"])


@pytest.mark.parametrize("valor", ["31/02/2026", "03/04/26", "04-03-2026", "ontem"])
def test_data_ilegivel_para_com_coluna_linha_e_valor(tmp_path, valor):
    arquivo = tmp_path / "os.csv"
    arquivo.write_text(f"data_abertura\n01/04/2026\n{valor}\n", encoding="utf-8")
    with pytest.raises(limpeza.ErroDeDados, match=f"coluna data_abertura, linha 3: '{valor}'"):
        limpeza.ler_csv(arquivo, ["data_abertura"])


def test_colunas_que_faltam_sao_listadas(tmp_path):
    arquivo = tmp_path / "tecnicos.csv"
    arquivo.write_text("id_tecnico;nome\nT01;Ana\n", encoding="utf-8")
    with pytest.raises(limpeza.ErroDeDados) as erro:
        limpeza.ler_csv(arquivo, obrigatorias=limpeza.COLUNAS_OBRIGATORIAS["tecnicos"])
    assert "especialidade" in str(erro.value) and "horas_semana" in str(erro.value)


def test_validar_cadastro():
    ok = limpeza.validar_cadastro(pd.DataFrame({"tag": ["B-101", "B-102"], "criticidade": ["a ", None]}))
    assert ok.loc[0, "criticidade"] == "A" and pd.isna(ok.loc[1, "criticidade"])
    for tags, criticidades in ([["B-101", "B-101"], ["A", "A"]], [["B-101", "B-102"], ["A", "X"]]):
        with pytest.raises(limpeza.ErroDeDados):
            limpeza.validar_cadastro(pd.DataFrame({"tag": tags, "criticidade": criticidades}))


def test_validar_os_abertas():
    base = {"numero_os": [1, 2], "status": ["Aberta", "Concluída"],
            "data_abertura": [pd.Timestamp("2026-01-05"), pd.NaT], "prioridade": [3, np.nan]}
    # a OS concluída pode estar incompleta: não trava a rotina
    limpeza.validar_os_abertas(pd.DataFrame(base))
    for campo, valor in (("prioridade", 5), ("prioridade", np.nan), ("data_abertura", pd.NaT)):
        tabela = pd.DataFrame(base)
        tabela.loc[0, campo] = valor
        with pytest.raises(limpeza.ErroDeDados, match="OS 1"):
            limpeza.validar_os_abertas(tabela)


# ---------------------------------------------------------------------------
# Revisão da parada 2: grafia, números e datas do comando
# ---------------------------------------------------------------------------

def test_grafia_diferente_vira_a_do_projeto():
    tabela = pd.DataFrame({
        "numero_os": [1, 2, 3], "status": ["Concluida", "ABERTA", "Em execucao"],
        "tipo": ["CORRETIVA", "preventiva ", "Melhoria"], "parada_equipamento": ["Sim", "não", None],
        "especialidade": ["Mecânica", "ELETRICA", "Caldeiraria"],
    })
    log = []
    resultado = limpeza.padronizar_valores(tabela, log)
    assert list(resultado["status"]) == ["Concluída", "Aberta", "Em execução"]
    assert list(resultado["tipo"]) == ["Corretiva", "Preventiva", "Melhoria"]
    assert list(resultado["parada_equipamento"][:2]) == ["S", "N"] and pd.isna(resultado["parada_equipamento"][2])
    assert list(resultado["especialidade"]) == ["mecânica", "elétrica", "caldeiraria"]
    assert {linha["regra"]: linha["linhas_afetadas"] for linha in log}["Padronizar a grafia de 'status'"] == 3


@pytest.mark.parametrize("coluna, valor", [("status", "Encerrada"), ("status", None), ("tipo", "Outro"),
                                           ("parada_equipamento", "talvez")])
def test_valor_desconhecido_para_a_rotina(coluna, valor):
    tabela = pd.DataFrame({"numero_os": [7], "status": ["Aberta"], "tipo": ["Corretiva"], "parada_equipamento": ["S"]})
    tabela[coluna] = [valor]
    with pytest.raises(limpeza.ErroDeDados, match=f"OS 7: {coluna}"):
        limpeza.padronizar_valores(tabela, [])


def test_converter_numeros():
    coluna = pd.Series(["8,5", "8.5", "1.234,5", "0.125", " 3 ", ""], name="horas")
    numeros = limpeza.converter_numeros(coluna, "x.csv")
    assert list(numeros[:5]) == [8.5, 8.5, 1234.5, 0.125, 3.0] and pd.isna(numeros[5])


@pytest.mark.parametrize("valor", ["3h", "abc", "1.234", "1,234.5"])   # 1.234: mil ou um vírgula dois?
def test_numero_ilegivel_para_com_linha_e_valor(valor):
    with pytest.raises(limpeza.ErroDeDados, match="coluna horas, linha 3"):
        limpeza.converter_numeros(pd.Series(["2,0", valor], name="horas"), "x.csv")


def test_data_do_comando_nunca_troca_dia_e_mes():
    assert limpeza.ler_data_argumento("07/12/2026") == pd.Timestamp("2026-12-07")
    assert limpeza.ler_data_argumento("2026-12-07") == pd.Timestamp("2026-12-07")
    with pytest.raises(argparse.ArgumentTypeError):
        limpeza.ler_data_argumento("12-07-2026")


def test_concluida_sem_data_fim_e_marcada_e_continua_na_lista_da_semana():
    # 1: concluída sem fim -> marca. 2: aberta (normal não ter fim). 3: concluída com fim.
    tabela = pd.DataFrame({"numero_os": [1, 2, 3], "status": ["Concluída", "Aberta", "Concluída"],
                           "data_fim": [pd.NaT, pd.NaT, pd.Timestamp("2025-02-04")]})
    assert list(limpeza.marcar_sem_data_fim(tabela, [])["sem_data_fim"]) == [True, False, False]

    # Aberta há 3 semanas: ainda aparece na semana de 03/02. Aberta há 1 ano: só no histórico.
    problemas = pd.DataFrame({"numero_os": [1, 2], "problema": "OS concluída sem data de fim",
                              "data_abertura": pd.to_datetime(["2025-01-15", "2024-02-01"]), "data_fim": pd.NaT})
    novos = limpeza.problemas_novos(problemas, pd.Timestamp("2025-02-03"), pd.Timestamp("2025-02-10"))
    assert list(novos["numero_os"]) == [1]
