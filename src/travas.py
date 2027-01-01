"""
Travas de entrada (guardrails): param a rotina antes de um dado errado virar relatório.

Há dois tipos:
  - valor IMPOSSÍVEL (horas negativas, data no futuro, técnico sem horas): sempre para;
  - dado SUSPEITO (exportação velha, OS que sumiram, TAGs fora do cadastro, contradições): também para,
    mas o programador pode liberar com --mesmo-assim, depois de conferir.

Nada é corrigido aqui: a correção é no sistema de origem. Os limites ficam em src/configuracao.py.
"""

import pandas as pd

from src import configuracao as cfg
from src import ressalvas
from src.limpeza import chave_do_plano, parar

COLUNAS_SEM_NEGATIVO = ["horas_estimadas", "horas_reais", "tempo_parado_h", "custo_material", "executantes"]
DATAS_JA_OCORRIDAS = ["data_abertura", "data_inicio", "data_fim"]   # data_programada pode ser futura


def vazios(coluna):
    """True onde não há nada escrito (vazio ou só espaços)."""
    return coluna.isna() | (coluna.astype("string").str.strip() == "").fillna(True)


def problemas_de_codigo(tabela, coluna):
    """Código vazio ou repetido (id do técnico, id do plano)."""
    linhas = [f"linha {i + 2}: {coluna} vazio" for i in tabela.index[vazios(tabela[coluna])]]
    repetidos = tabela.loc[tabela[coluna].duplicated() & ~vazios(tabela[coluna]), coluna].unique()
    return linhas + [f"{coluna} repetido: {codigo}" for codigo in repetidos]


# ---------------------------------------------------------------------------
# Valores impossíveis: sempre param
# ---------------------------------------------------------------------------

def conferir_tecnicos(tecnicos):
    """Horas vazias viravam capacidade sem limite: um técnico recebeu 85 h numa semana."""
    if tecnicos.empty:
        parar("tecnicos.csv: o arquivo não tem nenhum técnico.", ["confira a exportação"])
    problemas = problemas_de_codigo(tecnicos, "id_tecnico")
    # between dá False para vazio, então o campo em branco também é pego
    ruins = tecnicos[~tecnicos["horas_semana"].between(0, cfg.HORAS_SEMANA_MAXIMA)]
    problemas += [f"{linha.id_tecnico}: horas_semana '{'' if pd.isna(linha.horas_semana) else linha.horas_semana}'"
                  for linha in ruins.itertuples()]
    if problemas:
        parar(f"tecnicos.csv: use horas de 0 (férias) a {cfg.HORAS_SEMANA_MAXIMA} e um código por técnico.", problemas)
    if tecnicos["horas_semana"].sum() == 0:
        parar("tecnicos.csv: nenhum técnico tem horas nesta semana.", ["preencha horas_semana"])


def conferir_plano(plano):
    if plano.empty:
        parar("plano_preventiva.csv: o arquivo não tem nenhum plano.", ["confira a exportação"])
    problemas = problemas_de_codigo(plano, "id_plano")
    # 'PP-1' e 'pp1' seriam o mesmo plano para as OS
    chaves = plano["id_plano"].map(chave_do_plano)
    iguais = chaves.duplicated() & ~plano["id_plano"].duplicated() & ~vazios(plano["id_plano"])
    problemas += [f"id_plano repetido com outra grafia: {codigo}" for codigo in plano.loc[iguais, "id_plano"]]
    for coluna in ["periodicidade_dias", "horas_estimadas"]:
        ruins = plano[~(plano[coluna] > 0)]   # pega vazio, zero e negativo
        problemas += [f"plano {linha['id_plano']}: {coluna} vazio, zero ou negativo" for _, linha in ruins.iterrows()]
    if problemas:
        parar("plano_preventiva.csv: corrija estes planos.", problemas)


def conferir_os_bruta(os_bruta):
    """Antes da limpeza: o arquivo tem OS, e todas têm número."""
    if os_bruta.empty:
        parar("ordens_servico.csv: o arquivo não tem nenhuma OS.", ["confira a exportação"])
    sem_numero = os_bruta.index[vazios(os_bruta["numero_os"])]
    if len(sem_numero):
        parar("ordens_servico.csv: OS sem número.", [f"linha {i + 2}" for i in sem_numero])


def conferir_valores_os(tratada, exportacao):
    """Depois da limpeza: nada negativo, nada no futuro e nenhuma OS em aberto gigante."""
    problemas = []
    for coluna in COLUNAS_SEM_NEGATIVO:
        if coluna in tratada.columns:
            ruins = tratada[tratada[coluna] < 0]
            problemas += [f"OS {n}: {coluna} negativo ({v:g})" for n, v in zip(ruins["numero_os"], ruins[coluna])]

    if "executantes" in tratada.columns:   # 1,5 técnico viraria 1 sem aviso
        ruins = tratada[tratada["executantes"] % 1 > 0]
        problemas += [f"OS {n}: executantes {v:g} (use um número inteiro)"
                      for n, v in zip(ruins["numero_os"], ruins["executantes"])]

    # Vale o dia inteiro da exportação: a OS pode ter sido aberta minutos antes
    amanha = pd.Timestamp(exportacao).normalize() + pd.Timedelta(days=1)
    for coluna in DATAS_JA_OCORRIDAS:
        ruins = tratada[tratada[coluna] >= amanha]
        problemas += [f"OS {n}: {coluna} {v:%d/%m/%Y} é depois da exportação"
                      for n, v in zip(ruins["numero_os"], ruins[coluna])]

    em_aberto = ~tratada["status"].isin(["Concluída", "Cancelada"])
    ruins = tratada[em_aberto & (tratada["horas_estimadas"] > cfg.HORAS_OS_MAXIMA)]
    problemas += [f"OS {n}: {h:g} h estimadas (máximo {cfg.HORAS_OS_MAXIMA})"
                  for n, h in zip(ruins["numero_os"], ruins["horas_estimadas"])]
    if problemas:
        parar(f"ordens_servico.csv: valores impossíveis para uma exportação de "
              f"{pd.Timestamp(exportacao):%d/%m/%Y}.", problemas)


# ---------------------------------------------------------------------------
# Dados suspeitos: param, mas o programador pode liberar
# ---------------------------------------------------------------------------

def suspeita_de_exportacao_velha(tratada, exportacao):
    """Lista com o problema, ou vazia. Dados velhos mandavam abrir preventiva que já tinha OS."""
    ultima = tratada["data_abertura"].max()
    limite = pd.Timestamp(exportacao).normalize() - pd.Timedelta(days=cfg.DIAS_SEM_OS_NOVA)
    if ultima >= limite:
        return []
    quando = "sem nenhuma data de abertura" if pd.isna(ultima) else f"a OS mais nova é de {ultima:%d/%m/%Y}"
    return [f"Exportação velha? Dados de {pd.Timestamp(exportacao):%d/%m/%Y}, mas {quando}."]


def suspeita_de_os_sumidas(tratada, numeros_anteriores):
    """Compara com a última execução: OS que existia não deveria sumir da exportação."""
    anteriores = set(numeros_anteriores)
    if not anteriores:
        return []
    sumidas = anteriores - set(tratada["numero_os"].astype(str))
    if len(sumidas) / len(anteriores) <= cfg.LIMITE_OS_SUMIDAS:
        return []
    return [f"Exportação incompleta? {len(sumidas)} das {len(anteriores)} OS da última execução sumiram "
            f"({len(sumidas) / len(anteriores):.0%}). Exemplos: {', '.join(sorted(sumidas)[:5])}."]


def suspeita_de_cadastro(tratada, exportacao):
    """TAGs fora do cadastro nas OS recentes. As falhas delas não entram nos indicadores.

    Só as recentes: OS antiga de equipamento já desativado é normal.
    """
    inicio = pd.Timestamp(exportacao) - pd.Timedelta(weeks=cfg.SEMANAS_CONFERIR_TAG)
    recentes = tratada[tratada["data_abertura"] >= inicio]
    fora = recentes[recentes["tag_desconhecida"]]
    if recentes.empty or len(fora) / len(recentes) <= cfg.LIMITE_TAG_DESCONHECIDA:
        return []
    exemplos = ", ".join(fora["tag"].dropna().astype(str).unique()[:5])
    return [f"Cadastro não bate com as OS? {len(fora)} das {len(recentes)} OS das últimas "
            f"{cfg.SEMANAS_CONFERIR_TAG} semanas têm TAG fora de equipamentos.csv ({len(fora) / len(recentes):.0%}). "
            f"Exemplos: {exemplos}."]


def suspeita_de_planos(tratada, exportacao):
    """Preventivas recentes sem um plano reconhecido: a última execução se perde, e a rotina
    mandaria abrir de novo preventivas que já foram feitas."""
    if "plano_desconhecido" not in tratada.columns:
        return []
    inicio = pd.Timestamp(exportacao) - pd.Timedelta(weeks=cfg.SEMANAS_CONFERIR_TAG)
    recentes = tratada[(tratada["tipo"] == "Preventiva") & (tratada["data_abertura"] >= inicio)]
    fora = recentes[recentes["plano_desconhecido"]]
    if recentes.empty or len(fora) / len(recentes) <= cfg.LIMITE_PLANO_DESCONHECIDO:
        return []
    return [f"Código do plano não bate? {len(fora)} das {len(recentes)} preventivas das últimas "
            f"{cfg.SEMANAS_CONFERIR_TAG} semanas têm id_plano vazio ou fora de plano_preventiva.csv "
            f"({len(fora) / len(recentes):.0%}). Exemplos: OS {', '.join(fora['numero_os'].head(5).astype(str))}."]


def suspeita_de_contradicoes(tratada, exportacao):
    """OS recentes com status, tipo ou data que não pode ser (critérios 1 a 3 de 30/12/2026).

    Data programada antes da abertura e cancelada só com data de fim avisam, mas não contam aqui.
    Poucas viram aviso; muitas mostram que a exportação ou a conversão de valores está errada.
    A mesma OS com dois problemas conta uma vez.
    """
    if not set(ressalvas.PARA_DECIDIR) <= set(tratada.columns):
        return []
    inicio = pd.Timestamp(exportacao) - pd.Timedelta(weeks=cfg.SEMANAS_CONFERIR_TAG)
    datas = ressalvas.quando(tratada)   # com a abertura impossível, vale outra data da OS
    recentes = tratada[datas.isna() | (datas >= inicio)]
    marcas = ressalvas.contradicoes(recentes)
    ruins = recentes[marcas.any(axis=1)]
    if recentes.empty or len(ruins) / len(recentes) <= cfg.LIMITE_CONTRADICOES:
        return []
    casos = "; ".join(f"{ressalvas.RESSALVAS[coluna][0]}: {marcas[coluna].sum()}"
                      for coluna in marcas.columns if marcas[coluna].any())
    return [f"Dados contraditórios? {len(ruins)} das {len(recentes)} OS das últimas {cfg.SEMANAS_CONFERIR_TAG} semanas "
            f"({len(ruins) / len(recentes):.1%}) têm status, tipo ou data que não pode ser. {casos}. "
            f"Exemplos: OS {', '.join(ruins['numero_os'].head(5).astype(str))}."]


def ler_numeros_anteriores(caminho):
    """Números de OS da última execução (o arquivo tratado). Lista vazia na primeira vez."""
    if not caminho.exists():
        return []
    try:
        return pd.read_csv(caminho, sep=";", encoding="utf-8-sig", usecols=["numero_os"], dtype=str)["numero_os"].dropna()
    except pd.errors.EmptyDataError:
        parar(f"{caminho.name}: o arquivo está vazio. Ele é da última execução, e não da exportação.",
              [f"apague {caminho} e rode de novo: só a comparação com a última execução deixa de ser feita desta vez"])


def conferir_suspeitas(tratada, exportacao, numeros_anteriores, liberar=False):
    """Para se houver suspeita. Com liberar=True (--mesmo-assim), só avisa. Devolve as suspeitas."""
    suspeitas = (suspeita_de_exportacao_velha(tratada, exportacao)
                 + suspeita_de_os_sumidas(tratada, numeros_anteriores)
                 + suspeita_de_cadastro(tratada, exportacao)
                 + suspeita_de_planos(tratada, exportacao)
                 + suspeita_de_contradicoes(tratada, exportacao))
    if suspeitas and not liberar:
        parar("os dados parecem errados. Nada foi gravado. "
              "Se você conferiu e está certo, rode de novo com --mesmo-assim.", suspeitas)
    for texto in suspeitas:
        print(f"AVISO (liberado com --mesmo-assim): {texto}")
    return suspeitas
