"""
Fase 3 do Mini-PCM: programador semanal.

Distribui as OS abertas entre os técnicos de duas formas e compara:
  - Versão 1, regra simples: ordena por prioridade, criticidade e idade e entrega
    cada OS ao técnico da especialidade com mais horas livres.
  - Versão 2, otimização (pulp): escolhe o conjunto de OS de maior valor total
    que cabe nas horas de cada técnico.

Restrições das duas versões:
  - a OS só vai para técnico da mesma especialidade;
  - nenhum técnico passa da sua capacidade programável;
  - OS "Aguardando peça" não entram;
  - cada OS vai para um técnico só (decisão: OS grande não é dividida).
"""

import pandas as pd
import pulp

STATUS_PROGRAMAVEIS = ["Aberta", "Programada", "Em execução"]

# Valor da OS = peso da prioridade x peso da criticidade do equipamento
PESO_PRIORIDADE = {1: 8, 2: 4, 3: 2, 4: 1}
PESO_CRITICIDADE = {"A": 3, "B": 2, "C": 1}

# Só 80% das horas são programadas; 20% ficam de reserva para emergências
FRACAO_PROGRAMAVEL = 0.8

# Jornada de 44 h: 8 h de segunda a sexta e 4 h no sábado
JORNADA_DIA = [8, 8, 8, 8, 8, 4]
NOMES_DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]

FOLGA = 1e-9  # tolerância para comparar horas com casas decimais


# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------

def montar_candidatas(os_, novas, equipamentos, momento):
    """OS que podem ser programadas: abertas (sem 'Aguardando peça') + preventivas novas."""
    colunas = ["numero_os", "tag", "tipo", "prioridade", "especialidade", "descricao",
               "status", "data_abertura", "horas_estimadas"]

    abertas = os_[os_["status"].isin(STATUS_PROGRAMAVEIS)].copy()
    abertas["numero_os"] = abertas["numero_os"].astype(str)

    # As preventivas da Fase 2 ainda não têm número: ganham um provisório
    novas = novas.copy()
    novas["numero_os"] = [f"NOVA-{i}" for i in range(1, len(novas) + 1)]
    novas["status"] = "Nova"
    novas["data_abertura"] = momento

    candidatas = pd.concat([abertas[colunas], novas[colunas]], ignore_index=True)
    candidatas = candidatas.merge(equipamentos[["tag", "criticidade"]], on="tag", how="left")
    candidatas["idade_dias"] = (momento - candidatas["data_abertura"]).dt.days
    candidatas["valor"] = (candidatas["prioridade"].map(PESO_PRIORIDADE)
                           * candidatas["criticidade"].map(PESO_CRITICIDADE))
    return candidatas


def capacidade_dos_tecnicos(tecnicos, fracao=FRACAO_PROGRAMAVEL):
    """Horas programáveis de cada técnico na semana."""
    tabela = tecnicos[["id_tecnico", "nome", "especialidade"]].copy()
    tabela["capacidade_h"] = tecnicos["horas_semana"] * fracao
    return tabela


def ordenar_por_regra(candidatas):
    """Prioridade (1 primeiro), criticidade (A primeiro) e idade (mais antiga primeiro)."""
    return candidatas.sort_values(["prioridade", "criticidade", "idade_dias", "numero_os"],
                                  ascending=[True, True, False, True])


def motivo_impossivel(os_, tecnicos):
    """Motivo para uma OS que nenhuma versão conseguiria programar (ou None)."""
    da_especialidade = tecnicos[tecnicos["especialidade"] == os_.especialidade]
    if da_especialidade.empty:
        return "nenhum técnico da especialidade"
    if os_.horas_estimadas > da_especialidade["capacidade_h"].max() + FOLGA:
        return "maior que a semana de um técnico: dividir em etapas"
    return None


# ---------------------------------------------------------------------------
# Versão 1: regra simples
# ---------------------------------------------------------------------------

def programar_por_regra(candidatas, tecnicos):
    """Percorre as OS na ordem da regra e dá cada uma ao técnico mais livre.

    Devolve (alocadas, nao_programadas).
    """
    livres = dict(zip(tecnicos["id_tecnico"], tecnicos["capacidade_h"]))
    alocadas, nao_programadas = [], []

    for os_ in ordenar_por_regra(candidatas).itertuples():
        motivo = motivo_impossivel(os_, tecnicos)
        if motivo:
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
            continue

        # Técnico da especialidade com mais horas livres
        melhor, maior_livre = None, -1.0
        for tecnico in tecnicos.loc[tecnicos["especialidade"] == os_.especialidade, "id_tecnico"]:
            if livres[tecnico] > maior_livre:
                melhor, maior_livre = tecnico, livres[tecnico]

        if maior_livre + FOLGA >= os_.horas_estimadas:
            alocadas.append({"numero_os": os_.numero_os, "id_tecnico": melhor})
            livres[melhor] -= os_.horas_estimadas
        else:
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": "sem horas livres na especialidade"})

    return (pd.DataFrame(alocadas, columns=["numero_os", "id_tecnico"]),
            pd.DataFrame(nao_programadas, columns=["numero_os", "motivo"]))


# ---------------------------------------------------------------------------
# Versão 2: otimização com pulp
# ---------------------------------------------------------------------------

def programar_otimizado(candidatas, tecnicos):
    """Maximiza o valor total das OS programadas, respeitando as horas de cada técnico.

    Variável x[i, j] = 1 se a OS i vai para o técnico j, 0 se não.
    Devolve (alocadas, nao_programadas).
    """
    modelo = pulp.LpProblem("programacao_semanal", pulp.LpMaximize)

    # Só cria a variável quando a combinação é permitida (mesma especialidade e cabe na semana)
    x = {}
    for i, os_ in enumerate(candidatas.itertuples()):
        for j, tecnico in enumerate(tecnicos.itertuples()):
            if (tecnico.especialidade == os_.especialidade
                    and os_.horas_estimadas <= tecnico.capacidade_h + FOLGA):
                x[(os_.numero_os, tecnico.id_tecnico)] = pulp.LpVariable(f"x_{i}_{j}", cat="Binary")

    valor = dict(zip(candidatas["numero_os"], candidatas["valor"]))
    horas = dict(zip(candidatas["numero_os"], candidatas["horas_estimadas"]))

    # Objetivo: somar o valor das OS escolhidas
    modelo += pulp.lpSum(valor[n] * var for (n, _), var in x.items())

    # Cada OS vai para no máximo um técnico
    for numero in candidatas["numero_os"]:
        opcoes = [var for (n, _), var in x.items() if n == numero]
        if opcoes:
            modelo += pulp.lpSum(opcoes) <= 1

    # Nenhum técnico passa da sua capacidade
    for tecnico in tecnicos.itertuples():
        do_tecnico = [horas[n] * var for (n, t), var in x.items() if t == tecnico.id_tecnico]
        if do_tecnico:
            modelo += pulp.lpSum(do_tecnico) <= tecnico.capacidade_h

    modelo.solve(pulp.PULP_CBC_CMD(msg=False))
    if pulp.LpStatus[modelo.status] != "Optimal":
        raise RuntimeError(f"O otimizador não achou solução ótima: {pulp.LpStatus[modelo.status]}")

    alocadas = [{"numero_os": n, "id_tecnico": t} for (n, t), var in x.items() if var.value() > 0.5]
    alocadas = pd.DataFrame(alocadas, columns=["numero_os", "id_tecnico"])

    nao_programadas = []
    for os_ in candidatas[~candidatas["numero_os"].isin(alocadas["numero_os"])].itertuples():
        motivo = motivo_impossivel(os_, tecnicos) or "sem horas livres na especialidade"
        nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
    return alocadas, pd.DataFrame(nao_programadas, columns=["numero_os", "motivo"])


# ---------------------------------------------------------------------------
# Conferência das restrições
# ---------------------------------------------------------------------------

def verificar_restricoes(alocadas, candidatas, tecnicos):
    """Lista de violações encontradas. Vazia = programação válida."""
    problemas = []
    junta = (alocadas.merge(candidatas, on="numero_os", how="left")
                     .merge(tecnicos, on="id_tecnico", how="left", suffixes=("_os", "_tec")))

    for linha in junta[junta["especialidade_os"] != junta["especialidade_tec"]].itertuples():
        problemas.append(f"OS {linha.numero_os}: especialidade {linha.especialidade_os} "
                         f"dada a técnico de {linha.especialidade_tec}")

    for numero in junta.loc[junta["status"] == "Aguardando peça", "numero_os"]:
        problemas.append(f"OS {numero}: está aguardando peça")

    for numero in alocadas.loc[alocadas["numero_os"].duplicated(), "numero_os"]:
        problemas.append(f"OS {numero}: programada para mais de um técnico")

    carga = junta.groupby("id_tecnico").agg(horas=("horas_estimadas", "sum"), capacidade=("capacidade_h", "first"))
    for tecnico, linha in carga[carga["horas"] > carga["capacidade"] + FOLGA].iterrows():
        problemas.append(f"Técnico {tecnico}: {linha['horas']:g} h programadas para {linha['capacidade']:g} h")
    return problemas


# ---------------------------------------------------------------------------
# Saídas: por técnico, por dia e comparação
# ---------------------------------------------------------------------------

def detalhar(alocadas, candidatas, tecnicos):
    """Alocação com os dados da OS e do técnico, na ordem da regra dentro de cada técnico."""
    junta = (ordenar_por_regra(candidatas).merge(alocadas, on="numero_os")
             .merge(tecnicos[["id_tecnico", "nome"]], on="id_tecnico"))
    colunas = ["id_tecnico", "nome", "numero_os", "tag", "tipo", "prioridade", "criticidade",
               "especialidade", "idade_dias", "horas_estimadas", "valor", "descricao"]
    return junta[colunas].sort_values("id_tecnico", kind="stable").reset_index(drop=True)


def resumo_por_tecnico(detalhe, tecnicos):
    """Horas programadas x capacidade de cada técnico."""
    carga = detalhe.groupby("id_tecnico").agg(os_programadas=("numero_os", "count"),
                                              horas_programadas=("horas_estimadas", "sum"))
    tabela = tecnicos.merge(carga, on="id_tecnico", how="left").fillna({"os_programadas": 0, "horas_programadas": 0})
    tabela["os_programadas"] = tabela["os_programadas"].astype(int)
    tabela["ocupacao"] = tabela["horas_programadas"] / tabela["capacidade_h"]
    return tabela


def distribuir_por_dia(detalhe, tecnicos, inicio_semana):
    """Encaixa as OS de cada técnico nos dias da semana, em ordem; uma OS pode continuar no dia seguinte."""
    linhas = []
    total_jornada = sum(JORNADA_DIA)
    for tecnico in tecnicos.itertuples():
        horas_do_dia = [h / total_jornada * tecnico.capacidade_h for h in JORNADA_DIA]
        dia, livre = 0, horas_do_dia[0]
        for os_ in detalhe[detalhe["id_tecnico"] == tecnico.id_tecnico].itertuples():
            restante = os_.horas_estimadas
            while restante > FOLGA:
                if livre <= FOLGA:  # dia cheio: passa para o próximo
                    dia += 1
                    livre = horas_do_dia[dia]
                usar = min(restante, livre)
                linhas.append({
                    "id_tecnico": tecnico.id_tecnico, "nome": tecnico.nome,
                    "data": inicio_semana + pd.Timedelta(days=dia), "dia": NOMES_DIAS[dia],
                    "numero_os": os_.numero_os, "tag": os_.tag, "horas": round(usar, 2),
                    "descricao": os_.descricao,
                })
                restante -= usar
                livre -= usar
    return pd.DataFrame(linhas)


def comparar_versoes(candidatas, resultados):
    """Tabela com os números de cada versão lado a lado.

    resultados: {"Regra simples": (alocadas, nao_programadas), "Otimização": (...)}
    """
    urgentes = candidatas["prioridade"] <= 2
    linhas = {
        "OS candidatas": [], "OS programadas": [], "Horas programadas": [],
        "Valor programado": [], "% do valor possível": [],
        "OS prioridade 1 e 2 programadas": [], "OS não programadas": [],
    }
    for alocadas, nao in resultados.values():
        escolhidas = candidatas[candidatas["numero_os"].isin(alocadas["numero_os"])]
        linhas["OS candidatas"].append(len(candidatas))
        linhas["OS programadas"].append(len(escolhidas))
        linhas["Horas programadas"].append(escolhidas["horas_estimadas"].sum())
        linhas["Valor programado"].append(escolhidas["valor"].sum())
        linhas["% do valor possível"].append(escolhidas["valor"].sum() / candidatas["valor"].sum())
        linhas["OS prioridade 1 e 2 programadas"].append(
            f"{(escolhidas['prioridade'] <= 2).sum()} de {urgentes.sum()}")
        linhas["OS não programadas"].append(len(nao))

    tabela = pd.DataFrame(linhas, index=list(resultados)).T.reset_index()
    return tabela.rename(columns={"index": "Indicador"})
