"""Os 7 erros corrigidos antes dos dados reais (02/01/2027).

39 dos 59 testes falham no código anterior (9e1673f); os outros 20 protegem o que já estava certo.
"""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import main as rotina
from src import classificador as cl
from src import decisoes as d
from src import indicadores, preventivas, relatorio
from tests.test_consertos_feitos import FIM, corretivas, da_caldeira, defeito
from tests.test_dados_ruins import rodar, texto_da_aba  # noqa: F401
from tests.test_textos_da_verificacao import LEGAL, decisoes_de, pequena, prometida  # noqa: F401


def csv_de_os_a_abrir(tmp_path):
    return pd.read_csv(next((tmp_path / "saidas").glob("preventivas_para_abrir*.csv")), sep=";", decimal=",", encoding="utf-8-sig")


def linhas_da_secao(abas, aba, titulo):
    """As linhas de uma seção: do título dela até a próxima linha vazia (ou o fim da aba)."""
    linhas = [*abas[aba], []]
    inicio = next(i for i, linha in enumerate(linhas) if linha and str(linha[0]).startswith(titulo))
    return linhas[inicio:linhas.index([], inicio)]


# --- 1. Base sem nenhuma corretiva ------------------------------------------------------------------------------------------

def test_sem_corretivas_gera_as_planilhas_com_sem_dados(rodar):  # noqa: F811
    abas, tela = rodar(lambda os_: os_[os_["tipo"] != "Corretiva"])
    assert "AVISO, dados a conferir: Nenhuma OS corretiva na exportação" in tela
    resumo = texto_da_aba(abas, "Resumo")
    assert "ATENÇÃO, dados a conferir. Nenhuma OS corretiva na exportação" in resumo
    for indicador in relatorio.INDICADORES:
        linha = next(linha for linha in abas["Resumo"] if linha and str(linha[0]).startswith(indicador.nome))
        if indicador.chave in ["falhas", "mttr_h", "mtbf_h", "disponibilidade", "perc_preventiva"]:
            assert linha[1:] == ["sem dados", "sem dados", "Sem dados na semana"], indicador.nome
        elif indicador.chave != "aderencia_preventiva":          # a fila e o cumprimento saem, mas sem as corretivas
            assert "Não conta as corretivas" in linha[0] and linha[3] == "Número a conferir"
    assert all(linha[1:5] == ["sem dados"] * 4 for linha in abas["12 semanas"][4:])
    assert any(linha[2] == "Exportar as OS corretivas" for linha in decisoes_de(abas))


def test_sem_corretivas_nenhuma_aba_diz_que_nada_parou(rodar):  # noqa: F811
    abas, _ = rodar(lambda os_: os_[os_["tipo"] != "Corretiva"])
    for aba in ["Onde agir primeiro", "Equipamentos", "Causas e custo"]:
        texto = texto_da_aba(abas, aba)
        assert "Sem dados: a exportação não tem nenhuma OS corretiva" in texto
        assert "Nenhuma" not in texto and "Não parou" not in texto and "Nada por enquanto" not in texto
    caldeira = next(linha for linha in abas["Equipamentos"] if "Caldeira" in linha)
    assert caldeira[2:] == ["Sem dados de parada", "Exportar as OS corretivas"]       # sem o zero das horas paradas


def test_classificar_base_sem_corretivas():
    os_ = pd.DataFrame({"tipo": ["Preventiva"], "descricao": ["inspeção"], "numero_os": [1], "tag": ["B-101"], "status": ["Aberta"],
                        "data_abertura": [FIM], "data_fim": [pd.NaT], "parada_equipamento": ["N"], "tempo_parado_h": [np.nan]})
    tabela, sem_componente = cl.o_que_mais_quebra(cl.classificar_os(os_), FIM)
    assert tabela.empty and sem_componente == 0 and d.defeitos_repetidos(tabela).empty


# --- 2. Preventivas a conferir ficam fora do CSV ----------------------------------------------------------------------------

def test_exportacao_curta_tira_do_csv_as_que_sao_para_conferir(rodar, tmp_path):  # noqa: F811
    abas, tela = rodar(lambda os_: os_[os_["data_abertura"] >= "2026-09-14"].copy())
    arquivo = csv_de_os_a_abrir(tmp_path)
    assert set(arquivo["situacao"]) == {"Vencendo"} and len(arquivo) == 2
    assert "AVISO: 7 preventivas ficaram fora do CSV de OS a abrir: podem já ter sido feitas." in tela
    assert "Preventivas para abrir: 2 (" in tela
    # Na planilha, as duas listas batem com o arquivo
    assert len(linhas_da_secao(abas, "Preventivas", "Sem OS no sistema (2)")) >= 2
    conferir = linhas_da_secao(abas, "Preventivas", "Conferir antes de abrir (7)")
    assert conferir[1][0].startswith("Não estão no arquivo preventivas_para_abrir_2026-51.csv")
    # E elas continuam com lugar na semana, para decidir
    assert sum("Conferir antes se já foi feita" in linha for linha in abas["Uma a uma"]) == 7


def test_inspecao_legal_sem_laudo_tambem_sai_do_csv(rodar, tmp_path):  # noqa: F811
    """A aba Decidir manda conferir o último laudo antes de abrir a OS: o arquivo não pode mandar abrir."""
    def nova(plano):
        linha = plano[plano["tag"] == "CA-301"].iloc[[0]].assign(id_plano="PP-999", tarefa="Teste hidrostático", **{LEGAL: "S"})
        return pd.concat([plano, linha], ignore_index=True)
    abas, tela = rodar(mudar_plano=nova)
    assert "Conferir o último laudo antes de abrir a OS" in texto_da_aba(abas, "Decidir")
    assert "PP-999" not in set(csv_de_os_a_abrir(tmp_path)["id_plano"])
    assert "AVISO: 1 preventiva ficou fora do CSV de OS a abrir: pode já ter sido feita. Confira antes de abrir" in tela
    conferir = linhas_da_secao(abas, "Preventivas", "Conferir antes de abrir (1)")
    assert conferir[1][0].startswith("Não está no arquivo") and "Sem data da última inspeção, ver o último laudo" in conferir[3]


# --- 3. A OS que descreve dois serviços --------------------------------------------------------------------------------------

@pytest.mark.parametrize("descricao, componente, acao", [
    # Os três casos da verificação
    ("C-302 válvula de alívio vazando, trocada válvula, testado e liberado", "válvula de alívio", "troca"),
    ("EV-401 válvula dosadora travada, ajustada e trocada", "válvula dosadora", "troca"),
    ("EV-401 bico de envase pingando, feita limpeza e trocado", "bico de envase", "troca"),
    # Outras ordens, sinais e jeitos de escrever
    ("B-101 rolamento quente, substituído rolamento e lubrificado", "rolamento", "troca"),
    ("B-101 trocado e ajustado rolamento", "rolamento", "troca"),
    ("B-102 selo vazando, feita a troca do selo e teste", "selo mecânico", "troca"),
    ("B-102 selo vazando, trocado selo/testado", "selo mecânico", "troca"),
    ("B-102 selo vazando, trocado selo,testado", "selo mecânico", "troca"),
    ("B-102 selo vazando. Trocado selo. Testado e liberado.", "selo mecânico", "troca"),
    ("BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC., TESTADO", "selo mecânico", "troca"),
    ("Trocado selo da B-102, testado", "selo mecânico", "troca"),
    # A peça é a que foi trocada, e não a que foi só testada
    ("B-101 acoplamento solto, trocado acoplamento, testado motor", "acoplamento", "troca"),
    ("PA-501 sensor de presença não lê, trocado sensor, resetado", "sensor de presença", "troca"),
    # Teste e inspeção no fim não escondem nenhum conserto
    ("B-101 rolamento com ruído, lubrificado rolamento, testado e liberado", "rolamento", "lubrificação"),
    ("B-101 acoplamento desalinhado, ajustado acoplamento, inspecionado motor", "acoplamento", "ajuste"),
    # 'Realizada' era lida como 'realinhada', e virava um ajuste que não houve
    ("B-101 rolamento com ruído, realizada lubrificação do rolamento", "rolamento", "lubrificação"),
    # A troca que ainda não foi feita não conta
    ("B-101 selo vazando, ajustado, precisa trocar selo", "selo mecânico", "ajuste"),
    ("B-101 selo vazando, ajustado, troca pendente", "selo mecânico", "ajuste"),
    ("B-101 selo vazando, testado, deve ser trocado", "selo mecânico", "teste"),
])
def test_os_com_dois_servicos(descricao, componente, acao):
    resultado = cl.classificar(descricao)
    assert (resultado["componente"], resultado["acao"]) == (componente, acao)


@pytest.mark.parametrize("descricao, componente, acao", [
    ("B-101 selo vazando, ajustado, não foi necessário trocar", "selo mecânico", "ajuste"),
    ("RT-401 sensor de etiqueta falhando na troca de formato, ajustado", "sensor de etiqueta", "ajuste"),
    ("B-101 rolamento com ruído, trocado óleo, lubrificado rolamento", "rolamento", "lubrificação"),
    ("B-101 rolamento com ruído, trocado cabo, lubrificado rolamento", "rolamento", "lubrificação"),
    ("Troc. de calor P-201 com vazamento, testado", "", "teste"),
    ("troc.r P-201 vazando, testado", "", "teste"),
    ("B-101 selo vazando, testado após troca", "selo mecânico", "teste"),
    ("B-101 precisa trocar selo", "selo mecânico", "troca"),                 # um serviço só: continua como era
])
def test_troca_que_nao_houve_nao_e_inventada(descricao, componente, acao):
    """Não falhava antes: garante que a regra nova não cria troca onde não houve."""
    resultado = cl.classificar(descricao)
    assert (resultado["componente"], resultado["acao"]) == (componente, acao)


def test_troca_escondida_que_falhou_nao_e_recomendada_de_novo(pequena):  # noqa: F811
    textos = ["trocada válvula de alívio, testado e liberado", "ajustada válvula de alívio", "ajustada válvula de alívio"]
    abas = pequena([da_caldeira(900 + i, f"2026-11-{1 + 10 * i:02} 08:00") | dict(descricao=f"caldeira CA-301 válvula de alívio vazando, {texto}")
                    for i, texto in enumerate(textos)])
    onde = texto_da_aba(abas, "Onde agir primeiro")
    assert "Trocar e ajustar não resolveram. | Procurar a causa do defeito" in onde
    assert "Trocar a peça em vez de ajustar" not in onde


# --- 4. Peça recém-trocada, defeito que não voltou --------------------------------------------------------------------------

AJUSTES = [("2026-10-01", "2026-10-02", "Concluída", "ajuste"), ("2026-10-20", "2026-10-21", "Concluída", "ajuste")]
TROCA = ("2026-11-19", "2026-11-20", "Concluída", "troca")


def test_troca_recente_sem_volta_recomenda_esperar():
    linha = defeito([*AJUSTES, TROCA])
    assert d.o_que_nao_resolveu(linha)[1] == "Esperar mais uma semana"
    assert d.por_que(linha) == "Ajustar não resolveu. A peça foi trocada em 20/11, e o defeito não voltou desde então."
    assert d.ou_entao_do_defeito(linha) == "Procurar a causa do defeito"


@pytest.mark.parametrize("linhas", [
    [*AJUSTES, TROCA, ("2026-12-01", "2026-12-02", "Concluída", "ajuste")],               # o defeito voltou, e o último conserto é outro
    [*AJUSTES, TROCA, ("2026-12-01", None, "Aberta", "")],                                # voltou e está em aberto
    [*AJUSTES, TROCA, ("2026-10-25", None, "Aberta", "")],                                # há uma OS em aberto de antes da troca
    [("2026-10-01", "2026-10-02", "Concluída", "troca"), *AJUSTES[1:], TROCA],            # uma troca anterior já falhou (escolha do John)
    [*AJUSTES, ("2026-11-19", None, "Concluída", "troca")],                               # a troca não tem a data do fim
])
def test_nao_manda_esperar(linhas):
    assert d.o_que_nao_resolveu(defeito(linhas))[1] != "Esperar mais uma semana"


def test_defeito_que_voltou_depois_da_foto_nao_espera():
    """Exportação na quarta: a lista vai até segunda, mas a OS de terça já mostra que o defeito voltou."""
    def recomendado(status):
        tabela = corretivas([*AJUSTES, TROCA, ("2026-12-15", None, status, "")])
        return d.o_que_nao_resolveu(cl.o_que_mais_quebra(tabela, FIM)[0].iloc[0])[1]
    assert recomendado("Aberta") != "Esperar mais uma semana" and recomendado("Cancelada") == "Esperar mais uma semana"


def test_esperar_nas_duas_planilhas(pequena):  # noqa: F811
    acoes = ["ajustada", "ajustada", "trocada"]
    abas = pequena([da_caldeira(900 + i, f"2026-11-{1 + 10 * i:02} 08:00") | dict(descricao=f"caldeira CA-301 válvula de alívio vazando, {acao} válvula")
                    for i, acao in enumerate(acoes)])
    linha = next(linha for linha in abas["Onde agir primeiro"] if linha and linha[0] == 1)
    assert linha[2].endswith("Ajustar não resolveu. A peça foi trocada em 21/11, e o defeito não voltou desde então.")
    assert linha[3:5] == ["Esperar mais uma semana", "Procurar a causa do defeito"]
    [decisao] = [decisao for decisao in decisoes_de(abas) if "deu defeito" in decisao[1]]
    assert decisao[2:4] == ["Esperar mais uma semana", "Procurar a causa do defeito"]


@pytest.mark.parametrize("total, trocadas, recomendado, trecho", [
    (3, [1], "Atacar as outras 2", "Em 1 das 3, a peça já foi trocada e o defeito não voltou."),
    (2, [0], "Atacar a outra", "Em 1 das 2,"),
    (2, [0, 1], "Esperar mais uma semana", "Nessas, a peça já foi trocada"),
    (9, [2, 3], "Atacar as outras 3", "Em 2 das 5 piores,"),
    (9, [7], "Atacar as 5 piores primeiro", ""),       # a que espera nem está entre as 5
])
def test_decisao_dos_defeitos_conta_os_que_esperam(total, trocadas, recomendado, trecho):
    repetidos = pd.DataFrame({"tag": "B-101", "componente": "rolamento", "corretivas": 3,
                              "trocada_em": [FIM if i in trocadas else pd.NaT for i in range(total)]})
    semana = SimpleNamespace(repetidos=repetidos, maquina=lambda tag: "Bomba 1")
    texto = d.textos_dos_outros(semana, {"assunto": d.FALHA_REPETIDA, "quantidade": total})
    assert texto[1] == recomendado and trecho in texto[0]


# --- 5. Faltou a duração da parada ------------------------------------------------------------------------------------------

def paradas_por_semana(duracoes, tag="B-101"):
    """Uma parada por semana, a última na semana de 07/12. None = concluída sem o tempo parado."""
    abertura = [FIM - pd.Timedelta(weeks=len(duracoes) - i) + pd.Timedelta(days=1) for i in range(len(duracoes))]
    os_ = pd.DataFrame({
        "numero_os": range(len(duracoes)), "tag": tag, "tipo": "Corretiva", "status": "Concluída", "parada_equipamento": "S",
        "data_abertura": abertura, "data_programada": abertura, "data_fim": [dia + pd.Timedelta(days=2) for dia in abertura],
        "tempo_parado_h": [np.nan if horas is None else horas for horas in duracoes], "prioridade": 2, "horas_estimadas": 2.0,
        "horas_reais": 2.0, "horas_absurdas": False})
    maquinas = pd.DataFrame({"tag": ["B-101"], "descricao": "Bomba", "tipo": "Bomba", "criticidade": "A"})
    return indicadores.serie_semanal(os_, maquinas, 100, FIM)


def test_disponibilidade_sem_a_duracao_nao_sai_melhor():
    situacoes = relatorio.situacoes(paradas_por_semana([5.0] * 11 + [None]), {}, pd.Timestamp("2025-01-01"))
    assert situacoes["disponibilidade"] == situacoes["mtbf_h"] == "Número a conferir"
    assert situacoes["mttr_h"] == "Sem dados na semana" and situacoes["falhas"] == "Normal"


def test_semana_sem_duracao_nao_serve_de_comparacao():
    """Nove semanas sem a duração pareciam 100% disponíveis, e a atual, com 5 h, saía pior que o normal."""
    situacoes = relatorio.situacoes(paradas_por_semana([6.0, 5.0] + [None] * 9 + [7.0]), {}, pd.Timestamp("2025-01-01"))
    assert situacoes["disponibilidade"] == "Sem comparação ainda"


def test_parada_fora_do_cadastro_nao_sai_melhor():
    """A mesma família: a parada que não entra na conta por causa da TAG também faz a semana parecer melhor."""
    serie = paradas_por_semana([5.0] * 12)
    serie.loc[11, ["falhas", "disponibilidade", "falhas_fora_do_cadastro"]] = [0, 1.0, 1]
    situacoes = relatorio.situacoes(serie, {}, pd.Timestamp("2025-01-01"))
    assert situacoes["falhas"] == situacoes["disponibilidade"] == "Número a conferir"


def test_resumo_avisa_ao_lado_da_disponibilidade(pequena):  # noqa: F811
    abas = pequena([da_caldeira(900, "2026-12-08 08:00", parada_equipamento="S")])
    resumo = texto_da_aba(abas, "Resumo")
    assert ("Tempo em que a planta ficou disponível. ATENÇÃO: O real pode ser pior: falta contar 1 parada sem duração registrada | 100,0%"
            in resumo)
    assert "Melhorou: planta mais disponível" not in resumo
    assert "100,0% (a conferir)" in texto_da_aba(abas, "12 semanas")


# --- 6. Inspeção legal (NRs) a vencer sem mecânico --------------------------------------------------------------------------

def test_inspecao_a_vencer_sem_mecanico_pede_reforco(pequena):  # noqa: F811
    """As duas vencem na quarta e precisam de mais técnicos do que há: outra data seria deixar vencer."""
    sem_gente = [prometida(900 + i, f"PP-{1 + i}", tag, executantes=40) for i, tag in enumerate(["CA-301", "EM-501"])]
    abas = pequena(sem_gente, "S", 44)
    [decisao] = [linha for linha in decisoes_de(abas) if "passar do prazo" in linha[1]]
    assert decisao[2] == "Buscar reforço"
    uma_a_uma = texto_da_aba(abas, "Uma a uma")
    assert uma_a_uma.count("| Buscar reforço | Combinar outra data, antes do vencimento |") == 2
    assert "reforço ou outra data" not in uma_a_uma + texto_da_aba(abas, "Decidir")


def test_inspecao_vencida_sem_mecanico_tambem(pequena):  # noqa: F811
    abas = pequena([prometida(900, "PP-1", "CA-301", executantes=40), prometida(901, "PP-2", "EM-501", executantes=40)], "S", 41)
    assert texto_da_aba(abas, "Uma a uma").count("Não usar até inspecionar e buscar reforço |") == 2


@pytest.mark.parametrize("tem_prazo, esperado", [(True, "Buscar reforço"), (False, "Buscar reforço ou outra data")])
def test_servico_comum_continua_podendo_mudar_de_data(tem_prazo, esperado):
    for trecho in [trecho for trecho, acao in d.PELA_SITUACAO if acao == d.REFORCO_OU_DATA]:
        assert d.pela_situacao(f"não coube na semana: {trecho}", "Arrumar vaga", tem_prazo) == esperado


# --- 7. Singular e plural na tela -------------------------------------------------------------------------------------------

@pytest.fixture
def tela(monkeypatch):
    """O que a rotina escreve na tela, linha a linha."""
    linhas = []
    monkeypatch.setattr(rotina, "print", lambda *textos: linhas.append(" ".join(map(str, textos))), raising=False)
    return linhas


def test_uma_decisao_no_singular(pequena, tela):  # noqa: F811
    pequena([], "S", 44)
    texto = "\n".join(tela)
    assert "Comece pela aba 'Decidir': 1 decisão, com um recomendado." in texto
    assert "0 falhas repetidas e 0 problemas de dados" in texto


def test_nenhuma_decisao(pequena, tela):  # noqa: F811
    pequena([])
    assert "Comece pela aba 'Decidir': nada para decidir nesta semana." in tela


def test_as_outras_contagens_da_tela_no_singular(pequena, tela):  # noqa: F811
    defeitos = [da_caldeira(900 + i, f"2026-11-{1 + 10 * i:02} 08:00") for i in range(3)]
    sem_data = prometida(910, "PP-1", "CA-301") | dict(status="Concluída", data_fim=None, feita_em="2026-12-09 08:00")
    futura = dict(numero_os=911, status="Programada", data_programada=pd.Timestamp("2027-01-20 07:00"), descricao="pintura", executantes=np.nan)
    pequena([*defeitos, sem_data, futura, dict(numero_os=912, descricao="ajuste", executantes=np.nan)], periodicidade=44)
    texto = "\n".join(tela)
    assert "1 falha repetida e 1 problema de dados" in texto
    assert "AVISO: 1 OS sem o número de executantes: contada como de 1 técnico." in texto
    assert "AVISO: 1 preventiva ficou fora do CSV de OS a abrir: pode já ter sido feita. Confira antes de abrir" in texto
    assert "Fora da programação: 1 OS prometida para depois desta semana" in texto


@pytest.mark.parametrize("planos, esperado", [
    (1, "1 plano tem periodicidade maior, de 300 dias. 1 aparece sem execução e pode já ter sido feito: conferir antes de abrir."),
    (2, "2 planos têm periodicidade maior, de até 300 dias. 2 deles aparecem sem execução e podem já ter sido feitos:")])
def test_exportacao_curta_no_singular(planos, esperado):
    plano = pd.DataFrame({"id_plano": ["A", "B"][:planos], "periodicidade_dias": 300})
    os_ = pd.DataFrame({"tipo": ["Corretiva"], "status": "Concluída", "data_fim": [pd.Timestamp("2026-12-01")], "id_plano": [None]})
    assert esperado in preventivas.conferir_cobertura(plano, os_, FIM)["texto"]
