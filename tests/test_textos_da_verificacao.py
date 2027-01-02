"""Frases erradas achadas na verificação das planilhas por decisão (01/01/2027): cada teste repete o caso da prova.

A base pequena tem só o que o caso precisa: 3 máquinas, uma corretiva por semana, já feita, e 2 inspeções da mecânica.
"""

import re
from types import SimpleNamespace

import numpy as np
import openpyxl
import pandas as pd
import pytest

import main as rotina
from src import classificador, relatorio
from src import decisoes as d
from src import visual as v
from tests.test_dados_ruins import rodar, texto_da_aba  # noqa: F401 (rodar é fixture)

LEGAL = "inspeção legal (NRs)"
PECAS = ["selo mecânico", "rolamento", "motor", "acoplamento", "impelidor", "retentor", "mancal", "gaxeta"]


@pytest.fixture
def pequena(rodar):  # noqa: F811
    def executar(os_extras, legal="N", periodicidade=300, horas=4.0):
        """Com periodicidade 44, as duas inspeções vencem na quarta 16/12/2026."""
        modelo = dict(tag="B-101", tipo="Corretiva", id_plano=None, prioridade=3, especialidade="mecânica", descricao="", horas_estimadas=2.0,
                      horas_reais=2.0, executantes=1, status="Concluída", parada_equipamento="N", tempo_parado_h=np.nan,
                      causa_falha="desgaste", custo_material=10.0)

        def feita(numero, dia, **campos):
            dia = pd.Timestamp(dia)
            return {**modelo, "numero_os": numero, "data_abertura": dia, "data_programada": dia, "data_inicio": dia,
                    "data_fim": dia + pd.Timedelta(hours=2), **campos}

        def bases(os_):
            linhas = [feita(100 + s, pd.Timestamp("2026-12-12 08:00") - pd.Timedelta(weeks=s),
                            descricao=f"bomba B-101 com ruído no {PECAS[s % 8]}, trocado {PECAS[s % 8]}") for s in range(103)]
            linhas += [feita(500 + i, "2026-11-02 08:00", tipo="Preventiva", id_plano=plano, tag=tag, causa_falha=None,
                             descricao="inspeção geral do equipamento") for i, (plano, tag) in enumerate([("PP-1", "CA-301"), ("PP-2", "EM-501")])]
            for extra in os_extras:
                aberta = {**modelo, "horas_reais": np.nan, "status": "Aberta", "data_abertura": pd.Timestamp("2026-12-10 08:00"), **extra}
                linhas.append(feita(extra["numero_os"], extra["feita_em"], **{c: x for c, x in extra.items() if c != "feita_em"})
                              if "feita_em" in extra else aberta)
            tabela = pd.DataFrame(linhas).reindex(columns=os_.columns)
            for coluna in ["data_abertura", "data_programada", "data_inicio", "data_fim"]:
                tabela[coluna] = pd.to_datetime(tabela[coluna]).dt.strftime("%Y-%m-%d %H:%M")
            return tabela

        def planos(plano):
            return pd.DataFrame([{"id_plano": "PP-1", "tag": "CA-301", "tarefa": "Inspeção da caldeira"},
                                 {"id_plano": "PP-2", "tag": "EM-501", "tarefa": "Inspeção de garfos"}]).assign(
                especialidade="mecânica", periodicidade_dias=periodicidade, horas_estimadas=horas, **{LEGAL: legal})
        return rodar(bases, mudar_plano=planos)[0]
    return executar


def prometida(numero, plano, tag, dia="2026-12-19 07:00", **campos):
    return dict(numero_os=numero, tipo="Preventiva", id_plano=plano, tag=tag, status="Programada", data_programada=pd.Timestamp(dia),
                descricao="inspeção", causa_falha=None, **campos)


def decisoes_de(abas):
    return [linha for linha in abas["Decidir"] if linha and isinstance(linha[0], int)]


# --- 1 e 2: inspeção legal (NRs) --------------------------------------------------------------------------------------------

def test_inspecao_legal_recebe_uma_recomendacao_so(pequena):
    """As duas, de dupla, foram prometidas para um sábado com um técnico só e mudaram de dia: a decisão é antecipar, e não aceitar a nova data."""
    abas = pequena([prometida(900, "PP-1", "CA-301", executantes=2), prometida(901, "PP-2", "EM-501", executantes=2)], "S", 44)
    assert [linha[2] for linha in decisoes_de(abas)] == ["Antecipar as 2"]
    uma_a_uma = texto_da_aba(abas, "Uma a uma")
    assert "Aceitar a nova data" not in uma_a_uma and uma_a_uma.count("Seguir a decisão 1 | – | Aba Decidir, decisão 1") == 2


def test_inspecao_sem_os_que_vence_na_semana(pequena, tmp_path):
    """Em vermelho, com o nome certo, e sem a opção de deixar vencer."""
    abas = pequena([], "S", 44)
    [decisao] = decisoes_de(abas)
    assert decisao[1].startswith("2 inspeções legais (NRs) vencem nesta semana e ainda não têm OS aberta: caldeira (16/12)")
    assert decisao[2:4] == ["Abrir as 2 OS no sistema", "Combinar outras datas, antes do vencimento"]
    assert "próxima semana" not in texto_da_aba(abas, "Decidir") + texto_da_aba(abas, "Uma a uma")
    assert "2 inspeções legais (NRs): 2 ainda sem OS" in texto_da_aba(abas, "Resumo")
    assert "sem OS no sistema" not in texto_da_aba(abas, "Resumo")
    assert texto_da_aba(abas, "Preventivas").count(": inspeção legal (NRs)") == 2
    ws = openpyxl.load_workbook(next((tmp_path / "saidas").glob("programacao*.xlsx")))["Decidir"]
    assert ws["C5"].fill.fgColor.rgb == v.FUNDO_GRAVE.fgColor.rgb


def test_inspecao_vencida_sem_os_pede_para_conferir(rodar):  # noqa: F811
    """A linha 'sem OS' some da aba Decidir: a decisão que fica precisa dizer que falta a OS. Até 02/01/2027 ela mandava
    abrir; agora a atrasada sem OS é conferida antes, e a máquina continua sem uso até lá."""
    def marcar(plano):
        plano.loc[plano[LEGAL] == "S", "periodicidade_dias"] = 5
        return plano
    abas = rodar(mudar_plano=marcar)[0]
    decisao = decisoes_de(abas)[0]
    assert "não têm OS aberta" in decisao[1] and "podem já ter sido feitas" in decisao[1]
    assert decisao[2] == "Não usar até inspecionar ou confirmar que já foi feita"
    assert "Mas pode já ter sido feita | Não usar até conferir se já foi feita" in texto_da_aba(abas, "Uma a uma")


def test_inspecao_legal_nao_some_entre_as_comuns(rodar):  # noqa: F811
    """A que mudou de dia e continua no prazo é lembrada na decisão; a que já tem decisão não entra na conta."""
    abas = rodar(mudar_plano=lambda plano: plano.assign(**{LEGAL: "S"}))[0]
    datas = next(linha for linha in decisoes_de(abas) if "mudaram de data" in linha[1])
    assert datas[1].startswith("11 serviços") and "preventiva" not in datas[1]
    assert datas[1].endswith("4 são inspeções legais (NRs); a primeira vence em 16/12. Outras 4 inspeções legais (NRs) já se decidem acima.")


# --- 3 e 4: empate e máquina parada -----------------------------------------------------------------------------------------

def test_empate_de_acoes_nao_vira_afirmacao(pequena):
    acoes = ["ajustada", "trocada", "lubrificada"]        # a troca por último viraria "Esperar mais uma semana" (02/01/2027)
    abas = pequena([dict(numero_os=900 + i, tag="CA-301", feita_em=f"2026-11-{1 + 10 * i:02} 08:00",
                         descricao=f"caldeira CA-301 válvula de alívio vazando, {acao} válvula de alívio") for i, acao in enumerate(acoes)])
    onde = texto_da_aba(abas, "Onde agir primeiro")
    assert ("3 consertos feitos. Ajustar e trocar não resolveram. Lubrificar: ainda não dá para saber. | Procurar a causa do defeito") in onde


@pytest.mark.parametrize("acoes, esperado", [
    (["troca", "ajuste"], "ações diferentes"),
    (["troca", "ajuste", "troca"], "troca"), (["", "", "troca"], "troca"), (["", ""], "")])
def test_acao_mais_comum(acoes, esperado):
    assert classificador.acao_mais_comum(pd.Series(acoes)) == esperado


def test_maquina_parada_que_fica_de_fora_e_avisada(pequena):
    """Prioridade 3 não é urgente pela regra, mas a caldeira está parada: a frase não pode dizer que nada é urgente."""
    cheia = [dict(numero_os=700 + i, prioridade=2, horas_estimadas=9.0, status="Programada",
                  data_programada=pd.Timestamp("2026-12-14 07:00") + pd.Timedelta(days=i % 7)) for i in range(18)]
    parada = dict(numero_os=800, tag="CA-301", horas_estimadas=8.0, parada_equipamento="S", descricao="caldeira CA-301 não liga")
    abas = pequena([*cheia, parada])
    de_fora = next(linha for linha in decisoes_de(abas) if "próxima semana" in linha[1])
    assert de_fora[1] == "1 serviço não coube e fica para a próxima semana. Máquina parada."
    assert "h, e ninguém da mecânica tem tudo isso livre. Máquina parada" in texto_da_aba(abas, "Uma a uma")


# --- 5: Resumo --------------------------------------------------------------------------------------------------------------

def test_resumo_sem_dados_nao_e_normal(pequena):
    resumo = texto_da_aba(pequena([]), "Resumo")
    assert "Preventivas feitas no prazo | sem dados | 100,0% | Sem dados na semana" in resumo
    assert "7 normais" in resumo and "1 número sem dados nesta semana." in resumo
    assert "Nada para fazer agora." in resumo


def test_resumo_lembra_da_decisao_que_nao_esta_na_lista(pequena):
    """A única decisão é aceitar a data nova de uma OS que passou do dia: não entra em 'O que fazer agora'."""
    passou = dict(numero_os=900, tag="CA-301", descricao="caldeira CA-301 rolamento com ruído", status="Programada",
                  data_abertura=pd.Timestamp("2026-12-07 08:00"), data_programada=pd.Timestamp("2026-12-08 07:00"))
    resumo = texto_da_aba(pequena([passou]), "Resumo")
    assert "1 decisão espera por você na planilha de Programação, aba Decidir." in resumo and "Nada para fazer" not in resumo


def test_poucas_paradas_nao_e_historico_curto(pequena):
    parou = dict(numero_os=800, tag="CA-301", parada_equipamento="S", descricao="caldeira CA-301 não liga")
    resumo = texto_da_aba(pequena([parou]), "Resumo")
    assert "Sem comparação: poucas semanas tiveram parada." in resumo and "A exportação ainda não tem" not in resumo


def test_parada_sem_duracao_nao_e_semana_sem_parada():
    mttr = next(i for i in relatorio.INDICADORES if i.chave == "mttr_h")
    assert relatorio.escrever_indicador(mttr, float("nan"), paradas=2) == "duração não registrada"
    assert relatorio.escrever_indicador(mttr, float("nan"), paradas=0) == "sem paradas"


@pytest.mark.parametrize("chave, valor, esperado", [
    ("backlog_semanas", 0.01, "menos de 0,1 semanas"), ("backlog_semanas", 0.0, "0,0 semanas"), ("falhas", 0.08, "menos de 1"),
    ("falhas", 1.8, "cerca de 2"), ("mttr_h", 0.02, "menos de 0,1 h"), ("disponibilidade", 0.9999, "quase 100%"),
    ("disponibilidade", 1.0, "100,0%"), ("perc_preventiva", 0.0001, "menos de 0,1%")])
def test_numero_pequeno_nao_aparece_como_zero(chave, valor, esperado):
    """'0,0 semanas: pior que o normal' parecia erro."""
    assert next(i for i in relatorio.INDICADORES if i.chave == chave).escrever(valor) == esperado


# --- 6 e 7: horas da vaga e plural ------------------------------------------------------------------------------------------

def test_dupla_mostra_as_horas_de_cada_um(pequena):
    """12 h de dupla são 6 h para cada um: cabe em quem tem 7,2 h livres (9,6 h menos as 2,4 h da outra, já marcada na segunda)."""
    abas = pequena([prometida(900, "PP-1", "CA-301", horas_estimadas=12.0, executantes=2),
                    prometida(901, "PP-2", "EM-501", "2026-12-14 07:00", horas_estimadas=4.8, executantes=2)], "S", 44, horas=12.0)
    assert "Leva 12 h (6 h para cada um), e Carlos Mendes e Paulo Teixeira têm 7,2 h livres cada um na segunda." in texto_da_aba(abas, "Decidir")


def test_vagas_no_mesmo_dia_descontam_umas_as_outras(pequena):
    """Duas inspeções de dupla, 4 h cada (2 h por técnico), e só Carlos e Paulo na segunda.

    Conta à mão: 12 h menos a reserva de 20% = 9,6 h livres para cada um; depois da primeira, 7,6 h; depois das duas, 5,6 h.
    Na base pequena não sobra nada para o otimizador escolher. Com a base de exemplo, ele pode entregar outra programação
    de mesmo valor em outro computador, e as horas livres de cada técnico mudam.
    """
    abas = pequena([prometida(900 + i, plano, tag, horas_estimadas=4.0, executantes=2)
                    for i, (plano, tag) in enumerate([("PP-1", "CA-301"), ("PP-2", "EM-501")])], "S", 44)
    livres = re.findall(r"Carlos Mendes e Paulo Teixeira têm ([\d,]+) h livres cada um na segunda", texto_da_aba(abas, "Uma a uma"))
    assert livres == ["9,6", "7,6"]         # antes: 9,6 nas duas
    assert texto_da_aba(abas, "Horas da equipe").count("9,6 h (5,6 h se antecipar a caldeira e a empilhadeira)") == 2


def test_horas_da_equipe_com_muitas_maquinas():
    """8,1 h menos 6,5 h de inspeções = 1,6 h; com 3 máquinas ou mais, aparece a quantidade, e não os nomes."""
    dia = pd.Timestamp("2026-12-14")
    agenda = SimpleNamespace(livres={("T1", dia): 8.1}, vagas={("T1", dia): (6.5, ["bomba 1", "bomba 2", "bomba 3", "bomba 4"])})
    assert "8,1 h (1,6 h se antecipar as inspeções de 4 máquinas)" in relatorio.onde_ha_horas(agenda, "T1", [dia])


def test_singular_e_plural_do_recomendado():
    """O singular vai com 1 item, e o plural só com dois ou mais."""
    for assunto in d.ASSUNTOS.values():
        if assunto.na_decidir:
            assert not re.search(r"\b(os novos|outros|outras|as paradas|das OS)\b", " ".join(assunto.item)), assunto.titulo


def test_uma_preventiva_que_mudou_de_dia(pequena):
    """A preventiva nova vence na quarta, e os 3 mecânicos do dia já têm as 9,6 h tomadas por serviços prometidos."""
    cheios = [dict(numero_os=910 + i, status="Programada", data_programada=pd.Timestamp("2026-12-16 07:00"), horas_estimadas=9.6,
                   descricao="bomba B-101 com ruído no motor") for i in range(3)]
    abas = pequena([prometida(901, "PP-2", "EM-501", "2026-12-14 07:00"), *cheios], "N", 44)
    mudou = next(linha for linha in decisoes_de(abas) if "no dia previsto" in linha[1])
    assert mudou[1].startswith("1 preventiva nova não ficou") and mudou[2:4] == ["Aceitar o novo dia", "Combinar outro dia"]


# --- Textos cortados no Excel -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("texto, largura, forte", [      # medidos no Excel 16, zoom de 100%: o texto pede mais que a coluna
    ("Deixar para próxima semana", 26, False), ("Trocar por um desta semana", 26, False),
    ("Média das últimas 12 semanas", 26, True), ("Total do dia", 11, True)])
def test_texto_que_o_excel_quebra_em_duas_linhas(texto, largura, forte):
    assert v.linhas_do_texto(texto, largura, forte) == 2


def test_linhas_nas_abas_com_altura_para_o_texto():
    """Os lugares em que o texto saiu cortado, nos Excel de exemplo do repositório."""
    def altura(arquivo, aba, procurado, coluna):
        ws = openpyxl.load_workbook(next(rotina.SAIDAS.glob(f"{arquivo}*.xlsx")))[aba]
        linha = next(linha[0].row for linha in ws.iter_rows() if str(linha[coluna].value).startswith(procurado))
        return ws.row_dimensions[linha].height
    assert altura("programacao", "Decidir", "Deixar para próxima semana", 4) >= 30
    assert altura("programacao", "Decidir", "Trocar por um desta semana", 4) >= 30
    assert altura("programacao", "Quem faz o quê", "Total do dia", 6) >= 30
    assert altura("relatorio", "Resumo", "Média das últimas", 3) >= 30
    assert altura("programacao", "Uma a uma", "Venceu em 12/12", 3) >= 75
    assert altura("programacao", "Horas da equipe", "Livre na semana", 11) >= 30
