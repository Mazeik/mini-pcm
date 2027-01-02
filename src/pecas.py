"""
OS paradas por falta de peça: quem precisa ser cobrado (passo 4, 31/12/2026).

A OS 'Aguardando peça' fica fora da programação, porque ninguém consegue executá-la. Sem uma lista,
ela some da vista do programador. Este arquivo monta essa lista para a aba "Decidir" e o total
que aparece no Resumo. Não há controle de estoque, de compra nem previsão de chegada: a base não tem
esses dados.
"""

import pandas as pd

from src import indicadores, inspecoes, preventivas, programacao
from src.configuracao import CRITICIDADE_PROVISORIA, DIAS_PRIORIDADE_LEGAL

STATUS = "Aguardando peça"


def aguardando(os_):
    """Todas as OS paradas por falta de peça."""
    return os_[os_["status"] == STATUS]


def equipamento_parado(os_):
    """True na falha que ainda não terminou: a mesma regra dos indicadores (indicadores.fim_da_parada).

    Só a corretiva conta. Na preventiva, 'parada = S' quer dizer que o serviço vai parar o equipamento,
    e não que ele já está parado.
    """
    return indicadores.eh_falha(os_) & (os_["status"] != "Concluída") & ~(os_["tempo_parado_h"] > 0)


def lista_para_cobrar(os_, plano, equipamentos, momento, exportacao, ja_listadas=()):
    """As OS aguardando peça, no formato de programacao.para_decidir e na ordem em que devem ser cobradas.

    Ordem: inspeção legal (NRs) com prazo apertado (vencida, de vencimento desconhecido ou que vence em
    até DIAS_PRIORIDADE_LEGAL dias), equipamento parado, prioridade da OS e, por fim, a mais antiga.
    momento: segunda-feira da semana programada, de onde se conta a idade de todas as OS da aba.
    ja_listadas: linhas de os_ que já estão no topo como inspeção vencida ou fora do prazo por falta de peça.
    """
    lista = aguardando(os_)
    lista = lista[~lista.index.isin(ja_listadas)].copy()

    # Vencimento da inspeção legal de cada OS (vazio nas outras)
    legais = inspecoes.planos_legais(plano)
    vencimentos = preventivas.calcular_vencimentos(legais, os_)
    vencimento_do_plano = dict(zip(vencimentos["id_plano"], vencimentos["vencimento"]))
    lista["legal"] = (lista["tipo"] == "Preventiva") & lista["id_plano"].isin(legais["id_plano"])
    lista["vencimento"] = pd.to_datetime(pd.Series(
        [vencimento_do_plano[plano_da_os] if legal else pd.NaT for plano_da_os, legal in zip(lista["id_plano"], lista["legal"])],
        index=lista.index, dtype="object"))
    hoje = pd.Timestamp(exportacao).normalize()
    limite = hoje + pd.Timedelta(days=DIAS_PRIORIDADE_LEGAL)
    lista["apertada"] = lista["legal"] & ~(lista["vencimento"] > limite)   # vazio = desconhecido = apertada
    lista["parado"] = equipamento_parado(lista)

    def detalhe(linha):
        partes = [f"aberta em {linha.data_abertura:%d/%m/%Y}"]
        if linha.legal:
            if pd.isna(linha.vencimento):
                vence = "vencimento desconhecido"
            else:
                vence = f"{'venceu' if linha.vencimento < hoje else 'vencimento'} em {linha.vencimento:%d/%m/%Y}"
            partes.append(f"inspeção legal (NRs) do plano {linha.id_plano}, {vence}")
        if linha.parado:
            partes.append("equipamento parado")
        return ", ".join(partes) + ": fora da programação até a peça chegar, cobrar a compra"

    lista["detalhe"] = [detalhe(linha) for linha in lista.itertuples()]
    lista["assunto"] = programacao.AGUARDANDO_PECA
    lista["numero_os"] = lista["numero_os"].astype(str)
    criticidades = equipamentos.drop_duplicates("tag").set_index("tag")["criticidade"]
    lista["criticidade"] = lista["tag"].map(criticidades).fillna(CRITICIDADE_PROVISORIA)
    # Aberta depois da segunda-feira (exportação no meio da semana): zero, e não idade negativa
    lista["idade_dias"] = (momento - lista["data_abertura"]).dt.days.clip(lower=0)
    lista = lista.sort_values(["apertada", "parado", "prioridade", "data_abertura", "numero_os"],
                              ascending=[False, False, True, True, True])
    return programacao.completar_colunas(lista)


def resumo(os_, exportacao):
    """Uma frase com a quantidade de OS e as horas de serviço paradas, ou "" se não há nenhuma."""
    lista = aguardando(os_)
    if lista.empty:
        return ""
    horas = f"{lista['horas_estimadas'].sum():.1f}".replace(".", ",")
    texto = (f"{len(lista)} OS e {horas} h de serviço (homem-hora) paradas em {pd.Timestamp(exportacao):%d/%m/%Y}; "
             f"a mais antiga foi aberta em {lista['data_abertura'].min():%d/%m/%Y}")
    parados = int(equipamento_parado(lista).sum())
    if parados:
        texto += f"; {parados} com o equipamento parado"
    sem_horas = int((~(lista["horas_estimadas"] > 0)).sum())
    if sem_horas:
        texto += f"; {sem_horas} sem horas previstas, que somam zero"
    return texto
