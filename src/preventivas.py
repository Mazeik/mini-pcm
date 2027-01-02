"""
Fase 2 do Mini-PCM: gerador de preventivas da semana.

Cruza o plano de preventiva com a última execução de cada plano e responde:
  - quais preventivas vencem nos próximos 7 dias;
  - quais estão atrasadas, e há quantos dias;
  - quantas horas isso exige de cada especialidade, comparado com a capacidade.

Regra do vencimento: próxima data = dia da última execução + periodicidade.
"""

import numpy as np
import pandas as pd

from src import calendario

STATUS_ABERTOS = ["Aberta", "Programada", "Em execução", "Aguardando peça"]

# REGRA DO ARQUIVO DE OS A ABRIR: falta de dado na exportação nunca vira OS. Só vai para o CSV a preventiva que vence
# na semana e sem nenhum sinal de que já foi feita (prontas_para_abrir). As outras sem OS, como a atrasada e a que não
# tem execução registrada, podem já ter sido feitas e só faltar na exportação. Elas continuam na
# planilha, com uma observação que começa por CONFERIR e diz o porquê. Motivo novo para conferir: acrescentar a
# observação em lista_da_semana; prontas_para_abrir não muda.
CONFERIR = "Conferir antes de abrir"
SEM_EXECUCAO = f"{CONFERIR}: a exportação não tem nenhuma execução deste plano"
SEM_DATA_FIM = f"{CONFERIR}: concluída sem data de fim"
ATRASADA = f"{CONFERIR}: atrasada e sem OS na exportação, pode já ter sido feita"

# Observação do plano com periodicidade maior que o período exportado
SEM_COBERTURA = f"{CONFERIR}: a exportação não cobre a periodicidade"

# Observação da inspeção legal (NRs) sem data da última: a decisão dela já manda conferir o laudo antes
SEM_LAUDO = f"{CONFERIR}: sem data da última inspeção, ver o último laudo"

# Parte mais antiga das OS concluídas que não prova que o histórico foi exportado: uma data
# digitada errada ou uma OS solta de anos atrás esconderia a exportação curta
FRACAO_ANTIGA_IGNORADA = 0.01

# Ordem em que as situações aparecem na lista
ORDEM_SITUACAO = {"Sem execução registrada": 0, "Atrasada": 1, "Vencendo": 2}


def ultima_execucao_por_plano(os_):
    """Data de fim da preventiva concluída mais recente de cada plano."""
    concluidas = os_[
        (os_["tipo"] == "Preventiva")
        & (os_["status"] == "Concluída")
        & os_["id_plano"].notna()
    ]
    return concluidas.groupby("id_plano")["data_fim"].max()


def os_sem_data_fim_por_plano(os_, ultima_execucao):
    """Número da OS concluída sem data de fim de cada plano, se for mais nova que a última execução.

    O plano pode já ter sido feito: não dá para calcular o vencimento sem a data. Para saber
    se é mais nova, usa a data programada (ou a de abertura, se faltar).
    """
    sem_fim = os_[(os_["tipo"] == "Preventiva") & (os_["status"] == "Concluída")
                  & os_["data_fim"].isna() & os_["id_plano"].notna()]
    if sem_fim.empty:
        return {}
    data = sem_fim["data_programada"].fillna(sem_fim["data_abertura"])
    ultima = pd.to_datetime(sem_fim["id_plano"].map(ultima_execucao))
    mais_nova = sem_fim[ultima.isna() | (data > ultima)]
    return mais_nova.groupby("id_plano")["numero_os"].max().astype(str).to_dict()   # texto: "15355", não 15355.0


def sinais_de_execucao(plano, os_, ultima_execucao):
    """{id_plano: motivo} dos planos que parecem ter sido feitos depois da última execução registrada.

    A OS existe, mas foi gravada de um jeito que não conta como execução do plano:
      - com o código do plano e outro tipo ('Corretiva');
      - com o código do plano e cancelada, mas com data de fim, horas ou tempo parado;
      - concluída na mesma máquina, sem código de plano ou com o de outra máquina.
    """
    tag_do_plano = plano.set_index("id_plano")["tag"]
    # reindex: coluna que não veio fica vazia
    os_ = os_.reindex(columns=["numero_os", "tag", "tipo", "id_plano", "status", "horas_reais", "tempo_parado_h",
                               "data_abertura", "data_programada", "data_fim"])
    preventiva, concluida = os_["tipo"] == "Preventiva", os_["status"] == "Concluída"
    trabalhou = os_["data_fim"].notna() | (os_["horas_reais"] > 0) | (os_["tempo_parado_h"] > 0)
    quando = os_["data_fim"].fillna(os_["data_programada"]).fillna(os_["data_abertura"])
    outra_maquina = os_["id_plano"].map(tag_do_plano) != os_["tag"]       # sem código, também é True

    casos = [(~preventiva & concluida, "id_plano", "a OS {n}, deste plano, foi concluída como {tipo}"),
             ((os_["status"] == "Cancelada") & trabalhou, "id_plano", "a OS {n}, deste plano, está cancelada e parece feita"),
             (preventiva & concluida & outra_maquina, "tag", "a OS {n}, desta máquina, foi concluída sem o código certo do plano")]
    sinais = {}
    for marca, campo, motivo in casos:
        # A mais nova de cada plano (ou máquina) basta: se ela não é posterior à última execução, nenhuma é
        achadas = os_[marca & os_[campo].notna()].assign(quando=quando).sort_values("quando").drop_duplicates(campo, keep="last")
        achadas = achadas.set_index(campo)
        for codigo, tag in tag_do_plano.items():
            chave = codigo if campo == "id_plano" else tag
            if codigo in sinais or chave not in achadas.index:
                continue
            os_feita, ultima = achadas.loc[chave], ultima_execucao.get(codigo, pd.NaT)
            if pd.isna(ultima) or pd.isna(os_feita["quando"]) or os_feita["quando"] > ultima:
                sinais[codigo] = f"{CONFERIR}: {motivo.format(n=os_feita['numero_os'], tipo=os_feita['tipo'])}"
    return sinais


def os_aberta_por_plano(os_):
    """Número da OS de preventiva ainda aberta de cada plano (a mais antiga, se houver mais de uma)."""
    abertas = os_[
        (os_["tipo"] == "Preventiva")
        & os_["status"].isin(STATUS_ABERTOS)
        & os_["id_plano"].notna()
    ]
    return abertas.groupby("id_plano")["numero_os"].min()


def inicio_da_exportacao(os_):
    """Primeiro dia que a exportação cobre, contado pelas OS concluídas (ou None, se não há nenhuma).

    Ignora a parte mais antiga: uma OS solta de anos atrás não prova que o histórico foi exportado.
    """
    fins = os_.loc[os_["status"] == "Concluída", "data_fim"].dropna()
    return None if fins.empty else fins.quantile(FRACAO_ANTIGA_IGNORADA, interpolation="higher").normalize()


def conferir_cobertura(plano, os_, exportacao):
    """Planos cuja última execução pode estar fora da exportação, ou None se ela cobre todos.

    Uma exportação só dos últimos 3 meses não mostra a preventiva semestral feita há 5: o plano
    aparece "sem execução registrada", e a rotina manda abrir de novo o que já foi feito.
    A cobertura é contada pelas OS concluídas: OS antiga ainda em aberto não prova nada.
    """
    primeira = inicio_da_exportacao(os_)
    dia = pd.Timestamp(exportacao).normalize()
    if primeira is None:
        dias, desde = 0, "nenhuma OS concluída com data de fim"
    else:
        dias, desde = (dia - primeira).days, f"99% das OS concluídas são de {primeira:%d/%m/%Y} em diante ({(dia - primeira).days} dias)"
    maiores = plano[plano["periodicidade_dias"] > dias]
    if maiores.empty:
        return None
    sem_execucao = maiores[~maiores["id_plano"].isin(ultima_execucao_por_plano(os_).index)]
    maior, n = int(maiores["periodicidade_dias"].max()), len(sem_execucao)
    quais = (f"{len(maiores)} planos têm periodicidade maior, de até {maior} dias" if len(maiores) > 1
             else f"1 plano tem periodicidade maior, de {maior} dias")
    sem_data = (f"{n} {'deles aparecem' if n > 1 else 'deles aparece' if len(maiores) > 1 else 'aparece'} sem execução e "
                f"{'podem já ter sido feitos' if n > 1 else 'pode já ter sido feito'}: conferir antes de abrir. " if n else "")
    texto = (f"Exportação curta: {desde}, e {quais}. {sem_data}"
             "OS em aberto mais antigas também podem faltar no backlog.")
    return {"dias": dias, "maior": maior, "planos": list(maiores["id_plano"]),
            "sem_execucao": len(sem_execucao), "texto": texto}


def calcular_vencimentos(plano, os_):
    """Uma linha por plano: última execução e próximo vencimento."""
    tabela = plano.copy()
    # reindex procura o valor de cada plano; plano sem execução fica vazio (NaT)
    tabela["ultima_execucao"] = ultima_execucao_por_plano(os_).reindex(tabela["id_plano"]).to_numpy()
    # Conta pelo dia da execução, sem a hora: executou dia 10, periodicidade 7 -> vence dia 17
    dias = pd.to_timedelta(tabela["periodicidade_dias"], unit="D")
    tabela["vencimento"] = tabela["ultima_execucao"].dt.normalize() + dias
    tabela["os_aberta"] = os_aberta_por_plano(os_).reindex(tabela["id_plano"]).to_numpy()
    return tabela


def classificar(vencimento, referencia, horizonte_dias=7):
    """Atrasada, Vencendo, Em dia ou Sem execução registrada."""
    if pd.isna(vencimento):
        return "Sem execução registrada"
    if vencimento < referencia:
        return "Atrasada"
    if vencimento < referencia + pd.Timedelta(days=horizonte_dias):
        return "Vencendo"
    return "Em dia"


def lista_da_semana(plano, os_, referencia, horizonte_dias=7, planos_no_prazo=(), planos_depois=(),
                    planos_sem_cobertura=(), planos_legais=()):
    """Preventivas atrasadas e vencendo na semana que começa em 'referencia'.

    planos_no_prazo: planos cuja OS aberta está prometida para antes dessa semana e
    ainda não venceu (exportação no meio da semana); ganham uma observação.
    planos_depois: planos cuja OS aberta está prometida para depois dessa semana.
    planos_sem_cobertura: planos com periodicidade maior que o período exportado (conferir_cobertura).
    planos_legais: planos de inspeção legal (NRs); sem data da última, o laudo é conferido antes de abrir a OS.
    """
    tabela = calcular_vencimentos(plano, os_)
    tabela["situacao"] = tabela["vencimento"].map(lambda v: classificar(v, referencia, horizonte_dias))
    tabela["dias_atraso"] = np.where(
        tabela["situacao"] == "Atrasada",
        (referencia - tabela["vencimento"]).dt.days,
        np.nan,
    )
    lista = tabela[tabela["situacao"] != "Em dia"].copy()

    # Atrasadas primeiro (as mais atrasadas no topo), depois as que vencem, por data
    lista["ordem"] = lista["situacao"].map(ORDEM_SITUACAO)
    lista = lista.sort_values(["ordem", "dias_atraso", "vencimento"], ascending=[True, False, True])
    lista["observacao"] = np.where(lista["id_plano"].isin(planos_no_prazo),
                                   "OS prometida para antes desta semana: ainda no prazo", "")
    lista.loc[lista["id_plano"].isin(planos_depois), "observacao"] = "OS prometida para depois desta semana"
    sem_execucao, sem_os = lista["situacao"] == "Sem execução registrada", lista["os_aberta"].isna()
    lista.loc[sem_execucao & sem_os, "observacao"] = SEM_EXECUCAO
    lista.loc[sem_execucao & sem_os & lista["id_plano"].isin(planos_legais), "observacao"] = SEM_LAUDO
    lista.loc[sem_execucao & lista["id_plano"].isin(planos_sem_cobertura), "observacao"] = SEM_COBERTURA
    lista.loc[(lista["situacao"] == "Atrasada") & sem_os & (lista["observacao"] == ""), "observacao"] = ATRASADA
    # Há sinal de que já foi feita: diz qual é
    ultima = ultima_execucao_por_plano(os_)
    sinais = lista["id_plano"].map(sinais_de_execucao(plano, os_, ultima)).where(sem_os)
    lista.loc[sinais.notna(), "observacao"] = sinais.dropna()
    sem_fim = lista["id_plano"].map(os_sem_data_fim_por_plano(os_, ultima))
    lista.loc[sem_fim.notna(), "observacao"] = SEM_DATA_FIM + " (OS " + sem_fim.dropna().astype(str) + ")"
    colunas = ["id_plano", "tag", "tarefa", "especialidade", "periodicidade_dias", "horas_estimadas",
               "ultima_execucao", "vencimento", "situacao", "dias_atraso", "os_aberta", "observacao"]
    return lista[colunas].reset_index(drop=True)


def prontas_para_abrir(lista):
    """Códigos dos planos que podem ir para o arquivo de OS a abrir (a regra está em CONFERIR, no alto deste arquivo).

    Diz quem entra, e não quem sai: um caso que ninguém previu fica de fora, para conferir.
    """
    prontas = lista["os_aberta"].isna() & (lista["situacao"] == "Vencendo") & ~lista["observacao"].str.startswith(CONFERIR)
    return set(lista.loc[prontas, "id_plano"])


def a_conferir(lista):
    """Códigos dos outros planos sem OS aberta: ficam só na planilha, para conferir antes de abrir."""
    return set(lista.loc[lista["os_aberta"].isna(), "id_plano"]) - prontas_para_abrir(lista)


def horas_por_especialidade(lista, capacidade_por_especialidade):
    """Horas de preventiva da semana por especialidade, comparadas com a capacidade."""
    atrasadas = lista[lista["situacao"] != "Vencendo"].groupby("especialidade")["horas_estimadas"].sum()
    vencendo = lista[lista["situacao"] == "Vencendo"].groupby("especialidade")["horas_estimadas"].sum()

    tabela = pd.DataFrame({"capacidade_h": capacidade_por_especialidade})
    tabela["horas_atrasadas"] = atrasadas.reindex(tabela.index, fill_value=0)
    tabela["horas_vencendo"] = vencendo.reindex(tabela.index, fill_value=0)
    tabela["horas_necessarias"] = tabela["horas_atrasadas"] + tabela["horas_vencendo"]
    tabela["ocupacao"] = tabela["horas_necessarias"] / tabela["capacidade_h"]
    tabela = tabela.rename_axis("especialidade").reset_index()
    return tabela[["especialidade", "horas_atrasadas", "horas_vencendo", "horas_necessarias",
                   "capacidade_h", "ocupacao"]]


def tirar_do_feriado(dia, primeiro_dia):
    """Se o dia é feriado, recua até um dia de trabalho; se não houver na semana, avança."""
    original = dia
    while calendario.eh_feriado(dia) and dia > primeiro_dia:
        dia -= pd.Timedelta(days=1)
    if not calendario.eh_feriado(dia):
        return dia
    dia = original
    while calendario.eh_feriado(dia) or dia.weekday() == 6:
        dia += pd.Timedelta(days=1)
    return dia


def dia_com_equipe(dia, dias, primeiro_dia):
    """O próprio dia, se há equipe nele; senão, o dia com equipe anterior (para não vencer) ou, se não
    houver na semana, o próximo. dias: datas em que a especialidade trabalha (pode ser vazio)."""
    antes = [d for d in dias if primeiro_dia <= d <= dia]
    depois = [d for d in dias if d > dia]
    return max(antes) if antes else min(depois, default=dia)


def os_para_abrir(lista, referencia, dias_de_trabalho=None):
    """CSV pronto para virar OS: só os planos que ainda não têm OS aberta.

    A data daqui é a sugerida; a que vai para o arquivo é a da programação pronta
    (programacao.datas_das_preventivas).

    Plano com OS concluída sem data de fim também fica fora: a preventiva pode já ter sido feita. As outras que a
    planilha manda conferir (a_conferir) ficam aqui, para ter lugar na semana, e só saem do arquivo gravado (main.py).

    Atrasada é programada para o primeiro dia da semana; as outras, para o vencimento.
    Vencimento no domingo vai para o sábado anterior, para não vencer (decisão D7).

    dias_de_trabalho: {especialidade: datas da semana com equipe}, quando há escala ou jornada no
    domingo. Aí a preventiva só sai do dia em que vence se ninguém da especialidade trabalha nele.
    """
    conferir = lista["observacao"].str.startswith(SEM_DATA_FIM)
    sem_os = lista[lista["os_aberta"].isna() & ~conferir].copy()
    programada = sem_os["vencimento"].where(sem_os["situacao"] == "Vencendo", referencia)
    if dias_de_trabalho is None:
        programada = programada.where(programada.dt.day_of_week != 6, programada - pd.Timedelta(days=1))
        programada = programada.map(lambda dia: tirar_do_feriado(dia, referencia), na_action="ignore")
    else:
        programada = pd.Series([dia_com_equipe(dia, dias_de_trabalho.get(especialidade, ()), referencia)
                                for dia, especialidade in zip(programada, sem_os["especialidade"])],
                               index=sem_os.index, dtype="datetime64[us]")
    programada = pd.to_datetime(programada)
    return pd.DataFrame({
        "tag": sem_os["tag"],
        "tipo": "Preventiva",
        "id_plano": sem_os["id_plano"],
        "prioridade": 3,
        "especialidade": sem_os["especialidade"],
        "descricao": sem_os["tarefa"] + " " + sem_os["tag"],
        "data_programada": programada.dt.normalize() + pd.Timedelta(hours=7),
        "horas_estimadas": sem_os["horas_estimadas"],
        "situacao": sem_os["situacao"],
        "vencimento": sem_os["vencimento"].dt.normalize(),
        "dias_atraso": sem_os["dias_atraso"],
    }).reset_index(drop=True)
