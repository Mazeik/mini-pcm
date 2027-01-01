"""Janela fechada no meio: a execução morre sem avisar, então quem avisa é o que ela deixou no começo."""

import os
import shutil
import subprocess
import sys
import time

import pytest

import main as rotina
from src import arquivos


def registro(pasta):
    caminho = pasta / arquivos.ARQUIVO_REGISTRO
    return caminho.read_text(encoding="utf-8") if caminho.exists() else ""


def alerta(pasta):
    return pasta / arquivos.ARQUIVO_ALERTA


def alerta_de_inicio(pasta):
    return alerta(pasta).exists() and "não terminou" in alerta(pasta).read_text(encoding="utf-8-sig")


@pytest.fixture
def na_pasta(tmp_path, monkeypatch):
    """main.py gravando em tmp_path, com a rotina trocada por uma função rápida."""
    def preparar(rotina_falsa, *opcoes):
        monkeypatch.setattr(rotina, "SAIDAS", tmp_path)
        monkeypatch.setattr(rotina, "main", rotina_falsa)
        monkeypatch.setattr(sys, "argv", ["main.py", *opcoes])
        return tmp_path
    return preparar


def test_processo_morto_no_meio_deixa_alerta_e_a_proxima_avisa(tmp_path):
    """O caso real: a rotina inteira, morta à força, como o Windows faz ao fechar a janela."""
    for item in ["main.py", "src", "dados"]:
        origem = rotina.RAIZ / item
        copiar = shutil.copytree if origem.is_dir() else shutil.copy2
        copiar(origem, tmp_path / item)
    saidas = tmp_path / "saidas"
    comando = [sys.executable, str(tmp_path / "main.py"), "--foto", "2026-12-14"]

    processo = subprocess.Popen(comando, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    limite = time.monotonic() + 60
    while not alerta_de_inicio(saidas) and processo.poll() is None and time.monotonic() < limite:
        time.sleep(0.02)
    assert processo.poll() is None, "a rotina acabou sem registrar o começo"
    processo.kill()
    processo.wait()

    assert "COMEÇOU" in registro(saidas)
    assert "não terminou" in alerta(saidas).read_text(encoding="utf-8-sig")
    assert not list(saidas.glob("*.xlsx"))

    ambiente = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    seguinte = subprocess.run(comando, capture_output=True, text=True, encoding="utf-8", env=ambiente)
    assert seguinte.returncode == 0
    assert "AVISO: a execução anterior" in seguinte.stdout and "não terminou" in seguinte.stdout
    assert "INTERROMPIDA" in registro(saidas)
    assert not alerta(saidas).exists()


@pytest.mark.parametrize("fim", ["OK", "PAROU", "FALHOU"])
def test_execucao_que_terminou_nao_gera_aviso(tmp_path, capsys, fim):
    arquivos.registrar_inicio(tmp_path)
    # o detalhe tem várias linhas: nenhuma delas pode ser confundida com o começo de uma execução
    arquivos.registrar_execucao(tmp_path, fim, "linha 1\n  COMEÇOU | linha 2\nlinha 3")
    arquivos.registrar_inicio(tmp_path)
    assert "INTERROMPIDA" not in registro(tmp_path)
    assert "AVISO" not in capsys.readouterr().out


def test_duas_interrupcoes_seguidas_ficam_no_registro(tmp_path):
    for _ in range(3):
        arquivos.registrar_inicio(tmp_path)
    assert registro(tmp_path).count("INTERROMPIDA") == 2


def test_registro_de_versao_antiga_nao_gera_aviso(tmp_path):
    (tmp_path / arquivos.ARQUIVO_REGISTRO).write_text("2026-12-31 07:00:00 | OK | 64 OS\n", encoding="utf-8")
    arquivos.registrar_inicio(tmp_path)
    assert "INTERROMPIDA" not in registro(tmp_path)


def test_sem_poder_gravar_o_registro_a_rotina_segue(tmp_path, capsys):
    (tmp_path / arquivos.ARQUIVO_REGISTRO).mkdir()   # nem ler nem gravar
    arquivos.registrar_inicio(tmp_path)
    assert "não consegui gravar o registro" in capsys.readouterr().out


def test_ctrl_c_deixa_o_alerta(na_pasta):
    def interromper(argumentos):
        raise KeyboardInterrupt
    pasta = na_pasta(interromper)
    with pytest.raises(KeyboardInterrupt):
        rotina.executar()
    assert "não terminou" in alerta(pasta).read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("opcao", ["--help", "--opcao-errada"])
def test_ajuda_ou_comando_errado_nao_conta_como_execucao(na_pasta, opcao):
    pasta = na_pasta(lambda argumentos: "ok", opcao)
    with pytest.raises(SystemExit):
        rotina.executar()
    assert list(pasta.iterdir()) == []


def test_comando_errado_sem_janela_fica_no_alerta(na_pasta, monkeypatch):
    """Na tarefa agendada com pythonw.exe, a mensagem do argparse não aparece em lugar nenhum."""
    pasta = na_pasta(lambda argumentos: "ok", "--programar", "atul")
    monkeypatch.setattr(sys, "stderr", None)
    with pytest.raises(SystemExit):
        rotina.executar()
    assert "opção inválida no comando: --programar atul" in alerta(pasta).read_text(encoding="utf-8-sig")


def test_roda_sem_janela(na_pasta, monkeypatch):
    """O pythonw.exe do README não tem terminal: sys.stdout e sys.stderr são None."""
    def com_print(argumentos):
        print("texto que ninguém vê")
        return "64 OS"
    pasta = na_pasta(com_print)
    arquivos.registrar_inicio(pasta)   # a anterior não terminou: o aviso também usa print
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    rotina.executar()
    assert "INTERROMPIDA" in registro(pasta) and "| OK | 64 OS" in registro(pasta)
    assert not alerta(pasta).exists()
