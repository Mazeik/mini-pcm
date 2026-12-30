"""Planta 24 h com escala por técnico (passo 2, 30/12/2026): um bloco por critério de aceite.

Semana dos testes: segunda 03/02/2025 a domingo 09/02/2025.
"""

import time

import pandas as pd
import pulp
import pytest

from src import calendario, escala, limpeza, preventivas, travas
from src import indicadores as ind
from src import programacao as prog

SEGUNDA = pd.Timestamp("2025-02-03")
PADRAO = {"tag": "B-101", "tipo": "Corretiva", "prioridade": 3, "criticidade": "B", "especialidade": "mecânica",
          "status": "Aberta", "idade_dias": 0, "horas_estimadas": 1.0, "descricao": "teste",
          "dia_fixo": float("nan"), "aviso_data": "", "executantes": 1}
VERSOES = [prog.programar_por_regra, prog.programar_otimizado]


def dia(numero):
    return SEGUNDA + pd.Timedelta(days=numero)


def montar_candidatas(*linhas):
    return prog.completar_colunas(pd.DataFrame([{**PADRAO, **linha} for linha in linhas]))


def montar_tecnicos(*linhas):
    padrao = {"nome": "Fulano", "especialidade": "mecânica", "turno": 1, "horas_semana": 42.0}
    return pd.DataFrame([{**padrao, "id_tecnico": f"T{i:02d}", **linha} for i, linha in enumerate(linhas, start=1)])


def montar_escala(**jornadas):
    """T01=[12, 0, ...]: horas de segunda a domingo. Com (horas, turno), muda o turno do dia."""
    linhas = []
    for tecnico, horas in jornadas.items():
        for numero, valor in enumerate(horas):
            h, turno = valor if isinstance(valor, tuple) else (valor, None)
            linhas.append({"id_tecnico": tecnico, "data": dia(numero), "horas": h, "turno": turno})
    return pd.DataFrame(linhas)


def pela_escala(tecnicos, fracao=1.0, **jornadas):
    """Tabela de capacidade com 100% das horas programáveis, para a conta à mão ficar direta."""
    semana, _ = escala.da_semana(montar_escala(**jornadas), tecnicos, SEGUNDA)
    return prog.capacidade_pela_escala(tecnicos, semana, fracao)


def programar(candidatas, capacidade, versao=prog.programar_otimizado):
    """Programa, distribui e confere as restrições. Devolve (por_dia, não programadas, avisos)."""
    alocadas, nao = versao(candidatas, capacidade)
    assert prog.verificar_restricoes(alocadas, candidatas, capacidade, exigir_mesmo_turno=True) == []
    detalhe = prog.detalhar(alocadas, candidatas, capacidade)
    por_dia = prog.distribuir_por_dia(detalhe, capacidade, SEGUNDA)
    assert prog.verificar_escala(por_dia, detalhe, capacidade, SEGUNDA) == []
    return por_dia, nao, prog.avisos_de_data(por_dia, candidatas, capacidade)


DIA_SIM_DIA_NAO = [12, 0, 12, 0, 12, 0, 12]     # 12x36 que começa na segunda
DIA_NAO_DIA_SIM = [0, 12, 0, 12, 0, 12, 0]      # a outra turma


# --- Critério 1: 24 h x 7 dias = 168 h por semana -------------------------------------------------------

def test_criterio_1_semana_de_168_horas(planta_24h):
    assert calendario.horas_de_operacao_entre(SEGUNDA, dia(7)) == 168
    # Domingo 22h a segunda 5h: 7 h, sem descontar noite nem domingo
    assert calendario.horas_de_operacao_entre(dia(6) + pd.Timedelta(hours=22), dia(7) + pd.Timedelta(hours=5)) == 7
    assert calendario.proximo_horario_de_operacao(dia(6) + pd.Timedelta(hours=3)) == dia(6) + pd.Timedelta(hours=3)


def test_criterio_1_mtbf_e_disponibilidade_a_mao(planta_24h):
    # Falhas: terça 22h, 10 h parada (atravessa a noite); domingo 10h, 4 h parada.
    # Parado = 14 h. MTBF = (168 - 14) / 2 = 77 h. MTTR = 14 / 2 = 7 h. Disponibilidade = 154 / 168.
    os_ = pd.DataFrame({
        "numero_os": [1, 2], "tag": "B-101", "tipo": "Corretiva", "parada_equipamento": "S", "status": "Concluída",
        "data_abertura": [dia(1) + pd.Timedelta(hours=22), dia(6) + pd.Timedelta(hours=10)],
        "tempo_parado_h": [10.0, 4.0]})
    equipamentos = pd.DataFrame({"tag": ["B-101"], "descricao": ["Bomba"], "tipo": ["bomba"], "criticidade": ["A"]})
    linha = ind.indicadores_por_equipamento(os_, equipamentos, SEGUNDA, dia(7)).iloc[0]
    assert linha["mtbf_h"] == pytest.approx(77)
    assert linha["mttr_h"] == pytest.approx(7)
    assert linha["disponibilidade"] == pytest.approx(154 / 168)


# --- Critério 2: cada técnico só nos dias e nas horas da escala dele ---------------------------------------

@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_2_ninguem_trabalha_na_folga(versao):
    # 12x36 com 80% programável: 9,6 h por turno. T01 tem 4 turnos (38,4 h); T02 tem 3 (28,8 h).
    capacidade = pela_escala(montar_tecnicos({}, {}), 0.8, T01=DIA_SIM_DIA_NAO, T02=DIA_NAO_DIA_SIM)
    assert list(capacidade["capacidade_h"]) == pytest.approx([38.4, 28.8])
    candidatas = montar_candidatas(*[{"numero_os": str(i), "horas_estimadas": 5} for i in range(14)])
    por_dia, _, _ = programar(candidatas, capacidade, versao)
    dias = {t: set(grupo["dia"]) for t, grupo in por_dia.groupby("id_tecnico")}
    assert dias["T01"] <= {"Seg", "Qua", "Sex", "Dom"} and dias["T02"] <= {"Ter", "Qui", "Sáb"}
    assert por_dia.groupby(["id_tecnico", "data"])["horas"].sum().max() <= 9.6 + 0.01


def test_criterio_2_a_conferencia_acusa_quem_esta_de_folga():
    tecnicos = montar_tecnicos({})
    capacidade = pela_escala(tecnicos, T01=DIA_SIM_DIA_NAO)
    candidatas = montar_candidatas({"numero_os": "A", "horas_estimadas": 4})
    detalhe = prog.detalhar(pd.DataFrame({"numero_os": ["A"], "id_tecnico": ["T01"]}), candidatas, capacidade)
    por_dia = prog.distribuir_por_dia(detalhe, capacidade, SEGUNDA)
    na_folga = por_dia.assign(data=dia(1))
    assert prog.verificar_escala(na_folga, detalhe, capacidade, SEGUNDA) == ["Técnico T01: 4 h em Ter, mas está de folga"]
    demais = por_dia.assign(horas=13.0)
    assert "a escala permite 12 h" in prog.verificar_escala(demais, detalhe, capacidade, SEGUNDA)[0]


def test_criterio_2_turno_da_noite_fica_inteiro_no_dia_em_que_comeca():
    # Noite das 19h às 7h, com início na segunda: as 12 h são da segunda, e a terça é folga.
    capacidade = pela_escala(montar_tecnicos({"turno": 2}), T01=[12, 0, 0, 0, 0, 0, 0])
    por_dia, _, _ = programar(montar_candidatas({"numero_os": "A", "horas_estimadas": 12}), capacidade)
    assert list(zip(por_dia["dia"], por_dia["horas"], por_dia["turno"])) == [("Seg", 12, "2")]


def test_emergencia_vai_para_quem_trabalha_mais_cedo():
    # T01 só trabalha a partir de quinta; T02 está na planta na segunda. Os dois têm horas para a P1.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[0, 0, 0, 12, 12, 12, 0], T02=[12, 0, 0, 0, 0, 0, 0])
    por_dia, _, _ = programar(montar_candidatas({"numero_os": "E", "prioridade": 1, "horas_estimadas": 6}), capacidade)
    assert list(zip(por_dia["id_tecnico"], por_dia["dia"])) == [("T02", "Seg")]


# --- Critério 3: o domingo fica no domingo -----------------------------------------------------------------

@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_3_prometida_para_domingo_fica_no_domingo(versao):
    os_ = pd.DataFrame([{**PADRAO, "numero_os": 1, "status": "Programada", "data_abertura": dia(-10),
                         "data_programada": dia(6) + pd.Timedelta(hours=7), "horas_estimadas": 3.0}])
    novas = pd.DataFrame(columns=["tag", "tipo", "prioridade", "especialidade", "descricao", "horas_estimadas",
                                  "data_programada"]).astype({"data_programada": "datetime64[ns]"})
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})
    candidatas = prog.montar_candidatas(os_, novas, equipamentos, SEGUNDA, com_domingo=True)
    capacidade = pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO)
    por_dia, _, avisos = programar(candidatas, capacidade, versao)
    assert list(por_dia["dia"]) == ["Dom"]
    assert avisos.empty


def test_prometida_na_folga_da_especialidade_muda_com_aviso():
    # Prometida para domingo, mas o único mecânico folga no domingo: adiantada para o sábado, com o motivo.
    # A outra está prometida para segunda, também folga dele: começa na terça.
    capacidade = pela_escala(montar_tecnicos({}), T01=DIA_NAO_DIA_SIM)
    candidatas = montar_candidatas({"numero_os": "D", "dia_fixo": 6}, {"numero_os": "S", "dia_fixo": 0})
    por_dia, _, avisos = programar(candidatas, capacidade)
    assert dict(zip(por_dia["numero_os"], por_dia["dia"])) == {"D": "Sáb", "S": "Ter"}
    assert avisos["detalhe"].str.contains("especialidade de folga nesse dia").all() and len(avisos) == 2


def test_prometida_em_dia_cheio_vai_para_quem_comeca_antes():
    # Segunda: T01 está cheio com F1. F2 também é de segunda: T02 trabalha na terça, T01 só na quarta.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=DIA_SIM_DIA_NAO, T02=DIA_NAO_DIA_SIM)
    candidatas = montar_candidatas({"numero_os": "F1", "dia_fixo": 0, "horas_estimadas": 12, "prioridade": 2},
                                   {"numero_os": "F2", "dia_fixo": 0, "horas_estimadas": 3})
    por_dia, _, avisos = programar(candidatas, capacidade)
    assert list(por_dia.loc[por_dia["numero_os"] == "F2", "dia"]) == ["Ter"]
    assert "dia já cheio" in avisos.loc[0, "detalhe"]


@pytest.mark.parametrize("dias, esperado", [
    ({"mecânica": {dia(d) for d in (0, 2, 4, 6)}}, dia(6)),    # há mecânico no domingo: fica
    ({"mecânica": {dia(d) for d in (1, 3)}}, dia(3)),          # folga: o último dia com equipe antes de vencer
    ({"mecânica": set()}, dia(6)),                             # ninguém na semana: a data não muda
])
def test_criterio_3_preventiva_que_vence_no_domingo(dias, esperado):
    plano = pd.DataFrame([{"id_plano": "PP-001", "tag": "B-101", "tarefa": "Tarefa", "especialidade": "mecânica",
                           "periodicidade_dias": 30, "horas_estimadas": 1.0}])
    os_ = pd.DataFrame([{"numero_os": 1, "tipo": "Preventiva", "status": "Concluída", "id_plano": "PP-001",
                         "data_fim": pd.Timestamp("2025-01-10 15:00")}])   # + 30 dias = domingo 09/02
    lista = preventivas.lista_da_semana(plano, os_, SEGUNDA)
    abrir = preventivas.os_para_abrir(lista, SEGUNDA, dias)
    assert abrir.loc[0, "data_programada"] == esperado + pd.Timedelta(hours=7)


def test_preventiva_atrasada_vai_para_o_primeiro_dia_com_equipe():
    assert preventivas.dia_com_equipe(SEGUNDA, {dia(2), dia(4)}, SEGUNDA) == dia(2)


def test_domingo_tambem_pela_jornada_sem_escala():
    # 7º valor em JORNADA_DIA: a planta sem escala.csv também pode ter equipe no domingo
    jornada = [6, 6, 6, 6, 6, 6, 6]
    capacidade = prog.capacidade_dos_tecnicos(montar_tecnicos({}), 1.0, [1])   # 42 h
    dias = prog.dias_com_equipe(capacidade, SEGUNDA, jornada)
    assert prog.trabalha_no_domingo(jornada) and dia(6) in dias["mecânica"]
    assert not prog.trabalha_no_domingo([8, 8, 8, 8, 8, 4])


# --- Critério 4: dupla no mesmo turno e nos mesmos dias -------------------------------------------------------

@pytest.mark.parametrize("versao", VERSOES)
@pytest.mark.parametrize("dia_fixo", [float("nan"), 0])
def test_criterio_4_dupla_so_com_quem_trabalha_nos_mesmos_dias(versao, dia_fixo):
    # T01 e T02 são do mesmo turno, mas de turmas alternadas: nunca se encontram. T03 é da turma do T01.
    capacidade = pela_escala(montar_tecnicos({}, {}, {}),
                             T01=DIA_SIM_DIA_NAO, T02=[0, 12, 0, 12, 0, 12, 12], T03=DIA_SIM_DIA_NAO)
    candidatas = montar_candidatas({"numero_os": "D", "horas_estimadas": 40, "executantes": 2, "dia_fixo": dia_fixo})
    por_dia, _, avisos = programar(candidatas, capacidade, versao)
    assert {t: list(g["dia"]) for t, g in por_dia.groupby("id_tecnico")} == {"T01": ["Seg", "Qua"], "T03": ["Seg", "Qua"]}
    assert avisos.empty


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_4_turmas_que_nunca_se_encontram(versao):
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=DIA_SIM_DIA_NAO, T02=DIA_NAO_DIA_SIM)
    candidatas = montar_candidatas({"numero_os": "D", "horas_estimadas": 4, "executantes": 2})
    por_dia, nao, _ = programar(candidatas, capacidade, versao)
    assert por_dia.empty
    assert nao.loc[0, "motivo"] == prog.SEM_DIA_COMUM


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_4_dupla_dia_e_noite_so_se_nenhum_turno_da_conta(versao):
    # Um técnico de dia e um de noite, nos mesmos dias: a dupla sai com aviso (D2)
    tecnicos = montar_tecnicos({"turno": 1}, {"turno": 2})
    capacidade = pela_escala(tecnicos, T01=DIA_SIM_DIA_NAO, T02=DIA_SIM_DIA_NAO)
    candidatas = montar_candidatas({"numero_os": "D", "horas_estimadas": 4, "executantes": 2})
    _, _, avisos = programar(candidatas, capacidade, versao)
    assert list(avisos["assunto"]) == ["Dupla em turnos diferentes"]
    assert "T02 no 2º turno" in avisos.loc[0, "detalhe"]


@pytest.mark.parametrize("versao", VERSOES)
def test_criterio_4_quem_reveza_dia_e_noite(versao):
    # Escala 2 dias, 2 noites. T01: dia, dia, noite, noite. T02: dia, noite, noite, folga.
    # No mesmo turno só na segunda (dia) e na quarta (noite).
    capacidade = pela_escala(
        montar_tecnicos({}, {}),
        T01=[(12, "dia"), (12, "dia"), (12, "noite"), (12, "noite"), 0, 0, 0],
        T02=[(12, "DIA"), (12, "noite"), (12, "noite"), 0, 0, 0, 0])
    assert list(capacidade["turno"]) == ["DIA e NOITE", "DIA e NOITE"]
    candidatas = montar_candidatas({"numero_os": "D", "horas_estimadas": 40, "executantes": 2})   # 20 h de cada um
    por_dia, _, avisos = programar(candidatas, capacidade, versao)
    assert set(por_dia["dia"]) == {"Seg", "Qua"}
    assert avisos.empty


def test_criterio_4_duplas_que_disputam_os_mesmos_dias():
    # Os três só se encontram na segunda (12 h). Duplas de 8 h por técnico: só uma cabe, seja qual for o par.
    # Somando a semana inteira pareceriam caber as três.
    capacidade = pela_escala(montar_tecnicos({}, {}, {}), T01=[12, 12, 0, 0, 0, 0, 0], T02=[12, 0, 12, 0, 0, 0, 0],
                             T03=[12, 0, 0, 12, 0, 0, 0])
    candidatas = montar_candidatas(*[{"numero_os": n, "horas_estimadas": 16, "executantes": 2} for n in "ABC"])
    por_dia, nao, _ = programar(candidatas, capacidade)
    assert por_dia["numero_os"].nunique() == 1 and len(nao) == 2


def test_criterio_4_dias_das_duplas_sao_calculados_juntos():
    # T01 trabalha segunda e terça; T02, segunda e terça; T03, só segunda. A dupla A é de T01 e T02, e a B,
    # de T01 e T03. Nos primeiros dias livres, A ocuparia a segunda, a única de B. Juntas, cabem: A na terça.
    capacidade = pela_escala(montar_tecnicos({}, {}, {}), T01=[12, 12, 0, 0, 0, 0, 0], T02=[12, 12, 0, 0, 0, 0, 0],
                             T03=[12, 0, 0, 0, 0, 0, 0])
    candidatas = montar_candidatas({"numero_os": "A", "horas_estimadas": 24, "executantes": 2},
                                   {"numero_os": "B", "horas_estimadas": 24, "executantes": 2})
    alocadas = pd.DataFrame({"numero_os": ["A", "A", "B", "B"], "id_tecnico": ["T01", "T02", "T01", "T03"]})
    por_dia = prog.distribuir_por_dia(prog.detalhar(alocadas, candidatas, capacidade), capacidade, SEGUNDA)
    assert por_dia.groupby("numero_os")["dia"].agg(set).to_dict() == {"A": {"Ter"}, "B": {"Seg"}}


# --- Critério 5: sem escala.csv, a jornada atual ------------------------------------------------------------

def test_criterio_5_sem_arquivo(tmp_path):
    assert escala.ler(tmp_path) is None
    # O aviso e os números da rotina inteira estão em test_dados_ruins.py (criterio_8) e na referência


# --- Critério 6: escala com problema para ou avisa -------------------------------------------------------------

@pytest.mark.parametrize("mudanca, mensagem", [
    ({"id_tecnico": "T99"}, "T99 não está em tecnicos.csv"),
    ({"id_tecnico": None}, "id_tecnico vazio"),
    ({"horas": None}, "horas ''"),
    ({"horas": -1.0}, "horas '-1'"),
    ({"horas": 25.0}, "horas '25'"),
    ({"data": dia(1)}, "dia repetido"),
    ({"data": pd.NaT}, "linhas sem data"),
])
def test_criterio_6_escala_errada_para(mudanca, mensagem):
    tabela = montar_escala(T01=DIA_SIM_DIA_NAO)
    for coluna, valor in mudanca.items():
        tabela.loc[0, coluna] = valor
    with pytest.raises(limpeza.ErroDeDados, match=mensagem):
        escala.da_semana(tabela, montar_tecnicos({}), SEGUNDA)


def test_criterio_6_limites_da_semana():
    with pytest.raises(limpeza.ErroDeDados, match="T01: 72 h na semana .máximo 60"):
        escala.da_semana(montar_escala(T01=[12] * 6 + [0]), montar_tecnicos({}), SEGUNDA)
    with pytest.raises(limpeza.ErroDeDados, match="férias"):
        escala.da_semana(montar_escala(T01=DIA_SIM_DIA_NAO), montar_tecnicos({"horas_semana": 0}), SEGUNDA)
    with pytest.raises(limpeza.ErroDeDados, match="ninguém trabalha"):
        escala.da_semana(montar_escala(T01=[0] * 7), montar_tecnicos({}), SEGUNDA)
    with pytest.raises(limpeza.ErroDeDados, match="não há nenhuma linha da semana"):
        escala.da_semana(montar_escala(T01=[12] * 3), montar_tecnicos({}), dia(7))


def test_criterio_6_dia_que_falta_vira_folga_com_aviso():
    tecnicos = montar_tecnicos({}, {}, {"horas_semana": 0})   # T03 de férias: não precisa estar na escala
    tabela, faltas = escala.da_semana(montar_escala(T01=[12, 0, 12]), tecnicos, SEGUNDA)
    assert tabela.loc[0, "jornada"] == [12, 0, 12, 0, 0, 0, 0]
    assert {codigo: len(dias) for codigo, dias in faltas.items()} == {"T01": 4, "T02": 7}
    assert "T01 (06/02, 07/02, 08/02, 09/02)" in escala.texto_das_faltas(faltas)


def test_criterio_6_outra_semana_nao_atrapalha():
    # Alguém que já saiu continua nas linhas antigas da escala: não para a rotina
    antiga = montar_escala(T99=[12]).assign(data=dia(-7))
    tabela, faltas = escala.da_semana(pd.concat([antiga, montar_escala(T01=DIA_SIM_DIA_NAO)], ignore_index=True),
                                      montar_tecnicos({}), SEGUNDA)
    assert len(tabela) == 1 and faltas == {}


def test_escala_lida_do_arquivo(tmp_path):
    # Data brasileira, vírgula decimal, código em minúsculas com espaço e turno só em um dia
    (tmp_path / "escala.csv").write_text(
        "id_tecnico;data;horas;turno\n t01 ;03/02/2025;11,5;\nT01;2025-02-04;0;\nT01;05/02/2025;12;3\n", encoding="utf-8")
    lida = escala.ler(tmp_path)
    tabela, _ = escala.da_semana(lida, montar_tecnicos({}), SEGUNDA)
    assert tabela.loc[0, "jornada"][:3] == [11.5, 0, 12]
    assert tabela.loc[0, "turnos"][:3] == ["1", "1", "3"]


def test_escala_sem_coluna_obrigatoria_para(tmp_path):
    (tmp_path / "escala.csv").write_text("id_tecnico;data\nT01;03/02/2025\n", encoding="utf-8")
    with pytest.raises(limpeza.ErroDeDados, match="horas"):
        escala.ler(tmp_path)


def test_tecnico_com_codigo_numerico():
    tecnicos = montar_tecnicos({"id_tecnico": 7})
    tabela, faltas = escala.da_semana(montar_escala(T07=DIA_SIM_DIA_NAO).assign(id_tecnico=7.0), tecnicos, SEGUNDA)
    travas.conferir_tecnicos(tecnicos)
    assert sum(tabela.loc[0, "jornada"]) == 48 and faltas == {}


# --- Correções da verificação do PR 5 (30/12/2026) ---------------------------------------------------------------

def equipe_repetida(vezes):
    """12 mecânicos (vezes = 1) em 12 x 36 e uma fila de OS de valores parecidos: difícil de provar a melhor."""
    turmas = {f"T{i:02d}": (DIA_SIM_DIA_NAO if i % 2 else DIA_NAO_DIA_SIM) for i in range(1, 12 * vezes + 1)}
    tecnicos = montar_tecnicos(*[{"turno": 1 + (i // 2) % 2} for i in range(12 * vezes)])
    linhas = [{"numero_os": str(i), "horas_estimadas": 5 + (i * 7) % 23 + 0.5 * (i % 2), "executantes": 1 + i % 2,
               "prioridade": 3 + i % 2, "criticidade": "ABC"[i % 3]} for i in range(60 * vezes)]
    return montar_candidatas({"numero_os": "F", "dia_fixo": 0, "horas_estimadas": 3}, *linhas), \
        pela_escala(tecnicos, 0.8, **turmas)


def test_equipe_grande_termina_no_tempo_e_diz_que_nao_provou():
    candidatas, capacidade = equipe_repetida(2)
    comeco = time.monotonic()
    alocadas, _ = prog.programar_otimizado(candidatas, capacidade, segundos=4)
    assert time.monotonic() - comeco < 25           # folga para computador lento; antes, passava de minutos
    assert alocadas.attrs["sem_prova"] == ["mecânica"]
    # Continua respeitando tudo, com a prometida no lugar, e não perde para a regra simples
    assert prog.verificar_restricoes(alocadas, candidatas, capacidade, exigir_mesmo_turno=True) == []
    detalhe = prog.detalhar(alocadas, candidatas, capacidade)
    por_dia = prog.distribuir_por_dia(detalhe, capacidade, SEGUNDA)
    assert prog.verificar_escala(por_dia, detalhe, capacidade, SEGUNDA) == []
    assert set(por_dia.loc[por_dia["numero_os"] == "F", "dia"]) == {"Seg"}

    def valor(tabela):
        return candidatas.loc[candidatas["numero_os"].isin(tabela["numero_os"]), "valor"].sum()
    assert valor(alocadas) >= valor(prog.programar_por_regra(candidatas, capacidade)[0])


def test_equipe_pequena_continua_com_prova():
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=DIA_SIM_DIA_NAO, T02=DIA_NAO_DIA_SIM)
    alocadas, _ = prog.programar_otimizado(montar_candidatas({"numero_os": "A"}), capacidade)
    assert alocadas.attrs["sem_prova"] == []


def motivos(capacidade, *linhas):
    _, _, avisos = programar(montar_candidatas(*linhas), capacidade)
    return dict(zip(avisos["numero_os"], avisos["detalhe"]))


def test_motivo_dupla_em_turnos_diferentes_no_dia_prometido():
    # Quarta: T01 de dia e T02 de noite. Quinta: os dois de dia. O dia prometido está vazio, e não cheio.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[0, 0, (12, "1"), (12, "1"), 0, 0, 0],
                             T02=[0, 0, (12, "2"), (12, "1"), 0, 0, 0])
    detalhe = motivos(capacidade, {"numero_os": "D", "dia_fixo": 2, "horas_estimadas": 6, "executantes": 2})["D"]
    assert "começa em 06/02" in detalhe
    assert "turnos diferentes" in detalhe and "cheio" not in detalhe


def test_motivo_adiantada_por_turnos_diferentes():
    # O mesmo caso ao contrário: juntos só na segunda
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[(12, "1"), 0, (12, "1"), 0, 0, 0, 0],
                             T02=[(12, "1"), 0, (12, "2"), 0, 0, 0, 0])
    detalhe = motivos(capacidade, {"numero_os": "D", "dia_fixo": 2, "horas_estimadas": 6, "executantes": 2})["D"]
    assert "adiantada para 03/02" in detalhe and "turnos diferentes" in detalhe


def test_motivo_so_um_dos_dois_trabalha_no_dia():
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[0, 0, 12, 12, 0, 0, 0], T02=[0, 0, 0, 12, 0, 0, 0])
    detalhe = motivos(capacidade, {"numero_os": "D", "dia_fixo": 2, "horas_estimadas": 6, "executantes": 2})["D"]
    assert "só 1 técnico da especialidade trabalha nesse dia" in detalhe


def test_motivo_dia_com_horas_mas_nao_para_a_os_inteira():
    # Quarta: T02 tem 12 h livres, mas a OS tem 20 h e ele só trabalha nesse dia. Fica com T01, na quinta e na sexta.
    capacidade = pela_escala(montar_tecnicos({}, {}), T01=[0, 0, 0, 12, 12, 0, 0], T02=[0, 0, 12, 0, 0, 0, 0])
    detalhe = motivos(capacidade, {"numero_os": "G", "dia_fixo": 2, "horas_estimadas": 20})["G"]
    assert "não tem horas para a OS inteira" in detalhe and "cheio" not in detalhe


def com_preventiva(capacidade, *outras, vence=6, horas=3, situacao="Vencendo"):
    """Programa uma preventiva nova (NOVA-1) e devolve (dias dela, avisos dela, linha do CSV)."""
    novas = pd.DataFrame([{"tag": "B-101", "tipo": "Preventiva", "prioridade": 3, "especialidade": "mecânica",
                           "descricao": "teste", "horas_estimadas": horas, "situacao": situacao, "vencimento": dia(vence),
                           "data_programada": dia(max(vence, 0)) + pd.Timedelta(hours=7)}])
    abertas = pd.DataFrame([{**PADRAO, "numero_os": n, "data_abertura": dia(-3), "data_programada": pd.NaT, **linha}
                            for n, linha in enumerate(outras, start=1)]
                           or [{**PADRAO, "numero_os": 0, "data_abertura": dia(-3), "data_programada": pd.NaT,
                                "status": "Concluída"}])
    abertas["data_programada"] = pd.to_datetime(abertas["data_programada"])
    equipamentos = pd.DataFrame({"tag": ["B-101"], "criticidade": ["A"]})
    candidatas = prog.montar_candidatas(abertas, novas, equipamentos, SEGUNDA, com_domingo=True)
    por_dia, _, avisos = programar(candidatas, capacidade)
    csv = prog.datas_das_preventivas(novas, por_dia, avisos)
    dela = avisos[avisos["numero_os"] == "NOVA-1"]
    assert set(dela["assunto"]) <= {"Preventiva mudou de dia"}
    return list(por_dia.loc[por_dia["numero_os"] == "NOVA-1", "dia"]), " ".join(dela["detalhe"]), csv.iloc[0]


def test_preventiva_nova_fica_no_domingo_se_ha_espaco():
    # A semana inteira está livre: antes ela ia para a segunda, sem aviso, e o CSV dizia domingo
    dias, aviso, csv = com_preventiva(pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO))
    assert (dias, aviso, csv["aviso"]) == (["Dom"], "", "")
    assert csv["data_programada"] == dia(6) + pd.Timedelta(hours=7)


def test_preventiva_nova_com_domingo_cheio_diz_o_motivo():
    prometida = {"status": "Programada", "data_programada": dia(6), "horas_estimadas": 12}
    dias, aviso, csv = com_preventiva(pela_escala(montar_tecnicos({}), T01=[0, 0, 0, 0, 12, 0, 12]), prometida)
    assert dias == ["Sex"]
    assert aviso == "prevista para 09/02 (Dom), programada para 07/02 (Sex): sem espaço na agenda de T01 nesse dia"
    assert csv["aviso"] == aviso and csv["data_programada"] == dia(4) + pd.Timedelta(hours=7)


def test_preventiva_nova_na_folga_da_especialidade_muda_com_aviso():
    dias, aviso, _ = com_preventiva(pela_escala(montar_tecnicos({}), T01=DIA_NAO_DIA_SIM))
    assert dias == ["Sáb"] and "especialidade de folga nesse dia" in aviso


def test_preventiva_nova_depois_do_vencimento_diz_que_atrasou():
    dias, aviso, _ = com_preventiva(pela_escala(montar_tecnicos({}), T01=[0, 0, 0, 12, 0, 0, 0]), vence=1)
    assert dias == ["Qui"] and "com atraso" in aviso


def test_preventiva_nova_que_nao_coube_fica_sem_data_no_csv():
    dias, _, csv = com_preventiva(pela_escala(montar_tecnicos({}), T01=[12, 0, 0, 0, 0, 0, 0]), {"prioridade": 1,
                                  "horas_estimadas": 11})
    assert dias == [] and pd.isna(csv["data_programada"]) and "não coube" in csv["aviso"]


# --- Erros comuns da verificação das correções do PR 5 (passo 3, 30/12/2026) --------------------------------------

def test_preventiva_que_termina_depois_do_vencimento_avisa():
    # Vence na segunda e tem 15 h; T01 tem 12 h na segunda. Começa no dia certo e só termina na quarta.
    dias, aviso, csv = com_preventiva(pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO), vence=0, horas=15)
    assert dias == ["Seg", "Qua"]
    assert "só termina em 05/02 (Qua), depois do vencimento" in aviso and "não cabe inteira nesse dia (15 h)" in aviso
    assert csv["aviso"] == aviso


def test_preventiva_que_comeca_antes_e_termina_depois_do_vencimento_avisa():
    # A mesma família: vence na terça e ocupa segunda, terça e quarta. A terça está entre os dias, mas não basta.
    dias, aviso, _ = com_preventiva(pela_escala(montar_tecnicos({}), T01=[8, 8, 8, 0, 0, 0, 0]), vence=1, horas=20)
    assert dias == ["Seg", "Ter", "Qua"]
    assert "programada para 03/02 (Seg)" in aviso and "termina em 05/02 (Qua), depois do vencimento" in aviso


def test_preventiva_que_comeca_antes_para_terminar_no_vencimento_diz_que_mudou():
    # Vence na terça, 12 h: começa na segunda e termina na terça, no prazo. O dia de início mudou.
    dias, aviso, csv = com_preventiva(pela_escala(montar_tecnicos({}), T01=[8, 8, 8, 0, 0, 0, 0]), vence=1, horas=12)
    assert dias == ["Seg", "Ter"] and csv["data_programada"] == dia(0) + pd.Timedelta(hours=7)
    assert "programada para 03/02 (Seg)" in aviso and "vencimento" not in aviso


def test_preventiva_atrasada_que_continua_em_outro_dia_nao_avisa():
    # O prazo já tinha passado (ela está na lista de atrasadas): começou no primeiro dia, como previsto
    dias, aviso, _ = com_preventiva(pela_escala(montar_tecnicos({}), T01=DIA_SIM_DIA_NAO), vence=-3, horas=15,
                                    situacao="Atrasada")
    assert dias == ["Seg", "Qua"] and aviso == ""


class SolverQueMente(pulp.PULP_CBC_CMD):
    """Devolve 'meia OS' como solução ótima, como o CBC fez com 40 técnicos."""
    mente_sempre = False

    def actualSolve(self, lp, **opcoes):
        status = super().actualSolve(lp, **opcoes)
        if self.optionsDict.get("warmStart") or self.mente_sempre:
            for var in lp.variables():
                if var.name.startswith("z_"):
                    var.varValue = 0.6      # arredondado, vira 1 em todas: mais horas do que o técnico tem
        return status


class SolverQueSempreMente(SolverQueMente):
    mente_sempre = True


CHEIA = [{"numero_os": n, "horas_estimadas": 8, "prioridade": p} for n, p in [("A", 1), ("B", 2), ("C", 3)]]


def test_resposta_invalida_do_otimizador_e_refeita(monkeypatch):
    # T01 tem 12 h e cada OS tem 8 h: só cabe uma, a P1
    monkeypatch.setattr(prog.pulp, "PULP_CBC_CMD", SolverQueMente)
    por_dia, nao, _ = programar(montar_candidatas(*CHEIA), pela_escala(montar_tecnicos({}), T01=[12, 0, 0, 0, 0, 0, 0]))
    assert set(por_dia["numero_os"]) == {"A"} and set(nao["numero_os"]) == {"B", "C"}


def test_otimizador_que_so_erra_nao_para_a_rotina(monkeypatch):
    # Sem nenhuma resposta válida, sai a da regra simples, com o aviso de que não há prova
    monkeypatch.setattr(prog.pulp, "PULP_CBC_CMD", SolverQueSempreMente)
    capacidade = pela_escala(montar_tecnicos({}), T01=[12, 0, 0, 0, 0, 0, 0])
    candidatas = montar_candidatas(*CHEIA)
    programar(candidatas, capacidade)
    alocadas, _ = prog.programar_otimizado(candidatas, capacidade)
    assert list(alocadas["numero_os"]) == ["A"] and alocadas.attrs["sem_prova"] == ["mecânica"]
