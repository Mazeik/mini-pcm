"""
Ressalvas: dados que mudam um indicador sem que ninguém perceba.

A OS concluída também precisa de conferência, porque é ela que alimenta os indicadores.
Aqui cada campo é comparado com os outros da mesma OS: vazio, zero ou contraditório.

Nada é corrigido e nenhuma OS é apagada. O problema é marcado, vai para a aba Qualidade
e aparece no Resumo com a quantidade, para o programador saber em que número confiar.

Só pega os casos listados aqui. Ainda passam sem aviso: OS cancelada com serviço feito, tipo que
contradiz o código do plano e data de abertura ou programada impossível (docs/revisoes.md).

Para acrescentar uma conferência: uma linha em RESSALVAS e a condição em 'condicoes'.
"""

import pandas as pd

UM_DIA = pd.Timedelta(days=1)
UMA_HORA = pd.Timedelta(hours=1)

# coluna de marcação: (problema na aba Qualidade, o que corrigir, efeito mostrado no Resumo,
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
}


def condicoes(tabela, planos=None, exportacao=None):
    """{coluna de marcação: True nas OS com o problema}. OS cancelada nunca é marcada."""
    concluida = tabela["status"] == "Concluída"
    cancelada = tabela["status"] == "Cancelada"
    corretiva = tabela["tipo"] == "Corretiva"
    preventiva = tabela["tipo"] == "Preventiva"
    parou = tabela["parada_equipamento"] == "S"
    tem_tempo = tabela["tempo_parado_h"] > 0          # vazio e zero dão False
    fim_antes = tabela["data_fim"] < tabela["data_abertura"]

    # O equipamento não pode voltar depois de a OS ser concluída (ou, se está aberta,
    # depois da exportação). Uma hora de folga por causa de arredondamento.
    volta = tabela["data_abertura"] + pd.to_timedelta(tabela["tempo_parado_h"], unit="h")
    limite = tabela["data_fim"].where(concluida)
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
    }
    return {coluna: (marca & ~cancelada).astype(bool) for coluna, marca in marcas.items()}


def contar(tratada, inicio, fim):
    """{coluna de marcação: quantas OS na janela [inicio, fim)}.

    A semana vem da data que importa para aquele problema ou, se ela faltar, de outra data
    da OS. Sem nenhuma data, a OS conta sempre: não dá para dizer que ela é de outra semana.
    """
    quantidades = {}
    for coluna, (_, _, _, data) in RESSALVAS.items():
        marcadas = tratada[tratada[coluna]]
        quando = marcadas[data]
        for outra in ["data_abertura", "data_fim", "data_programada"]:
            quando = quando.fillna(marcadas[outra])
        quantidades[coluna] = int((quando.isna() | ((quando >= inicio) & (quando < fim))).sum())
    return quantidades


def textos(tratada, inicio, fim, inicio_periodo):
    """Uma frase para cada problema encontrado na semana [inicio, fim) ou no período de 12 semanas."""
    semana, periodo = contar(tratada, inicio, fim), contar(tratada, inicio_periodo, fim)
    return [f"{problema}: {semana[coluna]} na semana, {periodo[coluna]} nas 12 semanas ({efeito})."
            for coluna, (problema, _, efeito, _) in RESSALVAS.items() if periodo[coluna] or semana[coluna]]
