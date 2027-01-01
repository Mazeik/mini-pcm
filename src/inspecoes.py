"""
Inspeções legais (NRs): as que a lei obriga, como a de caldeira e vaso de pressão da NR-13.

Quem diz quais planos são inspeção legal, e com que prazo, é o Profissional Habilitado: aqui só se lê a
coluna "inspeção legal (NRs)" (S ou N) de plano_preventiva.csv. Com ela, este arquivo responde:
  - quais inspeções estão vencidas, quais vencem em 30, 60 e 90 dias e de quais não se sabe o vencimento
    (aba "Inspeções legais (NRs)" do relatório);
  - quais não terminam até o vencimento, e por quê (topo da aba "Decidir");
  - quais vencem logo depois da semana programada e ainda não têm OS (também na "Decidir").

A prioridade delas na programação fica em programacao.py (reservar_inspecoes).
"""

import numpy as np
import pandas as pd

from src import preventivas, programacao
from src.configuracao import CRITICIDADE_PROVISORIA, DIAS_PRIORIDADE_LEGAL

COLUNA = "inspecao_legal"   # nome interno da coluna, depois da leitura (limpeza.padronizar_inspecao_legal)
NOME_DA_COLUNA = "inspeção legal (NRs)"

VENCIDA = "Vencida"
DESCONHECIDO = "Vencimento desconhecido"
FAIXAS = [(30, "Vence em até 30 dias"), (60, "Vence em 31 a 60 dias"), (90, "Vence em 61 a 90 dias")]
DEPOIS = "Vence em mais de 90 dias"
SITUACOES = [VENCIDA, DESCONHECIDO, *[nome for _, nome in FAIXAS], DEPOIS]   # a ordem da aba

JA_VENCIDA = "Inspeção legal (NRs) vencida"            # venceu antes do dia da exportação
FORA_DO_PRAZO = "Inspeção legal (NRs) fora do prazo"   # ainda não venceu, mas não termina até o vencimento
SEM_VENCIMENTO = "Inspeção legal (NRs) com vencimento desconhecido"
ABRIR_OS = programacao.ABRIR_INSPECAO
UM_DIA = pd.Timedelta(days=1)


# ---------------------------------------------------------------------------
# Quais planos são inspeção legal
# ---------------------------------------------------------------------------

def planos_legais(plano):
    """Só os planos marcados com S (nenhum, se a coluna não existe)."""
    return plano[plano[COLUNA] == "S"] if COLUNA in plano.columns else plano.iloc[:0]


def aviso_da_marcacao(plano):
    """O que falta na coluna, ou "" se todos os planos têm S ou N."""
    if COLUNA not in plano.columns:
        return (f"plano_preventiva.csv não tem a coluna '{NOME_DA_COLUNA}': nenhuma inspeção obrigatória por lei tem "
                "prioridade nem controle de vencimento. Preencher com S ou N em cada plano")
    vazios = plano.loc[plano[COLUNA].isna(), "id_plano"].astype(str)
    if vazios.empty:
        return ""
    exemplos = ", ".join(vazios.head(5)) + (", ..." if len(vazios) > 5 else "")
    return (f"{len(vazios)} planos com a coluna '{NOME_DA_COLUNA}' vazia ({exemplos}): contam como N, sem prioridade nem "
            "controle de vencimento. Preencher com S ou N")


# ---------------------------------------------------------------------------
# Situação de cada inspeção, para o relatório
# ---------------------------------------------------------------------------

def situacao_do_prazo(dias):
    """dias: do dia da exportação até o vencimento (negativo = já venceu; vazio = desconhecido)."""
    if pd.isna(dias):
        return DESCONHECIDO
    if dias < 0:
        return VENCIDA
    return next((nome for limite, nome in FAIXAS if dias <= limite), DEPOIS)


def os_abertas_dos_planos(os_, planos):
    """OS de preventiva em aberto desses planos."""
    return os_[(os_["tipo"] == "Preventiva") & os_["status"].isin(preventivas.STATUS_ABERTOS) & os_["id_plano"].isin(planos)]


def tabela_de_vencimentos(plano, os_, exportacao, planos_sem_cobertura=()):
    """Uma linha por inspeção legal, da mais atrasada para a mais distante.

    Conta a partir do dia da exportação, e não da semana programada: 'vencida' é a que já venceu hoje.
    planos_sem_cobertura: periodicidade maior que o período exportado (preventivas.conferir_cobertura).
    """
    hoje = pd.Timestamp(exportacao).normalize()
    legais = planos_legais(plano)
    tabela = preventivas.calcular_vencimentos(legais, os_)
    tabela["dias_para_vencer"] = (tabela["vencimento"] - hoje).dt.days
    tabela["situacao"] = tabela["dias_para_vencer"].map(situacao_do_prazo).astype(object)

    abertas = os_abertas_dos_planos(os_, legais["id_plano"])
    prometidas = abertas[abertas["status"] == "Programada"].groupby("id_plano")["data_programada"].min()
    tabela["data_prometida"] = pd.to_datetime([prometidas.get(codigo, pd.NaT) for codigo in tabela["id_plano"]])
    sem_fim = preventivas.os_sem_data_fim_por_plano(os_, preventivas.ultima_execucao_por_plano(os_))

    def observacao(linha):
        if linha.id_plano in sem_fim:
            return f"OS {sem_fim[linha.id_plano]} concluída sem data de fim: a inspeção pode já ter sido feita, informar a data"
        if linha.situacao == DESCONHECIDO:
            return "Sem data da última execução" + (
                ": a exportação não cobre a periodicidade" if linha.id_plano in planos_sem_cobertura else "")
        if pd.notna(linha.data_prometida) and linha.data_prometida.normalize() > linha.vencimento:
            return "OS prometida para depois do vencimento"
        return "" if pd.notna(linha.os_aberta) else "Sem OS aberta"

    tabela["observacao"] = [observacao(linha) for linha in tabela.itertuples()]
    tabela["ordem"] = tabela["situacao"].map(SITUACOES.index)
    tabela = tabela.sort_values(["ordem", "vencimento", "id_plano"])
    colunas = ["situacao", "dias_para_vencer", "vencimento", "id_plano", "tag", "tarefa", "especialidade",
               "periodicidade_dias", "ultima_execucao", "os_aberta", "data_prometida", "observacao"]
    return tabela[colunas].reset_index(drop=True)


def resumo_dos_vencimentos(tabela):
    """Quantas inspeções em cada situação. A última linha é o total de planos marcados."""
    contagem = tabela["situacao"].value_counts()
    linhas = [{"situacao": nome, "quantidade": int(contagem.get(nome, 0))} for nome in SITUACOES]
    return pd.DataFrame(linhas + [{"situacao": "Total de inspeções marcadas", "quantidade": len(tabela)}])


# ---------------------------------------------------------------------------
# O que o programador precisa decidir
# ---------------------------------------------------------------------------

def motivo_do_atraso(os_, prazo, tecnicos, jornada, inicio_semana, livres):
    """Por que a inspeção programada não termina até o vencimento.

    livres: horas que sobram de cada técnico depois das OS que vêm antes dela (horas_sem_as_comuns).
    """
    if prazo < inicio_semana:
        return "o prazo acaba antes desta semana"
    ultimo = (prazo - inicio_semana).days
    if pd.notna(os_.dia_fixo) and os_.dia_fixo > ultimo:
        prometida = inicio_semana + int(os_.dia_fixo) * UM_DIA
        return f"a data prometida ({prometida:%d/%m}) já é depois do vencimento, combinar outra"
    grades = programacao.grades_da_semana(tecnicos, jornada)
    equipes = programacao.equipes_com_horas_em_comum(os_, tecnicos, grades)
    horas = max((sum(comum[:ultimo + 1]) for comum in equipes.values()), default=0)
    if horas <= programacao.FOLGA:
        return "ninguém da especialidade trabalha até o vencimento" if os_.executantes == 1 \
            else "a escala não tem dupla da especialidade até o vencimento"
    if horas + programacao.FOLGA < os_.horas_por_tecnico:
        return (f"precisa de {os_.horas_por_tecnico:g} h de cada técnico, e a escala só dá {horas:g} h até o "
                "vencimento").replace(".", ",")
    equipes = programacao.equipes_com_horas_em_comum(os_, tecnicos, livres)
    if pd.isna(os_.dia_fixo) and any(sum(comum[:ultimo + 1]) + programacao.FOLGA >= os_.horas_por_tecnico
                                     for comum in equipes.values()):
        return "ainda há horas até o vencimento, ocupadas por OS comuns: trocar de lugar com uma delas"
    return "as horas até o vencimento já estão com OS prometidas, emergências ou outras inspeções"


def horas_sem_as_comuns(candidatas, por_dia, tecnicos, jornada, inicio_semana):
    """Grade de cada técnico menos as OS prometidas, as emergências e as inspeções com prioridade."""
    livres = programacao.grades_da_semana(tecnicos, jornada)
    antes = candidatas[candidatas["dia_fixo"].notna() | (candidatas["ordem_de_entrada"] < programacao.OUTRAS)]
    for linha in por_dia[por_dia["numero_os"].isin(antes["numero_os"])].itertuples():
        livres[linha.id_tecnico][(linha.data - inicio_semana).days] -= linha.horas
    return livres


def itens_para_decidir(plano, os_, candidatas, por_dia, nao_programadas, tecnicos, jornada, inicio_semana, exportacao,
                       equipamentos, planos_sem_cobertura=()):
    """Inspeções que não terminam até o vencimento, ou sem vencimento conhecido, no formato de programacao.para_decidir.

    Olha o plano, e não só a OS: a inspeção pode estar parada por falta de peça, prometida para depois do
    vencimento ou concluída sem data. Entram as que vencem até o fim da semana programada e as que já têm
    data prometida para depois do vencimento, mesmo que ele esteja longe.
    A coluna na_programacao diz se o número é de uma OS candidata à semana. Se não é (sem peça, prometida para
    fora ou concluída sem data), outra OS com o mesmo número pode estar na programação: não são a mesma.
    A coluna linha_da_peca diz qual linha de os_ o item já cobra por falta de peça (src/pecas.py não repete).
    """
    hoje, fim_semana = pd.Timestamp(exportacao).normalize(), inicio_semana + 7 * UM_DIA
    vencimentos = preventivas.calcular_vencimentos(planos_legais(plano), os_)
    abertas = os_abertas_dos_planos(os_, vencimentos["id_plano"])
    sem_fim = preventivas.os_sem_data_fim_por_plano(os_, preventivas.ultima_execucao_por_plano(os_))
    termina = por_dia.groupby("numero_os")["data"].max()
    livres = horas_sem_as_comuns(candidatas, por_dia, tecnicos, jornada, inicio_semana)
    motivos = dict(zip(nao_programadas["numero_os"], nao_programadas["motivo"]))
    criticidades = equipamentos.drop_duplicates("tag").set_index("tag")["criticidade"]

    itens = []
    for linha in vencimentos.itertuples():
        prazo = linha.vencimento
        da_semana = candidatas[candidatas["inspecao_legal"] & (candidatas["id_plano"] == linha.id_plano)]
        do_plano = abertas[abertas["id_plano"] == linha.id_plano]
        # OS prometidas para fora da semana programada: não são candidatas, e a data combinada é mantida
        fora = do_plano[programacao.ainda_no_prazo(do_plano, exportacao, inicio_semana)
                        | programacao.prometida_para_depois(do_plano, inicio_semana)]
        paradas = do_plano[do_plano["status"] == "Aguardando peça"]

        # Quando cada OS termina: (data, número, linha da candidata ou None)
        opcoes = [(termina[os_da_semana.numero_os], os_da_semana.numero_os, os_da_semana)
                  for os_da_semana in da_semana.itertuples() if os_da_semana.numero_os in termina.index]
        opcoes += [(os_fora.data_programada.normalize(), str(os_fora.numero_os), None) for os_fora in fora.itertuples()]
        melhor = min(opcoes, key=lambda opcao: opcao[0], default=None)

        if pd.notna(prazo):
            # A já vencida aparece sempre, mesmo se a semana programada começou antes do vencimento
            if melhor is not None and melhor[0] <= prazo and prazo >= hoje:
                continue
            if prazo >= fim_semana and (melhor is None or len(opcoes) < len(do_plano)):
                continue    # ainda há tempo, e nenhuma data combinada passa do vencimento

        # O que acontece com ela
        linha_da_peca = np.nan
        if melhor is None and linha.id_plano in sem_fim:
            destino = f"OS {sem_fim[linha.id_plano]} concluída sem data de fim: pode já ter sido feita, informar a data"
        elif melhor is None and not da_semana.empty:
            destino = f"não coube na semana: {motivos.get(da_semana.iloc[0]['numero_os'], programacao.SEM_HORAS)}"
        elif melhor is None and not paradas.empty:
            destino = f"OS {paradas.iloc[0]['numero_os']} aguardando peça, fora da programação"
            linha_da_peca = paradas.index[0]
        elif melhor is None:
            destino = "nenhuma OS programada"
        elif melhor[2] is None:
            destino = f"OS prometida para {melhor[0]:%d/%m/%Y}"
        else:
            destino = f"programada, termina em {melhor[0]:%d/%m} ({programacao.NOMES_DIAS[melhor[0].weekday()]})"

        if pd.isna(prazo):
            curta = " (a exportação não cobre a periodicidade)" if linha.id_plano in planos_sem_cobertura else ""
            detalhe = f"sem data da última execução{curta}: não considerar em dia, conferir o último laudo; {destino}"
        else:
            dias = (hoje - prazo).days
            detalhe = f"venceu em {prazo:%d/%m/%Y}, há {dias} dia{'s' if dias > 1 else ''}" if dias > 0 \
                else f"vence em {prazo:%d/%m/%Y}"
            detalhe += f"; {destino}"
            if melhor is not None and melhor[2] is None:
                detalhe += ", depois do vencimento"
            elif melhor is not None and dias <= 0:
                detalhe += ", depois do vencimento: " + motivo_do_atraso(
                    melhor[2], prazo, tecnicos, jornada, inicio_semana, livres)

        # Os dados da OS, se há uma; senão, os do plano
        numero = melhor[1] if melhor else None
        na_programacao = not da_semana.empty and (melhor is None or melhor[2] is not None)
        dela = da_semana if na_programacao else do_plano
        if numero:
            dela = dela[dela["numero_os"].astype(str) == numero]
        dados = {} if dela.empty else dela.iloc[0].to_dict()
        aberta = dados.get("data_abertura", pd.NaT)
        itens.append({
            "assunto": SEM_VENCIMENTO if pd.isna(prazo) else JA_VENCIDA if prazo < hoje else FORA_DO_PRAZO,
            "numero_os": str(dados.get("numero_os", sem_fim.get(linha.id_plano, ""))), "tag": linha.tag, "tipo": "Preventiva",
            "prioridade": dados.get("prioridade", np.nan),
            "prioridade_efetiva": dados.get("prioridade_efetiva", dados.get("prioridade", np.nan)),
            "idade_dias": dados.get("idade_dias", (inicio_semana - aberta).days if pd.notna(aberta) else np.nan),
            "criticidade": criticidades.get(linha.tag, CRITICIDADE_PROVISORIA), "especialidade": linha.especialidade,
            "executantes": dados.get("executantes", np.nan), "horas_estimadas": linha.horas_estimadas,
            "detalhe": f"plano {linha.id_plano}: {detalhe}", "vencimento": prazo,
            "id_plano": linha.id_plano, "na_programacao": na_programacao, "linha_da_peca": linha_da_peca,
        })
    tabela = pd.DataFrame(itens, columns=["assunto", "numero_os", "tag", "tipo", "prioridade", "prioridade_efetiva",
                                          "idade_dias", "criticidade", "especialidade", "executantes",
                                          "horas_estimadas", "detalhe", "vencimento", "id_plano", "na_programacao", "linha_da_peca"])
    ordem = {JA_VENCIDA: 0, FORA_DO_PRAZO: 1, SEM_VENCIMENTO: 2}
    return tabela.sort_values(["assunto", "vencimento"], key=lambda c: c.map(ordem)
                              if c.name == "assunto" else c, kind="stable").drop(columns="vencimento").reset_index(drop=True)


def os_para_abrir(plano, os_, exportacao, equipamentos, ja_tratados=()):
    """Inspeções que vencem em até DIAS_PRIORIDADE_LEGAL dias e não têm OS aberta, no formato de programacao.para_decidir.

    ja_tratados: planos que a rotina já resolveu ou já mostra: as preventivas novas da semana (aparecem como
    "Abrir preventiva no sistema") e as inspeções que estão no topo da lista.
    """
    hoje = pd.Timestamp(exportacao).normalize()
    tabela = preventivas.calcular_vencimentos(planos_legais(plano), os_)
    dias = (tabela["vencimento"] - hoje).dt.days
    tabela = tabela[(dias <= DIAS_PRIORIDADE_LEGAL) & tabela["os_aberta"].isna()
                    & ~tabela["id_plano"].isin(list(ja_tratados))].sort_values(["vencimento", "id_plano"])
    sem_fim = preventivas.os_sem_data_fim_por_plano(os_, preventivas.ultima_execucao_por_plano(os_))
    criticidades = equipamentos.drop_duplicates("tag").set_index("tag")["criticidade"]

    def detalhe(linha):
        texto = (f"plano {linha.id_plano}: vence em {linha.vencimento:%d/%m/%Y}, em {(linha.vencimento - hoje).days} dias, "
                 "sem OS aberta: ")
        if linha.id_plano in sem_fim:
            return texto + f"conferir antes a OS {sem_fim[linha.id_plano]}, concluída sem data de fim"
        return texto + "abrir OS"

    return pd.DataFrame({
        "assunto": ABRIR_OS, "numero_os": [sem_fim.get(codigo, "") for codigo in tabela["id_plano"]], "tag": tabela["tag"],
        "tipo": "Preventiva", "prioridade": np.nan, "prioridade_efetiva": np.nan, "idade_dias": np.nan,
        "criticidade": tabela["tag"].map(criticidades).fillna(CRITICIDADE_PROVISORIA),
        "especialidade": tabela["especialidade"], "executantes": np.nan, "horas_estimadas": tabela["horas_estimadas"],
        "detalhe": [detalhe(linha) for linha in tabela.itertuples()], "id_plano": tabela["id_plano"],
    }).reset_index(drop=True)
