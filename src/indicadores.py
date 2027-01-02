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
from src.configuracao import MINIMO_FALHAS_MTBF

UMA_HORA = pd.Timedelta(hours=1)
UMA_SEMANA = pd.Timedelta(days=7)


def horas_entre(inicio, fim):
    """Número de horas entre dois momentos."""
    return (fim - inicio) / UMA_HORA


def horas_de_operacao(inicio, fim):
    """Horas de operação da planta entre dois momentos (ver src/calendario.py)."""
    return calendario.horas_de_operacao_entre(inicio, fim)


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

def eh_falha(os_):
    """Falha = OS corretiva com parada_equipamento = S. OS cancelada não é falha."""
    return (os_["tipo"] == "Corretiva") & (os_["parada_equipamento"] == "S") & (os_["status"] != "Cancelada")


def filtrar_falhas(os_, inicio, fim):
    """OS de falha abertas dentro da janela."""
    return os_[eh_falha(os_) & na_janela(os_["data_abertura"], inicio, fim)]


def fim_da_parada(falha, fim):
    """(quando o equipamento voltou, se a duração é conhecida) de uma OS de falha.

    - com tempo_parado_h: abertura + tempo parado (horas de relógio do CSV);
    - sem tempo parado e ainda não concluída: continua parado, até o fim da janela;
    - sem tempo parado e concluída: duração desconhecida (decisão D1). Conta como
      falha, mas sem tempo parado. Não usamos data_fim: a OS costuma ser fechada depois.

    Tempo parado zero vale como vazio: numa falha com parada ele não foi preenchido.
    """
    if falha.tempo_parado_h > 0:   # vazio também dá False
        return falha.data_abertura + pd.Timedelta(hours=falha.tempo_parado_h), True
    if falha.status != "Concluída":
        return fim, True
    return falha.data_abertura, False


def blocos_de_parada(os_, fim):
    """Paradas de cada equipamento até 'fim', juntando as que se sobrepõem (decisão D4).

    Duas OS da mesma parada (a mecânica e a elétrica) viram um bloco só: da primeira
    abertura até o último fim. Usa TODAS as falhas anteriores a 'fim', porque uma
    parada antiga pode continuar dentro da janela.
    """
    falhas = os_[eh_falha(os_) & (os_["data_abertura"] < fim)].sort_values("data_abertura")
    blocos = []
    for falha in falhas.itertuples():
        volta, conhecida = fim_da_parada(falha, fim)
        # último bloco já montado para o mesmo equipamento (ou None)
        anterior = next((b for b in reversed(blocos) if b["tag"] == falha.tag), None)
        sobrepoe = anterior is not None and (
            falha.data_abertura < anterior["fim"] or falha.data_abertura == anterior["inicio"])
        if sobrepoe:
            anterior["fim"] = max(anterior["fim"], volta)
            anterior["conhecida"] = anterior["conhecida"] or conhecida
        else:
            blocos.append({"tag": falha.tag, "inicio": falha.data_abertura, "fim": volta, "conhecida": conhecida})

    tabela = pd.DataFrame(blocos, columns=["tag", "inicio", "fim", "conhecida"])
    tabela["inicio"] = pd.to_datetime(tabela["inicio"])
    tabela["fim"] = pd.to_datetime(tabela["fim"])
    tabela["conhecida"] = tabela["conhecida"].astype(bool)
    return tabela


def falhas_e_paradas(os_, inicio, fim):
    """Por equipamento, o que aconteceu na janela [inicio, fim).

    - falhas: blocos que COMEÇAM na janela;
    - tempo_parado_h: a parte de cada bloco que cai na janela (mesmo começado antes),
      só em horas de operação (decisão D3);
    - falhas_com_duracao e parado_mttr_h: falhas da janela com duração conhecida, para o MTTR;
    - falhas_sem_duracao: falhas da janela sem duração registrada.
    """
    blocos = blocos_de_parada(os_, fim)
    blocos["parado_h"] = calendario.horas_de_operacao_series(
        blocos["inicio"].clip(lower=inicio), blocos["fim"].clip(upper=fim))
    nova = na_janela(blocos["inicio"], inicio, fim)
    blocos["falhas"] = nova
    blocos["falhas_com_duracao"] = nova & blocos["conhecida"]
    blocos["falhas_sem_duracao"] = nova & ~blocos["conhecida"]
    blocos["parado_mttr_h"] = blocos["parado_h"].where(blocos["falhas_com_duracao"], 0.0)

    # dropna=False: falha sem TAG também conta, como fora do cadastro
    return blocos.groupby("tag", dropna=False).agg(
        falhas=("falhas", "sum"),
        falhas_com_duracao=("falhas_com_duracao", "sum"),
        falhas_sem_duracao=("falhas_sem_duracao", "sum"),
        tempo_parado_h=("parado_h", "sum"),
        parado_mttr_h=("parado_mttr_h", "sum"),
    ).reset_index()


def paradas_abertas_com_falha_nova(os_, momento):
    """OS de parada ainda aberta em equipamento que voltou a falhar depois dela.

    Enquanto a OS antiga está aberta, o equipamento conta como parado e as falhas novas
    entram no mesmo bloco (decisão D4): somem da contagem. Se ele falhou de novo, é
    provável que tenha voltado a funcionar e que a OS antiga só não foi concluída.
    Devolve uma linha por OS antiga, com o detalhe para o programador.
    """
    falhas = os_[eh_falha(os_) & (os_["data_abertura"] < momento)].sort_values("data_abertura")
    sem_fim = falhas[(falhas["status"] != "Concluída") & ~(falhas["tempo_parado_h"] > 0)]

    linhas = []
    for antiga in sem_fim.itertuples():
        novas = falhas[(falhas["tag"] == antiga.tag) & (falhas["data_abertura"] > antiga.data_abertura)]
        if novas.empty:
            continue
        numeros = ", ".join(novas["numero_os"].head(5).astype(str))
        linhas.append({"indice": antiga.Index, "detalhe": (
            f"parada aberta desde {antiga.data_abertura:%d/%m/%Y} e {len(novas)} falha(s) depois dela "
            f"(OS {numeros}): se o equipamento já voltou, preencher o tempo parado")})
    avisos = pd.DataFrame(linhas, columns=["indice", "detalhe"]).set_index("indice")
    return os_.loc[avisos.index].assign(detalhe=avisos["detalhe"])


def falhas_com_ressalva(os_, equipamentos, inicio, fim):
    """Falhas da janela que os indicadores não conseguem contar por inteiro (nota do Resumo).

    - sem_duracao: contam como falha, mas ficam fora do tempo parado e do MTTR;
    - fora_do_cadastro: a TAG não existe no cadastro, então não entram em nenhum indicador.
    """
    por_tag = falhas_e_paradas(os_, inicio, fim)
    cadastrada = por_tag["tag"].isin(equipamentos["tag"])
    return {
        "sem_duracao": int(por_tag.loc[cadastrada, "falhas_sem_duracao"].sum()),
        "fora_do_cadastro": int(por_tag.loc[~cadastrada, "falhas"].sum()),
    }


def indicadores_por_equipamento(os_, equipamentos, inicio, fim):
    """Tabela com falhas, tempo parado, MTBF, MTTR e disponibilidade de cada equipamento.

    Tudo em horas de operação: horas do período = horas em que a planta operou na janela.
    """
    horas_periodo = horas_de_operacao(inicio, fim)
    por_tag = falhas_e_paradas(os_, inicio, fim)

    # Começa do cadastro para que equipamento sem falha também apareça
    tabela = equipamentos[["tag", "descricao", "tipo", "criticidade"]].merge(por_tag, on="tag", how="left")
    for coluna in ["falhas", "falhas_com_duracao", "falhas_sem_duracao"]:
        tabela[coluna] = tabela[coluna].fillna(0).astype(int)
    for coluna in ["tempo_parado_h", "parado_mttr_h"]:
        tabela[coluna] = tabela[coluna].fillna(0.0).astype(float)

    tabela["mtbf_h"] = ((horas_periodo - tabela["tempo_parado_h"]) / tabela["falhas"]).where(tabela["falhas"] > 0)
    tabela["mttr_h"] = (tabela["parado_mttr_h"] / tabela["falhas_com_duracao"]).where(tabela["falhas_com_duracao"] > 0)
    tabela["disponibilidade"] = (horas_periodo - tabela["tempo_parado_h"]) / horas_periodo
    tabela["base_mtbf"] = tabela["falhas"].map(base_do_mtbf)
    return tabela


def resumir_equipamentos(tabela, horas_periodo):
    """Junta vários equipamentos num número só (por tipo ou a planta inteira).

    MTBF = (soma das horas de todos os equipamentos - tempo parado) / falhas.
    """
    horas_totais = len(tabela) * horas_periodo
    falhas = int(tabela["falhas"].sum())
    com_duracao = int(tabela["falhas_com_duracao"].sum())
    parado = float(tabela["tempo_parado_h"].sum())
    return {
        "equipamentos": len(tabela),
        "falhas": falhas,
        "tempo_parado_h": parado,
        "mtbf_h": (horas_totais - parado) / falhas if falhas else np.nan,
        "mttr_h": float(tabela["parado_mttr_h"].sum()) / com_duracao if com_duracao else np.nan,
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

    OS canceladas não entram, nem concluídas sem data de fim (já foram feitas, só
    não se sabe quando). OS em aberto com data de fim preenchida continua no backlog:
    vale o status, e a contradição aparece no Resumo. Com momento = data da 'foto', isso é o mesmo que
    os status Aberta, Programada, Em execução e Aguardando peça.
    """
    ja_abriu = os_["data_abertura"] < momento
    nao_terminou = (os_["status"] != "Concluída") | (os_["data_fim"] >= momento)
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
    lista = lista.assign(especialidade=lista["especialidade"].fillna("(sem especialidade)"))
    tabela = lista.pivot_table(index="especialidade", columns="prioridade",
                               values="horas_estimadas", aggfunc="sum", fill_value=0)
    tabela.columns = [f"P{int(p)} (h)" for p in tabela.columns]
    tabela["Total (h)"] = tabela.sum(axis=1)
    tabela["Nº de OS"] = lista.groupby("especialidade").size()
    aguardando = lista[lista["status"] == "Aguardando peça"].groupby("especialidade")["horas_estimadas"].sum()
    tabela["Aguardando peça (h)"] = aguardando.reindex(tabela.index, fill_value=0)
    tabela["Capacidade (h/semana)"] = capacidade_por_especialidade.reindex(tabela.index, fill_value=0)
    # Sem capacidade (férias, especialidade vazia) a divisão não existe: fica em branco
    tabela["Backlog (semanas)"] = (tabela["Total (h)"] / tabela["Capacidade (h/semana)"]).where(
        tabela["Capacidade (h/semana)"] > 0)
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
    no_prazo = ((vencidas["status"] == "Concluída")
                & (vencidas["data_fim"].dt.normalize() <= vencidas["data_programada"].dt.normalize()))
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
    cumpridas = (programadas["status"] == "Concluída") & na_janela(programadas["data_fim"], inicio, fim)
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


def semana_a_programar(exportacao, escolhida=None):
    """Segunda-feira da semana a programar (decisão D6).

    Exportou na segunda: a semana que começa. De terça a domingo: a próxima,
    porque a corrente já está em andamento. 'escolhida' (--programar) troca a
    regra: vale a semana que contém essa data, ou a da exportação se for "atual".
    """
    if isinstance(escolhida, str) and escolhida == "atual":
        return momento_da_foto(exportacao)
    if escolhida is not None:
        return momento_da_foto(escolhida)
    foto = momento_da_foto(exportacao)
    return foto if pd.Timestamp(exportacao).weekday() == 0 else foto + UMA_SEMANA


def rotulo_semana(inicio):
    """'2026-50': ano e número da semana no padrão ISO."""
    ano, semana, _ = inicio.isocalendar()
    return f"{ano}-{semana:02d}"


def indicadores_da_semana(os_, equipamentos, capacidade_semanal, inicio):
    """Todos os indicadores de uma semana que começa em 'inicio'."""
    fim = inicio + UMA_SEMANA
    por_equipamento = indicadores_por_equipamento(os_, equipamentos, inicio, fim)
    planta = resumir_equipamentos(por_equipamento, horas_de_operacao(inicio, fim))
    ressalva = falhas_com_ressalva(os_, equipamentos, inicio, fim)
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
        "falhas_sem_duracao": ressalva["sem_duracao"],
        "falhas_fora_do_cadastro": ressalva["fora_do_cadastro"],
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


# Sem nenhuma corretiva na base, estes não têm como ser calculados: zero parada e 100% seriam números inventados
DEPENDEM_DAS_CORRETIVAS = ["falhas", "mtbf_h", "mttr_h", "disponibilidade", "perc_preventiva"]


def tem_corretivas(os_):
    return bool((os_["tipo"] == "Corretiva").any())


# Sem nenhuma preventiva concluída, 0% de preventiva e 0% no prazo também seriam inventados
DEPENDEM_DAS_PREVENTIVAS = ["perc_preventiva", "aderencia_preventiva"]


def tem_preventivas_feitas(os_):
    return bool(((os_["tipo"] == "Preventiva") & (os_["status"] == "Concluída")).any())


def sem_os_indicadores(quais, serie, periodo):
    """(serie, periodo) com esses indicadores em branco: faltam na exportação as OS de que eles dependem."""
    return serie.assign(**dict.fromkeys(quais, np.nan)), {**periodo, **dict.fromkeys(quais, np.nan)}
