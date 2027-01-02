"""Passo 1: dado ruim tem de aparecer no Resumo e em "Decidir" antes de o programador confiar na lista.

Os números 1 a 8 são os critérios de aceite aprovados pelo John em 30/12/2026.
"""

import shutil
import sys

import numpy as np
import openpyxl
import pandas as pd
import pytest

import main as rotina
from src import calendario, decisoes, limpeza, preventivas, ressalvas, travas
from src import programacao as prog
from tests.test_ressalvas import EQUIPAMENTOS, EXPORTACAO, FALHA, FIM, INICIO, PREVENTIVA, avisos, limpar

DOZE_SEMANAS = FIM - pd.Timedelta(weeks=12)
# Ainda não feita: base para os casos de OS em aberto
ABERTA = {**PREVENTIVA, "status": "Aberta", "data_programada": None, "data_inicio": None, "data_fim": None,
          "horas_reais": np.nan}
CANCELADA = {**ABERTA, "status": "Cancelada"}


def decidir(tratada, exportacao=EXPORTACAO):
    """{assunto: [números das OS]} do que vai para 'Para decidir'."""
    linhas = prog.dados_para_conferir(tratada, EQUIPAMENTOS, FIM, exportacao, desde=FIM - pd.Timedelta(days=180))
    return linhas.groupby("assunto")["numero_os"].agg(list).to_dict()


# --- Critérios 1 a 3: o caso vira aviso no Resumo e linha em "Para decidir" --------------------

@pytest.mark.parametrize("base, mudanca, marcacao", [
    # 1. cancelada com serviço feito
    (CANCELADA, {"data_fim": "2026-12-08 12:00"}, "cancelada_com_servico"),
    (CANCELADA, {"horas_reais": 2.0}, "cancelada_com_servico"),
    (CANCELADA, {"status": " CANCELADA", "horas_reais": "2.5"}, "cancelada_com_servico"),
    (FALHA, {"status": "Cancelada", "data_fim": None, "horas_reais": 0.0}, "cancelada_com_servico"),  # só tempo parado
    # 2. tipo que contradiz o código do plano
    (PREVENTIVA, {"tipo": "Corretiva"}, "tipo_contradiz_plano"),
    (PREVENTIVA, {"tipo": "CORRETIVA ", "id_plano": "pp 001"}, "tipo_contradiz_plano"),
    (PREVENTIVA, {"tipo": "Preditiva"}, "tipo_contradiz_plano"),
    (PREVENTIVA, {"tipo": "Melhoria"}, "tipo_contradiz_plano"),
    (PREVENTIVA, {"tipo": "Corretiva", "id_plano": "PP-0O1"}, "tipo_contradiz_plano"),   # letra O no lugar do zero
    # 3. data impossível
    (PREVENTIVA, {"data_programada": "2026-12-07 07:00"}, "programada_antes_da_abertura"),
    (PREVENTIVA, {"data_programada": "2006-12-08 07:00"}, "programada_antes_da_abertura"),
    (PREVENTIVA, {"data_programada": "2062-12-08 07:00"}, "programada_longe_demais"),
    (PREVENTIVA, {"data_programada": "2027-12-15"}, "programada_longe_demais"),
    (PREVENTIVA, {"data_abertura": "2006-12-08 08:00"}, "abertura_antiga"),
    (CANCELADA, {"data_abertura": "2006-12-08 08:00"}, "abertura_antiga"),   # também estica o histórico
])
def test_dado_contraditorio_e_avisado(base, mudanca, marcacao):
    tratada = limpar({**base, **mudanca})
    assert tratada[marcacao].tolist() == [True]
    textos = ressalvas.textos(tratada, INICIO, FIM, DOZE_SEMANAS)
    assert any(t.startswith(ressalvas.RESSALVAS[marcacao][0] + ":") for t in textos)
    assert decidir(tratada) == {ressalvas.PARA_DECIDIR[marcacao]: ["1"]}


@pytest.mark.parametrize("base, mudanca", [
    (CANCELADA, {}),
    (CANCELADA, {"horas_reais": 0.0, "tempo_parado_h": 0.0}),              # zero vale como vazio
    (FALHA, {"id_plano": None}), (FALHA, {"id_plano": " "}), (FALHA, {"id_plano": "0"}), (FALHA, {"id_plano": "N/A"}),
    (FALHA, {"id_plano": "000000"}),                                        # zero em qualquer tamanho
    (FALHA, {"tipo": "Preditiva", "id_plano": "ROTA-7"}),                   # preditiva pode ter plano próprio
    (PREVENTIVA, {"data_programada": "2026-12-08 00:00"}),                  # mesmo dia da abertura, sem hora
    (ABERTA, {"status": "Programada", "data_programada": "2027-12-14 07:00"}),   # no limite de 1 ano
    (PREVENTIVA, {"data_abertura": "2016-12-14 08:00"}),                    # no limite de 10 anos
])
def test_o_que_e_normal_nao_e_avisado(base, mudanca):
    assert avisos(limpar({**base, **mudanca})) == {}
    assert decidir(limpar({**base, **mudanca})) == {}


def test_numero_do_plano_zero_vira_float_e_nao_e_plano():
    assert not limpar({**FALHA, "id_plano": 0.0})["tipo_contradiz_plano"].any()


@pytest.mark.parametrize("coluna", ["data_abertura", "data_inicio", "data_fim"])
def test_data_real_no_futuro_continua_parando_a_rotina(coluna):
    """Ajuste 1 da pesquisa: para sempre, e --mesmo-assim não libera."""
    with pytest.raises(limpeza.ErroDeDados, match="OS 1"):
        travas.conferir_valores_os(limpar({**PREVENTIVA, coluna: "2062-12-08 08:00"}), EXPORTACAO)


# --- Ajustes da pesquisa sobre sistemas de manutenção, aprovados pelo John em 30/12/2026 ----------------

def test_codigos_sem_plano_ficam_na_configuracao(monkeypatch):
    assert limpar({**FALHA, "id_plano": "S/ PLANO"})["tipo_contradiz_plano"].tolist() == [True]
    monkeypatch.setattr(ressalvas.cfg, "CODIGOS_SEM_PLANO", ["000000", "s/ plano"])
    assert not limpar({**FALHA, "id_plano": "S/ PLANO"}, {**FALHA, "id_plano": "000000"})["tipo_contradiz_plano"].any()


def test_preventiva_com_plano_000000_e_preventiva_sem_plano():
    assert avisos(limpar({**PREVENTIVA, "id_plano": "000000"})) == {"plano_desconhecido": 1}


ROTINA_NORMAL = [{**PREVENTIVA, "data_programada": "2026-12-07 07:00"},     # emergência registrada depois
                 {**CANCELADA, "data_fim": "2026-12-08 12:00"}]              # pode ser a data do cancelamento


@pytest.mark.parametrize("normal", ROTINA_NORMAL)
def test_o_que_pode_ser_rotina_normal_avisa_mas_nao_para(normal):
    tratada = limpar(normal, FALHA)                                          # 1 de 2 = 50%
    assert travas.conferir_suspeitas(tratada, EXPORTACAO, []) == []
    assert len(ressalvas.textos(tratada, INICIO, FIM, DOZE_SEMANAS)) == 1 and len(decidir(tratada)) == 1


@pytest.mark.parametrize("mudanca", [{"horas_reais": 2.0}, {"tempo_parado_h": 3.0}, {"tipo": "Corretiva"}])
def test_cancelada_com_fim_e_outra_prova_continua_nos_5_por_cento(mudanca):
    assert len(travas.suspeita_de_contradicoes(limpar({**ROTINA_NORMAL[1], **mudanca}, FALHA), EXPORTACAO)) == 1


@pytest.mark.parametrize("periodicidade, data, avisa", [
    (180, "2027-12-14 07:00", False), (180, "2027-12-15 07:00", True),       # vale 1 ano
    (730, "2028-12-13 07:00", False), (730, "2028-12-14 07:00", True),       # vale a periodicidade: 730 dias
    (None, "2027-12-15 07:00", True),                                        # sem os planos, 1 ano
])
def test_limite_da_programada_respeita_a_maior_periodicidade(periodicidade, data, avisa):
    os_ = pd.DataFrame([{**ABERTA, "status": "Programada", "data_programada": data}])
    for coluna in limpeza.COLUNAS_DATA:
        os_[coluna] = pd.to_datetime(os_[coluna])
    tratada, _, _ = limpeza.limpar_os(os_, EQUIPAMENTOS["tag"], ["PP-001"], EXPORTACAO, periodicidade)
    assert tratada["programada_longe_demais"].tolist() == [avisa]


def test_limites_de_data_vem_da_configuracao(monkeypatch):
    monkeypatch.setattr(ressalvas.cfg, "ANOS_PROGRAMADA_MAXIMO", 2)
    monkeypatch.setattr(ressalvas.cfg, "ANOS_ABERTURA_MAXIMO", 30)
    tratada = limpar({**ABERTA, "status": "Programada", "data_programada": "2028-06-01 07:00"},
                     {**PREVENTIVA, "data_abertura": "2006-12-08 08:00"})
    assert not tratada["programada_longe_demais"].any() and not tratada["abertura_antiga"].any()


def test_os_fora_das_12_semanas_que_ainda_pesa_e_avisada():
    """Preventiva semestral de 20 semanas atrás gravada como corretiva: o plano aparece vencido hoje."""
    antiga = {c: "2026-07-27 08:00" for c in limpeza.COLUNAS_DATA}
    desde = FIM - pd.Timedelta(days=180)
    tratada = limpar({**PREVENTIVA, **antiga, "tipo": "Corretiva"})
    textos = ressalvas.textos(tratada, INICIO, FIM, DOZE_SEMANAS, desde)
    assert len(textos) == 1 and "0 nas 12 semanas, 1 no total a conferir" in textos[0]
    # e a de 2 anos atrás já não muda nada
    velha = {c: "2025-01-06 08:00" for c in limpeza.COLUNAS_DATA}
    assert ressalvas.textos(limpar({**PREVENTIVA, **velha, "tipo": "Corretiva"}), INICIO, FIM, DOZE_SEMANAS, desde) == []


def test_os_depois_da_foto_tambem_e_avisada():
    """Exportação na sexta: a OS cancelada na terça já mexe nas preventivas, mas não é da semana do relatório."""
    sexta = pd.Timestamp("2026-12-18 09:00")
    os_ = pd.DataFrame([{**CANCELADA, "numero_os": 1, "data_abertura": "2026-12-15 08:00", "data_fim": "2026-12-15 10:00"}])
    for coluna in limpeza.COLUNAS_DATA:
        os_[coluna] = pd.to_datetime(os_[coluna])
    tratada, _, _ = limpeza.limpar_os(os_, EQUIPAMENTOS["tag"], ["PP-001"], sexta)
    assert "1 no total a conferir" in ressalvas.textos(tratada, INICIO, FIM, DOZE_SEMANAS)[0]
    assert decidir(tratada, sexta) == {"Conferir OS cancelada com serviço": ["1"]}


def test_para_decidir_aguenta_campo_vazio():
    tratada = limpar({**CANCELADA, "horas_reais": 2.0, "data_abertura": None, "tag": None, "prioridade": None})
    assert decidir(tratada) == {"Conferir OS cancelada com serviço": ["1"]}


# --- Critério 4: OS em aberto sem horas previstas, ao lado do backlog ----------------------------

@pytest.mark.parametrize("horas", [np.nan, 0.0])
def test_os_sem_horas_previstas_sao_contadas_no_backlog(horas):
    tratada = limpar({**ABERTA, "horas_estimadas": horas}, ABERTA, {**PREVENTIVA, "horas_estimadas": horas})
    assert ressalvas.sem_horas_no_backlog(tratada, FIM) == (1, 2)
    observacoes = ressalvas.observacoes(tratada, FIM)
    assert list(observacoes) == ["backlog_semanas"]
    assert "1 das 2 OS em aberto" in observacoes["backlog_semanas"]


def test_sem_horas_que_nao_e_candidata_tambem_vai_para_decidir():
    """'Aguardando peça' e a prometida para depois não são programadas, mas pesam no backlog."""
    tratada = limpar({**ABERTA, "status": "Aguardando peça", "horas_estimadas": np.nan},
                     {**ABERTA, "status": "Programada", "data_programada": "2027-01-20", "horas_estimadas": 0.0},
                     {**ABERTA, "horas_estimadas": np.nan})
    assert decidir(tratada) == {"Estimar horas da OS": ["1", "2"]}   # a 3 já entra como candidata


# --- Critério 5: exportação curta ------------------------------------------------------------------

def plano(*dias):
    return pd.DataFrame({"id_plano": [f"PP-{i:03d}" for i in range(1, len(dias) + 1)], "tag": "B-101", "tarefa": "x",
                         "especialidade": "mecânica", "periodicidade_dias": [float(d) for d in dias],
                         "horas_estimadas": 1.0})


def concluidas(inicio, quantas=100):
    """Uma OS concluída por dia a partir de 'inicio', sem ser preventiva."""
    dias = pd.date_range(inicio, periods=quantas)
    return pd.DataFrame({"numero_os": range(1, quantas + 1), "tipo": "Corretiva", "status": "Concluída",
                         "id_plano": None, "data_abertura": dias, "data_programada": dias, "data_fim": dias})


def test_exportacao_curta_e_avisada_nas_preventivas():
    os_ = concluidas("2026-09-14", 91)
    curta = preventivas.conferir_cobertura(plano(30, 180), os_, EXPORTACAO)
    assert (curta["dias"], curta["planos"], curta["maior"]) == (90, ["PP-002"], 180)
    lista = preventivas.lista_da_semana(plano(30, 180), os_, FIM, planos_sem_cobertura=curta["planos"])
    observacoes = dict(zip(lista["id_plano"], lista["observacao"]))
    assert observacoes["PP-002"].startswith(preventivas.SEM_COBERTURA)
    # 30 dias: a exportação cobre o plano, mas a execução pode faltar por outro motivo (regra de 02/01/2027; antes era "")
    assert observacoes["PP-001"] == preventivas.SEM_EXECUCAO
    # as duas continuam com lugar na semana; quem tira do arquivo de OS a abrir é prontas_para_abrir
    assert set(preventivas.os_para_abrir(lista, FIM)["id_plano"]) == {"PP-001", "PP-002"}


def test_exportacao_que_cobre_o_plano_nao_e_avisada():
    assert preventivas.conferir_cobertura(plano(30, 90), concluidas("2026-09-14", 91), EXPORTACAO) is None


@pytest.mark.parametrize("coluna, valor", [("status", "Aberta"), ("data_fim", "2016-01-10")])
def test_uma_os_antiga_nao_esconde_a_exportacao_curta(coluna, valor):
    """OS velha ainda aberta, ou uma data digitada errada, não prova que o histórico foi exportado."""
    os_ = concluidas("2026-09-14", 91)
    os_.loc[0, "data_abertura"] = pd.Timestamp("2025-01-10")
    os_.loc[0, coluna] = pd.Timestamp(valor) if coluna == "data_fim" else valor
    assert preventivas.conferir_cobertura(plano(180), os_, EXPORTACAO) is not None


def test_exportacao_sem_nenhuma_os_concluida():
    curta = preventivas.conferir_cobertura(plano(30), concluidas("2026-12-01", 5).assign(status="Aberta"), EXPORTACAO)
    assert curta["dias"] == 0 and curta["planos"] == ["PP-001"]
    assert "nenhuma OS concluída" in curta["texto"]


# --- Critério 6: datas sem hora ----------------------------------------------------------------------

@pytest.mark.usefixtures("planta_2_turnos")   # planta que fecha à noite
def test_datas_sem_hora_avisam_que_o_mttr_cai():
    so_dia = {"data_abertura": "2026-12-08", "data_inicio": "2026-12-08", "data_fim": "2026-12-08"}
    tratada = limpar({**FALHA, **so_dia})
    assert avisos(tratada) == {"falha_sem_hora": 1}      # sem o aviso antigo, que dizia o contrário
    texto = ressalvas.textos(tratada, INICIO, FIM, DOZE_SEMANAS)[0]
    assert "menor que o real" in texto and "aumentar" not in texto
    assert "mttr_h" in ressalvas.observacoes(tratada, FIM)


def test_so_o_fim_sem_hora_nao_gera_alarme_falso():
    assert avisos(limpar({**FALHA, "data_inicio": None, "data_fim": "2026-12-08"})) == {}


def test_parada_longa_de_verdade_continua_avisada_sem_hora():
    so_dia = {"data_abertura": "2026-12-08", "data_inicio": "2026-12-08", "data_fim": "2026-12-08"}
    assert "parada_longa_demais" in avisos(limpar({**FALHA, **so_dia, "tempo_parado_h": 400.0}))


def test_planta_24_h_nao_perde_horas_com_data_sem_hora(monkeypatch):
    monkeypatch.setattr(calendario, "HORAS_POR_SEMANA", 168)
    assert avisos(limpar({**FALHA, "data_abertura": "2026-12-08"})) == {}


# --- Critério 7: acima de 5% a rotina para ----------------------------------------------------------

CASOS = [{**CANCELADA, "horas_reais": 2.0}, {**PREVENTIVA, "tipo": "Corretiva"},
         {**PREVENTIVA, "data_programada": "2062-12-08 07:00"}, {**PREVENTIVA, "data_abertura": "2006-12-08 08:00"}]


@pytest.mark.parametrize("ruim", CASOS)
def test_acima_de_5_por_cento_para(ruim, capsys):
    no_limite = limpar(ruim, *[FALHA] * 19)          # 1 de 20 = 5%: passa
    assert travas.conferir_suspeitas(no_limite, EXPORTACAO, []) == []
    acima = limpar(ruim, *[FALHA] * 18)              # 1 de 19
    with pytest.raises(limpeza.ErroDeDados, match="1 das 19 OS"):
        travas.conferir_suspeitas(acima, EXPORTACAO, [])
    assert len(travas.conferir_suspeitas(acima, EXPORTACAO, [], liberar=True)) == 1
    assert "AVISO" in capsys.readouterr().out


def test_trava_soma_os_casos_e_nao_conta_a_mesma_os_duas_vezes():
    dois_problemas = {**CASOS[1], "data_programada": "2062-12-08 07:00"}
    assert travas.suspeita_de_contradicoes(limpar(dois_problemas, *[FALHA] * 19), EXPORTACAO) == []
    assert len(travas.suspeita_de_contradicoes(limpar(CASOS[0], CASOS[1], *[FALHA] * 19), EXPORTACAO)) == 1


def test_trava_ignora_o_historico_antigo():
    antiga = {**CASOS[1], **{c: "2025-01-06 08:00" for c in limpeza.COLUNAS_DATA}}
    assert travas.suspeita_de_contradicoes(limpar(antiga, FALHA), EXPORTACAO) == []


# --- A rotina inteira, numa cópia dos dados de exemplo -------------------------------------------------

@pytest.fixture
def rodar(tmp_path, monkeypatch, capsys):
    """Função que roda main.py numa pasta temporária: devolve (textos por aba, saída do terminal)."""
    def executar(estragar=None, *opcoes, mudar_plano=None, escala=None):
        """escala: tabela que vira o escala.csv; False = rodar sem o arquivo; None = o que estiver na base."""
        brutos = tmp_path / "brutos"
        shutil.copytree(rotina.RAIZ / "dados" / "brutos", brutos)
        if estragar:
            caminho = brutos / "ordens_servico.csv"
            tabela = pd.read_csv(caminho, sep=";", decimal=",", encoding="utf-8-sig", dtype={c: str for c in limpeza.COLUNAS_DATA})
            estragar(tabela).to_csv(caminho, sep=";", decimal=",", encoding="utf-8-sig", index=False)
        if mudar_plano:
            formato = {"sep": ";", "decimal": ",", "encoding": "utf-8-sig"}
            caminho = brutos / "plano_preventiva.csv"
            mudar_plano(pd.read_csv(caminho, **formato)).to_csv(caminho, index=False, **formato)
        if escala is not None:
            (brutos / "escala.csv").unlink(missing_ok=True)
        if isinstance(escala, pd.DataFrame):
            escala.to_csv(brutos / "escala.csv", sep=";", decimal=",", encoding="utf-8-sig", index=False)
        monkeypatch.setattr(rotina, "BRUTOS", brutos)
        monkeypatch.setattr(rotina, "TRATADOS", tmp_path / "tratados")
        monkeypatch.setattr(rotina, "SAIDAS", tmp_path / "saidas")
        monkeypatch.setattr(sys, "argv", ["main.py", "--foto", "2026-12-14", *opcoes])
        rotina.main()
        abas = {}
        for arquivo in (tmp_path / "saidas").glob("*.xlsx"):
            for ws in openpyxl.load_workbook(arquivo, data_only=True):     # o que se lê na tela, e não a fórmula
                abas[ws.title] = [[c for c in linha if c is not None] for linha in ws.iter_rows(values_only=True)]
        return abas, capsys.readouterr().out
    return executar


def texto_da_aba(abas, nome):
    return "\n".join(" | ".join(map(str, linha)) for linha in abas[nome])


def test_rotina_usa_a_periodicidade_dos_planos(rodar):
    """Plano de 2 anos: a OS programada para 2028 é normal; a de 2062, não."""
    def estragar(os_):
        programadas = os_[os_["status"] == "Programada"].index
        os_.loc[programadas[0], "data_programada"] = "2028-06-01 07:00"
        os_.loc[programadas[1], "data_programada"] = "2062-06-01 07:00"
        return os_

    def plano_de_2_anos(plano_):
        plano_.loc[plano_["periodicidade_dias"].idxmax(), "periodicidade_dias"] = 730
        return plano_

    abas, _ = rodar(estragar, mudar_plano=plano_de_2_anos)
    assert "1 OS tem uma data programada que não parece certa." in texto_da_aba(abas, "Decidir")


def test_criterio_8_base_ficticia_sem_aviso_novo(rodar):
    # Referência da planta 24 h com escala.csv (30/12/2026). A anterior, com 2 turnos, era 65 OS, 299,0 h e 45 de 45
    abas, saida = rodar()
    assert "64 OS, 262.5 h" in saida and "46 de 46" in saida and "AVISO" not in saida
    # 01/01/2027: era só "ATENÇÃO"; agora a inspeção legal (NRs) vencida, que não é dado ruim, também usa a palavra
    assert "dados a conferir" not in texto_da_aba(abas, "Resumo")
    assert "onferir" not in texto_da_aba(abas, "Decidir") + texto_da_aba(abas, "Preventivas")


def test_rotina_avisa_tudo_no_resumo_e_no_para_decidir(rodar):
    def estragar(os_):
        semana = os_["data_fim"].between("2026-12-07", "2026-12-13")
        feitas = os_[semana & (os_["tipo"] == "Preventiva") & (os_["status"] == "Concluída")].index
        os_.loc[feitas[0], "status"] = "Cancelada"
        os_.loc[feitas[1], "tipo"] = "Corretiva"
        os_.loc[feitas[2], "data_programada"] = "2062-12-08 07:00"
        os_.loc[feitas[3], "data_abertura"] = "2006-12-08 08:00"
        abertas = os_[os_["status"] == "Aguardando peça"].index
        os_.loc[abertas[0], "horas_estimadas"] = np.nan
        estragar.numeros = [str(n) for n in os_.loc[[*feitas[:4], abertas[0]], "numero_os"]]
        return os_

    abas, saida = rodar(estragar)
    resumo, decidir_ = texto_da_aba(abas, "Resumo"), texto_da_aba(abas, "Uma a uma")
    for marcacao in ["cancelada_com_servico", "tipo_contradiz_plano", "programada_longe_demais", "abertura_antiga"]:
        assert ressalvas.RESSALVAS[marcacao][0] + ": " in resumo
        assert ressalvas.RESSALVAS[marcacao][0] + ": " in saida
        assert decisoes.ASSUNTOS[ressalvas.PARA_DECIDIR[marcacao]].titulo in decidir_
    for numero in estragar.numeros:
        assert f" | {numero} | " in decidir_      # cada OS com a sua linha
    linha_backlog = next(linha for linha in abas["Resumo"] if linha and str(linha[0]).startswith("Serviço acumulado na fila"))
    assert "leia o aviso no alto" in linha_backlog[0] and linha_backlog[3] == "Número a conferir"
    assert "sem horas previstas" in resumo


def test_rotina_avisa_exportacao_curta_e_datas_sem_hora(rodar):
    def estragar(os_):
        os_ = os_[os_["data_abertura"] >= "2026-09-14"].copy()
        for coluna in limpeza.COLUNAS_DATA:
            os_[coluna] = os_[coluna].str[:10]
        return os_

    abas, saida = rodar(estragar)
    for texto in [texto_da_aba(abas, "Resumo"), texto_da_aba(abas, "Preventivas"), saida]:
        assert "Exportação curta" in texto
    assert "menor que o real" in texto_da_aba(abas, "Resumo")
    decidir_ = texto_da_aba(abas, "Decidir")
    assert "Conferir preventivas sem histórico" in decidir_ and "Exportar as datas com hora" in decidir_
