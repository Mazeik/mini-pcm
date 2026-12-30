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

Na otimização, emergência vem primeiro: primeiro o máximo das OS de prioridade 1,
depois das de prioridade 2 e só então o valor total.

Envelhecimento (decisão de 2026-12-20): a cada 4 semanas na fila, a OS sobe um
nível de prioridade, até no máximo P2. Sem isso, uma OS de prioridade 4 nunca
ganha de outra e fica "para a próxima semana" para sempre.
"""

from itertools import combinations

import numpy as np
import pandas as pd
import pulp

from src import calendario, indicadores, ressalvas
from src.configuracao import (CRITICIDADE_PROVISORIA, DIAS_POR_NIVEL, FRACAO_PROGRAMAVEL, JORNADA_DIA,
                              PESO_CRITICIDADE, PESO_PRIORIDADE, PRIORIDADE_MAXIMA_POR_IDADE)

STATUS_PROGRAMAVEIS = ["Aberta", "Programada", "Em execução"]

# Pesos, reserva e jornada ficam em src/configuracao.py

NOMES_DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]
SABADO = 5

FOLGA = 1e-9  # tolerância para comparar horas com casas decimais

SEM_HORAS = "sem horas livres na especialidade"
DIVIDIR = "maior que a semana de um técnico: dividir em etapas"
SEM_ESTIMATIVA = "sem horas estimadas"
SEM_DUPLA_NO_TURNO = "sem técnicos do mesmo turno com horas livres para a dupla"



# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------

def dia_prometido(candidatas, inicio_semana):
    """Dia (0 = segunda ... 5 = sábado) em que cada OS 'Programada' foi prometida, e um aviso.

    - data já passou: vai para segunda, com aviso;
    - data no domingo (a planta não trabalha): vai para sábado, com aviso;
    - OS sem data prometida: dia vazio (a ferramenta escolhe). As prometidas para depois
      desta semana nem chegam aqui (ver prometida_para_depois).
    """
    dias = (candidatas["data_programada"].dt.normalize() - inicio_semana.normalize()).dt.days
    prometida = (candidatas["status"] == "Programada") & dias.notna() & (dias <= 6)
    data_txt = candidatas["data_programada"].dt.strftime("%d/%m")

    dia_fixo = dias.where(prometida).clip(lower=0, upper=SABADO)
    aviso = pd.Series("", index=candidatas.index)
    passou = prometida & (dias < 0)
    domingo = prometida & (dias == 6)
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


def montar_candidatas(os_, novas, equipamentos, momento, exportacao=None):
    """OS que podem ser programadas: abertas (sem 'Aguardando peça') + preventivas novas.

    momento: segunda-feira da semana programada. exportacao: dia em que os dados foram
    exportados; se informado, ficam de fora as OS prometidas que ainda não venceram.
    OS prometida para depois da semana programada também fica fora.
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
    candidatas["dia_fixo"], candidatas["aviso_data"] = dia_prometido(candidatas, momento)
    return candidatas


def jornada_da_semana(inicio_semana):
    """Horas de cada dia (seg a sáb) nessa semana: feriado vale 0."""
    return [0 if calendario.eh_feriado(inicio_semana + pd.Timedelta(days=dia)) else horas
            for dia, horas in enumerate(JORNADA_DIA)]


def capacidade_dos_tecnicos(tecnicos, fracao=FRACAO_PROGRAMAVEL, jornada=JORNADA_DIA):
    """Horas programáveis de cada técnico na semana. Com feriado na jornada, diminuem na proporção."""
    fracao = fracao * sum(jornada) / sum(JORNADA_DIA)
    tabela = tecnicos[["id_tecnico", "nome", "especialidade"]].copy()
    tabela["capacidade_h"] = tecnicos["horas_semana"] * fracao
    tabela["turno"] = tecnicos["turno"] if "turno" in tecnicos.columns else 1
    return tabela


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
    """
    capazes = tecnicos[(tecnicos["especialidade"] == os_.especialidade)
                       & (tecnicos["capacidade_h"] + FOLGA >= os_.horas_por_tecnico)]
    turnos = turno_de_cada(tecnicos)
    por_turno = capazes["id_tecnico"].map(turnos).value_counts()
    return (por_turno >= os_.executantes).any()


# ---------------------------------------------------------------------------
# Grade de horas por dia de cada técnico
# ---------------------------------------------------------------------------

def grade_vazia(capacidade_h, jornada=JORNADA_DIA):
    """Horas livres de cada dia (seg a sáb), proporcionais à jornada."""
    total = sum(jornada)
    if total == 0:   # semana inteira de feriado
        return [0.0] * len(jornada)
    return [h / total * capacidade_h for h in jornada]


def encaixar(livre, horas, dia_inicial=0):
    """Ocupa 'horas' na grade 'livre' a partir de 'dia_inicial' e devolve [(dia, horas), ...].

    Se não couber até sábado, usa os dias anteriores (do mais próximo para o mais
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


def encaixar_juntos(grades, tecnicos, horas, dia_inicial=0):
    """Encaixa a mesma OS em vários técnicos (uma dupla), nos MESMOS dias e horas.

    Usa a menor folga de cada dia entre eles. Devolve os pedaços, ou None (e não
    mexe nas grades) se não houver horário comum na semana.
    """
    comum = [min(grades[t][dia] for t in tecnicos) for dia in range(len(JORNADA_DIA))]
    pedacos = encaixar(comum, horas, dia_inicial)
    if pedacos is None:
        return None
    for t in tecnicos:
        for dia, h in pedacos:
            grades[t][dia] -= h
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

    Devolve (alocadas, nao_programadas, horas livres que sobram para cada técnico).
    """
    grades = {t.id_tecnico: grade_vazia(t.capacidade_h, jornada) for t in tecnicos.itertuples()}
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

    livres = {t: sum(grade) for t, grade in grades.items()}
    return alocadas, nao_programadas, livres


# ---------------------------------------------------------------------------
# Versão 1: regra simples
# ---------------------------------------------------------------------------

def programar_por_regra(candidatas, tecnicos, jornada=JORNADA_DIA):
    """Depois das prometidas, percorre as OS na ordem da regra e dá cada uma ao(s) técnico(s)
    mais livre(s) da especialidade. Devolve (alocadas, nao_programadas).
    """
    alocadas, nao_programadas, livres = alocar_fixas(candidatas, tecnicos, jornada)
    turnos = turno_de_cada(tecnicos)

    for os_ in ordenar_por_regra(candidatas[candidatas["dia_fixo"].isna()]).itertuples():
        motivo = motivo_impossivel(os_, tecnicos)
        if motivo:
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
            continue

        # Os técnicos da especialidade com mais horas livres (1 ou 2, conforme a OS)
        da_especialidade = tecnicos_da_especialidade(tecnicos, os_.especialidade)
        mais_livres = sorted(da_especialidade, key=lambda t: livres[t], reverse=True)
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

def programar_otimizado(candidatas, tecnicos, jornada=JORNADA_DIA):
    """Depois das prometidas, maximiza o valor das OS programadas, em três níveis,
    respeitando as horas que sobraram para cada técnico.

    Níveis, pela prioridade ORIGINAL (sem envelhecimento): primeiro o máximo de valor
    em P1; sem perder isso, o máximo em P2; sem perder isso, o máximo no total.

    Variáveis:
      y[i] = 1 se a OS i entra na semana, 0 se não;
      x[i, j] = 1 se o técnico j trabalha na OS i.
    Objetivo de cada nível: somar o valor das OS que entram (valor[i] x y[i]).
    Restrições:
      - a OS que entra recebe exatamente 'executantes' técnicos: soma de x[i, j] = executantes x y[i];
      - nenhum técnico passa das horas que sobraram: soma de horas_por_tecnico x x[i, j] <= livres[j].
    Devolve (alocadas, nao_programadas).
    """
    fixas_alocadas, nao_programadas, livres = alocar_fixas(candidatas, tecnicos, jornada)
    soltas = candidatas[candidatas["dia_fixo"].isna()]

    modelo = pulp.LpProblem("programacao_semanal", pulp.LpMaximize)

    # Só cria a variável quando a combinação é permitida (mesma especialidade e cabe no que sobrou)
    x, y = {}, {}
    for i, os_ in enumerate(soltas.itertuples()):
        if motivo_impossivel(os_, tecnicos):
            continue
        possiveis = [t for t in tecnicos.itertuples()
                     if t.especialidade == os_.especialidade
                     and os_.horas_por_tecnico <= livres[t.id_tecnico] + FOLGA]
        if len(possiveis) < os_.executantes:
            continue   # nem com todos os técnicos livres a OS caberia
        y[os_.numero_os] = pulp.LpVariable(f"y_{i}", cat="Binary")
        for j, tecnico in enumerate(possiveis):
            x[(os_.numero_os, tecnico.id_tecnico)] = pulp.LpVariable(f"x_{i}_{j}", cat="Binary")

    valor = dict(zip(soltas["numero_os"], soltas["valor"]))
    horas = dict(zip(soltas["numero_os"], soltas["horas_por_tecnico"]))
    executantes = dict(zip(soltas["numero_os"], soltas["executantes"]))

    # A OS escolhida recebe exatamente o número de técnicos que pede (e a não escolhida, nenhum)
    for numero, escolhida in y.items():
        modelo += pulp.lpSum(var for (n, _), var in x.items() if n == numero) == executantes[numero] * escolhida

    # Nenhum técnico passa das horas que sobraram depois das prometidas
    for tecnico in tecnicos.itertuples():
        do_tecnico = [horas[n] * var for (n, t), var in x.items() if t == tecnico.id_tecnico]
        if do_tecnico:
            modelo += pulp.lpSum(do_tecnico) <= livres[tecnico.id_tecnico]

    # Dupla no mesmo turno: se a especialidade consegue formar uma, proíbe a mista
    turnos = turno_de_cada(tecnicos)
    for os_ in soltas.itertuples():
        if os_.numero_os not in y or os_.executantes < 2:
            continue
        if not cabe_num_turno_so(os_, tecnicos):
            continue
        possiveis = [t for (n, t) in x if n == os_.numero_os]
        for a, b in combinations(possiveis, 2):
            if turnos[a] != turnos[b]:
                modelo += x[(os_.numero_os, a)] + x[(os_.numero_os, b)] <= 1

    # Resolve um nível de cada vez, travando o resultado dos anteriores
    prioridade = dict(zip(soltas["numero_os"], soltas["prioridade"]))
    niveis = [[n for n in y if prioridade[n] == 1], [n for n in y if prioridade[n] == 2], list(y)]
    for numeros in niveis:
        if not numeros:
            continue
        objetivo = pulp.lpSum(valor[n] * y[n] for n in numeros)
        modelo.setObjective(objetivo)
        modelo.solve(pulp.PULP_CBC_CMD(msg=False))
        if pulp.LpStatus[modelo.status] != "Optimal":
            raise RuntimeError(f"O otimizador não achou solução ótima: {pulp.LpStatus[modelo.status]}")
        # round em cada y (0 ou 1) tira o ruído do solver; o valor pode ter casas decimais,
        # porque os pesos de configuracao.py podem ser quebrados
        alcancado = sum(valor[n] * round(y[n].value()) for n in numeros)
        modelo += objetivo >= alcancado - 1e-6

    escolhidas = [{"numero_os": n, "id_tecnico": t} for (n, t), var in x.items() if var.value() > 0.5]
    alocadas = pd.DataFrame(fixas_alocadas + escolhidas, columns=["numero_os", "id_tecnico"])

    for os_ in soltas[~soltas["numero_os"].isin(alocadas["numero_os"])].itertuples():
        motivo = motivo_impossivel(os_, tecnicos)
        if motivo is None:
            so_mesmo_turno = os_.executantes > 1 and cabe_num_turno_so(os_, tecnicos)
            motivo = SEM_DUPLA_NO_TURNO if so_mesmo_turno else SEM_HORAS
        nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
    return alocadas, pd.DataFrame(nao_programadas, columns=["numero_os", "motivo"])


# ---------------------------------------------------------------------------
# Conferência das restrições
# ---------------------------------------------------------------------------

def verificar_restricoes(alocadas, candidatas, tecnicos, exigir_mesmo_turno=False):
    """Lista de violações encontradas. Vazia = programação válida.

    exigir_mesmo_turno: use na otimização, que não pode misturar turnos numa dupla quando
    um turno só dá conta. Na regra simples e nas OS prometidas a dupla mista é a última
    opção permitida (e gera aviso), por isso não é violação.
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

    if exigir_mesmo_turno:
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
               "horas_por_tecnico", "valor", "dia_fixo", "descricao"]
    return junta[colunas].sort_values("id_tecnico", kind="stable").reset_index(drop=True)


def resumo_por_tecnico(detalhe, tecnicos):
    """Horas programadas x capacidade de cada técnico."""
    carga = detalhe.groupby("id_tecnico").agg(os_programadas=("numero_os", "count"),
                                              horas_programadas=("horas_por_tecnico", "sum"))
    tabela = tecnicos.merge(carga, on="id_tecnico", how="left").fillna({"os_programadas": 0, "horas_programadas": 0})
    tabela["os_programadas"] = tabela["os_programadas"].astype(int)
    tabela["ocupacao"] = tabela["horas_programadas"] / tabela["capacidade_h"]
    return tabela


def distribuir_por_dia(detalhe, tecnicos, inicio_semana, jornada=JORNADA_DIA):
    """Encaixa as OS nos dias da semana.

    Primeiro as prometidas, no dia prometido; depois as outras, nos primeiros
    horários livres, começando pelas emergências (P1) e pelas P2. Uma OS pode continuar no dia seguinte. Uma dupla é encaixada
    nos mesmos dias e horas para os dois técnicos; se não houver horário comum,
    cada um faz a sua parte quando tiver folga (e avisos_de_data avisa).
    """
    grades = {t.id_tecnico: grade_vazia(t.capacidade_h, jornada) for t in tecnicos.itertuples()}
    nomes = dict(zip(tecnicos["id_tecnico"], tecnicos["nome"]))

    # Prioridade original: 1, 2 ou "o resto" (3). Os mesmos níveis da otimização
    detalhe = detalhe.copy()
    detalhe["nivel"] = detalhe["prioridade"].clip(upper=3) if "prioridade" in detalhe.columns else 3

    # Uma linha por OS, com a lista de técnicos; prometidas primeiro, por dia
    por_os = (detalhe.groupby("numero_os", sort=False)
              .agg(tecnicos=("id_tecnico", list), horas=("horas_por_tecnico", "first"),
                   dia_fixo=("dia_fixo", "first"), tag=("tag", "first"), descricao=("descricao", "first"),
                   nivel=("nivel", "first"))
              .reset_index())
    fixas = por_os[por_os["dia_fixo"].notna()].sort_values("dia_fixo", kind="stable")
    # Urgência primeiro. Dentro do mesmo nível, duplas antes das OS de uma pessoa: precisam
    # de horário comum, e as individuais preenchem os buracos que sobram em qualquer dia
    soltas = por_os[por_os["dia_fixo"].isna()].copy()
    soltas["dupla"] = soltas["tecnicos"].map(len) > 1
    soltas = soltas.sort_values(["nivel", "dupla"], ascending=[True, False], kind="stable")

    linhas = []
    for os_ in list(fixas.itertuples()) + list(soltas.itertuples()):
        dia_inicial = 0 if pd.isna(os_.dia_fixo) else int(os_.dia_fixo)
        pedacos_por_tecnico = {}
        if len(os_.tecnicos) > 1:
            juntos = encaixar_juntos(grades, os_.tecnicos, os_.horas, dia_inicial)
            if juntos is not None:
                pedacos_por_tecnico = {t: juntos for t in os_.tecnicos}
        for t in os_.tecnicos:
            if t not in pedacos_por_tecnico:
                pedacos_por_tecnico[t] = encaixar(grades[t], os_.horas, dia_inicial)
            if pedacos_por_tecnico[t] is None:
                raise ValueError(f"OS {os_.numero_os} não coube na semana do técnico {t}")

        prometida = pd.NaT if pd.isna(os_.dia_fixo) else inicio_semana + pd.Timedelta(days=int(os_.dia_fixo))
        for t, pedacos in pedacos_por_tecnico.items():
            for dia, horas in pedacos:
                linhas.append({
                    "id_tecnico": t, "nome": nomes[t],
                    "data": inicio_semana + pd.Timedelta(days=dia), "dia": NOMES_DIAS[dia],
                    "numero_os": os_.numero_os, "tag": os_.tag, "horas": round(horas, 2),
                    "data_prometida": prometida, "descricao": os_.descricao,
                })
    colunas = ["id_tecnico", "nome", "data", "dia", "numero_os", "tag", "horas", "data_prometida", "descricao"]
    tabela = pd.DataFrame(linhas, columns=colunas)
    return tabela.sort_values(["id_tecnico", "data"], kind="stable").reset_index(drop=True)


def avisos_de_data(por_dia, candidatas, tecnicos=None):
    """Avisos para o programador: data prometida que mudou (passada, domingo ou dia cheio),
    dupla que não conseguiu trabalhar nos mesmos dias e dupla de turnos diferentes.

    Uma linha por OS e assunto.
    """
    # Só das OS que entraram: dizer "colocada na segunda" de uma OS que ficou de fora confunde
    mudou = (candidatas["aviso_data"] != "") & candidatas["numero_os"].isin(por_dia["numero_os"])
    avisos = candidatas.loc[mudou, ["numero_os", "aviso_data"]]
    avisos = avisos.rename(columns={"aviso_data": "detalhe"}).to_dict("records")

    prometidas = por_dia[por_dia["data_prometida"].notna()]
    inicio = prometidas.groupby("numero_os").agg(comeca=("data", "min"), prometida=("data_prometida", "first"))
    for numero, linha in inicio.iterrows():
        if linha["comeca"] > linha["prometida"]:
            motivo = "feriado" if calendario.eh_feriado(linha["prometida"]) else "dia já cheio"
            avisos.append({"numero_os": numero, "detalhe": f"começa em {linha['comeca']:%d/%m}, depois do dia "
                                                           f"prometido ({linha['prometida']:%d/%m}): {motivo}"})
        elif linha["comeca"] < linha["prometida"]:
            avisos.append({"numero_os": numero, "detalhe": f"adiantada para {linha['comeca']:%d/%m} para terminar "
                                                           f"na semana (prometida {linha['prometida']:%d/%m})"})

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
            if len({turnos[t] for t in equipe}) > 1:
                quem = " e ".join(f"{t} no {turnos[t]}º turno" for t in equipe)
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
             "Abrir preventiva no sistema", "Fica para a próxima semana"]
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
