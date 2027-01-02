"""
Ressalvas: dados que mudam um indicador sem que ninguém perceba.

A OS concluída também precisa de conferência, porque é ela que alimenta os indicadores.
Aqui cada campo é comparado com os outros da mesma OS: vazio, zero ou contraditório.

Nada é corrigido e nenhuma OS é apagada. O problema é marcado, vai para a aba Corrigir dados
e aparece no Resumo com a quantidade, para o programador saber em que número confiar.

Só pega os casos listados aqui. Os que mexem na programação e nas preventivas (PARA_DECIDIR)
também vão, OS a OS, para a aba "Decidir".

Para acrescentar uma conferência: uma linha em RESSALVAS e a condição em 'condicoes'.
"""

import re

import pandas as pd

from src import calendario, indicadores, preventivas
from src import configuracao as cfg

UM_DIA = pd.Timedelta(days=1)
UMA_HORA = pd.Timedelta(hours=1)

# Uma OS em aberto até este número de dias mais antiga que o começo da exportação ainda conta como corte
FOLGA_DO_CORTE = 30

# coluna de marcação: (problema na aba Corrigir dados, o que corrigir, efeito mostrado no Resumo,
#                      data que diz em que semana o problema pesa)
RESSALVAS = {
    "sem_data_abertura": ("OS sem data de abertura", "preencher data de abertura",
                          "falha sem data de abertura não entra nos indicadores", "data_abertura"),
    "parada_contraditoria": ("Tempo parado sem parada = S", "conferir parada e tempo parado",
                             "não contam como falha", "data_abertura"),
    "parada_vazia": ("Corretiva sem informação de parada", "preencher parada com S ou N",
                     "contam como 'não parou'", "data_abertura"),
    "parada_longa_demais": ("Tempo parado passa do fim da OS", "conferir tempo parado",
                            "podem aumentar o MTTR e baixar a disponibilidade", "data_abertura"),
    "fim_antes_da_abertura": ("OS concluída antes de ser aberta", "conferir abertura e fim",
                              "podem mudar o vencimento da preventiva", "data_fim"),
    "horas_sem_estimativa": ("OS concluída sem horas estimadas", "preencher horas estimadas",
                             "não dá para saber se as horas reais são absurdas (% preventiva)", "data_fim"),
    "sem_data_programada": ("Preventiva sem data programada", "preencher data programada",
                            "ficam fora da aderência e do cumprimento", "data_abertura"),
    "aberta_com_data_fim": ("OS em aberto com data de fim", "conferir status e data de fim",
                            "continuam no backlog e não contam como concluídas", "data_fim"),
    "plano_desconhecido": ("Preventiva sem plano reconhecido", "conferir o código do plano",
                           "o plano pode aparecer como vencido sem estar", "data_abertura"),
    "sem_prioridade": ("OS sem prioridade", "preencher prioridade",
                       "contam no cumprimento como se não fossem emergência", "data_programada"),
    "cancelada_com_servico": ("OS cancelada com serviço feito", "conferir status, data de fim e horas",
                              "ficam fora de todos os indicadores, e a preventiva pode ser aberta de novo", "data_fim"),
    "tipo_contradiz_plano": ("Tipo que contradiz o código do plano", "conferir tipo e código do plano",
                             "não contam como preventiva, e o plano pode aparecer como vencido sem estar", "data_fim"),
    "programada_antes_da_abertura": ("Data programada antes da abertura", "conferir data programada e abertura",
                                     "mudam a aderência, o cumprimento e o dia na programação", "data_abertura"),
    "programada_longe_demais": ("Data programada longe demais", "conferir o ano da data programada",
                                "ficam fora da programação, da aderência e do cumprimento", "data_abertura"),
    "abertura_antiga": ("Data de abertura antiga demais", "conferir o ano da data de abertura",
                        "muda o backlog e estica o período do histórico: MTBF de TODOS os equipamentos errado",
                        "data_fim"),
    "falha_sem_hora": ("Falha com data de abertura sem hora", "exportar as datas com hora",
                       "a parada conta desde a meia-noite, com a planta fechada: o MTTR tende a ficar menor que o "
                       "real e a disponibilidade, maior; falhas do mesmo dia viram uma só", "data_abertura"),
}

# Numa planta 24 h, a data sem hora tem outro efeito: não há noite fechada para esconder a parada
EFEITO_SEM_HORA_24H = ("falhas do mesmo dia no mesmo equipamento viram uma só: o número de falhas fica menor e o MTBF, "
                       "maior que o real; o MTTR e a disponibilidade também tendem a ficar maiores")

# Problemas que mexem na lista que o programador vai usar -> assunto na aba "Decidir"
PARA_DECIDIR = {
    "cancelada_com_servico": "Conferir OS cancelada com serviço",
    "tipo_contradiz_plano": "Conferir tipo da OS",
    "programada_antes_da_abertura": "Conferir data programada",
    "programada_longe_demais": "Conferir data programada",
    "abertura_antiga": "Conferir data de abertura",
}

# Uma OS antiga com estes problemas ainda faz um plano parecer vencido hoje: contam desde a
# maior periodicidade dos planos, e não só nas 12 semanas
PESAM_NAS_PREVENTIVAS = {"cancelada_com_servico", "tipo_contradiz_plano", "plano_desconhecido", "fim_antes_da_abertura"}

# Estes mudam os números do histórico inteiro: contam sempre
PESAM_NO_HISTORICO = {"abertura_antiga", "falha_sem_hora"}

# O que pode ser rotina normal: gera aviso, mas não conta nos 5% que param a rotina.
# A emergência é registrada depois do serviço, e o sistema pode gravar a data do cancelamento no fim
AVISAM_SEM_PARAR = {"programada_antes_da_abertura"}


def so_letras_e_numeros(codigo):
    return re.sub(r"[\W_]", "", str(codigo).upper())


def plano_escrito(codigo):
    """True se há um código de plano de verdade no campo ('000000', '-' e 'N/A' valem como vazio)."""
    if pd.isna(codigo):
        return False
    if isinstance(codigo, float) and codigo.is_integer():
        codigo = int(codigo)
    limpo = so_letras_e_numeros(codigo)
    return limpo.strip("0") != "" and limpo not in map(so_letras_e_numeros, cfg.CODIGOS_SEM_PLANO)


def fim_do_dia_sem_hora(datas):
    """Data sem hora (00:00) vale até o fim daquele dia: '08/12' pode ser 08/12 às 18h."""
    return datas.where(datas != datas.dt.normalize(), datas + UM_DIA)


def falhas_sem_hora(tabela):
    """True nas falhas cuja abertura parece ter vindo sem hora (00:00).

    Planta que fecha à noite: ninguém registra uma falha à meia-noite, então 00:00 já basta.
    Planta 24 h: uma falha à meia-noite é possível. Só é marcada se as outras datas preenchidas da OS
    também estão em 00:00, ou se o mesmo equipamento tem outra falha às 00:00 do mesmo dia (é o caso
    em que as duas viram uma só).
    """
    falha = indicadores.eh_falha(tabela)
    zero_hora = falha & (tabela["data_abertura"] == tabela["data_abertura"].dt.normalize())
    if not calendario.sempre_em_operacao():
        return zero_hora
    outras = tabela[["data_inicio", "data_fim"]]
    preenchidas = outras.notna().sum(axis=1)
    em_zero = (outras["data_inicio"] == outras["data_inicio"].dt.normalize()).astype(int) \
        + (outras["data_fim"] == outras["data_fim"].dt.normalize()).astype(int)
    so_dias = (preenchidas > 0) & (em_zero == preenchidas)
    juntas = tabela[zero_hora].duplicated(["tag", "data_abertura"], keep=False).reindex(tabela.index, fill_value=False)
    return zero_hora & (so_dias | juntas)


VALEM_NA_CANCELADA = {"cancelada_com_servico", *PARA_DECIDIR}


def condicoes(tabela, planos=None, exportacao=None, periodicidade_maxima=None):
    """{coluna de marcação: True nas OS com o problema}.

    OS cancelada não entra em nenhum indicador, por isso só é marcada em VALEM_NA_CANCELADA.
    """
    concluida = tabela["status"] == "Concluída"
    cancelada = tabela["status"] == "Cancelada"
    corretiva = tabela["tipo"] == "Corretiva"
    preventiva = tabela["tipo"] == "Preventiva"
    parou = tabela["parada_equipamento"] == "S"
    tem_tempo = tabela["tempo_parado_h"] > 0          # vazio e zero dão False
    abertura, programada = tabela["data_abertura"], tabela["data_programada"]
    data_fim = fim_do_dia_sem_hora(tabela["data_fim"])
    fim_antes = data_fim < abertura
    codigo_escrito = tabela["id_plano"].map(plano_escrito).astype(bool)
    plano_conhecido = tabela["id_plano"].isin(list(planos or []))

    # O equipamento não pode voltar depois de a OS ser concluída (ou, se está aberta,
    # depois da exportação). Uma hora de folga por causa de arredondamento.
    volta = tabela["data_abertura"] + pd.to_timedelta(tabela["tempo_parado_h"], unit="h")
    limite = data_fim.where(concluida)
    if exportacao is not None:
        limite = limite.fillna(pd.Timestamp(exportacao).normalize() + UM_DIA)

    marcas = {
        "sem_data_abertura": tabela["data_abertura"].isna(),
        "parada_contraditoria": corretiva & ~parou & tem_tempo,
        "parada_vazia": corretiva & tabela["parada_equipamento"].isna() & ~tem_tempo,
        "parada_longa_demais": corretiva & parou & tem_tempo & ~fim_antes & (volta > limite + UMA_HORA),
        "fim_antes_da_abertura": fim_antes,
        "horas_sem_estimativa": concluida & (tabela["horas_reais"] > 0) & ~(tabela["horas_estimadas"] > 0),
        # 'Aberta' ou 'Aguardando peça' sem data é normal: ainda não foi programada
        "sem_data_programada": preventiva & tabela["data_programada"].isna() & ~tabela["status"].isin(["Aberta", "Aguardando peça"]),
        "aberta_com_data_fim": ~concluida & tabela["data_fim"].notna(),
        "plano_desconhecido": preventiva & (planos is not None) & ~tabela["id_plano"].isin(list(planos or [])),
        "sem_prioridade": tabela["prioridade"].isna(),
        "cancelada_com_servico": cancelada & (tabela["data_fim"].notna() | (tabela["horas_reais"] > 0) | tem_tempo),
        # Preditiva pode ter um plano próprio, fora de plano_preventiva.csv: só conta se o código estiver lá
        "tipo_contradiz_plano": (planos is not None) & ~preventiva & codigo_escrito
                                & (plano_conhecido | (tabela["tipo"] != "Preditiva")),
        # Compara só o dia: programar para as 7h uma OS aberta às 8h é normal
        "programada_antes_da_abertura": programada.dt.normalize() < abertura.dt.normalize(),
        "programada_longe_demais": pd.Series(False, index=tabela.index),
        "abertura_antiga": pd.Series(False, index=tabela.index),
        "falha_sem_hora": falhas_sem_hora(tabela),
    }
    if exportacao is not None:
        dia = pd.Timestamp(exportacao).normalize()
        mais_longe = dia + pd.DateOffset(years=cfg.ANOS_PROGRAMADA_MAXIMO)
        if periodicidade_maxima is not None:   # um plano de 2 anos gera data distante e correta
            mais_longe = max(mais_longe, dia + pd.Timedelta(days=float(periodicidade_maxima)))
        marcas["programada_longe_demais"] = programada.dt.normalize() > mais_longe
        marcas["abertura_antiga"] = abertura.dt.normalize() < dia - pd.DateOffset(years=cfg.ANOS_ABERTURA_MAXIMO)
    return {coluna: (marca & (~cancelada | (coluna in VALEM_NA_CANCELADA))).astype(bool)
            for coluna, marca in marcas.items()}


def quando(tabela, data="data_abertura"):
    """A data que diz de quando é cada OS: a pedida ou, se faltar ou for impossível, outra data dela.

    Sem isso, a OS com o ano digitado errado cairia fora das 12 semanas e o aviso sumiria.
    """
    datas = {coluna: tabela[coluna] for coluna in ["data_abertura", "data_fim", "data_inicio", "data_programada"]}
    datas["data_abertura"] = datas["data_abertura"].mask(tabela["abertura_antiga"])
    datas["data_programada"] = datas["data_programada"].mask(
        tabela["programada_longe_demais"] | tabela["programada_antes_da_abertura"])
    resultado = datas[data]
    for outra in datas.values():
        resultado = resultado.fillna(outra)
    return resultado


def contradicoes(tratada):
    """Só as marcas que contam nos 5% da trava: contradição de verdade, e não o que pode ser rotina normal."""
    marcas = tratada[[coluna for coluna in PARA_DECIDIR if coluna not in AVISAM_SEM_PARAR]].copy()
    trabalhou = (tratada["horas_reais"] > 0) | (tratada["tempo_parado_h"] > 0)
    marcas["cancelada_com_servico"] &= trabalhou   # só com data de fim, avisa sem contar
    return marcas


def ainda_pesam(tratada, coluna, desde):
    """True nas OS com o problema que ainda mudam o que o programador vai usar hoje.

    São as em aberto, as de 'desde' em diante, as sem nenhuma data e as que mudam o histórico inteiro.
    """
    data = quando(tratada, RESSALVAS[coluna][3])
    em_aberto = ~tratada["status"].isin(["Concluída", "Cancelada"])
    return tratada[coluna] & ((coluna in PESAM_NO_HISTORICO) | em_aberto | data.isna() | (data >= desde))


def contar(tratada, inicio, fim):
    """{coluna de marcação: quantas OS na janela [inicio, fim)}.

    A semana vem da data que importa para aquele problema ou, se ela faltar, de outra data
    da OS. Sem nenhuma data, a OS conta sempre: não dá para dizer que ela é de outra semana.
    """
    quantidades = {}
    for coluna, (_, _, _, data) in RESSALVAS.items():
        datas = quando(tratada, data)[tratada[coluna]]
        quantidades[coluna] = int((datas.isna() | ((datas >= inicio) & (datas < fim))).sum())
    return quantidades


def textos(tratada, inicio, fim, inicio_periodo, desde=None):
    """Uma frase para cada problema encontrado na semana [inicio, fim), nas 12 semanas ou fora delas,
    se a OS ainda pesa no que o programador vai usar.

    desde: quanto tempo para trás uma OS ainda muda as preventivas (a maior periodicidade dos planos).
    """
    semana, periodo = contar(tratada, inicio, fim), contar(tratada, inicio_periodo, fim)
    frases = []
    for coluna, (problema, _, efeito, _) in RESSALVAS.items():
        if coluna == "falha_sem_hora" and calendario.sempre_em_operacao():
            efeito = EFEITO_SEM_HORA_24H
        limite = desde if desde is not None and coluna in PESAM_NAS_PREVENTIVAS else inicio_periodo
        total = int(ainda_pesam(tratada, coluna, min(limite, inicio_periodo)).sum())
        if total or periodo[coluna]:
            resto = f", {total} no total a conferir" if total > periodo[coluna] else ""
            frases.append(f"{problema}: {semana[coluna]} na semana, {periodo[coluna]} nas 12 semanas{resto} ({efeito}).")
    return frases


def sem_horas_no_backlog(tratada, momento):
    """(OS em aberto sem horas previstas, OS em aberto) no momento: as primeiras somam zero no backlog."""
    abertas = indicadores.os_abertas_em(tratada, momento)
    return int((~(abertas["horas_estimadas"] > 0)).sum()), len(abertas)


def fila_perto_do_corte(tratada, exportacao):
    """Texto de aviso se OS em aberto antigas podem ter ficado fora da exportação, ou None.

    O arquivo não diz o que falta nele. Há dois sinais: a exportação cobre menos de um ano, ou a OS em
    aberto mais antiga tem quase a idade da exportação (a fila parece cortada ali). Se há OS em aberto
    bem mais antigas que o começo do histórico, elas foram exportadas à parte, e não falta nada.
    Ignora 1% das mais antigas (pelo menos uma), para uma OS solta não esconder o corte.
    """
    inicio = preventivas.inicio_da_exportacao(tratada)
    if inicio is None:
        return None
    dia = pd.Timestamp(exportacao).normalize()
    em_aberto = ~tratada["status"].isin(["Concluída", "Cancelada"]) & ~tratada["abertura_antiga"]
    idades = (dia - tratada.loc[em_aberto, "data_abertura"].dropna()).dt.days
    if idades.empty:
        return None
    cobertos = (dia - inicio).days
    idade = idades.quantile(1 - preventivas.FRACAO_ANTIGA_IGNORADA, interpolation="lower")
    curta = cobertos < cfg.DIAS_MINIMOS_DO_BACKLOG or idade >= cfg.FILA_PERTO_DO_CORTE * cobertos
    if not curta or idade > cobertos + FOLGA_DO_CORTE:
        return None
    return (f"Pode ser menor que o real: a exportação começa perto de {inicio:%d/%m/%Y} ({cobertos} dias), e OS em aberto "
            "mais antigas podem ter ficado de fora. Exportar todas as OS em aberto, sem limite de data")


# Exportação sem nenhuma corretiva, para o Resumo e o terminal
SEM_CORRETIVAS = ("Nenhuma OS corretiva na exportação: os números das paradas por defeito e a parte das horas em preventiva ficam "
                  "sem dados, e a fila e o programado cumprido não contam as corretivas. Confira o filtro da exportação e rode de novo.")

# Exportação sem nenhuma preventiva concluída: faltam, só vieram canceladas ou só vieram em aberto
SEM_PREVENTIVAS = ("Nenhuma preventiva concluída na exportação: não dá para saber o que já foi feito nem o que venceu. As preventivas "
                   "sem OS ficam na planilha, para conferir, e fora do arquivo de OS a abrir. Confira o filtro da exportação e rode de novo.")


def observacoes(tratada, fim, semanas=12, exportacao=None):
    """{indicador: texto que aparece ao lado dele no Resumo}. Vazio se não há nada a dizer.

    exportacao: dia da exportação, para conferir se a fila de OS em aberto parece cortada.
    """
    notas = {}
    fotos = [fim - pd.Timedelta(weeks=k) for k in range(semanas)]   # os fins de semana da média de 12 semanas
    sem_horas, abertas = sem_horas_no_backlog(tratada, fim)
    fotos_com_problema = sum(sem_horas_no_backlog(tratada, foto)[0] > 0 for foto in fotos)
    if fotos_com_problema:
        notas["backlog_semanas"] = (f"Menor que o real: {sem_horas} das {abertas} OS em aberto sem horas previstas "
                                    f"(problema em {fotos_com_problema} das {semanas} semanas)")
    corte = fila_perto_do_corte(tratada, exportacao) if exportacao is not None else None
    if corte:
        notas["backlog_semanas"] = ". ".join(filter(None, [notas.get("backlog_semanas"), corte]))
    if contar(tratada, fotos[-1] - pd.Timedelta(weeks=1), fim)["falha_sem_hora"]:
        if calendario.sempre_em_operacao():
            # Das falhas que viram uma só, fica a duração da mais longa: menos falhas e menos horas paradas
            for indicador in ["mtbf_h", "mttr_h", "disponibilidade"]:
                notas[indicador] = "Tende a ser maior que o real: há falhas sem hora, e as do mesmo dia viram uma só"
        else:
            notas["mttr_h"] = "Tende a ser menor que o real: há falhas com data de abertura sem hora"
    return notas


def acrescentar(notas, aviso, indicadores_):
    return {**notas, **{indicador: ". ".join(filter(None, [aviso, notas.get(indicador)])) for indicador in indicadores_}}


def observacoes_sem_corretivas(notas):
    """As observações de uma exportação sem nenhuma corretiva: a fila e o cumprimento saem, mas incompletos."""
    return acrescentar(notas, "Não conta as corretivas, que não vieram na exportação", ["backlog_semanas", "cumprimento_programacao"])


def observacoes_sem_preventivas(notas, tratada):
    """O mesmo, sem nenhuma preventiva concluída. Se vieram preventivas em aberto, a fila está certa."""
    em_aberto = (tratada["tipo"] == "Preventiva") & tratada["status"].isin(preventivas.STATUS_ABERTOS)
    notas = acrescentar(notas, "Não conta as preventivas feitas, que não vieram na exportação", ["cumprimento_programacao"])
    return notas if em_aberto.any() else acrescentar(
        notas, "Não conta as preventivas, que não vieram na exportação", ["backlog_semanas"])


def detalhe_da_os(os_, coluna):
    """O que está errado na OS e o que fazer, para a aba 'Uma a uma'. os_: uma linha de itertuples()."""
    def data(valor):
        return "vazia" if pd.isna(valor) else f"{valor:%d/%m/%Y}"

    def horas(valor):
        return f"{valor:g} h".replace(".", ",")

    plano = f" Plano {os_.id_plano}: conferir antes de abrir a preventiva." if plano_escrito(os_.id_plano) else ""
    if coluna == "cancelada_com_servico":
        feito = [f"fim em {data(os_.data_fim)}"] if pd.notna(os_.data_fim) else []
        feito += [f"{horas(os_.horas_reais)} reais"] if os_.horas_reais > 0 else []
        feito += [f"{horas(os_.tempo_parado_h)} de parada"] if os_.tempo_parado_h > 0 else []
        duvida = "" if len(feito) > 1 or pd.isna(os_.data_fim) else " (pode ser só a data do cancelamento)"
        return f"cancelada, mas com {', '.join(feito)}{duvida}: se foi feita, corrigir o status.{plano}"
    if coluna == "tipo_contradiz_plano":
        return f"tipo {os_.tipo} com código de plano: corrigir o tipo ou tirar o código.{plano}"
    if coluna == "abertura_antiga":
        return f"aberta em {data(os_.data_abertura)}: conferir o ano"
    if coluna == "programada_longe_demais":
        return f"programada para {data(os_.data_programada)}: conferir o ano"
    return f"programada para {data(os_.data_programada)}, mas aberta em {data(os_.data_abertura)}"
