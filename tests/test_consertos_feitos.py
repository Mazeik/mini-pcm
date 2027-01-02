"""Defeitos repetidos: OS cancelada não conta, e OS em aberto é defeito que voltou, não conserto feito.

Regra escolhida pelo John em 02/01/2027. Antes, toda corretiva era chamada de 'conserto' na planilha.
"""
import pandas as pd
import pytest

from src import classificador as cl
from src import decisoes as d
from tests.test_dados_ruins import rodar, texto_da_aba  # noqa: F401
from tests.test_textos_da_verificacao import decisoes_de, pequena  # noqa: F401

FIM = pd.Timestamp("2026-12-14")


def corretivas(linhas):
    """Cada linha: (abertura, fim, status, ação). Sempre o selo do misturador M-202, sem parar a máquina."""
    tabela = pd.DataFrame(linhas, columns=["data_abertura", "data_fim", "status", "acao"])
    return tabela.assign(
        data_abertura=pd.to_datetime(tabela["data_abertura"], format="ISO8601"), data_fim=pd.to_datetime(tabela["data_fim"], format="ISO8601"),
        numero_os=range(1, len(tabela) + 1), tag="M-202", componente="selo mecânico", problema="ruído",
        parada_equipamento="N", tempo_parado_h=0.0)


def defeito(linhas):
    return cl.o_que_mais_quebra(corretivas(linhas), FIM)[0].iloc[0]


# --- A contagem -------------------------------------------------------------------------------------------------------------

def test_cancelada_nao_conta():
    """O selo do Misturador 2 na base de exemplo: 2 feitos e 2 cancelados não são 4 consertos."""
    linha = defeito([("2026-09-25", None, "Cancelada", "troca"), ("2026-09-26 08:00", "2026-09-26 12:00", "Concluída", "lubrificação"),
                     ("2026-09-26 21:00", None, "Cancelada", "ajuste"), ("2026-11-05", "2026-11-11", "Concluída", "troca")])
    assert (linha["corretivas"], linha["feitos"], linha["repetida"]) == (2, 2, "Não")


def test_so_canceladas_somem_da_lista():
    tabela, sem_peca = cl.o_que_mais_quebra(corretivas([(f"2026-11-0{i}", None, "Cancelada", "troca") for i in (1, 2, 3)]), FIM)
    assert tabela.empty and sem_peca == 0


def test_cancelada_sem_peca_no_texto_nao_entra_no_rodape():
    os_ = corretivas([("2026-11-01", None, "Cancelada", ""), ("2026-11-02", "2026-11-03", "Concluída", "")]).assign(componente="")
    assert cl.o_que_mais_quebra(os_, FIM)[1] == 1


@pytest.mark.parametrize("status", ["Aberta", "Programada", "Em execução", "Aguardando peça"])
def test_em_aberto_conta_como_defeito_e_nao_como_conserto(status):
    linha = defeito([("2026-10-01", "2026-10-02", "Concluída", "troca"), ("2026-11-01", "2026-11-02", "Concluída", "troca"),
                     ("2026-12-01", None, status, "ajuste")])
    assert (linha["corretivas"], linha["feitos"], linha["repetida"]) == (3, 2, "Sim")


# --- 'Não resolveu' só com prova --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("linhas, acao, voltou", [
    # Trocou em 02/10 e o defeito voltou em 01/11
    ([("2026-10-01", "2026-10-02", "Concluída", "troca"), ("2026-11-01", None, "Aberta", ""), ("2026-12-01", None, "Aberta", "")], "troca", True),
    # A troca foi a última coisa feita: ninguém sabe ainda se resolveu
    ([("2026-10-01", "2026-10-02", "Concluída", ""), ("2026-10-10", "2026-10-11", "Concluída", ""),
      ("2026-11-01", "2026-11-02", "Concluída", "troca")], "troca", False),
    # As outras OS foram abertas antes de a troca terminar
    ([("2026-11-01", "2026-11-20", "Concluída", "troca"), ("2026-11-05", None, "Aberta", ""), ("2026-11-06", None, "Aberta", "")], "troca", False),
    # A troca está só no texto das OS em aberto: ainda não foi feita
    ([("2026-10-01", "2026-10-02", "Concluída", "ajuste"), ("2026-11-01", None, "Aberta", "troca"), ("2026-12-01", None, "Aberta", "troca")], "ajuste", True),
    # Depois da troca só houve OS cancelada
    ([("2026-10-01", None, "Aberta", ""), ("2026-10-02", None, "Aberta", ""), ("2026-11-01", "2026-11-02", "Concluída", "troca"),
      ("2026-12-01", None, "Cancelada", "")], "troca", False),
    # Sem a data do fim, não dá para saber o que veio depois
    ([("2026-10-01", None, "Concluída", "troca"), ("2026-11-01", None, "Aberta", ""), ("2026-12-01", None, "Aberta", "")], "troca", False),
])
def test_nao_resolveu_so_se_o_defeito_voltou_depois(linhas, acao, voltou):
    linha = defeito(linhas)
    assert (linha["acao"], linha["voltou"]) == (acao, voltou)


# --- As frases na planilha --------------------------------------------------------------------------------------------------

def da_caldeira(numero, dia, acao="trocada", **campos):
    return dict(numero_os=numero, tag="CA-301", descricao=f"caldeira CA-301 válvula de alívio vazando, {acao} válvula de alívio",
                **({"data_abertura": pd.Timestamp(dia)} if campos.get("status") else {"feita_em": dia}), **campos)


def test_frase_separa_feitos_de_em_aberto(pequena):  # noqa: F811
    abas = pequena([da_caldeira(900, "2026-11-01 08:00"), da_caldeira(901, "2026-11-11 08:00"),
                    da_caldeira(902, "2026-12-10 08:00", status="Aberta")])
    onde = texto_da_aba(abas, "Onde agir primeiro")
    assert ("3 defeitos em 90 dias, sem parar a máquina: 2 consertos feitos e 1 OS em aberto. Trocar não resolveu. "
            "| Descobrir por que a peça não dura") in onde
    assert "3 consertos" not in onde and "foi consertada" not in onde
    assert "válvula de alívio da caldeira" in str(decisoes_de(abas)).lower() and "3 defeitos em 90 dias" in str(decisoes_de(abas))


def test_frase_sem_nenhum_conserto_feito(pequena):  # noqa: F811
    abas = pequena([da_caldeira(900 + i, f"2026-12-0{1 + i} 08:00", status="Aberta") for i in range(3)])
    onde = texto_da_aba(abas, "Onde agir primeiro")
    assert "3 defeitos em 90 dias, sem parar a máquina: nenhum conserto feito e 3 OS em aberto. | Procurar a causa do defeito" in onde
    assert "não resolveu" not in onde


def test_tres_canceladas_nao_viram_consertos(pequena):  # noqa: F811
    """O caso extremo da verificação: dizia '3 consertos em 90 dias. Trocar não resolveu'."""
    abas = pequena([da_caldeira(900 + i, f"2026-12-0{1 + i} 08:00", status="Cancelada") for i in range(3)])
    onde = texto_da_aba(abas, "Onde agir primeiro")
    assert "aldeira" not in onde and "Nenhuma peça deu defeito 3 vezes ou mais em 90 dias" in onde


def test_troca_que_ainda_nao_falhou_nao_e_criticada(pequena):  # noqa: F811
    textos = ["caldeira CA-301 válvula de alívio vazando", "caldeira CA-301 válvula de alívio com ruído"]
    abas = pequena([dict(da_caldeira(900 + i, f"2026-11-0{1 + i} 08:00"), descricao=texto) for i, texto in enumerate(textos)]
                   + [da_caldeira(902, "2026-11-20 08:00")])
    assert "3 consertos em 90 dias, sem parar a máquina. | Procurar a causa do defeito" in texto_da_aba(abas, "Onde agir primeiro")


def test_decisao_com_todos_feitos_continua_falando_em_consertos():
    assert d.frase_das_vezes({"corretivas": 3, "feitos": 3}) == "3 consertos em 90 dias"
