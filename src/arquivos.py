"""Gravação segura de arquivos de saída (usada pelo main.py e pela preditiva)."""

from datetime import datetime


def salvar(gravar, caminho):
    """Grava o arquivo. Se ele estiver aberto no Excel, grava com outro nome e avisa.

    Sem isso, um relatório esquecido aberto derruba a execução semanal inteira.
    'gravar' é uma função que recebe o caminho e grava o arquivo nele.
    """
    try:
        gravar(caminho)
        return caminho
    except PermissionError:
        alternativo = caminho.with_name(f"{caminho.stem}_{datetime.now():%Hh%M}{caminho.suffix}")
        gravar(alternativo)
        print(f"AVISO: {caminho.name} está aberto (provavelmente no Excel). Salvo como {alternativo.name}.")
        return alternativo
