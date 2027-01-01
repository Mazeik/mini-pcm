"""Avisos da planta 24 h e da exportação curta, e a rotina inteira com e sem escala.csv (passo 2, 30/12/2026)."""

import re

import pandas as pd
import pytest

import main as rotina
from src import calendario, gerar_dados, limpeza, ressalvas
from src import indicadores as ind
from tests.test_dados_ruins import ABERTA, DOZE_SEMANAS, rodar, texto_da_aba  # noqa: F401 (rodar é fixture)
from tests.test_ressalvas import EQUIPAMENTOS, EXPORTACAO, FALHA, FIM, INICIO, avisos, limpar

SO_DIA = {"data_abertura": "2026-12-08", "data_inicio": "2026-12-08", "data_fim": "2026-12-08"}


# --- Aviso falso de MTTR: só a data de fim veio sem hora ---------------------------------------------

def test_fim_sem_hora_no_mesmo_dia_nao_troca_as_datas():
    # Início 08:30 e fim "2026-12-08" (vira 00:00): o fim parece antes do início, mas é só a hora que falta.
    # Antes: a limpeza trocava os dois, a data de abertura e o aviso do MTTR ficavam errados.
    tratada = limpar({**FALHA, "data_fim": "2026-12-08"})
    assert tratada.loc[0, "data_inicio"] == pd.Timestamp("2026-12-08 08:30")
    assert avisos(tratada) == {}
    assert ressalvas.textos(tratada, INICIO, FIM, DOZE_SEMANAS) == []


def test_fim_em_dia_anterior_continua_sendo_invertido():
    tratada = limpar({**FALHA, "data_abertura": "2026-12-07 08:00", "data_inicio": "2026-12-08 08:30",
                      "data_fim": "2026-12-07"})
    assert tratada.loc[0, "data_inicio"] == pd.Timestamp("2026-12-07")


# --- Datas sem hora em planta 24 h --------------------------------------------------------------------

def test_24h_falhas_do_mesmo_dia_sem_hora_viram_uma_e_avisam(planta_24h):
    # 8h (4 h parada) e 20h (2 h parada) do mesmo dia: 2 falhas, MTBF (168 - 6) / 2 = 81 h.
    # Sem a hora, as duas começam às 00:00 e se juntam: 1 falha de 4 h, MTBF (168 - 4) / 1 = 164 h.
    segunda = {**FALHA, "data_abertura": "2026-12-08 20:00", "data_inicio": "2026-12-08 20:10",
               "data_fim": "2026-12-08 22:00", "tempo_parado_h": 2.0, "descricao": "outra falha"}

    def mtbf(tratada):
        return ind.indicadores_por_equipamento(tratada, EQUIPAMENTOS, INICIO, FIM).set_index("tag").loc["B-101", "mtbf_h"]

    certa, sem_hora = limpar(FALHA, segunda), limpar({**FALHA, **SO_DIA}, {**segunda, **SO_DIA})
    assert mtbf(certa) == pytest.approx(81) and avisos(certa) == {}
    assert mtbf(sem_hora) == pytest.approx(164)
    assert avisos(sem_hora) == {"falha_sem_hora": 2}
    # MTTR: certo (4 + 2) / 2 = 3 h; sem hora, 4 / 1 = 4 h. Os dois indicadores precisam do aviso ao lado
    notas = ressalvas.observacoes(sem_hora, FIM)
    assert "maior que o real" in notas["mtbf_h"] and "maior que o real" in notas["mttr_h"]
    assert "maior que o real" in notas["disponibilidade"]
    texto = " ".join(ressalvas.textos(sem_hora, INICIO, FIM, DOZE_SEMANAS))
    assert "MTBF" in texto


def test_24h_falha_a_meia_noite_de_verdade_nao_avisa(planta_24h):
    assert avisos(limpar({**FALHA, "data_abertura": "2026-12-08 00:00"})) == {}


# --- Backlog com exportação curta ------------------------------------------------------------------------

def fila(dias_cobertos, dias_das_abertas):
    """OS concluídas a cada 2 dias, de 'dias_cobertos' atrás até a exportação, mais as OS em aberto pedidas."""
    concluidas = [{**FALHA, "data_abertura": inicio, "data_inicio": inicio, "data_fim": inicio + pd.Timedelta(hours=2),
                   "tempo_parado_h": 2.0}
                  for inicio in pd.date_range(EXPORTACAO - pd.Timedelta(days=dias_cobertos), periods=dias_cobertos // 2,
                                              freq="2D")]
    abertas = [{**ABERTA, "data_abertura": EXPORTACAO - pd.Timedelta(days=d)} for d in dias_das_abertas]
    return limpar(*concluidas, *abertas)


@pytest.mark.parametrize("cobertos, abertas, avisa", [
    (90, [10, 50, 85], True),          # 3 meses
    (200, [10, 100], True),            # menos de 1 ano: não dá para saber se falta
    (400, [10, 100, 385, 390], True),       # mais de 1 ano, mas a fila acaba junto com a exportação
    (400, [10, 100, 200], False),      # a OS mais antiga em aberto está longe do corte
    (90, [10, 85, 300, 400], False),   # as em aberto foram exportadas à parte, sem limite de data
    (90, [], False),                   # nada em aberto: não há backlog para errar
])
def test_backlog_avisa_quando_podem_faltar_os_em_aberto(cobertos, abertas, avisa):
    tratada = fila(cobertos, abertas)
    texto = ressalvas.fila_perto_do_corte(tratada, EXPORTACAO)
    assert (texto is not None) == avisa
    notas = ressalvas.observacoes(tratada, FIM, exportacao=EXPORTACAO)
    assert ("Exportar todas as OS em aberto" in notas.get("backlog_semanas", "")) == avisa


# --- A rotina inteira ---------------------------------------------------------------------------------------

def escala_12x36(noite=("T02", "T04", "T07", "T10")):
    """Turnos de 12 h, dia sim, dia não. As duplas de especialidade ficam em turmas alternadas."""
    tecnicos = pd.read_csv(rotina.BRUTOS / "tecnicos.csv", sep=";", encoding="utf-8-sig")
    linhas = []
    for posicao, codigo in enumerate(tecnicos["id_tecnico"]):
        for dia in range(7):
            linhas.append({"id_tecnico": codigo, "data": f"{pd.Timestamp('2026-12-14') + pd.Timedelta(days=dia):%d/%m/%Y}",
                           "horas": 12 if (dia + posicao) % 2 == 0 else 0, "turno": 2 if codigo in noite else 1})
    return pd.DataFrame(linhas)


def test_rotina_sem_escala_usa_a_jornada_e_avisa(rodar):  # noqa: F811
    abas, saida = rodar(escala=False)
    assert "AVISO, escala: Sem escala.csv" in saida
    assert "Informar a escala dos técnicos" in texto_da_aba(abas, "Para decidir")
    assert "a mesma jornada" in saida and "Seg 14/12" in texto_da_aba(abas, "Horas da equipe")


def test_rotina_com_escala_12x36(rodar):  # noqa: F811
    escala = escala_12x36()
    abas, saida = rodar(escala=escala)
    assert "AVISO, escala" not in saida
    assert "escala dos técnicos" not in texto_da_aba(abas, "Para decidir")
    trabalha = {(linha.id_tecnico, linha.data): linha.horas for linha in escala.itertuples()}
    datas = set()
    for linha in abas["Quem faz o quê"]:
        data = next((c for c in linha if hasattr(c, "weekday")), None)     # a 1ª data da linha é o dia do serviço
        if data is not None:
            datas.add(data.weekday())
            codigo = next(c for c in linha if re.fullmatch(r"T\d\d", str(c)))
            assert trabalha[(codigo, f"{data:%d/%m/%Y}")] == 12
    assert 6 in datas          # alguém trabalha no domingo


def test_rotina_com_dia_faltando_avisa(rodar):  # noqa: F811
    abas, saida = rodar(escala=escala_12x36().iloc[1:])
    assert "AVISO, escala: Dias que faltam na escala contam como folga: T01 (14/12)" in saida
    assert "Completar a escala dos técnicos" in texto_da_aba(abas, "Para decidir")


def test_rotina_com_escala_errada_para_sem_gravar_nada(rodar, tmp_path):  # noqa: F811
    escala = escala_12x36()
    escala.loc[0, "id_tecnico"] = "T77"
    with pytest.raises(limpeza.ErroDeDados, match="T77"):
        rodar(escala=escala)
    assert not list(tmp_path.glob("saidas/*.xlsx")) and not list(tmp_path.glob("tratados/*.csv"))


def test_rotina_avisa_quando_o_tempo_da_otimizacao_acaba(rodar, monkeypatch):  # noqa: F811
    original = rotina.programacao.programar_otimizado

    def sem_prova(*argumentos):
        alocadas, nao = original(*argumentos)
        alocadas.attrs["sem_prova"] = ["mecânica"]
        return alocadas, nao

    monkeypatch.setattr(rotina.programacao, "programar_otimizado", sem_prova)
    abas, saida = rodar()
    assert "AVISO, programação: O tempo da otimização acabou (mecânica)" in saida
    assert "Programação sem prova de ser a melhor" in texto_da_aba(abas, "Para decidir")


def test_csv_de_preventivas_repete_as_datas_da_programacao(rodar, tmp_path):  # noqa: F811
    abas, _ = rodar()
    csv = pd.read_csv(next(tmp_path.glob("saidas/preventivas_para_abrir_*.csv")), sep=";", encoding="utf-8-sig")
    comeca = {}
    for linha in abas["Quem faz o quê"]:
        data = next((c for c in linha if hasattr(c, "weekday")), None)
        numero = next((c for c in linha if str(c).startswith("NOVA-")), None)
        if data is not None and numero:
            comeca[numero] = min(data, comeca.get(numero, data))
    assert len(csv) == len(comeca) == 2
    for i, data in enumerate(csv["data_programada"], start=1):
        assert pd.Timestamp(data).normalize() == comeca[f"NOVA-{i}"]


# --- A planta fictícia de 24 h (etapa 2) ----------------------------------------------------------------------

def test_base_ficticia_tem_equipe_nas_24_horas_de_todos_os_dias():
    escala = gerar_dados.gerar_escala()
    trabalha = escala[escala["horas"] > 0]
    por_dia_e_turno = trabalha.groupby(["data", "turno"])["id_tecnico"].nunique().unstack()
    assert por_dia_e_turno.shape == (28, 2)          # 28 dias, turno do dia e da noite
    assert por_dia_e_turno.min().min() >= 2          # nenhum turno vazio
    # 12 x 36: 14 turnos de 12 h em 4 semanas = 42 h por semana, igual a tecnicos.csv
    assert (escala.groupby("id_tecnico")["horas"].sum() == 4 * gerar_dados.HORAS_SEMANA).all()


def test_gerador_mantem_no_domingo_se_a_planta_trabalha_no_domingo(monkeypatch):
    domingo = pd.Timestamp("2026-12-20 07:00")
    monkeypatch.setattr(calendario, "DIAS_DE_OPERACAO", 7)
    assert gerar_dados.dia_util(domingo) == domingo
    monkeypatch.setattr(calendario, "DIAS_DE_OPERACAO", 6)
    assert gerar_dados.dia_util(domingo) == pd.Timestamp("2026-12-21 07:00")
