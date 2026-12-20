"""
Fase 1 do Mini-PCM: cálculo dos indicadores de manutenção.

Todas as funções recebem a tabela de OS JÁ LIMPA e uma janela de tempo
[inicio, fim): o início entra, o fim não. Assim a mesma função serve para
uma semana, para 12 semanas ou para o histórico inteiro.

Definições: seção 6.2 do CLAUDE.md e o registro de decisões (seção 12).

Base de tempo (decisões D1 e D3, 2026-12-20): MTBF e disponibilidade usam as
HORAS DE OPERAÇÃO da planta (seg a sáb, 06:00 às 22:00), e o tempo parado só
conta a parte que caiu dentro desse horário (é o que tirou produção).
"""

import numpy as np
import pandas as pd

from src import calendario

UMA_HORA = pd.Timedelta(hours=1)
UMA_SEMANA = pd.Timedelta(days=7)


def horas_entre(inicio, fim):
    """Número de horas entre dois momentos."""
    return (fim - inicio) / UMA_HORA


def horas_de_operacao(inicio, fim):
    """Horas de operação da planta entre dois momentos (ver src/calendario.py)."""
    return calendario.horas_de_operacao_entre(inicio, fim)


# Decisão D4: MTBF com menos falhas que isso tem pouca base estatística
MINIMO_FALHAS_MTBF = 10


def base_do_mtbf(falhas):
    """Texto que avisa quando o MTBF tem pouca base."""
    if falhas == 0:
        return "sem falhas"
    if falhas < MINIMO_FALHAS_MTBF:
        return "poucas falhas"
    return "ok"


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
    """Tempo parado de cada falha, em horas de OPERAÇÃO, cortado no fim da janela.

    1. Fim da parada = abertura + tempo_parado_h (horas de relógio do CSV).
       Falha ainda aberta (sem tempo_parado_h) fica parada até o fim da janela.
    2. Se a parada passa do fim da janela, é cortada no fim.
    3. Conta só as horas dentro do horário de operação (decisão D3): um reparo
       que atravessa a noite só tira produção até as 22:00 e depois das 06:00.
    """
    fim_parada = falhas["data_abertura"] + pd.to_timedelta(falhas["tempo_parado_h"], unit="h")
    fim_parada = fim_parada.fillna(fim).clip(upper=fim)
    return calendario.horas_de_operacao_series(falhas["data_abertura"], fim_parada)


def indicadores_por_equipamento(os_, equipamentos, inicio, fim):
    """Tabela com falhas, tempo parado, MTBF, MTTR e disponibilidade de cada equipamento.

    Tudo em horas de operação: horas do período = horas em que a planta operou na janela.
    """
    horas_periodo = horas_de_operacao(inicio, fim)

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
    tabela["base_mtbf"] = tabela["falhas"].map(base_do_mtbf)
    return tabela


def resumir_equipamentos(tabela, horas_periodo):
    """Junta vários equipamentos num número só (por tipo ou a planta inteira).

    MTBF = (soma das horas de todos os equipamentos - tempo parado) / falhas.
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
        "base_mtbf": base_do_mtbf(falhas),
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


def contar_cumprimento(os_, inicio, fim):
    """(OS programadas na janela e concluídas na janela, OS programadas na janela).

    Emergências (prioridade 1) e canceladas não entram.
    """
    programadas = os_[
        na_janela(os_["data_programada"], inicio, fim)
        & (os_["prioridade"] != 1)
        & (os_["status"] != "Cancelada")
    ]
    cumpridas = na_janela(programadas["data_fim"], inicio, fim)
    return int(cumpridas.sum()), len(programadas)


def cumprimento_programacao(os_, inicio, fim):
    """OS programadas na janela e concluídas na janela / OS programadas na janela."""
    cumpridas, programadas = contar_cumprimento(os_, inicio, fim)
    return cumpridas / programadas if programadas else np.nan


# ---------------------------------------------------------------------------
# Semanas
# ---------------------------------------------------------------------------

def momento_da_foto(exportacao):
    """Segunda-feira 00:00 no dia da exportação ou antes dela: o momento da 'foto'.

    A semana do relatório é a semana completa que termina aí (segunda a domingo).
    Ex.: dados exportados na quarta 09/12 às 15h -> foto na segunda 07/12 00:00,
    relatório da semana de 30/11 a 06/12 (a semana de 07/12 ainda não acabou).
    """
    dia = pd.Timestamp(exportacao).normalize()
    return dia - pd.Timedelta(days=dia.weekday())


def dados_parecem_antigos(os_, foto, dias=7):
    """True se nenhuma OS foi aberta nos 'dias' antes da foto (exportação velha?)."""
    return os_["data_abertura"].max() < foto - pd.Timedelta(days=dias)


def rotulo_semana(inicio):
    """'2026-50': ano e número da semana no padrão ISO."""
    ano, semana, _ = inicio.isocalendar()
    return f"{ano}-{semana:02d}"


def indicadores_da_semana(os_, equipamentos, capacidade_semanal, inicio):
    """Todos os indicadores de uma semana que começa em 'inicio'."""
    fim = inicio + UMA_SEMANA
    por_equipamento = indicadores_por_equipamento(os_, equipamentos, inicio, fim)
    planta = resumir_equipamentos(por_equipamento, horas_de_operacao(inicio, fim))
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


def indicadores_do_periodo(os_, equipamentos, capacidade_semanal, fim, semanas=12):
    """Os mesmos indicadores para as últimas N semanas JUNTAS (não a média das semanas).

    Média de razões engana: uma semana com 1 falha dá MTBF enorme, e a semana sem
    falha some da média. Aqui somamos falhas, horas e OS do período inteiro:
      - falhas: média por semana;
      - MTBF, MTTR, disponibilidade, % preventiva e aderência: período inteiro;
      - cumprimento: soma das OS cumpridas ÷ soma das programadas de cada semana;
      - backlog: média das fotos de cada fim de semana (é um estoque, não um fluxo).
    """
    inicio = fim - semanas * UMA_SEMANA
    por_equipamento = indicadores_por_equipamento(os_, equipamentos, inicio, fim)
    planta = resumir_equipamentos(por_equipamento, horas_de_operacao(inicio, fim))

    cumpridas = programadas = 0
    backlogs = []
    for k in range(semanas):
        ini_semana = inicio + k * UMA_SEMANA
        c, p = contar_cumprimento(os_, ini_semana, ini_semana + UMA_SEMANA)
        cumpridas, programadas = cumpridas + c, programadas + p
        backlogs.append(backlog_semanas(os_, capacidade_semanal, ini_semana + UMA_SEMANA))

    return {
        "falhas": planta["falhas"] / semanas,
        "mtbf_h": planta["mtbf_h"],
        "mttr_h": planta["mttr_h"],
        "disponibilidade": planta["disponibilidade"],
        "backlog_semanas": float(np.mean(backlogs)),
        "perc_preventiva": percentual_preventiva(os_, inicio, fim),
        "aderencia_preventiva": aderencia_preventiva(os_, inicio, fim),
        "cumprimento_programacao": cumpridas / programadas if programadas else np.nan,
    }


def serie_semanal(os_, equipamentos, capacidade_semanal, fim_ultima_semana, semanas=12):
    """Indicadores das últimas N semanas, da mais antiga para a mais recente."""
    linhas = []
    for k in range(semanas, 0, -1):
        inicio = fim_ultima_semana - k * UMA_SEMANA
        linhas.append(indicadores_da_semana(os_, equipamentos, capacidade_semanal, inicio))
    return pd.DataFrame(linhas)
