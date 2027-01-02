"""
Histórico de manutenções: o que já aconteceu com cada equipamento, num Excel só.

Responde o que o programador hoje procura OS por OS no sistema:
  - ficha: quanto cada máquina falhou, parou e custou, e qual a principal causa;
  - linha do tempo: todas as OS de cada máquina, em ordem de data;
  - causas e custo: o que mais para a planta e onde o material é gasto.

Nenhum indicador é recalculado de outro jeito: falhas, MTBF, MTTR e horas paradas vêm de
src/indicadores.py, iguais aos do relatório semanal. Nenhuma OS é excluída nem corrigida; a
causa só tem a grafia padronizada. No fim, conferir_totais() para a rotina se algo não fechar.
"""

import numpy as np
import pandas as pd

from src import calendario, indicadores
from src.limpeza import normalizar_texto, parar

# Só o histórico usa estas colunas; as outras já são conferidas na leitura
COLUNAS_DO_HISTORICO = ["causa_falha", "custo_material"]

NAO_INFORMADA = "não informada"        # campo vazio: ninguém preencheu
VARIAS_CAUSAS = "mais de uma causa"    # OS da mesma parada com causas diferentes
SEM_TAG = "(sem TAG)"
FORA_DO_CADASTRO = "fora do cadastro de equipamentos"

# Grafias conhecidas (sem acento e em minúsculas) -> como o projeto escreve.
# "desconhecida" é diferente de "não informada": alguém olhou e não descobriu a causa.
CAUSAS = {"desgaste": "desgaste", "lubrificacao": "lubrificação", "operacao": "operação",
          "eletrica": "elétrica", "desconhecida": "desconhecida",
          "": NAO_INFORMADA, "na": NAO_INFORMADA, "nd": NAO_INFORMADA,
          "nao informada": NAO_INFORMADA, "nao informado": NAO_INFORMADA}


# ---------------------------------------------------------------------------
# Preparação
# ---------------------------------------------------------------------------

def conferir_colunas(os_bruta):
    """Para a rotina se faltar a causa ou o custo: sem eles o histórico sairia zerado."""
    faltando = [c for c in COLUNAS_DO_HISTORICO if c not in os_bruta.columns]
    if faltando:
        parar("ordens_servico.csv: faltam colunas do histórico de manutenções. Inclua na exportação ou, se "
              "tiverem outro nome, informe em COLUNAS_DA_EMPRESA (src/configuracao.py).", faltando)


def padronizar_causa(coluna):
    """'Desgaste ', 'ELETRICA' -> 'desgaste', 'elétrica'. Vazio -> 'não informada'.

    Causa que não está na lista não para a rotina nem se perde: fica como veio, em minúsculas.
    """
    grafias = dict(CAUSAS)

    def padronizar(valor):
        chave = "" if pd.isna(valor) else normalizar_texto(valor)
        # setdefault: usa a grafia que já existe ou guarda esta como a grafia da causa nova
        return grafias.setdefault(chave, " ".join(str(valor).lower().split()))

    return coluna.astype(object).map(padronizar)


def preparar(tratada):
    """Cópia das OS com a causa padronizada (só nas corretivas) e um nome para a TAG vazia."""
    os_ = tratada.copy()
    corretiva = os_["tipo"] == "Corretiva"
    os_["causa_falha"] = padronizar_causa(os_["causa_falha"]).where(corretiva, os_["causa_falha"])
    os_["tag"] = os_["tag"].astype(object).where(os_["tag"].notna() & (os_["tag"] != ""), SEM_TAG)
    return os_


# ---------------------------------------------------------------------------
# Causas das paradas
# ---------------------------------------------------------------------------

def causa_da_parada(causas):
    """Uma causa para a parada, que pode juntar mais de uma OS (decisão D4).

    Causas diferentes viram 'mais de uma causa': não dá para saber quantas horas são de cada uma.
    """
    informadas = set(causas) - {NAO_INFORMADA}
    if not informadas:
        return NAO_INFORMADA
    return informadas.pop() if len(informadas) == 1 else VARIAS_CAUSAS


def paradas_com_causa(os_, equipamentos, inicio, fim):
    """Uma linha por parada, com a causa e as horas. Mesmas paradas e horas do relatório semanal."""
    paradas = indicadores.blocos_de_parada(os_, fim)
    paradas = paradas[paradas["tag"].isin(equipamentos["tag"])].reset_index(drop=True)
    paradas["tempo_parado_h"] = calendario.horas_de_operacao_series(
        paradas["inicio"].clip(lower=inicio), paradas["fim"].clip(upper=fim))
    paradas["falhas"] = indicadores.na_janela(paradas["inicio"], inicio, fim).astype(int)
    paradas["falhas_sem_duracao"] = paradas["falhas"].where(~paradas["conhecida"], 0)

    falhas = os_[indicadores.eh_falha(os_)]
    causas = []
    for parada in paradas.itertuples():
        # OS desta parada: do mesmo equipamento, abertas do começo até a volta dele.
        # Na parada sem duração, começo e volta são iguais: por isso o "ou".
        abertura = falhas["data_abertura"]
        dentro = (abertura == parada.inicio) | ((abertura > parada.inicio) & (abertura < parada.fim))
        causas.append(causa_da_parada(falhas.loc[dentro & (falhas["tag"] == parada.tag), "causa_falha"]))
    paradas["causa_falha"] = pd.Series(causas, index=paradas.index, dtype=object)
    return paradas


def acrescentar_percentuais(tabela, coluna):
    """Colunas do Pareto: % do total e % acumulado (em branco se o total for zero)."""
    total = tabela[coluna].sum()
    tabela["pct_total"] = tabela[coluna] / total if total else np.nan
    tabela["pct_acumulado"] = tabela["pct_total"].cumsum()
    return tabela


def pareto_causas(os_, paradas):
    """Causas por horas paradas. A coluna 'corretivas' conta também as que não pararam a máquina."""
    tabela = paradas.groupby("causa_falha")[["falhas", "falhas_sem_duracao", "tempo_parado_h"]].sum()
    corretivas = os_[(os_["tipo"] == "Corretiva") & (os_["status"] != "Cancelada")]
    # join "outer": a causa que só aparece em corretiva sem parada também entra, com zero hora
    tabela = tabela.join(corretivas.groupby("causa_falha").size().rename("corretivas"), how="outer").fillna(0)
    tabela = tabela.astype({"falhas": int, "falhas_sem_duracao": int, "corretivas": int, "tempo_parado_h": float})
    tabela = tabela.rename_axis("causa_falha").reset_index().sort_values(
        ["tempo_parado_h", "falhas", "corretivas", "causa_falha"], ascending=[False, False, False, True])
    tabela = acrescentar_percentuais(tabela.reset_index(drop=True), "tempo_parado_h")
    return tabela[["causa_falha", "tempo_parado_h", "pct_total", "pct_acumulado", "falhas",
                   "falhas_sem_duracao", "corretivas"]]


def principal_causa(paradas):
    """Por equipamento, a causa com mais horas paradas (no empate, a que tem mais falhas)."""
    por_causa = paradas.groupby(["tag", "causa_falha"], as_index=False)[["tempo_parado_h", "falhas"]].sum()
    total = por_causa.groupby("tag")["tempo_parado_h"].transform("sum")
    por_causa["pct_principal"] = (por_causa["tempo_parado_h"] / total).where(total > 0)
    por_causa = por_causa.sort_values(["tempo_parado_h", "falhas", "causa_falha"], ascending=[False, False, True])
    return (por_causa.drop_duplicates("tag").rename(columns={"causa_falha": "principal_causa"})
            [["tag", "principal_causa", "pct_principal"]])


# ---------------------------------------------------------------------------
# Custo de material
# ---------------------------------------------------------------------------

def somar_custo(os_, coluna):
    """OS e custo por TAG ou por status. Zero entra na soma e é contado à parte, como o vazio."""
    concluida_ou_cancelada = os_["status"].isin(["Concluída", "Cancelada"])
    return os_.assign(
        custo_em_aberto=os_["custo_material"].where(~concluida_ou_cancelada, 0.0),
        custo_zero=os_["custo_material"] == 0,
        custo_vazio=os_["custo_material"].isna(),
    ).groupby(coluna).agg(
        total_os=("numero_os", "size"),
        custo_material=("custo_material", "sum"),
        custo_em_aberto=("custo_em_aberto", "sum"),
        custo_zero=("custo_zero", "sum"),
        custo_vazio=("custo_vazio", "sum"),
    ).reset_index()


def pareto_custo(os_, equipamentos):
    """Equipamentos por custo de material, incluindo TAG fora do cadastro."""
    tabela = somar_custo(os_, "tag").merge(equipamentos[["tag", "descricao"]], on="tag", how="left")
    tabela["descricao"] = tabela["descricao"].where(tabela["tag"].isin(equipamentos["tag"]), FORA_DO_CADASTRO)
    tabela = tabela.sort_values(["custo_material", "tag"], ascending=[False, True]).reset_index(drop=True)
    tabela = acrescentar_percentuais(tabela, "custo_material")
    return tabela[["tag", "descricao", "custo_material", "pct_total", "pct_acumulado", "custo_em_aberto",
                   "total_os", "custo_zero", "custo_vazio"]]


def custo_por_status(os_):
    """Conciliação: de que situação de OS vem o custo, com o total no fim."""
    tabela = somar_custo(os_, "status").drop(columns="custo_em_aberto").sort_values(
        "custo_material", ascending=False)
    total = tabela.drop(columns="status").sum().to_frame().T.assign(status="Total")
    tabela = pd.concat([tabela, total], ignore_index=True)
    return tabela.astype({"total_os": int, "custo_zero": int, "custo_vazio": int})


# ---------------------------------------------------------------------------
# Ficha e linha do tempo
# ---------------------------------------------------------------------------

def montar_ficha(os_, ranking, paradas):
    """Uma linha por equipamento, do que mais parou para o que menos parou.

    ranking: a tabela por equipamento do relatório semanal, usada como está.
    """
    custo = somar_custo(os_, "tag")
    # "outer": o equipamento sem OS e a OS com TAG fora do cadastro também aparecem
    ficha = ranking.merge(custo, on="tag", how="outer").merge(principal_causa(paradas), on="tag", how="left")
    for coluna in ["total_os", "custo_zero", "custo_vazio"]:
        ficha[coluna] = ficha[coluna].fillna(0).astype(int)
    ficha["custo_material"] = ficha["custo_material"].fillna(0.0)

    cadastrado = ficha["tag"].isin(ranking["tag"])
    ficha["descricao"] = ficha["descricao"].where(cadastrado, FORA_DO_CADASTRO)
    ficha["principal_causa"] = ficha["principal_causa"].fillna("sem falhas").where(cadastrado)
    ficha = ficha.sort_values(["tempo_parado_h", "falhas", "tag"], ascending=[False, False, True],
                              na_position="last").reset_index(drop=True)
    return ficha[["tag", "descricao", "tipo", "criticidade", "falhas", "tempo_parado_h", "mtbf_h", "base_mtbf",
                  "mttr_h", "disponibilidade", "principal_causa", "pct_principal", "total_os", "custo_material",
                  "custo_zero", "custo_vazio"]]


def montar_linha_do_tempo(os_, equipamentos, fim):
    """Todas as OS, por equipamento e em ordem de abertura (sem data, no fim do equipamento)."""
    avisos = [
        (~os_["tag"].isin(equipamentos["tag"]), "TAG fora do cadastro"),
        (os_["data_abertura"].isna(), "sem data de abertura"),
        (os_["numero_os_repetido"], "número de OS repetido"),
        (os_["data_abertura"] >= fim, "aberta depois do período dos indicadores"),
    ]
    observacao = pd.Series("", index=os_.index, dtype=object)
    for marcada, texto in avisos:
        observacao = observacao.where(~marcada, observacao + texto + "; ")
    linha = os_.assign(observacao=observacao.str.removesuffix("; "), parado_relogio_h=os_["tempo_parado_h"])
    linha = linha.sort_values(["tag", "data_abertura", "numero_os"], na_position="last").reset_index(drop=True)
    return linha[["tag", "data_abertura", "numero_os", "tipo", "status", "especialidade", "descricao",
                  "parada_equipamento", "parado_relogio_h", "causa_falha", "custo_material", "data_fim",
                  "observacao"]]


# ---------------------------------------------------------------------------
# Tudo junto, com a conferência
# ---------------------------------------------------------------------------

def conferir_totais(historico, tratada, ranking):
    """Para a rotina se o histórico perder OS, custo, falha ou hora parada."""
    custo = tratada["custo_material"].sum()
    horas, falhas = ranking["tempo_parado_h"].sum(), ranking["falhas"].sum()
    ficha, causas = historico["ficha"], historico["causas"]
    contas = {
        "OS na linha do tempo": (len(historico["linha_do_tempo"]), len(tratada)),
        "OS na ficha": (ficha["total_os"].sum(), len(tratada)),
        "custo na linha do tempo": (historico["linha_do_tempo"]["custo_material"].sum(), custo),
        "custo na ficha": (ficha["custo_material"].sum(), custo),
        "custo por equipamento": (historico["custos"]["custo_material"].sum(), custo),
        "falhas por causa": (causas["falhas"].sum(), falhas),
        "horas paradas por causa": (causas["tempo_parado_h"].sum(), horas),
    }
    # meio centavo de folga: somar decimais em outra ordem muda as últimas casas
    erros = [f"{nome}: {obtido} em vez de {esperado}"
             for nome, (obtido, esperado) in contas.items() if abs(obtido - esperado) > 0.005]
    if erros:
        raise ValueError("Histórico não fecha com a base: " + "; ".join(erros))


def montar(tratada, equipamentos, ranking, inicio, fim):
    """Todas as tabelas do histórico.

    Falhas e horas paradas são do período [inicio, fim), o mesmo dos indicadores por equipamento. A linha do
    tempo e o custo têm todas as OS da base; as abertas depois do período são contadas à parte.
    """
    os_ = preparar(tratada)
    paradas = paradas_com_causa(os_, equipamentos, inicio, fim)
    historico = {
        "ficha": montar_ficha(os_, ranking, paradas),
        "linha_do_tempo": montar_linha_do_tempo(os_, equipamentos, fim),
        "causas": pareto_causas(os_, paradas),
        "custos": pareto_custo(os_, equipamentos),
        "custo_status": custo_por_status(os_),
        "periodo": (inicio, fim),
        "depois_do_periodo": int((os_["data_abertura"] >= fim).sum()),
        "falhas_fora_do_cadastro": indicadores.falhas_com_ressalva(
            tratada, equipamentos, inicio, fim)["fora_do_cadastro"],
    }
    conferir_totais(historico, tratada, ranking)
    return historico
