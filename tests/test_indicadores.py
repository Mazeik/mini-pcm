"""
Testes dos indicadores: tabelas pequenas com o resultado calculado à mão.

Rodar na pasta do projeto:  pytest
"""

import numpy as np
import pandas as pd
import pytest

from src import indicadores as ind

# As contas à mão supõem a planta de 2 turnos (96 h), seja qual for a de configuracao.py (30/12/2026).
# A planta 24 h está em test_escala.py, critério 1.
pytestmark = pytest.mark.usefixtures("planta_2_turnos")

# Todas as datas dos testes partem de uma segunda-feira, 06/01/2025 00:00
T0 = pd.Timestamp("2025-01-06 00:00")


def t(horas):
    """Momento T0 + 'horas' horas."""
    return T0 + pd.Timedelta(hours=horas)


# Valores padrão de uma OS; cada teste só informa o que importa para ele
PADRAO = {
    "numero_os": 0,
    "tag": "B-101",
    "tipo": "Corretiva",
    "prioridade": 3,
    "status": "Concluída",
    "parada_equipamento": "N",
    "tempo_parado_h": 0.0,
    "data_abertura": t(0),
    "data_programada": pd.NaT,
    "data_inicio": pd.NaT,
    "data_fim": pd.NaT,
    "horas_estimadas": 1.0,
    "horas_reais": 1.0,
    "horas_absurdas": False,
}


def montar_os(linhas):
    """Cria a tabela de OS completando cada linha com os valores padrão."""
    tabela = pd.DataFrame([{**PADRAO, "numero_os": i + 1, **linha} for i, linha in enumerate(linhas)])
    for coluna in ["data_abertura", "data_programada", "data_inicio", "data_fim"]:
        tabela[coluna] = pd.to_datetime(tabela[coluna])
    return tabela


EQUIPAMENTOS = pd.DataFrame({
    "tag": ["B-101", "B-102"],
    "descricao": ["Bomba 1", "Bomba 2"],
    "tipo": ["bomba", "bomba"],
    "criticidade": ["A", "B"],
})


# ---------------------------------------------------------------------------
# Falha
# ---------------------------------------------------------------------------

def test_falha_e_so_corretiva_com_parada():
    os_ = montar_os([
        {"tipo": "Corretiva", "parada_equipamento": "S"},   # falha
        {"tipo": "Corretiva", "parada_equipamento": "N"},   # defeito sem parada: não é falha
        {"tipo": "Preventiva", "parada_equipamento": "S"},  # parada planejada: não é falha
        {"tipo": "Corretiva", "parada_equipamento": "S", "data_abertura": t(200)},  # fora da janela
        {"tipo": "Corretiva", "parada_equipamento": "S", "data_abertura": t(50)},   # falha
    ])
    falhas = ind.filtrar_falhas(os_, t(0), t(100))
    assert list(falhas["numero_os"]) == [1, 5]


# ---------------------------------------------------------------------------
# MTBF, MTTR e disponibilidade
# ---------------------------------------------------------------------------

def test_mtbf_mttr_disponibilidade_em_horas_de_operacao():
    # Janela de 2 semanas (segunda 06/01 a segunda 20/01) = 2 x 96 = 192 h de operação.
    # B-101 teve 2 falhas:
    #   - terça 20:00, parada de 10 h de relógio (até quarta 06:00): só 20h-22h contam = 2 h;
    #   - sábado 18:00, parada de 40 h (até segunda 10:00): 4 h no sábado + 0 no domingo
    #     + 4 h na segunda = 8 h.
    # Tempo parado em operação = 10 h.
    # MTBF = (192 - 10) / 2 = 91 h ; MTTR = 10 / 2 = 5 h ; disponibilidade = 182 / 192
    # B-102 não falhou: MTBF e MTTR vazios, disponibilidade 100%.
    os_ = montar_os([
        {"parada_equipamento": "S", "tempo_parado_h": 10.0, "data_abertura": t(24 + 20)},
        {"parada_equipamento": "S", "tempo_parado_h": 40.0, "data_abertura": t(5 * 24 + 18)},
        {"parada_equipamento": "N", "data_abertura": t(30)},                       # não é falha
        {"tipo": "Preventiva", "parada_equipamento": "S", "tempo_parado_h": 3.0,   # parada planejada
         "data_abertura": t(40)},
        {"tag": "B-102", "parada_equipamento": "N", "data_abertura": t(20)},
    ])
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, t(0), t(14 * 24)).set_index("tag")

    assert tabela.loc["B-101", "falhas"] == 2
    assert tabela.loc["B-101", "tempo_parado_h"] == pytest.approx(10.0)
    assert tabela.loc["B-101", "mtbf_h"] == pytest.approx(91.0)
    assert tabela.loc["B-101", "mttr_h"] == pytest.approx(5.0)
    assert tabela.loc["B-101", "disponibilidade"] == pytest.approx(182 / 192)
    assert tabela.loc["B-101", "base_mtbf"] == "poucas falhas"   # menos de 10 falhas (D4)

    assert tabela.loc["B-102", "falhas"] == 0
    assert np.isnan(tabela.loc["B-102", "mtbf_h"])
    assert tabela.loc["B-102", "disponibilidade"] == pytest.approx(1.0)
    assert tabela.loc["B-102", "base_mtbf"] == "sem falhas"


def test_falha_aberta_conta_ate_o_fim_da_janela():
    # Janela de 1 semana = 96 h de operação.
    # B-102: falha aberta no sábado 20:00, ainda sem tempo parado: conta até o fim da janela
    #   (segunda 00:00), mas só 20h-22h de sábado são de operação = 2 h.
    # B-101: falha na quarta 12:00 que durou 300 h: cortada no fim da janela.
    #   Quarta 12h-22h = 10 h, quinta, sexta e sábado = 3 x 16 = 48 h. Total 58 h.
    # B-101: MTTR = 58 h ; MTBF = (96 - 58) / 1 = 38 h
    # B-102: MTTR = 2 h ; MTBF = (96 - 2) / 1 = 94 h
    # São equipamentos diferentes: no mesmo, as paradas se sobreporiam e seriam uma falha só (D4).
    os_ = montar_os([
        {"tag": "B-102", "parada_equipamento": "S", "tempo_parado_h": np.nan, "status": "Em execução",
         "data_abertura": t(5 * 24 + 20)},
        {"parada_equipamento": "S", "tempo_parado_h": 300.0, "data_abertura": t(2 * 24 + 12)},
    ])
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, t(0), t(7 * 24)).set_index("tag")
    assert tabela.loc["B-101", "mttr_h"] == pytest.approx(58.0)
    assert tabela.loc["B-101", "mtbf_h"] == pytest.approx(38.0)
    assert tabela.loc["B-102", "mttr_h"] == pytest.approx(2.0)
    assert tabela.loc["B-102", "mtbf_h"] == pytest.approx(94.0)


def test_resumo_por_tipo_soma_as_horas_dos_equipamentos():
    # 2 bombas x 96 h = 192 h. Uma falha de 10 h na B-101, segunda das 08:00 às 18:00.
    # MTBF do tipo = (192 - 10) / 1 = 182 h ; disponibilidade = 182 / 192
    os_ = montar_os([{"parada_equipamento": "S", "tempo_parado_h": 10.0, "data_abertura": t(8)}])
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, t(0), t(7 * 24))
    por_tipo = ind.indicadores_por_tipo(tabela, ind.horas_de_operacao(t(0), t(7 * 24))).set_index("tipo")
    assert por_tipo.loc["bomba", "mtbf_h"] == pytest.approx(182.0)
    assert por_tipo.loc["bomba", "disponibilidade"] == pytest.approx(182 / 192)


# ---------------------------------------------------------------------------
# Backlog
# ---------------------------------------------------------------------------

def test_backlog_em_semanas():
    # Momento = 100 h. Capacidade = 15 h por semana.
    # Abertas no momento: OS 1 (10 h) e OS 2 (20 h, só terminou depois) = 30 h
    # Backlog = 30 / 15 = 2,0 semanas
    os_ = montar_os([
        {"horas_estimadas": 10, "status": "Aberta", "data_abertura": t(10)},
        {"horas_estimadas": 20, "data_abertura": t(20), "data_fim": t(150)},
        {"horas_estimadas": 5, "data_abertura": t(30), "data_fim": t(40)},     # terminou antes
        {"horas_estimadas": 8, "status": "Cancelada", "data_abertura": t(30)},  # cancelada
        {"horas_estimadas": 7, "status": "Aberta", "data_abertura": t(120)},    # abriu depois
    ])
    assert ind.backlog_semanas(os_, 15, t(100)) == pytest.approx(2.0)


# ---------------------------------------------------------------------------
# % preventiva
# ---------------------------------------------------------------------------

def test_percentual_preventiva():
    # Concluídas na janela [0, 100): preventiva 6 h + corretiva 3 h = 9 h
    # % preventiva = 6 / 9 = 0,667
    os_ = montar_os([
        {"tipo": "Preventiva", "horas_reais": 6.0, "data_fim": t(10)},
        {"tipo": "Corretiva", "horas_reais": 3.0, "data_fim": t(20)},
        {"tipo": "Preventiva", "horas_reais": 600.0, "horas_absurdas": True, "data_fim": t(30)},  # marcada
        {"tipo": "Preventiva", "horas_reais": np.nan, "data_fim": t(40)},   # sem horas
        {"tipo": "Corretiva", "horas_reais": 10.0, "data_fim": t(150)},     # fora da janela
        {"tipo": "Preventiva", "horas_reais": 2.0, "status": "Em execução", "data_fim": pd.NaT},
    ])
    assert ind.percentual_preventiva(os_, t(0), t(100)) == pytest.approx(6 / 9)


# ---------------------------------------------------------------------------
# Aderência à preventiva
# ---------------------------------------------------------------------------

def test_aderencia_preventiva():
    # Programadas na janela de 7 dias (0 a 168 h), sem contar a cancelada: OS 1, 2, 3 e 6.
    # No prazo: OS 1 (mesmo dia, mais tarde) e OS 6 (2 dias antes). Aderência = 2 / 4 = 0,5
    prev = {"tipo": "Preventiva"}
    os_ = montar_os([
        {**prev, "data_programada": t(31), "data_fim": t(40)},                     # dia 2, concluída dia 2
        {**prev, "data_programada": t(31), "data_fim": t(50)},                     # concluída dia 3: atraso
        {**prev, "data_programada": t(55), "status": "Programada"},                 # não concluída
        {**prev, "data_programada": t(55), "status": "Cancelada"},                  # fora do denominador
        {**prev, "data_programada": t(200), "data_fim": t(200)},                   # fora da janela
        {**prev, "data_programada": t(103), "data_fim": t(55)},                    # 2 dias antes
    ])
    assert ind.aderencia_preventiva(os_, t(0), t(168)) == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# Cumprimento da programação
# ---------------------------------------------------------------------------

def test_cumprimento_programacao():
    # Programadas na janela [0, 168), sem prioridade 1 e sem cancelada: OS 1, 2 e 4.
    # Concluída na janela: só a OS 1. Cumprimento = 1 / 3
    os_ = montar_os([
        {"data_programada": t(10), "data_fim": t(12)},
        {"data_programada": t(150), "data_fim": t(170)},                        # terminou na outra semana
        {"prioridade": 1, "data_programada": t(20), "data_fim": t(25)},         # emergência: fora
        {"data_programada": t(30), "status": "Programada"},                      # não executada
        {"data_programada": t(40), "status": "Cancelada"},                       # cancelada: fora
        {"data_programada": t(300), "data_fim": t(301)},                        # fora da janela
    ])
    assert ind.cumprimento_programacao(os_, t(0), t(168)) == pytest.approx(1 / 3)


# ---------------------------------------------------------------------------
# Semana do relatório
# ---------------------------------------------------------------------------

def test_momento_da_foto_e_rotulo():
    # Exportado na quarta 15/01/2025 às 15h -> foto na segunda 13/01 00:00.
    # A semana do relatório é a de 06/01 a 12/01 (semana ISO 2025-02); a de 13/01 não acabou.
    foto = ind.momento_da_foto(pd.Timestamp("2025-01-15 15:00"))
    assert foto == pd.Timestamp("2025-01-13 00:00")
    assert ind.rotulo_semana(foto - pd.Timedelta(days=7)) == "2025-02"
    # Exportado exatamente na segunda 00:00: a foto é a própria segunda
    assert ind.momento_da_foto(pd.Timestamp("2025-01-13 00:00")) == pd.Timestamp("2025-01-13 00:00")


def test_doze_semanas_somam_em_vez_de_tirar_media():
    # 2 semanas, 1 bomba (B-101): 2 x 96 = 192 h de operação.
    # Semana 1: 1 falha de 2 h (segunda 08:00); 3 OS programadas e cumpridas.
    # Semana 2: nenhuma falha; 1 OS programada e não cumprida.
    # Período inteiro: MTBF = (192 - 2) / 1 = 190 h ; falhas por semana = 0,5 ;
    #   cumprimento = (3 + 0) / (3 + 1) = 0,75.
    # (A média das semanas daria MTBF 94 h, porque a semana sem falha some, e cumprimento 0,5.)
    linhas = [{"parada_equipamento": "S", "tempo_parado_h": 2.0, "data_abertura": t(8)}]
    linhas += [{"data_programada": t(10 + i), "data_fim": t(20 + i)} for i in range(3)]
    linhas += [{"data_programada": t(8 * 24), "status": "Programada"}]
    os_ = montar_os(linhas)
    uma_bomba = EQUIPAMENTOS[EQUIPAMENTOS["tag"] == "B-101"]

    periodo = ind.indicadores_do_periodo(os_, uma_bomba, 44, t(14 * 24), semanas=2)
    assert periodo["mtbf_h"] == pytest.approx(190.0)
    assert periodo["falhas"] == pytest.approx(0.5)
    assert periodo["cumprimento_programacao"] == pytest.approx(0.75)


# ---------------------------------------------------------------------------
# Tempo parado e falhas (Etapa 2 das correções)
# ---------------------------------------------------------------------------

FALHA = {"parada_equipamento": "S"}


def semana(os_, numero):
    """Indicadores da B-101 na semana 'numero' (0 = a que começa em T0)."""
    tabela = ind.indicadores_por_equipamento(os_, EQUIPAMENTOS, t(numero * 168), t((numero + 1) * 168))
    return tabela.set_index("tag").loc["B-101"]


def test_parada_que_cruza_tres_semanas():
    # Parada começa na sexta 08:00 (t = 104) e o equipamento continua parado.
    #   Semana 0: sexta 08h-22h = 14 h + sábado 16 h = 30 h. Disponibilidade = 66/96 = 68,75%.
    #   Semanas 1, 2 e 3: parado as 96 h. Disponibilidade 0%.
    # A falha conta só na semana em que começou.
    os_ = montar_os([{**FALHA, "status": "Aguardando peça", "tempo_parado_h": np.nan,
                      "data_abertura": t(4 * 24 + 8)}])

    assert semana(os_, 0)["falhas"] == 1
    assert semana(os_, 0)["disponibilidade"] == pytest.approx(66 / 96)
    for numero in (1, 2, 3):
        assert semana(os_, numero)["falhas"] == 0
        assert semana(os_, numero)["tempo_parado_h"] == pytest.approx(96.0)
        assert semana(os_, numero)["disponibilidade"] == pytest.approx(0.0)


def test_concluida_sem_tempo_parado_conta_falha_mas_nao_parada():
    # Semana de 96 h. Falha A: segunda 08:00, 4 h. Falha B: terça, concluída e sem tempo parado.
    # Falhas = 2; tempo parado = 4 h; MTBF = (96 - 4)/2 = 46 h; MTTR = 4/1 = 4 h (só a conhecida).
    os_ = montar_os([
        {**FALHA, "tempo_parado_h": 4.0, "data_abertura": t(8)},
        {**FALHA, "tempo_parado_h": np.nan, "data_abertura": t(32)},
    ])
    linha = semana(os_, 0)
    assert linha["falhas"] == 2
    assert linha["falhas_sem_duracao"] == 1
    assert linha["tempo_parado_h"] == pytest.approx(4.0)
    assert linha["mtbf_h"] == pytest.approx(46.0)
    assert linha["mttr_h"] == pytest.approx(4.0)
    # e não derruba a semana seguinte
    assert semana(os_, 1)["disponibilidade"] == pytest.approx(1.0)


def test_os_cancelada_nao_e_falha():
    os_ = montar_os([{**FALHA, "status": "Cancelada", "tempo_parado_h": np.nan, "data_abertura": t(8)}])
    for numero in (0, 1):
        assert semana(os_, numero)["falhas"] == 0
        assert semana(os_, numero)["disponibilidade"] == pytest.approx(1.0)


def test_duas_os_da_mesma_parada_sao_uma_falha():
    # Mecânica: segunda 08:00, 2 h (até 10:00). Elétrica: segunda 09:00, 2 h (até 11:00).
    # Uma falha, parada das 08:00 às 11:00 = 3 h (somando daria 4 h).
    os_ = montar_os([
        {**FALHA, "tempo_parado_h": 2.0, "data_abertura": t(8)},
        {**FALHA, "tempo_parado_h": 2.0, "data_abertura": t(9)},
    ])
    linha = semana(os_, 0)
    assert linha["falhas"] == 1
    assert linha["tempo_parado_h"] == pytest.approx(3.0)
    assert linha["mttr_h"] == pytest.approx(3.0)


def test_parada_que_comecou_antes_da_janela():
    # Começa no sábado 20:00 da semana 0 (t = 140) e ainda não terminou.
    # Semana 1: não é falha nova, mas o equipamento ficou parado as 96 h.
    # MTBF e MTTR ficam vazios, porque nenhuma falha começou na semana.
    os_ = montar_os([{**FALHA, "status": "Em execução", "tempo_parado_h": np.nan,
                      "data_abertura": t(5 * 24 + 20)}])
    linha = semana(os_, 1)
    assert linha["falhas"] == 0
    assert linha["tempo_parado_h"] == pytest.approx(96.0)
    assert np.isnan(linha["mtbf_h"]) and np.isnan(linha["mttr_h"])
    assert linha["base_mtbf"] == "sem falhas"


def test_tempo_parado_zero_numa_parada_aberta_vale_como_vazio():
    # Parada na segunda 08:00, OS ainda aberta e tempo parado gravado como 0.
    #   Semana 0: segunda 08h-22h = 14 h + terça a sábado 5 x 16 = 80 h -> 94 h parado de 96 h.
    #   Semana 1: parado as 96 h.
    os_ = montar_os([{**FALHA, "status": "Aberta", "tempo_parado_h": 0.0, "data_abertura": t(8)}])
    assert semana(os_, 0)["tempo_parado_h"] == pytest.approx(94.0)
    assert semana(os_, 1)["disponibilidade"] == pytest.approx(0.0)


def test_tempo_parado_zero_numa_concluida_nao_baixa_o_mttr():
    # Falha A: 4 h. Falha B: concluída com 0 h (não preenchida). MTTR = 4/1 = 4 h, e não 4/2 = 2 h.
    os_ = montar_os([
        {**FALHA, "tempo_parado_h": 4.0, "data_abertura": t(8)},
        {**FALHA, "tempo_parado_h": 0.0, "data_abertura": t(32)},
    ])
    linha = semana(os_, 0)
    assert linha["falhas"] == 2
    assert linha["falhas_sem_duracao"] == 1
    assert linha["mttr_h"] == pytest.approx(4.0)


def test_falhas_com_ressalva_separa_sem_duracao_e_fora_do_cadastro():
    # B-101: 1 falha sem duração. ZZ-999 não existe no cadastro: 2 falhas, uma delas sem duração
    # (conta só em fora_do_cadastro, porque não entra em nenhum indicador).
    os_ = montar_os([
        {**FALHA, "tempo_parado_h": np.nan, "data_abertura": t(8)},
        {**FALHA, "tag": "ZZ-999", "tempo_parado_h": 2.0, "data_abertura": t(8)},
        {**FALHA, "tag": "ZZ-999", "tempo_parado_h": np.nan, "data_abertura": t(32)},
    ])
    assert ind.falhas_com_ressalva(os_, EQUIPAMENTOS, t(0), t(168)) == {"sem_duracao": 1, "fora_do_cadastro": 2}


def test_parada_aberta_com_falha_nova_e_avisada():
    # OS 1: parada esquecida aberta. OS 2: falha nova na mesma bomba -> avisa a OS 1.
    # OS 3: parada aberta em outra bomba, sem falha depois -> não avisa.
    # OS 4: falha depois do momento da foto -> não conta.
    os_ = montar_os([
        {**FALHA, "status": "Aguardando peça", "tempo_parado_h": np.nan, "data_abertura": t(8)},
        {**FALHA, "tempo_parado_h": 2.0, "data_abertura": t(56)},
        {**FALHA, "tag": "B-102", "status": "Aberta", "tempo_parado_h": np.nan, "data_abertura": t(8)},
        {**FALHA, "tempo_parado_h": 2.0, "data_abertura": t(200)},
    ])
    avisos = ind.paradas_abertas_com_falha_nova(os_, t(168))
    assert list(avisos["numero_os"]) == [1]
    assert "1 falha(s)" in avisos["detalhe"].iloc[0] and "(OS 2)" in avisos["detalhe"].iloc[0]


def test_semana_a_programar():
    # Segunda 06/01: a própria semana. Quarta 08/01 e sexta 10/01: a de 13/01.
    assert ind.semana_a_programar(t(9)) == T0
    assert ind.semana_a_programar(t(2 * 24 + 9)) == t(168)
    assert ind.semana_a_programar(t(4 * 24 + 9)) == t(168)
    # --programar vence a regra: quinta 23/01 -> semana de 20/01
    assert ind.semana_a_programar(t(4 * 24), escolhida=pd.Timestamp("2025-01-23")) == t(2 * 168)


def test_programar_atual_vale_em_qualquer_dia():
    # Tarefa agendada de segunda que só rodou na terça: continua na semana de 06/01
    assert ind.semana_a_programar(t(24 + 9), escolhida="atual") == T0
    assert ind.semana_a_programar(t(9), escolhida="atual") == T0


def test_concluida_sem_data_fim_nao_e_backlog():
    # As duas têm 4 h e não têm data de fim; só a Aberta é devida.
    os_ = montar_os([
        {"status": "Concluída", "data_abertura": t(8), "data_fim": pd.NaT, "horas_estimadas": 4.0},
        {"status": "Aberta", "data_abertura": t(8), "data_fim": pd.NaT, "horas_estimadas": 4.0},
    ])
    assert ind.backlog_semanas(os_, 40, t(168)) == pytest.approx(0.1)
