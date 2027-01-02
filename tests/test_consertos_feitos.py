"""Defeitos repetidos: OS cancelada não conta, e OS em aberto é defeito que voltou, não conserto feito.

Regra escolhida pelo John em 01/01/2027. Antes, toda corretiva era chamada de 'conserto' na planilha.
"""
import pandas as pd
import pytest

from src import classificador as cl
from src import decisoes as d
from src import relatorio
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
    assert "1 peça deu defeito 3 vezes ou mais em 90 dias: a válvula de alívio da caldeira, com 3 defeitos." in str(decisoes_de(abas))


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
    assert ("3 defeitos em 90 dias, sem parar a máquina: 3 consertos feitos. A peça foi trocada em 20/11, "
            "e o defeito não voltou desde então. | Esperar mais uma semana | Procurar a causa do defeito") in texto_da_aba(abas, "Onde agir primeiro")


# --- O que o leigo não entendia (3ª revisão, 01/01/2027) ------------------------------------------------------------------

@pytest.mark.parametrize("linhas, motivo", [
    # Empate, e o defeito voltou depois das duas ações (a Bomba 4 da base de exemplo)
    ([("2026-10-10", "2026-10-17", "Concluída", "troca"), ("2026-10-18", "2026-10-25", "Concluída", "ajuste"), ("2026-12-11", None, "Aberta", "")],
     "Trocar e ajustar não resolveram."),
    # A última ação ainda não foi posta à prova (o sensor da Rotuladora)
    ([("2026-11-01", "2026-11-03", "Concluída", "ajuste"), ("2026-11-07", "2026-11-28 01:45", "Concluída", "troca"),
      ("2026-11-28 02:48", "2026-11-28 03:16", "Concluída", "lubrificação")], "Ajustar e trocar não resolveram. Lubrificar: ainda não dá para saber."),
    ([("2026-10-01", None, "Aberta", ""), ("2026-10-02", "2026-11-01", "Concluída", "troca"), ("2026-10-03", "2026-11-02", "Concluída", "ajuste")],
     "Ainda não dá para saber se resolveram: a OS em aberto é de antes de os consertos terminarem."),
    ([("2026-10-01", None, "Aberta", ""), ("2026-10-02", None, "Aberta", ""), ("2026-10-03", "2026-11-02", "Concluída", "troca")],
     "Ainda não dá para saber se resolveu: as 2 OS em aberto são de antes de o conserto terminar."),
    ([("2026-10-01", "2026-11-01", "Concluída", "ajuste")] * 3, "Ainda não dá para saber se resolveram: o defeito não voltou depois."),
    ([("2026-10-01", None, "Concluída", "troca"), ("2026-11-01", None, "Aberta", ""), ("2026-12-01", None, "Aberta", "")],
     "Ainda não dá para saber se resolveu: falta a data do fim."),
    # A ação não tem nome próprio na planilha, mas o defeito voltou
    ([("2026-10-01", "2026-10-02", "Concluída", "reset"), ("2026-11-01", None, "Aberta", ""), ("2026-12-01", None, "Aberta", "")],
     "O defeito voltou depois do conserto."),
    ([(f"2026-11-0{i}", None, "Aberta", "troca") for i in (1, 2, 3)], ""),
])
def test_motivo_de_procurar_a_causa(linhas, motivo):
    linha = defeito(linhas)
    assert d.o_que_nao_resolveu(linha) == (None, d.PROCURAR_A_CAUSA) and d.por_que_procurar_a_causa(linha) == motivo


def test_conta_defeitos_mesmo_com_todos_consertados():
    """'3 consertos, 1 com a máquina parada' parecia dizer que o conserto foi feito com a máquina parada."""
    linha = {"corretivas": 3, "feitos": 3, "falhas": 1, "parou": True, "tempo_parado_h": 6.1, "acao": "troca", "voltou": True}
    assert relatorio.frase_do_defeito(linha) == "3 defeitos em 90 dias, 1 com a máquina parada (6,1 h): 3 consertos feitos. Trocar não resolveu."


def test_nao_resolveu_e_recomendados_sao_explicados(pequena):  # noqa: F811
    trocas = [da_caldeira(900 + i, f"2026-11-{1 + 10 * i:02} 08:00") for i in range(3)]
    onde = texto_da_aba(pequena(trocas), "Onde agir primeiro")
    assert '"Não resolveu" quer dizer que o defeito voltou depois daquele conserto.' in onde
    assert "Descobrir por que a peça não dura: a peça já foi trocada e o defeito voltou. Peça a quem fizer o próximo serviço" in onde
    assert "Procurar a causa do defeito:" not in onde          # só explica o que está na aba


def test_os_dois_recomendados_parecidos():
    texto = relatorio.explicar_recomendados({d.PROCURAR_A_CAUSA, relatorio.NAO_DURA})
    assert "Nos dois casos, peça a quem fizer o próximo serviço para procurar a causa e escrevê-la na OS." in texto
    assert relatorio.explicar_recomendados({"Revisar a parte elétrica"}) == ""


# --- A troca que já falhou não é recomendada de novo (regra confirmada pelo John em 02/01/2027) ------------------------------

@pytest.mark.parametrize("linhas, motivo", [
    # Ajustar é o mais comum, mas a troca também falhou (o bico da Envasadora 2 da base de exemplo)
    ([("2026-10-01", "2026-10-02", "Concluída", "ajuste"), ("2026-11-20", "2026-11-25", "Concluída", "troca"),
      ("2026-11-28", "2026-11-29", "Concluída", "ajuste")], "Ajustar e trocar não resolveram."),
    # Lubrificar é o mais comum (o acoplamento da Bomba 4)
    ([("2026-09-18", "2026-09-19", "Concluída", "troca"), ("2026-10-25", "2026-10-26", "Concluída", "lubrificação"),
      ("2026-10-27", "2026-10-28", "Concluída", "lubrificação")], "Trocar e lubrificar não resolveram."),
    # A regra vale para qualquer ação mais comum
    ([("2026-10-01", "2026-10-02", "Concluída", "reparo de conexão"), ("2026-10-10", "2026-10-11", "Concluída", "troca"),
      ("2026-10-20", "2026-10-21", "Concluída", "reparo de conexão"), ("2026-11-20", None, "Aberta", "")],
     "Refazer a conexão e trocar não resolveram."),
    # A ação mais comum ainda não falhou, mas a troca sim
    ([("2026-10-01", "2026-10-02", "Concluída", "troca"), ("2026-10-10", "2026-10-20", "Concluída", "ajuste"),
      ("2026-10-11", "2026-10-21", "Concluída", "ajuste")], "Trocar não resolveu. Ajustar: ainda não dá para saber."),
])
def test_troca_que_ja_falhou_nao_e_recomendada_de_novo(linhas, motivo):
    linha = defeito(linhas)
    assert d.o_que_nao_resolveu(linha) == (None, d.PROCURAR_A_CAUSA)
    assert d.por_que_procurar_a_causa(linha) == motivo


@pytest.mark.parametrize("linhas, esperado", [
    # Nunca trocaram: trocar continua sendo a recomendação
    ([("2026-10-01", "2026-10-02", "Concluída", "ajuste"), ("2026-11-01", "2026-11-02", "Concluída", "ajuste"), ("2026-12-01", None, "Aberta", "")],
     ("Ajustar", "Trocar a peça em vez de ajustar")),
    # A troca é a mais comum e falhou: a recomendação própria dela já manda procurar a causa
    ([("2026-10-01", "2026-10-02", "Concluída", "troca"), ("2026-11-01", "2026-11-02", "Concluída", "troca"), ("2026-12-01", None, "Aberta", "")],
     ("Trocar", "Descobrir por que a peça não dura")),
    # A troca está só no texto da OS em aberto: ainda não foi feita, então não falhou
    ([("2026-10-01", "2026-10-02", "Concluída", "lubrificação"), ("2026-11-01", None, "Aberta", "troca"), ("2026-12-01", None, "Aberta", "")],
     ("Lubrificar", "Trocar a peça em vez de lubrificar")),
])
def test_outras_recomendacoes_continuam(linhas, esperado):
    assert d.o_que_nao_resolveu(defeito(linhas)) == esperado


def test_planilha_nao_manda_repetir_a_troca(pequena):  # noqa: F811
    abas = pequena([da_caldeira(900, "2026-11-01 08:00", "ajustada"), da_caldeira(901, "2026-11-11 08:00"),
                    da_caldeira(902, "2026-11-21 08:00", "ajustada")])
    onde = texto_da_aba(abas, "Onde agir primeiro")
    assert "3 consertos feitos. Ajustar e trocar não resolveram. | Procurar a causa do defeito" in onde
    assert "Trocar a peça" not in onde
