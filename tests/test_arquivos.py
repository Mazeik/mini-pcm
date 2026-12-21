"""Testes da gravação segura e do registro das execuções."""

import os

import pandas as pd
import pytest
from openpyxl import load_workbook

from src import arquivos, relatorio


def texto(conteudo):
    return lambda caminho: caminho.write_text(conteudo, encoding="utf-8")


def quebra(caminho):
    caminho.write_text("meio arq", encoding="utf-8")
    raise OSError("disco cheio")


def test_se_um_falha_nenhum_e_trocado(tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("bom")
    with pytest.raises(OSError):
        arquivos.entregar([(texto("novo"), a), (quebra, b)])
    assert a.read_text() == "bom"
    assert os.listdir(tmp_path) == ["a.csv"]   # nenhum temporário esquecido


def test_versao_anterior_e_guardada(tmp_path):
    a = tmp_path / "a.csv"
    a.write_text("com anotação", encoding="utf-8")
    arquivos.entregar([(texto("novo"), a)], guardar=[a])
    assert a.read_text() == "novo"
    assert [c.read_text(encoding="utf-8") for c in (tmp_path / "anteriores").iterdir()] == ["com anotação"]


def test_arquivo_aberto_no_excel_grava_com_outro_nome(tmp_path, monkeypatch):
    a = tmp_path / "a.csv"
    a.write_text("aberto")
    trocar = os.replace

    def trocar_com_trava(origem, destino):
        if destino == a:
            raise PermissionError("aberto")
        trocar(origem, destino)

    monkeypatch.setattr(arquivos.os, "replace", trocar_com_trava)
    [final] = arquivos.entregar([(texto("novo"), a)], guardar=[a])
    assert final != a and final.read_text() == "novo"
    assert a.read_text() == "aberto"
    assert list((tmp_path / "anteriores").iterdir()) == []


def test_formula_no_csv_vira_texto():
    tabela = pd.DataFrame({"descricao": ["=1+1", "bomba", None], "horas": [-1.0, 2.0, 3.0]})
    protegida = arquivos.proteger_formulas(tabela)
    assert list(protegida["descricao"].iloc[:2]) == ["'=1+1", "bomba"]
    assert list(protegida["horas"]) == [-1.0, 2.0, 3.0]


def test_formula_e_caractere_invalido_no_excel(tmp_path):
    tabela = pd.DataFrame({"descricao": ['=HYPERLINK("http://x","y")', "bomba\x0bvazando", "#N/A"], "horas": [1, 2, 3]})
    caminho = tmp_path / "t.xlsx"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        relatorio.escrever_tabela(writer, "Aba", tabela, linha=2, titulo="T")
    ws = load_workbook(caminho)["Aba"]
    assert ws["A3"].value.startswith("=HYPERLINK") and ws["A3"].quotePrefix
    # no arquivo gravado a célula é texto (compartilhado), sem a marca de fórmula <f>
    import zipfile
    assert b"<f>" not in zipfile.ZipFile(caminho).read("xl/worksheets/sheet1.xml")
    assert ws["A4"].value == "bomba vazando"
    assert ws["B4"].value == 2


def test_alerta_aparece_na_falha_e_some_no_sucesso(tmp_path):
    arquivos.registrar_execucao(tmp_path, "PAROU", "exportação velha")
    alerta = tmp_path / arquivos.ARQUIVO_ALERTA
    assert "exportação velha" in alerta.read_text(encoding="utf-8-sig")
    arquivos.registrar_execucao(tmp_path, "OK", "65 OS")
    assert not alerta.exists()
    registro = (tmp_path / arquivos.ARQUIVO_REGISTRO).read_text(encoding="utf-8")
    assert "PAROU" in registro and "OK" in registro
