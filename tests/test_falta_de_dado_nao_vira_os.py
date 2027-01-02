"""Falta de dado na exportação não pode virar OS a abrir (02/01/2027).

A regra: só vai para o arquivo de OS a abrir a preventiva que vence na semana e sem sinal de que já foi feita. A
atrasada e a que não tem execução registrada ficam na planilha, para conferir. Os testes da rotina rodam do CSV de entrada ao CSV de saída, para pegar o erro onde quer que ele volte.
"""

from functools import partial

import numpy as np
import pandas as pd
import pytest

import main as rotina
from src import preventivas as prev
from src import relatorio
from tests.test_antes_dos_dados_reais import csv_de_os_a_abrir, linhas_da_secao
from tests.test_dados_ruins import rodar, texto_da_aba  # noqa: F401
from tests.test_textos_da_verificacao import LEGAL, decisoes_de, pequena, prometida  # noqa: F401

FORMATO = {"sep": ";", "decimal": ",", "encoding": "utf-8-sig"}
PLANO = pd.read_csv(rotina.RAIZ / "dados" / "brutos" / "plano_preventiva.csv", **FORMATO)
EQUIPAMENTOS = pd.read_csv(rotina.RAIZ / "dados" / "brutos" / "equipamentos.csv", **FORMATO)
OS = pd.read_csv(rotina.RAIZ / "dados" / "brutos" / "ordens_servico.csv", **FORMATO)
CERTAS = {"PP-075", "PP-076"}          # as que a base completa manda abrir
# Limite conhecido: a preventiva vence mesmo nesta semana, e o que faltou na exportação foi a OS dela aberta há poucos dias
# (ainda em aberto ou feita antes do prazo). Nada no arquivo mostra isso.
COM_OS_RECENTE = set(OS.loc[(OS["tipo"] == "Preventiva") & (OS["data_abertura"] >= "2026-11-30"), "id_plano"].dropna())


@pytest.fixture(autouse=True)
def otimizacao_curta(monkeypatch):
    """Com 90 preventivas a mais, a otimização usa os 60 s inteiros. Aqui não importa qual programação ela acha."""
    monkeypatch.setattr(rotina.programacao, "programar_otimizado", partial(rotina.programacao.programar_otimizado, segundos=4))


def feitas(os_):
    return (os_["tipo"] == "Preventiva") & (os_["status"] == "Concluída")


def da_ultima_semana(os_):
    return os_[feitas(os_) & (os_["data_fim"] >= "2026-12-07")].index


def do_plano(os_, coluna, valor):
    """Preventivas dos planos em que a coluna tem o valor ('area' vem do cadastro de equipamentos)."""
    planos = PLANO.merge(EQUIPAMENTOS[["tag", "area"]], on="tag")
    return (os_["tipo"] == "Preventiva") & os_["id_plano"].isin(planos.loc[planos[coluna] == valor, "id_plano"])


def so_canceladas(os_):
    marca = os_["tipo"] == "Preventiva"
    os_.loc[marca, "status"] = "Cancelada"
    os_.loc[marca, ["data_inicio", "data_fim", "horas_reais"]] = np.nan
    return os_


def mudar_feitas(coluna, valor, quantas=None):
    def mudar(os_):
        os_.loc[da_ultima_semana(os_)[:quantas], coluna] = valor
        return os_
    return mudar


def sem_as_recentes(desde, area=None):
    """Tira as preventivas abertas a partir de 'desde': os planos delas parecem atrasados."""
    return lambda os_: os_[~((os_["tipo"] == "Preventiva") & (os_["data_abertura"] >= desde)
                             & (True if area is None else do_plano(os_, "area", area)))]


SEM_PREVENTIVA_FEITA = {
    "nenhuma preventiva": lambda os_: os_[os_["tipo"] != "Preventiva"],
    "só canceladas": so_canceladas,
    "só em aberto": lambda os_: os_[~feitas(os_)],
}
COM_PARTE = {
    "sem as de uma área": lambda os_: os_[~do_plano(os_, "area", "Mistura")],
    "sem as de uma especialidade": lambda os_: os_[~do_plano(os_, "especialidade", "lubrificação")],
    "sem as de uma periodicidade": lambda os_: os_[~do_plano(os_, "periodicidade_dias", 30)],
    "sem as dos últimos 3 meses": sem_as_recentes("2026-09-14"),
    "sem as das últimas 2 semanas": sem_as_recentes("2026-11-30"),
    "sem as recentes de uma área": sem_as_recentes("2026-09-14", "Mistura"),
    "feitas gravadas como Corretiva": mudar_feitas("tipo", "Corretiva", 5),
    "feitas gravadas como canceladas": mudar_feitas("status", "Cancelada", 5),
    "feitas sem o código do plano": mudar_feitas("id_plano", None, 5),
    "feitas com o código de outra máquina": mudar_feitas("id_plano", "PP-001", 5),
}


SEM_OS_RECENTES = ["sem as dos últimos 3 meses", "sem as das últimas 2 semanas", "sem as recentes de uma área"]


# --- A regra geral, do arquivo de entrada ao arquivo de saída -------------------------------------------------------------

def test_base_completa_manda_abrir_so_as_duas(rodar, tmp_path):  # noqa: F811
    _, tela = rodar()
    assert set(csv_de_os_a_abrir(tmp_path)["id_plano"]) == CERTAS
    assert "fora do CSV" not in tela and "preventiva concluída na exportação" not in tela


@pytest.mark.parametrize("caso", {**SEM_PREVENTIVA_FEITA, **COM_PARTE})
def test_dado_que_falta_nao_vira_os(rodar, tmp_path, caso):  # noqa: F811
    estragar = {**SEM_PREVENTIVA_FEITA, **COM_PARTE}[caso]
    abas, tela = rodar(estragar)
    arquivo = set(csv_de_os_a_abrir(tmp_path)["id_plano"])
    a_mais = arquivo - CERTAS
    assert a_mais <= COM_OS_RECENTE if caso in SEM_OS_RECENTES else not a_mais, f"{len(a_mais)} OS a mais"
    # Nada some: as que ficaram fora estão na planilha, com o motivo, e a tela diz quantas são
    conferir = next(linha[0] for linha in abas["Preventivas"] if linha and str(linha[0]).startswith("Conferir antes de abrir ("))
    quantas = int(conferir.split("(")[1].rstrip(")"))
    assert quantas > 0 and f"AVISO: {quantas} preventivas ficaram fora do CSV de OS a abrir" in tela
    assert f"Preventivas para abrir: {len(arquivo)} (" in tela
    linhas = linhas_da_secao(abas, "Preventivas", conferir)[3:]
    assert len(linhas) == quantas and all(linha[3] for linha in linhas)


@pytest.mark.parametrize("tipo", [None, "Prev. sistemática"])
def test_tipo_vazio_ou_desconhecido_para_a_rotina(rodar, tmp_path, tipo):  # noqa: F811
    """Já parava antes: garante que a preventiva que o programa não reconhece não some em silêncio."""
    with pytest.raises(ValueError, match="tipo ''|tipo 'Prev. sistemática'"):
        rodar(mudar_feitas("tipo", tipo, 5))
    assert not list((tmp_path / "saidas").glob("preventivas_para_abrir*.csv"))


def test_liberar_a_trava_nao_libera_as_os(rodar, tmp_path):  # noqa: F811
    """--mesmo-assim deixa a rotina seguir sem o código dos planos, mas não manda abrir as preventivas."""
    def sem_codigo(os_):
        os_.loc[os_["tipo"] == "Preventiva", "id_plano"] = None
        return os_
    rodar(sem_codigo, "--mesmo-assim")
    assert csv_de_os_a_abrir(tmp_path).empty


# --- O aviso de que as preventivas não vieram -----------------------------------------------------------------------------

@pytest.mark.parametrize("caso", SEM_PREVENTIVA_FEITA)
def test_avisa_que_nao_ha_preventivas(rodar, caso):  # noqa: F811
    abas, tela = rodar(SEM_PREVENTIVA_FEITA[caso])
    assert "AVISO, dados a conferir: Nenhuma preventiva concluída na exportação" in tela
    assert "ATENÇÃO, dados a conferir. Nenhuma preventiva concluída na exportação" in texto_da_aba(abas, "Resumo")
    assert any(linha[2] == "Exportar as OS preventivas" for linha in decisoes_de(abas))
    numeros = {i.chave: next(linha for linha in abas["Resumo"] if linha and str(linha[0]).startswith(i.nome)) for i in relatorio.INDICADORES}
    for chave in ["perc_preventiva", "aderencia_preventiva"]:          # 0% seria um número inventado
        assert numeros[chave][1:] == ["sem dados", "sem dados", "Sem dados na semana"]
    assert numeros["cumprimento_programacao"][3] == "Número a conferir"
    # Se as preventivas em aberto vieram, a fila está certa
    assert ("Não conta as preventivas" in numeros["backlog_semanas"][0]) == (caso != "só em aberto")
    assert numeros["falhas"][3] == "Normal"


# --- Quem pode ir para o arquivo ------------------------------------------------------------------------------------------

def uma_os(**campos):
    return {"numero_os": 1, "tag": "B-101", "tipo": "Preventiva", "id_plano": "PP-1", "status": "Concluída", "horas_reais": 1.0,
            "tempo_parado_h": np.nan, "data_abertura": pd.Timestamp("2026-11-01"), "data_programada": pd.NaT,
            "data_fim": pd.Timestamp("2026-11-10 10:00"), **campos}


def situacao(*outras, semana="2026-12-07"):
    """(vai para o arquivo?, observação) do plano mensal da B-101, feito em 10/11, que vence em 10/12."""
    plano = pd.DataFrame([{"id_plano": "PP-1", "tag": "B-101", "tarefa": "Inspeção", "especialidade": "mecânica", "periodicidade_dias": 30,
                           "horas_estimadas": 1.0},
                          {"id_plano": "PP-2", "tag": "B-102", "tarefa": "Inspeção", "especialidade": "mecânica", "periodicidade_dias": 30,
                           "horas_estimadas": 1.0}])
    lista = prev.lista_da_semana(plano, pd.DataFrame([uma_os(), *outras]), pd.Timestamp(semana)).set_index("id_plano")
    return "PP-1" in prev.prontas_para_abrir(lista.reset_index()), lista.loc["PP-1", "observacao"]


def test_vencendo_e_sem_sinal_vai_para_o_arquivo():
    assert situacao() == (True, "")


def test_atrasada_sem_os_fica_para_conferir():
    """Decisão do John em 02/01/2027: a OS da última execução pode só ter ficado fora da exportação."""
    assert situacao(semana="2026-12-14") == (False, "Conferir antes de abrir: atrasada e sem OS na exportação, pode já ter sido feita")
    aberta = uma_os(numero_os=2, status="Aberta", data_fim=pd.NaT, horas_reais=np.nan)
    assert situacao(aberta, semana="2026-12-14") == (False, "")          # com OS aberta, segue na programação, sem conferir


DEPOIS = pd.Timestamp("2026-12-01 09:00")


@pytest.mark.parametrize("campos, motivo", [
    ({"tipo": "Corretiva"}, "a OS 2, deste plano, foi concluída como Corretiva"),
    ({"status": "Cancelada"}, "a OS 2, deste plano, está cancelada e parece feita"),
    ({"status": "Cancelada", "data_fim": pd.NaT, "data_programada": DEPOIS}, "a OS 2, deste plano, está cancelada e parece feita"),
    ({"id_plano": None}, "a OS 2, desta máquina, foi concluída sem o código certo do plano"),
    ({"id_plano": "PP-2"}, "a OS 2, desta máquina, foi concluída sem o código certo do plano"),
    ({"id_plano": "000000"}, "a OS 2, desta máquina, foi concluída sem o código certo do plano"),
    ({"data_fim": pd.NaT, "data_programada": DEPOIS}, "concluída sem data de fim (OS 2)"),
])
def test_sinal_de_que_ja_foi_feita(campos, motivo):
    assert situacao(uma_os(numero_os=2, **{"data_fim": DEPOIS, **campos})) == (False, f"Conferir antes de abrir: {motivo}")


@pytest.mark.parametrize("campos", [
    {"tipo": "Corretiva", "data_fim": pd.Timestamp("2026-10-10")},                              # de antes da última execução
    {"tipo": "Corretiva", "id_plano": None, "data_fim": DEPOIS},                                # conserto comum da máquina
    {"id_plano": "PP-2", "tag": "B-102", "data_fim": DEPOIS},                                   # preventiva de outra máquina
    {"status": "Cancelada", "data_fim": pd.NaT, "horas_reais": np.nan, "data_programada": DEPOIS},   # cancelada de verdade
])
def test_o_que_nao_e_sinal_nao_tira_do_arquivo(campos):
    assert situacao(uma_os(numero_os=2, **campos)) == (True, "")


def test_observacao_que_ninguem_previu_tambem_fica_fora():
    """A função diz quem entra, e não quem sai: uma situação nova não entra nem sem observação."""
    lista = pd.DataFrame({"id_plano": ["PP-1", "PP-2", "PP-3"], "os_aberta": [np.nan, np.nan, 7], "observacao": "",
                          "situacao": ["Situação nova", "Vencendo", "Vencendo"]})
    assert prev.prontas_para_abrir(lista) == {"PP-2"} and prev.a_conferir(lista) == {"PP-1"}


# --- A inspeção legal (NRs) que parece feita ------------------------------------------------------------------------------

def test_inspecao_legal_que_parece_feita_nao_manda_abrir(pequena, tmp_path):  # noqa: F811
    """As duas vencem na quarta 16/12 e não têm OS; a da caldeira foi gravada como cancelada, mas terminou em 10/12."""
    feita = dict(numero_os=900, tipo="Preventiva", status="Cancelada", horas_reais=np.nan, id_plano="PP-1", tag="CA-301",
                 feita_em="2026-12-10 08:00", descricao="inspeção", causa_falha=None)
    abas = pequena([feita], legal="S", periodicidade=44)
    assert set(csv_de_os_a_abrir(tmp_path)["id_plano"]) == {"PP-2"}
    textos = texto_da_aba(abas, "Uma a uma")
    assert "Mas a OS 900, deste plano, está cancelada e parece feita" in textos and "Conferir antes se já foi feita" in textos
    decisao = next(linha for linha in decisoes_de(abas) if "ainda não têm OS aberta" in linha[1])
    assert set(decisao[2].split(" / ")) == {"Abrir a OS no sistema (1)", "Conferir antes se já foi feita (1)"}


def test_inspecao_vencida_que_parece_feita(pequena, tmp_path):  # noqa: F811
    feita = dict(numero_os=900, tipo="Preventiva", status="Cancelada", horas_reais=np.nan, id_plano="PP-1", tag="CA-301",
                 feita_em="2026-12-10 08:00", descricao="inspeção", causa_falha=None)
    abas = pequena([feita, {**feita, "numero_os": 901, "id_plano": "PP-2", "tag": "EM-501"}], legal="S", periodicidade=30)
    assert csv_de_os_a_abrir(tmp_path).empty
    decisao = decisoes_de(abas)[0]
    assert "2 inspeções legais (NRs) já venceram" in decisao[1] and "2 podem já ter sido feitas." in decisao[1]
    assert decisao[2] == "Não usar até inspecionar ou confirmar que já foi feita"
    assert sum("Não usar até conferir se já foi feita" in linha for linha in abas["Uma a uma"]) == 2
