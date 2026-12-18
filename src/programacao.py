"""
Fase 3 do Mini-PCM: programador semanal.

Objetivo: entregar ao programador de PCM a semana já montada, para ele só revisar
e decidir o que ficou de fora, em vez de encaixar OS por OS à mão.

Ordem do trabalho:
  1. OS já prometidas (status "Programada") entram primeiro, no dia prometido.
     São iguais nas duas versões: o programador já combinou essas datas.
  2. O resto das horas é preenchido de duas formas, para comparar:
     - Versão 1, regra simples: ordena por prioridade, criticidade e idade e entrega
       cada OS ao técnico da especialidade com mais horas livres.
     - Versão 2, otimização (pulp): escolhe o conjunto de OS de maior valor total
       que cabe nas horas livres de cada técnico.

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
SABADO = 5

FOLGA = 1e-9  # tolerância para comparar horas com casas decimais

SEM_HORAS = "sem horas livres na especialidade"


# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------

def dia_prometido(candidatas, inicio_semana):
    """Dia (0 = segunda ... 5 = sábado) em que cada OS 'Programada' foi prometida, e um aviso.

    - data já passou: vai para segunda, com aviso;
    - data no domingo (a planta não trabalha): vai para sábado, com aviso;
    - OS sem data prometida nesta semana: dia vazio (a ferramenta escolhe).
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


def montar_candidatas(os_, novas, equipamentos, momento):
    """OS que podem ser programadas: abertas (sem 'Aguardando peça') + preventivas novas."""
    colunas = ["numero_os", "tag", "tipo", "prioridade", "especialidade", "descricao",
               "status", "data_abertura", "data_programada", "horas_estimadas"]

    abertas = os_[os_["status"].isin(STATUS_PROGRAMAVEIS)].copy()
    abertas["numero_os"] = abertas["numero_os"].astype(str)

    # As preventivas da Fase 2 ainda não têm número: ganham um provisório.
    # A data delas é só sugestão (não foi prometida), então a ferramenta pode mudar.
    novas = novas.copy()
    novas["numero_os"] = [f"NOVA-{i}" for i in range(1, len(novas) + 1)]
    novas["status"] = "Nova"
    novas["data_abertura"] = momento

    candidatas = pd.concat([abertas[colunas], novas[colunas]], ignore_index=True)
    candidatas = candidatas.merge(equipamentos[["tag", "criticidade"]], on="tag", how="left")
    candidatas["idade_dias"] = (momento - candidatas["data_abertura"]).dt.days
    candidatas["valor"] = (candidatas["prioridade"].map(PESO_PRIORIDADE)
                           * candidatas["criticidade"].map(PESO_CRITICIDADE))
    candidatas["dia_fixo"], candidatas["aviso_data"] = dia_prometido(candidatas, momento)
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
# Grade de horas por dia de cada técnico
# ---------------------------------------------------------------------------

def grade_vazia(capacidade_h):
    """Horas livres de cada dia (seg a sáb), proporcionais à jornada."""
    total = sum(JORNADA_DIA)
    return [h / total * capacidade_h for h in JORNADA_DIA]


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


def ordenar_fixas(candidatas):
    """OS prometidas na ordem em que são encaixadas: dia prometido, depois a regra."""
    fixas = candidatas[candidatas["dia_fixo"].notna()]
    return ordenar_por_regra(fixas).sort_values("dia_fixo", kind="stable")


# ---------------------------------------------------------------------------
# Passo comum: OS já prometidas
# ---------------------------------------------------------------------------

def alocar_fixas(candidatas, tecnicos):
    """Encaixa as OS prometidas no dia prometido, com o técnico da especialidade
    que tem mais horas livres no próprio dia (desempate: mais horas daquele dia em diante).

    Devolve (alocadas, nao_programadas, horas livres que sobram para cada técnico).
    """
    grades = {t.id_tecnico: grade_vazia(t.capacidade_h) for t in tecnicos.itertuples()}
    alocadas, nao_programadas = [], []

    for os_ in ordenar_fixas(candidatas).itertuples():
        motivo = motivo_impossivel(os_, tecnicos)
        if motivo:
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": motivo})
            continue
        dia = int(os_.dia_fixo)
        da_especialidade = tecnicos.loc[tecnicos["especialidade"] == os_.especialidade, "id_tecnico"]
        # max() devolve o primeiro em caso de empate
        melhor = max(da_especialidade, key=lambda t: (round(grades[t][dia], 6), sum(grades[t][dia:])))
        if encaixar(grades[melhor], os_.horas_estimadas, dia) is None:
            nao_programadas.append({"numero_os": os_.numero_os,
                                    "motivo": "sem horas para manter a data prometida"})
        else:
            alocadas.append({"numero_os": os_.numero_os, "id_tecnico": melhor})

    livres = {t: sum(grade) for t, grade in grades.items()}
    return alocadas, nao_programadas, livres


# ---------------------------------------------------------------------------
# Versão 1: regra simples
# ---------------------------------------------------------------------------

def programar_por_regra(candidatas, tecnicos):
    """Depois das prometidas, percorre as OS na ordem da regra e dá cada uma ao técnico mais livre.

    Devolve (alocadas, nao_programadas).
    """
    alocadas, nao_programadas, livres = alocar_fixas(candidatas, tecnicos)

    for os_ in ordenar_por_regra(candidatas[candidatas["dia_fixo"].isna()]).itertuples():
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
            nao_programadas.append({"numero_os": os_.numero_os, "motivo": SEM_HORAS})

    return (pd.DataFrame(alocadas, columns=["numero_os", "id_tecnico"]),
            pd.DataFrame(nao_programadas, columns=["numero_os", "motivo"]))


# ---------------------------------------------------------------------------
# Versão 2: otimização com pulp
# ---------------------------------------------------------------------------

def programar_otimizado(candidatas, tecnicos):
    """Depois das prometidas, maximiza o valor total das OS programadas,
    respeitando as horas que sobraram para cada técnico.

    Variável x[i, j] = 1 se a OS i vai para o técnico j, 0 se não.
    Devolve (alocadas, nao_programadas).
    """
    fixas_alocadas, nao_programadas, livres = alocar_fixas(candidatas, tecnicos)
    soltas = candidatas[candidatas["dia_fixo"].isna()]

    modelo = pulp.LpProblem("programacao_semanal", pulp.LpMaximize)

    # Só cria a variável quando a combinação é permitida (mesma especialidade e cabe no que sobrou)
    x = {}
    for i, os_ in enumerate(soltas.itertuples()):
        for j, tecnico in enumerate(tecnicos.itertuples()):
            if (tecnico.especialidade == os_.especialidade
                    and os_.horas_estimadas <= livres[tecnico.id_tecnico] + FOLGA):
                x[(os_.numero_os, tecnico.id_tecnico)] = pulp.LpVariable(f"x_{i}_{j}", cat="Binary")

    valor = dict(zip(soltas["numero_os"], soltas["valor"]))
    horas = dict(zip(soltas["numero_os"], soltas["horas_estimadas"]))

    # Objetivo: somar o valor das OS escolhidas
    modelo += pulp.lpSum(valor[n] * var for (n, _), var in x.items())

    # Cada OS vai para no máximo um técnico
    for numero in soltas["numero_os"]:
        opcoes = [var for (n, _), var in x.items() if n == numero]
        if opcoes:
            modelo += pulp.lpSum(opcoes) <= 1

    # Nenhum técnico passa das horas que sobraram depois das prometidas
    for tecnico in tecnicos.itertuples():
        do_tecnico = [horas[n] * var for (n, t), var in x.items() if t == tecnico.id_tecnico]
        if do_tecnico:
            modelo += pulp.lpSum(do_tecnico) <= livres[tecnico.id_tecnico]

    if x:
        modelo.solve(pulp.PULP_CBC_CMD(msg=False))
        if pulp.LpStatus[modelo.status] != "Optimal":
            raise RuntimeError(f"O otimizador não achou solução ótima: {pulp.LpStatus[modelo.status]}")

    escolhidas = [{"numero_os": n, "id_tecnico": t} for (n, t), var in x.items() if var.value() > 0.5]
    alocadas = pd.DataFrame(fixas_alocadas + escolhidas, columns=["numero_os", "id_tecnico"])

    for os_ in soltas[~soltas["numero_os"].isin(alocadas["numero_os"])].itertuples():
        motivo = motivo_impossivel(os_, tecnicos) or SEM_HORAS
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
# Saídas: por técnico, por dia, avisos e comparação
# ---------------------------------------------------------------------------

def detalhar(alocadas, candidatas, tecnicos):
    """Alocação com os dados da OS e do técnico, na ordem da regra dentro de cada técnico."""
    junta = (ordenar_por_regra(candidatas).merge(alocadas, on="numero_os")
             .merge(tecnicos[["id_tecnico", "nome"]], on="id_tecnico"))
    colunas = ["id_tecnico", "nome", "numero_os", "tag", "tipo", "prioridade", "criticidade",
               "especialidade", "idade_dias", "horas_estimadas", "valor", "dia_fixo", "descricao"]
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
    """Encaixa as OS de cada técnico nos dias da semana.

    Primeiro as prometidas, no dia prometido; depois as outras, nos primeiros
    horários livres. Uma OS pode continuar no dia seguinte.
    """
    linhas = []
    for tecnico in tecnicos.itertuples():
        livre = grade_vazia(tecnico.capacidade_h)
        do_tecnico = detalhe[detalhe["id_tecnico"] == tecnico.id_tecnico]
        fixas = do_tecnico[do_tecnico["dia_fixo"].notna()].sort_values("dia_fixo", kind="stable")
        soltas = do_tecnico[do_tecnico["dia_fixo"].isna()]

        for os_ in list(fixas.itertuples()) + list(soltas.itertuples()):
            dia_inicial = 0 if pd.isna(os_.dia_fixo) else int(os_.dia_fixo)
            pedacos = encaixar(livre, os_.horas_estimadas, dia_inicial)
            if pedacos is None:
                raise ValueError(f"OS {os_.numero_os} não coube na semana do técnico {tecnico.id_tecnico}")
            prometida = pd.NaT if pd.isna(os_.dia_fixo) else inicio_semana + pd.Timedelta(days=int(os_.dia_fixo))
            for dia, horas in pedacos:
                linhas.append({
                    "id_tecnico": tecnico.id_tecnico, "nome": tecnico.nome,
                    "data": inicio_semana + pd.Timedelta(days=dia), "dia": NOMES_DIAS[dia],
                    "numero_os": os_.numero_os, "tag": os_.tag, "horas": round(horas, 2),
                    "data_prometida": prometida, "descricao": os_.descricao,
                })
    colunas = ["id_tecnico", "nome", "data", "dia", "numero_os", "tag", "horas", "data_prometida", "descricao"]
    tabela = pd.DataFrame(linhas, columns=colunas)
    return tabela.sort_values(["id_tecnico", "data"], kind="stable").reset_index(drop=True)


def avisos_de_data(por_dia, candidatas):
    """OS prometidas cuja data mudou: data passada, domingo, ou dia cheio na semana."""
    avisos = candidatas.loc[candidatas["aviso_data"] != "", ["numero_os", "aviso_data"]]
    avisos = avisos.rename(columns={"aviso_data": "detalhe"}).to_dict("records")

    prometidas = por_dia[por_dia["data_prometida"].notna()]
    inicio = prometidas.groupby("numero_os").agg(comeca=("data", "min"), prometida=("data_prometida", "first"))
    for numero, linha in inicio.iterrows():
        if linha["comeca"] > linha["prometida"]:
            avisos.append({"numero_os": numero, "detalhe": f"começa em {linha['comeca']:%d/%m}, depois do dia "
                                                           f"prometido ({linha['prometida']:%d/%m}): dia já cheio"})
        elif linha["comeca"] < linha["prometida"]:
            avisos.append({"numero_os": numero, "detalhe": f"adiantada para {linha['comeca']:%d/%m} para terminar "
                                                           f"na semana (prometida {linha['prometida']:%d/%m})"})
    # Uma linha por OS, juntando os avisos
    tabela = pd.DataFrame(avisos, columns=["numero_os", "detalhe"])
    return tabela.groupby("numero_os", sort=False)["detalhe"].agg("; ".join).reset_index()


def para_decidir(candidatas, nao_programadas, avisos):
    """Tudo o que a ferramenta não resolve sozinha: a agenda de decisões do programador."""
    assunto_por_motivo = {
        "maior que a semana de um técnico: dividir em etapas": "Dividir em etapas",
        "nenhum técnico da especialidade": "Sem técnico da especialidade",
        "sem horas para manter a data prometida": "Data prometida não cabe",
        SEM_HORAS: "Fica para a próxima semana",
    }
    fora = nao_programadas.rename(columns={"motivo": "detalhe"})
    fora["assunto"] = fora["detalhe"].map(assunto_por_motivo)
    datas = avisos.assign(assunto="Data prometida ajustada")
    novas = candidatas.loc[candidatas["status"] == "Nova", ["numero_os"]].assign(
        assunto="Abrir preventiva no sistema", detalhe="preventiva nova da semana (CSV de OS a abrir)")

    # Urgentes (prioridade 1 e 2) que ficaram de fora vêm em destaque
    tabela = pd.concat([fora, datas, novas], ignore_index=True).merge(candidatas, on="numero_os")
    tabela.loc[(tabela["assunto"] == "Fica para a próxima semana") & (tabela["prioridade"] <= 2),
               "assunto"] = "Urgente fora da semana"

    ordem = ["Urgente fora da semana", "Data prometida não cabe", "Sem técnico da especialidade",
             "Dividir em etapas", "Data prometida ajustada", "Abrir preventiva no sistema",
             "Fica para a próxima semana"]
    tabela["ordem"] = tabela["assunto"].map(ordem.index)
    tabela = tabela.sort_values(["ordem", "prioridade", "numero_os"])
    colunas = ["assunto", "numero_os", "tag", "tipo", "prioridade", "criticidade", "especialidade",
               "horas_estimadas", "detalhe"]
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
