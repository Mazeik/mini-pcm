"""
Fase 3 do Mini-PCM: programador semanal.

Objetivo: entregar ao programador de PCM a semana já montada, para ele só revisar
e decidir o que ficou de fora, em vez de encaixar OS por OS à mão.

Ordem do trabalho:
  1. OS já prometidas (status "Programada") entram primeiro, no dia prometido.
     São iguais nas duas versões: o programador já combinou essas datas.
  2. O resto das horas é preenchido de duas formas, para comparar:
     - Versão 1, regra simples: ordena por prioridade, criticidade e idade e entrega
       cada OS ao(s) técnico(s) da especialidade com mais horas livres.
     - Versão 2, otimização (pulp): escolhe o conjunto de OS de maior valor total
       que cabe nas horas livres de cada técnico.

Restrições das duas versões:
  - a OS só vai para técnico da mesma especialidade;
  - nenhum técnico passa da sua capacidade programável;
  - OS "Aguardando peça" não entram;
  - a OS vai para tantos técnicos quanto a coluna 'executantes' pede (1 ou 2),
    e cada um faz horas_estimadas / executantes (decisão de 2026-12-20);
  - dupla no mesmo turno. Só mistura turnos se a especialidade não tem, em nenhum
    turno, técnicos suficientes com horas na semana para a OS (férias, por exemplo),
    e avisa (decisão D2, 2026-12-21).

Com dados/brutos/escala.csv (passo 2, 2026-12-30), cada técnico só trabalha nos dias e nas horas da
escala dele, de segunda a domingo, e a dupla só recebe dias em que os dois estão na planta. Sem o
arquivo, vale JORNADA_DIA para todos. Quem tem escala tem as colunas 'grade' (horas livres de cada
dia) e 'turnos_dia' na tabela de técnicos.

Na otimização, emergência vem primeiro: primeiro o máximo das OS de prioridade 1,
depois das de prioridade 2 e só então o valor total.

Envelhecimento (decisão de 2026-12-20): a cada 4 semanas na fila, a OS sobe um
nível de prioridade, até no máximo P2. Sem isso, uma OS de prioridade 4 nunca
ganha de outra e fica "para a próxima semana" para sempre.
"""

import time
from collections import defaultdict
from itertools import combinations

import numpy as np
import pandas as pd
import pulp

from src import calendario, indicadores, ressalvas
from src.configuracao import (CRITICIDADE_PROVISORIA, DIAS_POR_NIVEL, FRACAO_PROGRAMAVEL, JORNADA_DIA,
                              PESO_CRITICIDADE, PESO_PRIORIDADE, PRIORIDADE_MAXIMA_POR_IDADE, SEGUNDOS_DA_OTIMIZACAO)

STATUS_PROGRAMAVEIS = ["Aberta", "Programada", "Em execução"]

# Pesos, reserva e jornada ficam em src/configuracao.py

NOMES_DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
SABADO, DOMINGO = 5, 6

FOLGA = 1e-9  # tolerância para comparar horas com casas decimais

SEM_HORAS = "sem horas livres na especialidade"
DIVIDIR = "maior que a semana de um técnico: dividir em etapas"
SEM_ESTIMATIVA = "sem horas estimadas"
SEM_DUPLA_NO_TURNO = "sem técnicos do mesmo turno com horas livres para a dupla"
SEM_DIA_COMUM = "a escala não dá dias em comum suficientes para a dupla"


# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------

def trabalha_no_domingo(jornada):
    """True se a jornada (de todos ou da escala) tem horas no domingo."""
    return len(jornada) > DOMINGO and jornada[DOMINGO] > 0


def dia_prometido(candidatas, inicio_semana, com_domingo=False):
    """Dia (0 = segunda ... 6 = domingo) em que cada OS 'Programada' foi prometida, e um aviso.

    - data já passou: vai para segunda, com aviso;
    - data no domingo: fica no domingo se há equipe nesse dia (com_domingo); senão, vai para
      sábado, com aviso;
    - OS sem data prometida: dia vazio (a ferramenta escolhe). As prometidas para depois
      desta semana nem chegam aqui (ver prometida_para_depois).
    """
    dias = (candidatas["data_programada"].dt.normalize() - inicio_semana.normalize()).dt.days
    prometida = (candidatas["status"] == "Programada") & dias.notna() & (dias <= 6)
    data_txt = candidatas["data_programada"].dt.strftime("%d/%m")

    dia_fixo = dias.where(prometida).clip(lower=0, upper=DOMINGO if com_domingo else SABADO)
    aviso = pd.Series("", index=candidatas.index)
    passou = prometida & (dias < 0)
    domingo = prometida & (dias == DOMINGO) & (not com_domingo)
    aviso[passou] = "data prometida (" + data_txt[passou] + ") já passou: colocada na segunda"
    aviso[domingo] = "data prometida (" + data_txt[domingo] + ") cai no domingo: colocada no sábado"
    return dia_fixo, aviso


def ainda_no_prazo(os_, exportacao, inicio_semana):
    """True nas OS prometidas entre o dia da exportação e a semana programada.

    Exportando na sexta para programar a segunda seguinte, a OS prometida para
    sexta ou sábado ainda não atrasou: não entra de novo na programação.
    """
    dia = os_["data_programada"].dt.normalize()
    return ((os_["status"] == "Programada")
            & (dia >= pd.Timestamp(exportacao).normalize()) & (dia < inicio_semana))


def prometida_para_depois(os_, inicio_semana):
    """True nas OS prometidas para depois da semana programada: a data combinada é mantida."""
    fim_semana = inicio_semana + indicadores.UMA_SEMANA
    return (os_["status"] == "Programada") & (os_["data_programada"] >= fim_semana)


def prioridade_com_idade(prioridade, idade_dias):
    """Prioridade depois do envelhecimento: P4 com 8 semanas na fila vira P2.

    P1 e P2 não mudam. As outras sobem 1 nível a cada DIAS_POR_NIVEL, até P2.
    """
    if prioridade <= PRIORIDADE_MAXIMA_POR_IDADE:
        return prioridade
    niveis = max(int(idade_dias), 0) // DIAS_POR_NIVEL
    return max(prioridade - niveis, PRIORIDADE_MAXIMA_POR_IDADE)


def completar_colunas(candidatas):
    """Colunas que a programação usa: executantes, prioridade com idade, valor e horas por técnico."""
    candidatas = candidatas.copy()
    if "executantes" not in candidatas.columns:
        candidatas["executantes"] = np.nan
    # Sem o número de executantes (vazio ou zero), a OS conta como de 1 técnico e é avisada
    candidatas["sem_executantes"] = ~(candidatas["executantes"] >= 1)
    candidatas["executantes"] = candidatas["executantes"].mask(candidatas["sem_executantes"], 1).astype(int)
    if "dia_alvo" not in candidatas.columns:
        candidatas["dia_alvo"] = np.nan   # só as preventivas novas têm
    if "tag_sem_cadastro" not in candidatas.columns:
        candidatas["tag_sem_cadastro"] = False
    if "numero_repetido" not in candidatas.columns:
        candidatas["numero_repetido"] = False
    candidatas["prioridade_efetiva"] = [prioridade_com_idade(p, i) for p, i in
                                        zip(candidatas["prioridade"], candidatas["idade_dias"])]
    candidatas["valor"] = (candidatas["prioridade_efetiva"].map(PESO_PRIORIDADE)
                           * candidatas["criticidade"].map(PESO_CRITICIDADE))
    # horas_estimadas é homem-hora: numa dupla, cada técnico faz metade
    candidatas["horas_por_tecnico"] = candidatas["horas_estimadas"] / candidatas["executantes"]
    return candidatas


def montar_candidatas(os_, novas, equipamentos, momento, exportacao=None, com_domingo=False):
    """OS que podem ser programadas: abertas (sem 'Aguardando peça') + preventivas novas.

    momento: segunda-feira da semana programada. exportacao: dia em que os dados foram
    exportados; se informado, ficam de fora as OS prometidas que ainda não venceram.
    OS prometida para depois da semana programada também fica fora.
    com_domingo: há equipe no domingo, então a OS prometida para esse dia fica nele.
    """
    colunas = ["numero_os", "tag", "tipo", "prioridade", "especialidade", "descricao",
               "status", "data_abertura", "data_programada", "horas_estimadas", "executantes"]

    abertas = os_[os_["status"].isin(STATUS_PROGRAMAVEIS)].copy()
    abertas = abertas[~prometida_para_depois(abertas, momento)]
    if exportacao is not None:
        abertas = abertas[~ainda_no_prazo(abertas, exportacao, momento)]
    abertas["numero_os"] = abertas["numero_os"].astype(str)
    if "executantes" not in abertas.columns:
        abertas["executantes"] = np.nan   # completar_colunas põe 1 e marca, para avisar

    # As preventivas da Fase 2 ainda não têm número: ganham um provisório.
    # A data delas é só sugestão (não foi prometida), então a ferramenta pode mudar.
    novas = novas.copy()
    novas["numero_os"] = [f"NOVA-{i}" for i in range(1, len(novas) + 1)]
    novas["status"] = "Nova"
    novas["data_abertura"] = momento
    novas["executantes"] = 1
    # Dia em que ela deveria ser feita: o do vencimento ou, se está atrasada, o primeiro da semana
    vence = novas["data_programada"]
    if "vencimento" in novas.columns:
        vence = novas["vencimento"].where(novas["situacao"] == "Vencendo", momento)
    novas["dia_alvo"] = (pd.to_datetime(vence).dt.normalize() - momento).dt.days.clip(lower=0)
    abertas["dia_alvo"] = np.nan

    colunas.append("dia_alvo")
    candidatas = pd.concat([abertas[colunas], novas[colunas]], ignore_index=True)

    # Número repetido (OS diferentes com o mesmo número): vira 15064/1, 15064/2
    repetido = candidatas["numero_os"].duplicated(keep=False)
    ordem_no_numero = candidatas.groupby("numero_os").cumcount() + 1
    candidatas.loc[repetido, "numero_os"] += "/" + ordem_no_numero[repetido].astype(str)
    candidatas["numero_repetido"] = repetido

    candidatas = candidatas.merge(equipamentos[["tag", "criticidade"]], on="tag", how="left")
    candidatas["tag_sem_cadastro"] = candidatas["criticidade"].isna()
    candidatas["criticidade"] = candidatas["criticidade"].fillna(CRITICIDADE_PROVISORIA)
    candidatas["idade_dias"] = (momento - candidatas["data_abertura"]).dt.days
    candidatas = completar_colunas(candidatas)
    candidatas["dia_fixo"], candidatas["aviso_data"] = dia_prometido(candidatas, momento, com_domingo)
    return candidatas


def jornada_da_semana(inicio_semana):
    """Horas de cada dia de JORNADA_DIA nessa semana: feriado vale 0. Só vale sem escala.csv."""
    return [0 if calendario.eh_feriado(inicio_semana + pd.Timedelta(days=dia)) else horas
            for dia, horas in enumerate(JORNADA_DIA)]


def capacidade_dos_tecnicos(tecnicos, fracao=FRACAO_PROGRAMAVEL, jornada=JORNADA_DIA):
    """Horas programáveis de cada técnico na semana. Com feriado na jornada, diminuem na proporção."""
    fracao = fracao * sum(jornada) / sum(JORNADA_DIA)
    tabela = tecnicos[["id_tecnico", "nome", "especialidade"]].copy()
    tabela["capacidade_h"] = tecnicos["horas_semana"] * fracao
    tabela["turno"] = tecnicos["turno"] if "turno" in tecnicos.columns else 1
    return tabela


def capacidade_pela_escala(tecnicos, escala_semana, fracao=FRACAO_PROGRAMAVEL):
    """Como capacidade_dos_tecnicos, mas com os dias e as horas da escala de cada um.

    escala_semana: tabela de escala.da_semana. As horas programáveis de cada dia são a jornada do
    dia x a fração (12 h x 80% = 9,6 h); no dia de folga, zero.
    """
    tabela = tecnicos[["id_tecnico", "nome", "especialidade"]].merge(escala_semana, on="id_tecnico")
    tabela["grade"] = [[horas * fracao for horas in jornada] for jornada in tabela.pop("jornada")]
    tabela["turnos_dia"] = tabela.pop("turnos")
    tabela["capacidade_h"] = tabela["grade"].map(sum)
    # Quem reveza mostra os dois turnos da semana ("1 e 2"); quem folga a semana toda, o do cadastro
    tabela["turno"] = [" e ".join(dict.fromkeys(turno for turno, horas in zip(turnos, grade) if horas > 0)) or turnos[0]
                       for turnos, grade in zip(tabela["turnos_dia"], tabela["grade"])]
    return tabela


def dias_com_equipe(tecnicos, inicio_semana, jornada=JORNADA_DIA):
    """{especialidade: datas da semana em que há pelo menos um técnico trabalhando}."""
    dias = {}
    grades = grades_da_semana(tecnicos, jornada)
    for t in tecnicos.itertuples():
        trabalha = {inicio_semana + pd.Timedelta(days=dia) for dia, h in enumerate(grades[t.id_tecnico]) if h > 0}
        dias[t.especialidade] = dias.get(t.especialidade, set()) | trabalha
    return dias


def ordenar_por_regra(candidatas):
    """Prioridade com idade (1 primeiro), criticidade (A primeiro) e idade (mais antiga primeiro)."""
    return candidatas.sort_values(["prioridade_efetiva", "criticidade", "idade_dias", "numero_os"],
                                  ascending=[True, True, False, True])


def motivo_impossivel(os_, tecnicos):
    """Motivo para uma OS que nenhuma versão conseguiria programar (ou None)."""
    # Primeiro as horas: comparações com vazio dão sempre False e deixariam a OS passar
    if not os_.horas_por_tecnico > 0:
        return SEM_ESTIMATIVA
    da_especialidade = tecnicos[tecnicos["especialidade"] == os_.especialidade]
    if da_especialidade.empty:
        return "nenhum técnico da especialidade"
    if os_.executantes > len(da_especialidade):
        return f"precisa de {os_.executantes} técnicos e a especialidade só tem {len(da_especialidade)}"
    if os_.horas_por_tecnico > da_especialidade["capacidade_h"].max() + FOLGA:
        return DIVIDIR
    if tem_escala(tecnicos) and not any(equipes_da_escala(os_, tecnicos)):
        return SEM_DIA_COMUM
    return None


def tecnicos_da_especialidade(tecnicos, especialidade):
    return list(tecnicos.loc[tecnicos["especialidade"] == especialidade, "id_tecnico"])


def turno_de_cada(tecnicos):
    """{id_tecnico: turno}. Sem a coluna 'turno', todos são do turno 1."""
    turnos = tecnicos["turno"] if "turno" in tecnicos.columns else [1] * len(tecnicos)
    return dict(zip(tecnicos["id_tecnico"], turnos))


def equipes_possiveis(mais_livres, executantes, turnos):
    """Equipes de 'executantes' técnicos, na ordem em que devem ser tentadas.

    'mais_livres' já vem do mais livre para o menos livre. Primeiro as duplas do
    mesmo turno, depois as mistas (sorted é estável: mantém a ordem dentro de cada grupo).
    """
    equipes = [list(e) for e in combinations(mais_livres, executantes)]
    return sorted(equipes, key=lambda equipe: len({turnos[t] for t in equipe}) > 1)


def cabe_num_turno_so(os_, tecnicos):
    """True se algum turno tem técnicos suficientes da especialidade para a OS.

    Só conta quem tem capacidade na semana para a sua parte da OS: um técnico de férias
    (0 h) não forma dupla. Se nenhum turno consegue, a dupla mista é permitida (D2).
    Com escala, os dois também precisam estar nos mesmos dias.
    """
    if tem_escala(tecnicos):
        return len(equipes_da_escala(os_, tecnicos)[0]) > 0
    capazes = tecnicos[(tecnicos["especialidade"] == os_.especialidade)
                       & (tecnicos["capacidade_h"] + FOLGA >= os_.horas_por_tecnico)]
    turnos = turno_de_cada(tecnicos)
    por_turno = capazes["id_tecnico"].map(turnos).value_counts()
    return (por_turno >= os_.executantes).any()


# ---------------------------------------------------------------------------
# Escala: quem pode trabalhar com quem, e em que dias
# ---------------------------------------------------------------------------

def tem_escala(tecnicos):
    """True se a tabela de técnicos veio de capacidade_pela_escala."""
    return "grade" in tecnicos.columns


def turnos_por_dia(tecnicos):
    """{id_tecnico: o turno de cada dia da semana}. Só existe com escala."""
    return dict(zip(tecnicos["id_tecnico"], tecnicos["turnos_dia"]))


def horas_em_comum(grades, equipe, turnos_dia=None):
    """Horas que a equipe inteira tem livres em cada dia: a menor folga entre eles.

    Com turnos_dia, o dia em que eles estão em turnos diferentes vale zero.
    """
    comum = [min(grades[t][dia] for t in equipe) for dia in range(len(grades[equipe[0]]))]
    if turnos_dia is None:
        return comum
    return [horas if len({turnos_dia[t][dia] for t in equipe}) == 1 else 0.0 for dia, horas in enumerate(comum)]


def equipes_da_escala(os_, tecnicos):
    """(equipes do mesmo turno, equipes mistas) que a escala permite para a OS, com a semana ainda vazia.

    Uma equipe serve se tem, nos dias em comum, horas para a parte de cada técnico. A mista só conta
    os dias em que os dois trabalham, mesmo em turnos diferentes.
    """
    grades, turnos_dia = grades_da_semana(tecnicos), turnos_por_dia(tecnicos)
    mesmo_turno, mistas = [], []
    for equipe in combinations(tecnicos_da_especialidade(tecnicos, os_.especialidade), os_.executantes):
        if sum(horas_em_comum(grades, equipe, turnos_dia)) + FOLGA >= os_.horas_por_tecnico:
            mesmo_turno.append(equipe)
        elif sum(horas_em_comum(grades, equipe)) + FOLGA >= os_.horas_por_tecnico:
            mistas.append(equipe)
    return mesmo_turno, mistas


# ---------------------------------------------------------------------------
# Grade de horas por dia de cada técnico
# ---------------------------------------------------------------------------

def grades_da_semana(tecnicos, jornada=JORNADA_DIA):
    """{id_tecnico: horas livres de cada dia}: as da escala ou, sem ela, a jornada igual para todos."""
    if tem_escala(tecnicos):
        return {t.id_tecnico: list(t.grade) for t in tecnicos.itertuples()}
    return {t.id_tecnico: grade_vazia(t.capacidade_h, jornada) for t in tecnicos.itertuples()}


def grade_vazia(capacidade_h, jornada=JORNADA_DIA):
    """Horas livres de cada dia da jornada, proporcionais a ela."""
    total = sum(jornada)
    if total == 0:   # semana inteira de feriado
        return [0.0] * len(jornada)
    return [h / total * capacidade_h for h in jornada]


def encaixar(livre, horas, dia_inicial=0):
    """Ocupa 'horas' na grade 'livre' a partir de 'dia_inicial' e devolve [(dia, horas), ...].

    Se não couber até o fim da semana, usa os dias anteriores (do mais próximo para o mais
    distante): a OS é adiantada, nunca passa da semana. Devolve None se não couber
    na semana; nesse caso a grade não é alterada.
    """
    if sum(livre) + FOLGA < horas:
        return None
    ordem = list(range(dia_inicial, len(livre))) + list(range(dia_inicial - 1, -1, -1))
    pedacos, restante = [], horas
    for dia in ordem:
        if restante <= FOLGA:
            break
        usar = min(restante, livre[dia])
        if usar > FOLGA:
            pedacos.append((dia, usar))
            livre[dia] -= usar
            restante -= usar
    return sorted(pedacos)


def encaixar_ate_o_dia(livre, horas, dia_alvo):
    """Encaixa uma preventiva no dia em que ela vence; sem espaço, no dia livre mais perto antes dele.

    Se nem assim couber antes de vencer, vai para os primeiros dias livres. avisos_de_data avisa a mudança.
    """
    for dia in range(dia_alvo, -1, -1):
        if sum(livre[dia:dia_alvo + 1]) + FOLGA >= horas:
            return encaixar(livre, horas, dia)
    return encaixar(livre, horas)


def encaixar_juntos(grades, tecnicos, horas, dia_inicial=0, turnos_dia=None):
    """Encaixa a mesma OS em vários técnicos (uma dupla), nos MESMOS dias e horas.

    Usa a menor folga de cada dia entre eles. Devolve os pedaços, ou None (e não
    mexe nas grades) se não houver horário comum na semana. Com turnos_dia, só valem os
    dias em que estão no mesmo turno.
    """
    pedacos = encaixar(horas_em_comum(grades, tecnicos, turnos_dia), horas, dia_inicial)
    if pedacos is None:
        return None
    for t in tecnicos:
        for dia, h in pedacos:
            grades[t][dia] -= h
    return pedacos


def encaixar_pela_escala(grades, equipe, horas, dia_inicial, turnos_dia, aceita_mista):
    """encaixar_juntos no mesmo turno e, se não couber e for permitido, em turnos diferentes."""
    pedacos = encaixar_juntos(grades, equipe, horas, dia_inicial, turnos_dia)
    if pedacos is None and aceita_mista:
        pedacos = encaixar_juntos(grades, equipe, horas, dia_inicial)
    return pedacos


def ordenar_fixas(candidatas):
    """OS prometidas na ordem em que são encaixadas: dia prometido, depois a regra."""
    fixas = candidatas[candidatas["dia_fixo"].notna()]
    return ordenar_por_regra(fixas).sort_values("dia_fixo", kind="stable")


# ---------------------------------------------------------------------------
# Passo comum: OS já prometidas
# ---------------------------------------------------------------------------

def alocar_fixas(candidatas, tecnicos, jornada=JORNADA_DIA):
    """Encaixa as OS prometidas no dia prometido, com o(s) técnico(s) da especialidade
    que têm mais horas livres no próprio dia (desempate: mais horas daquele dia em diante).

    Devolve (alocadas, nao_programadas, grade de horas livres que sobra para cada técnico).
    """
    grades = grades_da_semana(tecnicos, jornada)
    alocadas, nao_programadas = [], []
    turnos = turno_de_cada(tecnicos)

    for os_ in ordenar_fixas(candidatas).itertuples():
        motivo = motivo_impossivel(os_, tecnicos)
        if motivo:
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
            continue
        dia = int(os_.dia_fixo)
        da_especialidade = tecnicos_da_especialidade(tecnicos, os_.especialidade)
        # sorted é estável: em caso de empate, fica a ordem da lista de técnicos
        mais_livres = sorted(da_especialidade, reverse=True,
                             key=lambda t: (round(grades[t][dia], 6), round(sum(grades[t][dia:]), 6)))
        # Tenta as equipes (de 1 ou 2 técnicos) até uma caber: quem está mais livre no dia
        # prometido pode não ter horas para a OS inteira, e outro técnico ter
        if tem_escala(tecnicos):
            escolhidos = alocar_fixa_pela_escala(grades, mais_livres, os_, dia, turnos_por_dia(tecnicos))
            if escolhidos is None:
                nao_programadas.append({"numero_os": os_.numero_os,
                                        "motivo": "sem horas para manter a data prometida"})
            else:
                alocadas += [{"numero_os": os_.numero_os, "id_tecnico": t} for t in escolhidos]
            continue
        for escolhidos in equipes_possiveis(mais_livres, os_.executantes, turnos):
            # Testa numa cópia: só mexe nas grades se a OS inteira couber
            copia = {t: grades[t].copy() for t in escolhidos}
            if all(encaixar(copia[t], os_.horas_por_tecnico, dia) is not None for t in escolhidos):
                grades.update(copia)
                alocadas += [{"numero_os": os_.numero_os, "id_tecnico": t} for t in escolhidos]
                break
        else:   # nenhuma equipe coube
            nao_programadas.append({"numero_os": os_.numero_os,
                                    "motivo": "sem horas para manter a data prometida"})

    return alocadas, nao_programadas, grades


def alocar_fixa_pela_escala(grades, mais_livres, os_, dia, turnos_dia):
    """Encaixa a OS prometida na primeira equipe que cabe e devolve a equipe (ou None).

    Primeiro as equipes no mesmo turno; a mista é a última opção. Em cada grupo, começa por quem
    tem mais horas em comum no dia prometido e, no empate, no dia seguinte, e assim por diante: a OS
    começa o mais perto possível da data combinada.
    """
    for mesmo_turno in (turnos_dia, None):
        equipes = sorted(combinations(mais_livres, os_.executantes), reverse=True,
                         key=lambda e: [round(h, 6) for h in horas_em_comum(grades, e, mesmo_turno)[dia:]])
        for equipe in equipes:
            if encaixar_juntos(grades, equipe, os_.horas_por_tecnico, dia, mesmo_turno) is not None:
                return equipe
    return None


# ---------------------------------------------------------------------------
# Versão 1: regra simples
# ---------------------------------------------------------------------------

def programar_por_regra(candidatas, tecnicos, jornada=JORNADA_DIA):
    """Depois das prometidas, percorre as OS na ordem da regra e dá cada uma ao(s) técnico(s)
    mais livre(s) da especialidade. Devolve (alocadas, nao_programadas).
    """
    alocadas, nao_programadas, grades = alocar_fixas(candidatas, tecnicos, jornada)
    livres = {t: sum(grade) for t, grade in grades.items()}
    turnos = turno_de_cada(tecnicos)

    for os_ in ordenar_por_regra(candidatas[candidatas["dia_fixo"].isna()]).itertuples():
        motivo = motivo_impossivel(os_, tecnicos)
        if motivo:
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
            continue

        # Os técnicos da especialidade com mais horas livres (1 ou 2, conforme a OS)
        da_especialidade = tecnicos_da_especialidade(tecnicos, os_.especialidade)
        mais_livres = sorted(da_especialidade, key=lambda t: livres[t], reverse=True)
        if tem_escala(tecnicos):   # já ocupa os dias, para a dupla ter sempre horário comum
            permitidas = equipes_da_escala(os_, tecnicos)
            permitidas = {frozenset(e) for e in permitidas[0] or permitidas[1]}
            equipe = next((e for e in combinations(mais_livres, os_.executantes) if frozenset(e) in permitidas
                           and encaixar_pela_escala(grades, e, os_.horas_por_tecnico, 0, turnos_por_dia(tecnicos),
                                                    not cabe_num_turno_so(os_, tecnicos)) is not None), None)
        else:
            # Primeira equipe em que todos têm horas (mesmo turno antes das mistas)
            equipe = next((e for e in equipes_possiveis(mais_livres, os_.executantes, turnos)
                           if all(livres[t] + FOLGA >= os_.horas_por_tecnico for t in e)), None)

        if equipe is not None:
            for t in equipe:
                alocadas.append({"numero_os": os_.numero_os, "id_tecnico": t})
                livres[t] -= os_.horas_por_tecnico
        else:
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": SEM_HORAS})

    return (pd.DataFrame(alocadas, columns=["numero_os", "id_tecnico"]),
            pd.DataFrame(nao_programadas, columns=["numero_os", "motivo"]))


# ---------------------------------------------------------------------------
# Versão 2: otimização com pulp
# ---------------------------------------------------------------------------

def programar_otimizado(candidatas, tecnicos, jornada=JORNADA_DIA, segundos=SEGUNDOS_DA_OTIMIZACAO):
    """Depois das prometidas, escolhe as OS de maior valor, uma especialidade de cada vez (escolher_os).

    Um técnico só faz OS da especialidade dele: resolver cada uma em separado dá o mesmo resultado que
    resolver todas juntas, e muito mais rápido. O tempo é dividido entre as especialidades. Numa equipe
    grande, provar que não existe solução melhor pode levar horas: quando o tempo acaba, vale a melhor
    solução encontrada, que respeita todas as restrições.

    Com escala, confere se cada dupla coube mesmo nos dias em comum. O encaixe segue uma ordem fixa
    (urgente primeiro, nos primeiros dias livres), e outra OS pode ocupar o dia de que a dupla
    precisava: nesse caso, proíbe essa equipe para essa OS e resolve de novo. Sempre termina, porque
    cada volta tira uma opção (ou a OS inteira, se o tempo já acabou).

    Devolve (alocadas, nao_programadas). alocadas.attrs["sem_prova"] lista as especialidades em que
    o tempo acabou antes de provar que a solução é a melhor (vazia = é a melhor possível).
    """
    limite = time.monotonic() + segundos
    fixas_alocadas, nao_programadas, grades = alocar_fixas(candidatas, tecnicos, jornada)
    soltas = candidatas[candidatas["dia_fixo"].isna()]
    especialidades = list(dict.fromkeys(soltas["especialidade"]))
    alocadas, sem_prova = list(fixas_alocadas), []

    for i, especialidade in enumerate(especialidades):
        da_especialidade = soltas[soltas["especialidade"] == especialidade]
        equipe = set(tecnicos_da_especialidade(tecnicos, especialidade))
        fixas = [linha for linha in fixas_alocadas if linha["id_tecnico"] in equipe]
        proibidas = set()   # pares (número da OS, equipe)
        while True:
            restante = max(limite - time.monotonic(), 0) / (len(especialidades) - i)
            escolhidas, provada = escolher_os(da_especialidade, tecnicos, grades, proibidas, restante)
            if not tem_escala(tecnicos):
                break
            tabela = pd.DataFrame(fixas + escolhidas, columns=["numero_os", "id_tecnico"])
            _, sem_dia = encaixar_na_semana(detalhar(tabela, candidatas, tecnicos), tecnicos, jornada)
            if not sem_dia:
                break
            if sem_dia <= proibidas:
                raise RuntimeError(f"Dupla sem dia em comum que não saiu da programação: {sem_dia}")
            proibidas |= sem_dia
            if time.monotonic() > limite:   # sem tempo para procurar outra equipe: a OS sai da semana
                sem_vaga = {numero for numero, _ in sem_dia}
                da_especialidade = da_especialidade[~da_especialidade["numero_os"].isin(sem_vaga)]
        if not provada:   # sem prova, a regra simples pode ter achado coisa melhor: entrega a melhor das duas
            escolhidas = melhor_das_duas(escolhidas, fixas, especialidade, candidatas, tecnicos, jornada)
        alocadas += escolhidas
        if not provada or len(da_especialidade) < (soltas["especialidade"] == especialidade).sum():
            sem_prova.append(especialidade)

    alocadas = pd.DataFrame(alocadas, columns=["numero_os", "id_tecnico"])
    alocadas.attrs["sem_prova"] = sem_prova
    for os_ in soltas[~soltas["numero_os"].isin(alocadas["numero_os"])].itertuples():
        motivo = motivo_impossivel(os_, tecnicos)
        if motivo is None:
            so_mesmo_turno = os_.executantes > 1 and cabe_num_turno_so(os_, tecnicos)
            motivo = SEM_DUPLA_NO_TURNO if so_mesmo_turno else SEM_HORAS
        nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
    return alocadas, pd.DataFrame(nao_programadas, columns=["numero_os", "motivo"])


def melhor_das_duas(escolhidas, fixas, especialidade, candidatas, tecnicos, jornada):
    """Compara a escolha da otimização com a da regra simples numa especialidade e devolve a melhor.

    Vale primeiro a prioridade 1, depois a 2, depois o total. A da regra só serve se passar nas mesmas
    conferências da otimização: dupla no mesmo turno e nos mesmos dias.
    """
    da_especialidade = candidatas[candidatas["especialidade"] == especialidade]
    pela_regra, _ = programar_por_regra(da_especialidade, tecnicos, jornada)
    if verificar_restricoes(pela_regra, candidatas, tecnicos, exigir_mesmo_turno=True):
        return escolhidas
    if tem_escala(tecnicos) and encaixar_na_semana(detalhar(pela_regra, candidatas, tecnicos), tecnicos, jornada)[1]:
        return escolhidas

    def nota(numeros):
        dentro = da_especialidade[da_especialidade["numero_os"].isin(numeros)]
        return [round(dentro.loc[dentro["prioridade"] == 1, "valor"].sum(), 6),
                round(dentro.loc[dentro["prioridade"] == 2, "valor"].sum(), 6), round(dentro["valor"].sum(), 6)]

    if nota(pela_regra["numero_os"]) <= nota([linha["numero_os"] for linha in fixas + escolhidas]):
        return escolhidas
    prometidas = {linha["numero_os"] for linha in fixas}
    return pela_regra[~pela_regra["numero_os"].isin(prometidas)].to_dict("records")


def equipes_do_modelo(os_, tecnicos, grades):
    """{equipe: horas em comum em cada dia} das equipes que a otimização pode escolher para a OS,
    com as horas que sobraram das prometidas. Sem escala, os dias não são conferidos (None).
    """
    if tem_escala(tecnicos):
        mesmo_turno, mistas = equipes_da_escala(os_, tecnicos)
        # A mista só é opção se nenhuma equipe do mesmo turno daria conta (D2)
        turnos_dia = turnos_por_dia(tecnicos) if mesmo_turno else None
        comuns = {equipe: horas_em_comum(grades, equipe, turnos_dia) for equipe in mesmo_turno or mistas}
        return {equipe: comum for equipe, comum in comuns.items() if sum(comum) + FOLGA >= os_.horas_por_tecnico}

    possiveis = [t for t in tecnicos_da_especialidade(tecnicos, os_.especialidade)
                 if os_.horas_por_tecnico <= sum(grades[t]) + FOLGA]
    equipes = list(combinations(possiveis, os_.executantes))
    if os_.executantes > 1 and cabe_num_turno_so(os_, tecnicos):
        turnos = turno_de_cada(tecnicos)
        equipes = [e for e in equipes if len({turnos[t] for t in e}) == 1]
    return dict.fromkeys(equipes)


def escolher_os(soltas, tecnicos, grades, proibidas, segundos):
    """Maximiza o valor das OS de uma especialidade, em níveis, nas horas que sobraram das prometidas.

    Níveis, pela prioridade ORIGINAL (sem envelhecimento): primeiro o máximo de valor
    em P1; sem perder isso, o máximo em P2; sem perder isso, o máximo no total. Com escala há um
    quarto nível: sem perder nada, dar as P1 e P2 a quem trabalha mais cedo na semana (sem ele,
    uma emergência poderia ir para quem está de folga até quinta).

    Variáveis:
      z[i, e] = 1 se a equipe e (1 técnico, ou 2 numa dupla) faz a OS i, 0 se não;
      h[i, e, d] = horas da dupla e na OS i no dia d (só com escala).
    Objetivo de cada nível: somar o valor das OS que entram (valor[i] x z[i, e]).
    Restrições:
      - cada OS vai para no máximo uma equipe;
      - nenhum técnico passa das horas que sobraram: a soma de horas_por_tecnico x z[i, e], nas
        equipes em que ele está, é no máximo livres[t];
      - com escala, cada dupla faz as horas da OS nos dias em comum, e as horas em dupla de um técnico
        num dia não passam das que ele tem livres nesse dia. As OS individuais cabem em qualquer dia.
    grades: horas livres por dia de cada técnico, depois das prometidas.
    proibidas: pares (número da OS, equipe) que não couberam dia a dia.
    segundos: tempo máximo, dividido entre os níveis.
    Devolve (lista de alocações, True se ficou provado que não há valor maior).
    """
    modelo = pulp.LpProblem("programacao_semanal", pulp.LpMaximize)

    # Só cria a variável quando a equipe é permitida e tem horas
    z, h = {}, {}
    for i, os_ in enumerate(soltas.itertuples()):
        if motivo_impossivel(os_, tecnicos):
            continue
        for j, (equipe, comum) in enumerate(equipes_do_modelo(os_, tecnicos, grades).items()):
            if (os_.numero_os, frozenset(equipe)) in proibidas:
                continue
            par = (os_.numero_os, equipe)
            z[par] = pulp.LpVariable(f"z_{i}_{j}", cat="Binary")
            if comum and len(equipe) > 1:
                for dia, livre in enumerate(comum):
                    if livre > FOLGA:
                        h[(*par, dia)] = pulp.LpVariable(f"h_{i}_{j}_{dia}", lowBound=0, upBound=livre)

    valor = dict(zip(soltas["numero_os"], soltas["valor"]))
    horas = dict(zip(soltas["numero_os"], soltas["horas_por_tecnico"]))
    prioridade = dict(zip(soltas["numero_os"], soltas["prioridade"]))

    # Junta as variáveis por OS, por técnico e por dia de uma vez só: numa equipe grande são milhares
    da_os, do_tecnico, em_dupla, da_dupla = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for (n, equipe), var in z.items():
        da_os[n].append(var)
        for tecnico in equipe:
            do_tecnico[tecnico].append(horas[n] * var)
    for (n, equipe, dia), var in h.items():
        da_dupla[n, equipe].append(var)
        for tecnico in equipe:
            em_dupla[tecnico, dia].append(var)

    for variaveis in da_os.values():                        # no máximo uma equipe por OS
        modelo += pulp.lpSum(variaveis) <= 1
    for tecnico, partes in do_tecnico.items():              # horas da semana
        modelo += pulp.lpSum(partes) <= sum(grades[tecnico])
    for (tecnico, dia), variaveis in em_dupla.items():      # horas em dupla no dia
        modelo += pulp.lpSum(variaveis) <= grades[tecnico][dia]
    for par, variaveis in da_dupla.items():                 # os dias somam as horas da OS
        modelo += pulp.lpSum(variaveis) == horas[par[0]] * z[par]

    limite = time.monotonic() + segundos
    solucao = dict.fromkeys(z, 0)   # a melhor até aqui; nenhuma OS a mais também é uma solução válida

    def maximizar(objetivo, niveis_que_faltam):
        """Resolve um nível a partir da solução anterior. Devolve True se provou que é a melhor."""
        tempo = max((limite - time.monotonic()) / niveis_que_faltam, 1)
        modelo.setObjective(objetivo)
        modelo.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=tempo, warmStart=True))
        if modelo.sol_status not in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible):
            return False            # o tempo acabou sem nenhuma solução nova: fica a anterior
        # round em cada z (0 ou 1) tira o ruído do solver
        solucao.update({par: round(var.value()) for par, var in z.items()})
        return modelo.sol_status == pulp.LpSolutionOptimal

    # Resolve um nível de cada vez, travando o resultado dos anteriores
    provada = True
    niveis = [[par for par in z if prioridade[par[0]] in prioridades]
              for prioridades in ([1], [2], list(PESO_PRIORIDADE))]
    niveis = [nivel for nivel in niveis if nivel]
    for i, do_nivel in enumerate(niveis):
        objetivo = pulp.lpSum(valor[par[0]] * z[par] for par in do_nivel)
        provada = maximizar(objetivo, len(niveis) - i + 1) and provada
        # O valor pode ter casas decimais, porque os pesos de configuracao.py podem ser quebrados
        alcancado = sum(valor[par[0]] * solucao[par] for par in do_nivel)
        modelo += objetivo >= alcancado - 1e-6

    urgentes = [(n, equipe) for n, equipe in z if prioridade[n] <= 2]
    if tem_escala(tecnicos) and urgentes:   # este nível é só preferência: não muda o valor
        def primeiro_dia(equipe):
            return next(dia for dia, h in enumerate(horas_em_comum(grades, equipe)) if h > FOLGA)
        maximizar(pulp.lpSum(-primeiro_dia(equipe) * z[(n, equipe)] for n, equipe in urgentes), 1)

    return [{"numero_os": n, "id_tecnico": t} for (n, equipe), usa in solucao.items() if usa for t in equipe], provada


# ---------------------------------------------------------------------------
# Conferência das restrições
# ---------------------------------------------------------------------------

def verificar_restricoes(alocadas, candidatas, tecnicos, exigir_mesmo_turno=False):
    """Lista de violações encontradas. Vazia = programação válida.

    exigir_mesmo_turno: use na otimização, que não pode misturar turnos numa dupla quando
    um turno só dá conta. Na regra simples e nas OS prometidas a dupla mista é a última
    opção permitida (e gera aviso), por isso não é violação. Com escala o turno pode mudar de um dia
    para o outro: quem confere é verificar_escala, com a programação por dia pronta.
    """
    problemas = []
    junta = (alocadas.merge(candidatas, on="numero_os", how="left")
                     .merge(tecnicos, on="id_tecnico", how="left", suffixes=("_os", "_tec")))

    for linha in junta[junta["especialidade_os"] != junta["especialidade_tec"]].itertuples():
        problemas.append(f"OS {linha.numero_os}: especialidade {linha.especialidade_os} "
                         f"dada a técnico de {linha.especialidade_tec}")

    for numero in junta.loc[junta["status"] == "Aguardando peça", "numero_os"].unique():
        problemas.append(f"OS {numero}: está aguardando peça")

    for linha in alocadas[alocadas.duplicated()].itertuples():
        problemas.append(f"OS {linha.numero_os}: técnico {linha.id_tecnico} aparece duas vezes")

    for numero in junta.loc[~(junta["horas_estimadas"] > 0), "numero_os"].unique():
        problemas.append(f"OS {numero}: programada sem horas estimadas")

    contagem = junta.groupby("numero_os").agg(tecnicos=("id_tecnico", "nunique"),
                                              precisa=("executantes", "first"))
    for numero, linha in contagem[contagem["tecnicos"] != contagem["precisa"]].iterrows():
        problemas.append(f"OS {numero}: programada para {linha['tecnicos']} técnico(s), "
                         f"precisa de {linha['precisa']}")

    if exigir_mesmo_turno and not tem_escala(tecnicos):
        turnos = turno_de_cada(tecnicos)
        soltas = junta[junta["dia_fixo"].isna()]
        for numero, equipe in soltas.groupby("numero_os"):
            os_ = candidatas[candidatas["numero_os"] == numero].iloc[0]
            if equipe["id_tecnico"].map(turnos).nunique() > 1 and cabe_num_turno_so(os_, tecnicos):
                problemas.append(f"OS {numero}: dupla em turnos diferentes, e um turno só daria conta")

    carga = junta.groupby("id_tecnico").agg(horas=("horas_por_tecnico", "sum"),
                                            capacidade=("capacidade_h", "first"))
    for tecnico, linha in carga[carga["horas"] > carga["capacidade"] + FOLGA].iterrows():
        problemas.append(f"Técnico {tecnico}: {linha['horas']:g} h programadas para {linha['capacidade']:g} h")
    return problemas


# ---------------------------------------------------------------------------
# Saídas: por técnico, por dia, avisos e comparação
# ---------------------------------------------------------------------------

def detalhar(alocadas, candidatas, tecnicos):
    """Alocação com os dados da OS e do técnico, na ordem da regra dentro de cada técnico."""
    junta = (ordenar_por_regra(candidatas).merge(alocadas, on="numero_os")
             .merge(tecnicos[["id_tecnico", "nome"]], on="id_tecnico"))
    colunas = ["id_tecnico", "nome", "numero_os", "tag", "tipo", "prioridade", "prioridade_efetiva",
               "criticidade", "especialidade", "idade_dias", "executantes", "horas_estimadas",
               "horas_por_tecnico", "valor", "dia_fixo", "dia_alvo", "descricao"]
    return junta[colunas].sort_values("id_tecnico", kind="stable").reset_index(drop=True)


def resumo_por_tecnico(detalhe, tecnicos):
    """Horas programadas x capacidade de cada técnico."""
    carga = detalhe.groupby("id_tecnico").agg(os_programadas=("numero_os", "count"),
                                              horas_programadas=("horas_por_tecnico", "sum"))
    cadastro = tecnicos.drop(columns=["grade", "turnos_dia"], errors="ignore")
    tabela = cadastro.merge(carga, on="id_tecnico", how="left").fillna({"os_programadas": 0, "horas_programadas": 0})
    tabela["os_programadas"] = tabela["os_programadas"].astype(int)
    tabela["ocupacao"] = tabela["horas_programadas"] / tabela["capacidade_h"]
    return tabela


def encaixar_na_semana(detalhe, tecnicos, jornada=JORNADA_DIA):
    """Encaixa as OS nos dias (ver encaixar_na_ordem). Devolve (encaixes, duplas sem dia em comum).

    Com escala, se outra OS ocupou o dia de que uma dupla precisava, tenta de novo com todas as duplas
    logo depois das emergências (P1) e, por fim, calcula os dias de todas as duplas de uma vez.
    """
    encaixes, sem_dia = encaixar_na_ordem(detalhe, tecnicos, jornada, ["nivel", "dupla"])
    if sem_dia:
        outros_encaixes, ainda_sem_dia = encaixar_na_ordem(detalhe, tecnicos, jornada, ["emergencia", "dupla", "nivel"])
        if not ainda_sem_dia:
            return outros_encaixes, ainda_sem_dia
        outros_encaixes, ainda_sem_dia = encaixar_na_ordem(detalhe, tecnicos, jornada, ["dupla", "nivel"],
                                                           calcular_duplas=True)
        if not ainda_sem_dia:
            return outros_encaixes, ainda_sem_dia
    return encaixes, sem_dia


def dias_das_duplas(duplas, grades, tecnicos):
    """{número da OS: [(dia, horas)]} de todas as duplas ao mesmo tempo, ou {} se não couberem juntas.

    Encaixar uma dupla por vez pode gastar o dia que era o único da seguinte. Aqui um modelo pequeno
    decide todas juntas: h[os, dia] = horas da dupla no dia. Os dias somam as horas da OS, e nenhum
    técnico passa das horas livres do dia. Objetivo: trabalhar o mais cedo possível, com mais peso
    para as urgentes.
    """
    turnos_dia = turnos_por_dia(tecnicos)
    modelo = pulp.LpProblem("dias_das_duplas", pulp.LpMinimize)
    h, por_tecnico = {}, {}
    for i, os_ in enumerate(duplas):
        so_mesmo_turno = cabe_num_turno_so(os_, tecnicos)   # senão, a dupla de dia e noite é aceita (D2)
        for dia, livre in enumerate(horas_em_comum(grades, os_.tecnicos, turnos_dia if so_mesmo_turno else None)):
            if livre > FOLGA:
                h[i, dia] = pulp.LpVariable(f"h_{i}_{dia}", lowBound=0, upBound=livre)
                for t in os_.tecnicos:
                    por_tecnico.setdefault((t, dia), []).append(h[i, dia])
        modelo += pulp.lpSum(var for (j, _), var in h.items() if j == i) == os_.horas_por_tecnico
    for (t, dia), horas in por_tecnico.items():
        modelo += pulp.lpSum(horas) <= grades[t][dia]
    modelo.setObjective(pulp.lpSum((4 - duplas[i].nivel) * dia * var for (i, dia), var in h.items()))
    modelo.solve(pulp.PULP_CBC_CMD(msg=False))
    if pulp.LpStatus[modelo.status] != "Optimal":
        return {}
    return {os_.numero_os: [(dia, var.value()) for (j, dia), var in h.items() if j == i and var.value() > FOLGA]
            for i, os_ in enumerate(duplas)}


def encaixar_na_ordem(detalhe, tecnicos, jornada, ordem, calcular_duplas=False):
    """Escolhe os dias de cada OS. Devolve (encaixes, duplas sem dia em comum).

    Primeiro as prometidas, no dia prometido; depois as outras, nos primeiros
    horários livres, começando pelas emergências (P1) e pelas P2. Uma OS pode continuar no dia
    seguinte. Uma dupla é encaixada nos mesmos dias e horas para os dois técnicos. Se não houver
    horário comum:
      - sem escala, cada um faz a sua parte quando tiver folga (e avisos_de_data avisa);
      - com escala, a dupla não é encaixada: é devolvida como (número da OS, equipe), e
        programar_otimizado escolhe outra.

    encaixes: lista de (linha da OS, {id_tecnico: [(dia, horas), ...]}).
    ordem: colunas que decidem quem é encaixado primeiro, entre as OS sem data prometida.
    calcular_duplas: True = os dias das duplas vêm de dias_das_duplas, e não dos primeiros livres.
    """
    grades = grades_da_semana(tecnicos, jornada)
    com_escala = tem_escala(tecnicos)

    # Prioridade original: 1, 2 ou "o resto" (3). Os mesmos níveis da otimização
    detalhe = detalhe.copy()
    detalhe["nivel"] = detalhe["prioridade"].clip(upper=3) if "prioridade" in detalhe.columns else 3

    # Uma linha por OS, com a lista de técnicos; prometidas primeiro, por dia
    if "dia_alvo" not in detalhe.columns:
        detalhe["dia_alvo"] = np.nan
    colunas = ["horas_por_tecnico", "dia_fixo", "dia_alvo", "tag", "descricao", "nivel"]
    if com_escala:
        colunas += ["especialidade", "executantes", "prioridade_efetiva", "criticidade", "idade_dias"]
    por_os = (detalhe.groupby("numero_os", sort=False)
              .agg(tecnicos=("id_tecnico", list), **{c: (c, "first") for c in colunas})
              .reset_index())
    if com_escala:   # a mesma ordem de alocar_fixas: o que coube lá cabe aqui
        por_os = ordenar_por_regra(por_os)
    fixas = por_os[por_os["dia_fixo"].notna()].sort_values("dia_fixo", kind="stable")
    # Urgência primeiro. Dentro do mesmo nível, duplas antes das OS de uma pessoa: precisam
    # de horário comum, e as individuais preenchem os buracos que sobram em qualquer dia
    soltas = por_os[por_os["dia_fixo"].isna()].copy()
    soltas["dupla"] = soltas["tecnicos"].map(len) > 1
    soltas["emergencia"] = soltas["nivel"] == 1
    soltas = soltas.sort_values(ordem, ascending=[coluna == "nivel" for coluna in ordem], kind="stable")

    encaixes, sem_dia, dias_calculados = [], set(), None
    for os_ in list(fixas.itertuples()) + list(soltas.itertuples()):
        prometida = pd.notna(os_.dia_fixo)
        if calcular_duplas and not prometida and dias_calculados is None:   # as prometidas já entraram
            dias_calculados = dias_das_duplas(list(soltas[soltas["dupla"]].itertuples()), grades, tecnicos)
        dia_inicial = int(os_.dia_fixo) if prometida else 0
        juntos = None
        if len(os_.tecnicos) > 1 and com_escala:
            # Mista: última opção na prometida; nas outras, só se nenhum turno daria conta (D2)
            aceita_mista = prometida or not cabe_num_turno_so(os_, tecnicos)
            if dias_calculados and os_.numero_os in dias_calculados:
                juntos = dias_calculados[os_.numero_os]
                for t in os_.tecnicos:
                    for dia, horas in juntos:
                        grades[t][dia] -= horas
            else:
                juntos = encaixar_pela_escala(grades, os_.tecnicos, os_.horas_por_tecnico, dia_inicial,
                                              turnos_por_dia(tecnicos), aceita_mista)
            if juntos is None:
                sem_dia.add((os_.numero_os, frozenset(os_.tecnicos)))
                continue
        elif len(os_.tecnicos) > 1:
            juntos = encaixar_juntos(grades, os_.tecnicos, os_.horas_por_tecnico, dia_inicial)

        pedacos_por_tecnico = {}
        for t in os_.tecnicos:
            if pd.notna(os_.dia_alvo):   # preventiva nova: sempre de um técnico só
                pedacos_por_tecnico[t] = encaixar_ate_o_dia(grades[t], os_.horas_por_tecnico, int(os_.dia_alvo))
            else:
                pedacos_por_tecnico[t] = juntos or encaixar(grades[t], os_.horas_por_tecnico, dia_inicial)
            if pedacos_por_tecnico[t] is None:
                raise ValueError(f"OS {os_.numero_os} não coube na semana do técnico {t}")
        encaixes.append((os_, pedacos_por_tecnico))
    return encaixes, sem_dia


def distribuir_por_dia(detalhe, tecnicos, inicio_semana, jornada=JORNADA_DIA):
    """Tabela com uma linha por técnico, dia e OS (ver encaixar_na_semana).

    Com escala, tem também a coluna 'turno': o da noite fica no dia em que começa.
    """
    encaixes, sem_dia = encaixar_na_semana(detalhe, tecnicos, jornada)
    if sem_dia:
        raise ValueError(f"Duplas sem dia em comum na escala: {sorted(numero for numero, _ in sem_dia)}")
    nomes = dict(zip(tecnicos["id_tecnico"], tecnicos["nome"]))
    turnos_dia = turnos_por_dia(tecnicos) if tem_escala(tecnicos) else None

    linhas = []
    for os_, pedacos_por_tecnico in encaixes:
        prometida = pd.NaT if pd.isna(os_.dia_fixo) else inicio_semana + pd.Timedelta(days=int(os_.dia_fixo))
        for t, pedacos in pedacos_por_tecnico.items():
            for dia, horas in pedacos:
                linhas.append({
                    "id_tecnico": t, "nome": nomes[t],
                    "data": inicio_semana + pd.Timedelta(days=dia), "dia": NOMES_DIAS[dia],
                    "turno": turnos_dia[t][dia] if turnos_dia else None,
                    "numero_os": os_.numero_os, "tag": os_.tag, "horas": round(horas, 2),
                    "data_prometida": prometida, "descricao": os_.descricao,
                })
    colunas = ["id_tecnico", "nome", "data", "dia", "turno", "numero_os", "tag", "horas", "data_prometida",
               "descricao"]
    if turnos_dia is None:
        colunas.remove("turno")
    tabela = pd.DataFrame(linhas, columns=colunas)
    return tabela.sort_values(["id_tecnico", "data"], kind="stable").reset_index(drop=True)


def verificar_escala(por_dia, detalhe, tecnicos, inicio_semana):
    """Lista de violações da escala na programação por dia. Vazia = todos nos dias e horas certos.

    Confere o resultado pronto, sem usar o que o encaixe calculou: horas de cada dia x escala,
    horas de cada OS e dupla nos mesmos dias e no mesmo turno (menos a prometida e a de especialidade
    em que nenhum turno dá conta, que podem ser mistas e geram aviso). Só faz sentido com escala.
    """
    problemas = []
    grades = grades_da_semana(tecnicos)
    por_dia = por_dia.assign(numero_dia=(pd.to_datetime(por_dia["data"]) - inicio_semana).dt.days)
    for (tecnico, dia), horas in por_dia.groupby(["id_tecnico", "numero_dia"])["horas"].sum().items():
        limite = grades[tecnico][dia]
        if horas > limite + 0.1:   # as horas da tabela estão arredondadas em 2 casas
            motivo = f"e a escala permite {limite:g} h" if limite else "mas está de folga"
            problemas.append(f"Técnico {tecnico}: {horas:g} h em {NOMES_DIAS[dia]}, {motivo}")

    previstas = detalhe.set_index(["numero_os", "id_tecnico"])["horas_por_tecnico"]
    feitas = por_dia.groupby(["numero_os", "id_tecnico"])["horas"].sum().reindex(previstas.index, fill_value=0)
    for numero, tecnico in previstas.index[(previstas - feitas).abs() > 0.1]:
        problemas.append(f"OS {numero}: horas do técnico {tecnico} não fecham na semana")

    for numero, grupo in por_dia.groupby("numero_os"):
        dias = grupo.groupby("id_tecnico")["numero_dia"].apply(frozenset)
        if dias.nunique() > 1:
            problemas.append(f"OS {numero}: dupla em dias diferentes")

    turnos_dia = turnos_por_dia(tecnicos)
    duplas = detalhe[(detalhe["executantes"] > 1) & detalhe["dia_fixo"].isna()].drop_duplicates("numero_os")
    for os_ in duplas.itertuples():
        linhas = por_dia[por_dia["numero_os"] == os_.numero_os]
        turnos = linhas.assign(turno=[turnos_dia[t][d] for t, d in zip(linhas["id_tecnico"], linhas["numero_dia"])])
        if turnos.groupby("numero_dia")["turno"].nunique().max() > 1 and cabe_num_turno_so(os_, tecnicos):
            problemas.append(f"OS {os_.numero_os}: dupla em turnos diferentes, e um turno só daria conta")
    return problemas


def nome_do_turno(turno):
    """1 -> '1º turno'; 'NOITE' -> 'turno NOITE'."""
    return f"{turno}º turno" if str(turno).isdigit() else f"turno {turno}"


def motivo_de_mudar(data, especialidade, executantes, tecnicos, grades, livres):
    """Por que uma OS prometida não pôde ser feita (ou começar) no dia prometido.

    grades: horas da escala ou da jornada. livres: o que sobra depois de todas as prometidas.
    """
    dia = data.weekday()
    com_escala = tem_escala(tecnicos)
    da_especialidade = tecnicos_da_especialidade(tecnicos, especialidade)
    no_dia = [t for t in da_especialidade if grades[t][dia] > FOLGA]
    if not com_escala and calendario.eh_feriado(data):   # com escala, quem manda é ela, e não o feriado
        return "feriado"
    if not no_dia:
        return "especialidade de folga nesse dia" if com_escala else "sem equipe nesse dia"
    if len(no_dia) < executantes:
        return f"só {len(no_dia)} técnico da especialidade trabalha nesse dia"

    def cabe_equipe(gente):
        """Há técnicos bastantes no mesmo turno? (Sem escala, a dupla de turnos diferentes é aceita.)"""
        if not com_escala:
            return len(gente) >= executantes
        turnos = turnos_por_dia(tecnicos)
        por_turno = pd.Series([turnos[t][dia] for t in gente], dtype=object).value_counts()
        return len(gente) > 0 and por_turno.max() >= executantes

    if not cabe_equipe(no_dia):
        return "nesse dia, os técnicos da especialidade estão em turnos diferentes"
    if not cabe_equipe([t for t in no_dia if livres[t][dia] > FOLGA]):
        return "dia já cheio"
    return "quem tem horas livres nesse dia não tem horas para a OS inteira"


def avisos_das_preventivas(por_dia, candidatas, tecnicos, grades):
    """Preventiva nova que não ficou no dia em que vence (ou, se atrasada, no primeiro da semana), com o motivo."""
    avisos = []
    novas = candidatas[candidatas["dia_alvo"].notna()] if "dia_alvo" in candidatas.columns else candidatas.iloc[:0]
    for os_ in novas.itertuples():
        partes = por_dia[por_dia["numero_os"] == os_.numero_os]
        if partes.empty or int(os_.dia_alvo) in set(partes["data"].dt.weekday):
            continue
        comeca, dia, t = partes["data"].min(), int(os_.dia_alvo), partes["id_tecnico"].iloc[0]
        previsto = comeca + pd.Timedelta(days=dia - comeca.weekday())
        if not any(grades[outro][dia] > FOLGA for outro in tecnicos_da_especialidade(tecnicos, os_.especialidade)):
            motivo = "especialidade de folga nesse dia" if tem_escala(tecnicos) else "sem equipe nesse dia"
        elif grades[t][dia] <= FOLGA:
            motivo = f"{t}, que ficou com ela, está de folga nesse dia"
        else:
            motivo = f"sem espaço na agenda de {t} nesse dia"
        tarde = ", com atraso" if comeca > previsto else ""
        avisos.append({"numero_os": os_.numero_os, "assunto": "Preventiva mudou de dia",
                       "detalhe": f"prevista para {previsto:%d/%m} ({NOMES_DIAS[dia]}), programada para "
                                  f"{comeca:%d/%m} ({NOMES_DIAS[comeca.weekday()]}){tarde}: {motivo}"})
    return avisos


def datas_das_preventivas(abrir, por_dia, avisos):
    """CSV de preventivas a abrir com as datas da programação pronta, para um não contradizer o outro.

    A que não coube na semana fica sem data. A coluna 'aviso' diz o que mudou.
    """
    abrir = abrir.copy()
    numeros = pd.Series([f"NOVA-{i}" for i in range(1, len(abrir) + 1)], index=abrir.index, dtype=object)
    comeca = por_dia.groupby("numero_os")["data"].min()
    abrir["data_programada"] = pd.to_datetime(numeros.map(comeca)) + pd.Timedelta(hours=7)
    mudou = avisos[avisos["assunto"] == "Preventiva mudou de dia"].set_index("numero_os")["detalhe"]
    abrir["aviso"] = numeros.map(mudou).fillna("")
    abrir.loc[abrir["data_programada"].isna(), "aviso"] = "não coube na programação da semana: definir a data"
    return abrir


def avisos_de_data(por_dia, candidatas, tecnicos=None, jornada=JORNADA_DIA):
    """Avisos para o programador: data prometida que mudou (com o motivo), preventiva nova que saiu do dia
    em que vence, dupla que não conseguiu trabalhar nos mesmos dias e dupla de turnos diferentes.

    Uma linha por OS e assunto.
    """
    # Só das OS que entraram: dizer "colocada na segunda" de uma OS que ficou de fora confunde
    mudou = (candidatas["aviso_data"] != "") & candidatas["numero_os"].isin(por_dia["numero_os"])
    avisos = candidatas.loc[mudou, ["numero_os", "aviso_data"]]
    avisos = avisos.rename(columns={"aviso_data": "detalhe"}).to_dict("records")

    prometidas = por_dia[por_dia["data_prometida"].notna()]
    inicio = prometidas.groupby("numero_os").agg(comeca=("data", "min"), prometida=("data_prometida", "first"),
                                                 equipe=("id_tecnico", "unique"))
    com_escala = tecnicos is not None and tem_escala(tecnicos)
    if tecnicos is not None:
        # Sem domingo na jornada, a grade tem 6 dias: completa com 0 h para poder perguntar pelo domingo
        grades = {t: (list(grade) + [0.0] * 7)[:7] for t, grade in grades_da_semana(tecnicos, jornada).items()}
        livres = {t: list(grade) for t, grade in grades.items()}
        nome_especialidade = dict(zip(tecnicos["id_tecnico"], tecnicos["especialidade"]))
        for linha in prometidas.itertuples():
            livres[linha.id_tecnico][linha.data.weekday()] -= linha.horas + 0.01   # as horas estão arredondadas
    for numero, linha in inicio.iterrows():
        if tecnicos is not None:
            motivo = ": " + motivo_de_mudar(linha["prometida"], nome_especialidade[linha["equipe"][0]],
                                            len(linha["equipe"]), tecnicos, grades, livres)
        else:
            motivo = ": feriado" if calendario.eh_feriado(linha["prometida"]) else ""
        if linha["comeca"] > linha["prometida"]:
            avisos.append({"numero_os": numero, "detalhe": f"começa em {linha['comeca']:%d/%m}, depois do dia "
                                                           f"prometido ({linha['prometida']:%d/%m}){motivo}"})
        elif linha["comeca"] < linha["prometida"]:
            avisos.append({"numero_os": numero, "detalhe": f"adiantada para {linha['comeca']:%d/%m} para terminar "
                                                           f"na semana (prometida {linha['prometida']:%d/%m}){motivo}"})
    if tecnicos is not None:
        avisos += avisos_das_preventivas(por_dia, candidatas, tecnicos, grades)

    # Dupla: os dois técnicos deveriam estar nos mesmos dias
    for numero, grupo in por_dia.groupby("numero_os"):
        dias = grupo.groupby("id_tecnico")["dia"].apply(frozenset)
        if len(dias) > 1 and dias.nunique() > 1:
            avisos.append({"numero_os": numero, "detalhe": "dupla sem horário comum: os dois técnicos ficaram "
                                                           "em dias diferentes, ajustar"})
    for aviso in avisos:
        aviso.setdefault("assunto", "Dupla em dias diferentes" if aviso["detalhe"].startswith("dupla")
                         else "Data prometida ajustada")

    if tecnicos is not None:
        turnos = turno_de_cada(tecnicos)
        for numero, grupo in por_dia.groupby("numero_os"):
            equipe = sorted(grupo["id_tecnico"].unique())
            if com_escala:   # compara o turno dia a dia: quem reveza pode estar junto num dia e não no outro
                separados = grupo.groupby("data")["turno"].nunique() > 1
                if not separados.any():
                    continue
                no_dia = grupo[grupo["data"] == separados.idxmax()]
                turnos = dict(zip(no_dia["id_tecnico"], no_dia["turno"]))
            if len({turnos[t] for t in equipe}) > 1:
                quem = " e ".join(f"{t} no {nome_do_turno(turnos[t])}" for t in equipe)
                avisos.append({"numero_os": numero, "assunto": "Dupla em turnos diferentes",
                               "detalhe": f"{quem}: combinar o horário"})

    # Uma linha por OS e assunto, juntando os detalhes
    tabela = pd.DataFrame(avisos, columns=["assunto", "numero_os", "detalhe"])
    return tabela.groupby(["assunto", "numero_os"], sort=False)["detalhe"].agg("; ".join).reset_index()


def paradas_para_conferir(os_, equipamentos, momento):
    """Paradas ainda abertas em equipamento que voltou a falhar, no formato do 'Para decidir'.

    Vêm da tabela de OS inteira, e não das candidatas: a OS esquecida pode estar
    'Aguardando peça', que não é programada.
    """
    paradas = indicadores.paradas_abertas_com_falha_nova(os_, momento)
    paradas["numero_os"] = paradas["numero_os"].astype(str)
    criticidades = equipamentos.drop_duplicates("tag").set_index("tag")["criticidade"]
    paradas["criticidade"] = paradas["tag"].map(criticidades).fillna(CRITICIDADE_PROVISORIA)
    paradas["idade_dias"] = (momento - paradas["data_abertura"]).dt.days
    return completar_colunas(paradas).assign(assunto="Parada aberta com falha nova")


def dados_para_conferir(os_, equipamentos, momento, exportacao, desde):
    """OS com dado contraditório que mexe na programação ou nas preventivas, no formato do 'Para decidir'.

    Vêm da tabela inteira, e não das candidatas: a concluída e a cancelada também mudam a lista.
    desde: até onde uma OS antiga ainda pesa (a maior periodicidade dos planos).
    Inclui a OS sem horas previstas que não é candidata: ela não aparece em outro lugar da lista.
    """
    partes = []
    for coluna, assunto in ressalvas.PARA_DECIDIR.items():
        linhas = os_[ressalvas.ainda_pesam(os_, coluna, desde)]
        detalhes = [ressalvas.detalhe_da_os(linha, coluna) for linha in linhas.itertuples()]
        partes.append(linhas.assign(assunto=assunto, detalhe=detalhes))

    fora = ((os_["status"] == "Aguardando peça") | prometida_para_depois(os_, momento)
            | ainda_no_prazo(os_, exportacao, momento))
    partes.append(os_[os_["sem_horas_estimadas"] & fora].assign(
        assunto="Estimar horas da OS", detalhe=SEM_ESTIMATIVA + ": soma zero no backlog"))

    tabela = pd.concat(partes, ignore_index=True)
    tabela["numero_os"] = tabela["numero_os"].astype(str)
    criticidades = equipamentos.drop_duplicates("tag").set_index("tag")["criticidade"]
    tabela["criticidade"] = tabela["tag"].map(criticidades).fillna(CRITICIDADE_PROVISORIA)
    tabela["idade_dias"] = (momento - tabela["data_abertura"]).dt.days
    # Na cancelada a prioridade pode estar vazia ou ser um texto desconhecido
    tabela["prioridade"] = pd.to_numeric(tabela["prioridade"], errors="coerce")
    tabela["prioridade_efetiva"] = tabela["prioridade"]
    if "executantes" not in tabela.columns:
        tabela["executantes"] = np.nan
    return tabela


def para_decidir(candidatas, nao_programadas, avisos, paradas=None, conferir=None):
    """Tudo o que a ferramenta não resolve sozinha: a agenda de decisões do programador.

    paradas: resultado de paradas_para_conferir (opcional).
    conferir: resultado de dados_para_conferir (opcional).
    """
    def assunto_do_motivo(motivo):
        if motivo == SEM_ESTIMATIVA:
            return "Estimar horas da OS"
        if motivo == DIVIDIR:
            return "Dividir em etapas"
        if motivo == "nenhum técnico da especialidade" or motivo.startswith("precisa de"):
            return "Sem técnicos suficientes na especialidade"
        if motivo == "sem horas para manter a data prometida":
            return "Data prometida não cabe"
        return "Fica para a próxima semana"

    fora = nao_programadas.rename(columns={"motivo": "detalhe"})
    fora["assunto"] = fora["detalhe"].map(assunto_do_motivo)
    novas = candidatas.loc[candidatas["status"] == "Nova", ["numero_os"]].assign(
        assunto="Abrir preventiva no sistema", detalhe="preventiva nova da semana (CSV de OS a abrir)")

    sem_cadastro = candidatas.loc[candidatas["tag_sem_cadastro"], ["numero_os"]].assign(
        assunto="Conferir TAG no cadastro",
        detalhe=f"TAG fora do cadastro: criticidade {CRITICIDADE_PROVISORIA} provisória")

    repetidas = candidatas.loc[candidatas["numero_repetido"], ["numero_os"]].assign(
        assunto="Número de OS repetido",
        detalhe="OS diferentes com o mesmo número: a barra (/1, /2) só existe aqui, corrigir no sistema")

    # Urgentes de verdade (prioridade 1 e 2 ORIGINAL) que ficaram de fora vêm em destaque,
    # seja qual for o motivo (ele continua no detalhe).
    # OS que só chegou a P2 pelo envelhecimento não é urgência.
    urgentes = candidatas.loc[candidatas["prioridade"] <= 2, "numero_os"]
    fora.loc[fora["numero_os"].isin(urgentes), "assunto"] = "Urgente fora da semana"

    tabela = pd.concat([fora, avisos, novas, sem_cadastro, repetidas], ignore_index=True)
    tabela = tabela.merge(candidatas, on="numero_os")
    if paradas is not None and not paradas.empty:
        tabela = pd.concat([tabela, paradas], ignore_index=True)
    if conferir is not None and not conferir.empty:
        tabela = pd.concat([tabela, conferir], ignore_index=True)

    ordem = ["Urgente fora da semana", "Data prometida não cabe", "Parada aberta com falha nova",
             *dict.fromkeys(ressalvas.PARA_DECIDIR.values()),
             "Estimar horas da OS", "Conferir TAG no cadastro", "Número de OS repetido", "Sem técnicos suficientes na especialidade",
             "Dividir em etapas", "Dupla em turnos diferentes", "Dupla em dias diferentes", "Data prometida ajustada",
             "Preventiva mudou de dia", "Abrir preventiva no sistema", "Fica para a próxima semana"]
    tabela["ordem"] = tabela["assunto"].map(ordem.index)
    tabela = tabela.sort_values(["ordem", "prioridade", "numero_os"])
    colunas = ["assunto", "numero_os", "tag", "tipo", "prioridade", "prioridade_efetiva", "idade_dias",
               "criticidade", "especialidade", "executantes", "horas_estimadas", "detalhe"]
    return tabela[colunas].reset_index(drop=True)


def comparar_versoes(candidatas, resultados):
    """Tabela com os números de cada versão lado a lado.

    resultados: {"Regra simples": (alocadas, nao_programadas), "Otimização": (...)}
    """
    urgentes = candidatas["prioridade"] <= 2
    prometidas = candidatas["dia_fixo"].notna()
    linhas = {
        "OS candidatas": [], "OS programadas": [], "OS prometidas mantidas": [],
        "Horas programadas": [], "Valor programado": [], "% do valor possível": [],
        "OS prioridade 1 e 2 programadas": [], "OS que voltam para o programador": [],
    }
    for alocadas, nao in resultados.values():
        escolhidas = candidatas[candidatas["numero_os"].isin(alocadas["numero_os"])]
        linhas["OS candidatas"].append(len(candidatas))
        linhas["OS programadas"].append(len(escolhidas))
        linhas["OS prometidas mantidas"].append(f"{escolhidas['dia_fixo'].notna().sum()} de {prometidas.sum()}")
        linhas["Horas programadas"].append(escolhidas["horas_estimadas"].sum())
        linhas["Valor programado"].append(escolhidas["valor"].sum())
        linhas["% do valor possível"].append(escolhidas["valor"].sum() / candidatas["valor"].sum())
        linhas["OS prioridade 1 e 2 programadas"].append(
            f"{(escolhidas['prioridade'] <= 2).sum()} de {urgentes.sum()}")
        linhas["OS que voltam para o programador"].append(len(nao))

    tabela = pd.DataFrame(linhas, index=list(resultados)).T.reset_index()
    return tabela.rename(columns={"index": "Indicador"})
