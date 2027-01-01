"""Gravação segura dos arquivos de saída e registro das execuções.

Quatro cuidados:
  - tudo ou nada: os arquivos são escritos com nome temporário e só trocados no fim.
    Se um deles falhar, os da última execução boa continuam inteiros;
  - a versão anterior não se perde: vai para a pasta 'anteriores' (com as anotações do programador);
  - arquivo aberto no Excel não derruba a rotina: grava com outro nome e avisa;
  - execução interrompida deixa rastro: o começo é registrado antes de tudo, porque quem tem a janela
    fechada morre na hora e não consegue avisar.
"""

import os
import re
import shutil
from datetime import datetime

import pandas as pd

# Texto que o Excel trataria como fórmula ao abrir um CSV
INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")

ARQUIVO_REGISTRO = "execucoes.log"
ARQUIVO_ALERTA = "ATENCAO_A_ROTINA_PAROU.txt"


def guardar_versao(caminho):
    """Copia o arquivo atual para 'anteriores', com data e hora no nome. Devolve a cópia."""
    pasta = caminho.parent / "anteriores"
    pasta.mkdir(exist_ok=True)
    copia = pasta / f"{caminho.stem}_{datetime.now():%Y-%m-%d_%Hh%Mm%S}{caminho.suffix}"
    shutil.copy2(caminho, copia)
    return copia


def publicar(temporario, caminho, guardar):
    """Troca o arquivo antigo pelo novo. Devolve o caminho em que ele ficou."""
    copia = None
    try:
        if guardar and caminho.exists():
            copia = guardar_versao(caminho)
        os.replace(temporario, caminho)
    except PermissionError:   # aberto no Excel: o antigo fica como está
        if copia is not None:
            copia.unlink()
        alternativo = caminho.with_name(f"{caminho.stem}_{datetime.now():%Hh%M}{caminho.suffix}")
        os.replace(temporario, alternativo)
        print(f"AVISO: {caminho.name} está aberto (provavelmente no Excel). Salvo como {alternativo.name}.")
        return alternativo
    if copia is not None:
        print(f"{caminho.name} já existia: a versão anterior está em {copia.parent.name}/{copia.name}.")
    return caminho


def entregar(arquivos, guardar=()):
    """Grava vários arquivos: ou todos ficam prontos, ou nenhum é trocado.

    arquivos: lista de (gravar, caminho); 'gravar' recebe um caminho e escreve nele.
    guardar: caminhos cuja versão anterior deve ser guardada.
    Devolve os caminhos finais, na mesma ordem.
    """
    temporarios = []
    try:
        for gravar, caminho in arquivos:
            # A extensão fica no fim: o pandas precisa dela para gravar o Excel
            temporario = caminho.with_name(f"~gravando_{os.getpid()}_{caminho.name}")
            temporarios.append(temporario)
            gravar(temporario)
        return [publicar(temporario, caminho, caminho in guardar)
                for temporario, (_, caminho) in zip(temporarios, arquivos)]
    finally:
        for temporario in temporarios:
            temporario.unlink(missing_ok=True)   # só sobra algum se deu erro


def salvar(gravar, caminho):
    """Um arquivo só, com o mesmo cuidado (usado pela conferência e pela preditiva)."""
    return entregar([(gravar, caminho)])[0]


def proteger_formulas(tabela):
    """Para CSV: põe um apóstrofo antes de texto que o Excel abriria como fórmula."""
    def proteger(valor):
        return "'" + valor if isinstance(valor, str) and valor.startswith(INICIO_DE_FORMULA) else valor

    tabela = tabela.copy()
    for coluna in tabela.columns:
        if not (pd.api.types.is_numeric_dtype(tabela[coluna])
                or pd.api.types.is_datetime64_any_dtype(tabela[coluna])):
            tabela[coluna] = tabela[coluna].map(proteger, na_action="ignore")
    return tabela


# ---------------------------------------------------------------------------
# Registro: a tarefa agendada roda sem ninguém olhando o terminal
# ---------------------------------------------------------------------------

def execucao_sem_fim(registro):
    """Data e hora da última execução do registro, se ela começou e não terminou. Senão, None."""
    if not registro.exists():
        return None
    texto = registro.read_text(encoding="utf-8", errors="replace")
    # Só as linhas que começam com data e hora: o detalhe de uma falha ocupa várias linhas
    marcas = re.findall(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \| (\S+) \|", texto, flags=re.MULTILINE)
    return marcas[-1][0] if marcas and marcas[-1][1] == "COMEÇOU" else None


def registrar_inicio(pasta):
    """Anota o começo da execução, já com o alerta; o fim (registrar_execucao) troca ou apaga o alerta.

    Se a execução anterior começou e não terminou, avisa no terminal e no registro.
    Nunca derruba a rotina: se não der para gravar o registro, só avisa.
    """
    agora = datetime.now()
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        sem_fim = execucao_sem_fim(pasta / ARQUIVO_REGISTRO)
        with open(pasta / ARQUIVO_REGISTRO, "a", encoding="utf-8") as arquivo:
            if sem_fim:
                aviso = (f"a execução anterior, começada em {datetime.fromisoformat(sem_fim):%d/%m/%Y %H:%M}, não "
                         "terminou: a janela foi fechada, o computador foi desligado ou ela ainda está rodando")
                arquivo.write(f"{agora:%Y-%m-%d %H:%M:%S} | INTERROMPIDA | {aviso}\n")
                print(f"AVISO: {aviso}.")
            arquivo.write(f"{agora:%Y-%m-%d %H:%M:%S} | COMEÇOU | \n")
        (pasta / ARQUIVO_ALERTA).write_text(
            f"A rotina começou em {agora:%d/%m/%Y %H:%M} e ainda não terminou.\n\n"
            "Se ela está rodando, espere: este arquivo some quando os novos ficam prontos.\n"
            "Se já passaram alguns minutos, ela foi interrompida (janela fechada ou computador desligado): "
            "os arquivos desta pasta podem ser de uma execução anterior. Rode de novo.\n", encoding="utf-8-sig")
    except OSError as erro:
        print(f"AVISO: não consegui gravar o registro da execução ({erro}).")


def registrar_execucao(pasta, resultado, detalhe=""):
    """Acrescenta a execução em execucoes.log e cria (ou apaga) o arquivo de alerta.

    Nunca derruba a rotina: se não der para gravar o registro, só avisa.
    """
    agora = datetime.now()
    alerta = pasta / ARQUIVO_ALERTA
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        with open(pasta / ARQUIVO_REGISTRO, "a", encoding="utf-8") as arquivo:
            arquivo.write(f"{agora:%Y-%m-%d %H:%M:%S} | {resultado} | {detalhe.strip()}\n")
        if resultado == "OK":
            alerta.unlink(missing_ok=True)
        else:
            alerta.write_text(f"A rotina de {agora:%d/%m/%Y %H:%M} parou. Os arquivos desta pasta são de uma "
                              f"execução anterior.\n\n{detalhe.strip()}\n", encoding="utf-8-sig")
    except OSError as erro:
        print(f"AVISO: não consegui gravar o registro da execução ({erro}).")
