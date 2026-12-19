"""
Fase 1 do Mini-PCM: cálculo dos indicadores de manutenção.

Todas as funções recebem a tabela de OS JÁ LIMPA e uma janela de tempo
[inicio, fim): o início entra, o fim não. Assim a mesma função serve para
uma semana, para 12 semanas ou para o histórico inteiro.

Definições: seção 6.2 do CLAUDE.md e o registro de decisões (seção 12).
"""

import numpy as np
import pandas as pd

# O calendário da planta (segunda a sábado, 06h às 22h) fica em src/calendario.py.
# Rodando como módulo (main.py, pytest) o pacote src está no caminho do Python.
try:
    from src import calendario
except ModuleNotFoundError:
    import calendario

# MTBF com menos falhas que isto é pouco confiável: com poucas falhas, uma ou duas a mais ou a menos
# mudam muito o resultado (no gabarito, a paletizadora, com 9 falhas, ficou 62% acima do valor verdadeiro).
MINIMO_FALHAS_MTBF = 10
BASE_SEM_FALHAS = "sem falhas"
BASE_POUCAS_FALHAS = f"pouco confiável (menos de {MINIMO_FALHAS_MTBF} falhas)"
BASE_CONFIAVEL = "ok"

UMA_HORA = pd.Timedelta(hours=1)
UMA_SEMANA = pd.Timedelta(days=7)


def horas_entre(inicio, fim):
    """Número de horas de relógio entre dois momentos."""
    return (fim - inicio) / UMA_HORA


def horas_operacao_entre(inicio, fim):
    """Horas em que a planta opera entre dois momentos (segunda a sábado, 06h às 22h).

    É a base de tempo do MTBF e da disponibilidade: uma semana vale 96 h, não 168 h.
    """
    return calendario.horas_de_operacao_entre(inicio, fim)


def na_janela(datas, inicio, fim):
    """True para as datas dentro de [inicio, fim)."""
    return (datas >= inicio) & (datas < fim)


# ---------------------------------------------------------------------------
# Falhas, MTBF, MTTR e disponibilidade
# ---------------------------------------------------------------------------

def filtrar_falhas(os_, inicio, fim):
    """Falha = OS corretiva com parada_equipamento = S, aberta dentro da janela."""
    eh_falha = (os_["tipo"] == "Corretiva") & (os_["parada_equipamento"] == "S")
    return os_[eh_falha & na_janela(os_["data_abertura"], inicio, fim)]


def tempo_parado_na_janela(falhas, fim):
    """Horas de operação perdidas em cada falha, cortadas no fim da janela.

    O reparo é medido em horas de relógio (tempo_parado_h), mas só conta o que
    caiu dentro do horário de operação: uma falha que atravessa a noite ou o
    domingo não tirou produção nesse intervalo. Falha ainda aberta (sem
    tempo_parado_h) conta até o fim da janela.
    """
    volta_a_operar = falhas["data_abertura"] + pd.to_timedelta(falhas["tempo_parado_h"], unit="h")
    # NaT = falha aberta; a parada é cortada no fim da janela
    volta_a_operar = volta_a_operar.fillna(fim).clip(upper=fim)
    return calendario.horas_de_operacao_entre(falhas["data_abertura"], volta_a_operar)


def base_do_mtbf(falhas):
    """Diz se o MTBF tem falhas suficientes para ser levado a sério (aceita um número ou uma Series)."""
    return np.where(falhas == 0, BASE_SEM_FALHAS,
                    np.where(falhas < MINIMO_FALHAS_MTBF, BASE_POUCAS_FALHAS, BASE_CONFIAVEL))


def indicadores_por_equipamento(os_, equipamentos, inicio, fim):
    """Tabela com falhas, tempo parado, MTBF, MTTR e disponibilidade de cada equipamento.

    Tudo em horas de operação: o período vale 96 h por semana e o tempo parado
    só conta dentro do horário de operação.
    """
    horas_periodo = horas_operacao_entre(inicio, fim)

    falhas = filtrar_falhas(os_, inicio, fim).copy()
    falhas["parado_h"] = tempo_parado_na_janela(falhas, fim)
    por_tag = falhas.groupby("tag").agg(
        falhas=("numero_os", "count"),
        tempo_parado_h=("parado_h", "sum"),
    ).reset_index()

    # Começa do cadastro para que equipamento sem falha também apareça
    tabela = equipamentos[["tag", "descricao", "tipo", "criticidade"]].merge(por_tag, on="tag", how="left")
    tabela["falhas"] = tabela["falhas"].fillna(0).astype(int)
    tabela["tempo_parado_h"] = tabela["tempo_parado_h"].fillna(0.0)

    tem_falha = tabela["falhas"] > 0
    tabela["mtbf_h"] = ((horas_periodo - tabela["tempo_parado_h"]) / tabela["falhas"]).where(tem_falha)
    tabela["mttr_h"] = (tabela["tempo_parado_h"] / tabela["falhas"]).where(tem_falha)
    # MTBF / (MTBF + MTTR) dá o mesmo que a conta abaixo, que vale também sem falha
    tabela["disponibilidade"] = (horas_periodo - tabela["tempo_parado_h"]) / horas_periodo
    tabela["base_mtbf"] = base_do_mtbf(tabela["falhas"])
    return tabela


def resumir_equipamentos(tabela, horas_periodo):
    """Junta vários equipamentos num número só (por tipo ou a planta inteira).

    MTBF = (soma das horas de operação de todos os equipamentos - tempo parado) / falhas.
    `horas_periodo` é em horas de operação (use horas_operacao_entre).
    """
    horas_totais = len(tabela) * horas_periodo
    falhas = int(tabela["falhas"].sum())
    parado = float(tabela["tempo_parado_h"].sum())
    return {
        "equipamentos": len(tabela),
        "falhas": falhas,
        "tempo_parado_h": parado,
        "mtbf_h": (horas_totais - parado) / falhas if falhas else np.nan,
        "mttr_h": parado / falhas if falhas else np.nan,
        "disponibilidade": (horas_totais - parado) / horas_totais,
    }


def indicadores_por_tipo(tabela_equipamentos, horas_periodo):
    """MTBF e MTTR agregados por tipo de equipamento (para comparar com o gabarito)."""
    linhas = []
    for tipo, grupo in tabela_equipamentos.groupby("tipo"):
        linhas.append({"tipo": tipo, **resumir_equipamentos(grupo, horas_periodo)})
    return pd.DataFrame(linhas)


# ---------------------------------------------------------------------------
# Backlog
# ---------------------------------------------------------------------------

def os_abertas_em(os_, momento):
    """OS em aberto num momento: já tinham sido abertas e ainda não tinham terminado.

    OS canceladas não entram. Com momento = data da 'foto', isso é o mesmo que
    os status Aberta, Programada, Em execução e Aguardando peça.
    """
    ja_abriu = os_["data_abertura"] < momento
    nao_terminou = os_["data_fim"].isna() | (os_["data_fim"] >= momento)
    nao_cancelada = os_["status"] != "Cancelada"
    return os_[ja_abriu & nao_terminou & nao_cancelada]


def backlog_semanas(os_, capacidade_semanal, momento):
    """Horas estimadas das OS abertas / capacidade semanal da equipe."""
    horas_abertas = os_abertas_em(os_, momento)["horas_estimadas"].sum()
    return horas_abertas / capacidade_semanal


def lista_backlog(os_, momento):
    """OS abertas no momento, com a idade em dias. Ordem: prioridade e mais antigas primeiro."""
    abertas = os_abertas_em(os_, momento).copy()
    abertas["idade_dias"] = (momento - abertas["data_abertura"]).dt.days
    colunas = ["numero_os", "tag", "tipo", "prioridade", "especialidade", "status",
               "data_abertura", "idade_dias", "horas_estimadas", "descricao"]
    return abertas[colunas].sort_values(["prioridade", "idade_dias"], ascending=[True, False])


def backlog_por_especialidade(lista, capacidade_por_especialidade):
    """Horas em aberto por especialidade e prioridade, e quantas semanas isso representa."""
    tabela = lista.pivot_table(index="especialidade", columns="prioridade",
                               values="horas_estimadas", aggfunc="sum", fill_value=0)
    tabela.columns = [f"P{p} (h)" for p in tabela.columns]
    tabela["Total (h)"] = tabela.sum(axis=1)
    tabela["Nº de OS"] = lista.groupby("especialidade").size()
    aguardando = lista[lista["status"] == "Aguardando peça"].groupby("especialidade")["horas_estimadas"].sum()
    tabela["Aguardando peça (h)"] = aguardando.reindex(tabela.index, fill_value=0)
    tabela["Capacidade (h/semana)"] = capacidade_por_especialidade.reindex(tabela.index, fill_value=0)
    tabela["Backlog (semanas)"] = tabela["Total (h)"] / tabela["Capacidade (h/semana)"]
    return tabela.reset_index()


# ---------------------------------------------------------------------------
# Preventiva e programação
# ---------------------------------------------------------------------------

def percentual_preventiva(os_, inicio, fim):
    """Horas em preventiva / horas totais executadas (OS concluídas na janela).

    Ficam de fora OS sem horas reais e OS com horas marcadas como absurdas.
    """
    executadas = os_[
        (os_["status"] == "Concluída")
        & na_janela(os_["data_fim"], inicio, fim)
        & os_["horas_reais"].notna()
        & ~os_["horas_absurdas"]
    ]
    total = executadas["horas_reais"].sum()
    if total == 0:
        return np.nan
    preventiva = executadas.loc[executadas["tipo"] == "Preventiva", "horas_reais"].sum()
    return preventiva / total


def aderencia_preventiva(os_, inicio, fim):
    """Preventivas concluídas até o dia programado / preventivas que venceram na janela."""
    vencidas = os_[
        (os_["tipo"] == "Preventiva")
        & (os_["status"] != "Cancelada")
        & na_janela(os_["data_programada"], inicio, fim)
    ]
    if len(vencidas) == 0:
        return np.nan
    # "Até o dia programado": compara só a data (normalize zera a hora)
    no_prazo = vencidas["data_fim"].dt.normalize() <= vencidas["data_programada"].dt.normalize()
    return no_prazo.sum() / len(vencidas)


def cumprimento_programacao(os_, inicio, fim):
    """OS programadas na janela e concluídas na janela / OS programadas na janela.

    Emergências (prioridade 1) e canceladas não entram.
    """
    programadas = os_[
        na_janela(os_["data_programada"], inicio, fim)
        & (os_["prioridade"] != 1)
        & (os_["status"] != "Cancelada")
    ]
    if len(programadas) == 0:
        return np.nan
    cumpridas = na_janela(programadas["data_fim"], inicio, fim)
    return cumpridas.sum() / len(programadas)


# ---------------------------------------------------------------------------
# Semanas
# ---------------------------------------------------------------------------

def fim_da_ultima_semana(os_):
    """Segunda-feira seguinte à última abertura de OS: é o momento da 'foto'."""
    ultima = os_["data_abertura"].max()
    return ultima.normalize() + pd.Timedelta(days=7 - ultima.weekday())


def rotulo_semana(inicio):
    """'2026-50': ano e número da semana no padrão ISO."""
    ano, semana, _ = inicio.isocalendar()
    return f"{ano}-{semana:02d}"


def indicadores_da_semana(os_, equipamentos, capacidade_semanal, inicio):
    """Todos os indicadores de uma semana que começa em 'inicio'."""
    fim = inicio + UMA_SEMANA
    por_equipamento = indicadores_por_equipamento(os_, equipamentos, inicio, fim)
    planta = resumir_equipamentos(por_equipamento, horas_operacao_entre(inicio, fim))
    return {
        "semana": rotulo_semana(inicio),
        "inicio": inicio,
        "falhas": planta["falhas"],
        "mtbf_h": planta["mtbf_h"],
        "mttr_h": planta["mttr_h"],
        "disponibilidade": planta["disponibilidade"],
        "backlog_semanas": backlog_semanas(os_, capacidade_semanal, fim),
        "perc_preventiva": percentual_preventiva(os_, inicio, fim),
        "aderencia_preventiva": aderencia_preventiva(os_, inicio, fim),
        "cumprimento_programacao": cumprimento_programacao(os_, inicio, fim),
    }


def serie_semanal(os_, equipamentos, capacidade_semanal, fim_ultima_semana, semanas=12):
    """Indicadores das últimas N semanas, da mais antiga para a mais recente."""
    linhas = []
    for k in range(semanas, 0, -1):
        inicio = fim_ultima_semana - k * UMA_SEMANA
        linhas.append(indicadores_da_semana(os_, equipamentos, capacidade_semanal, inicio))
    return pd.DataFrame(linhas)
