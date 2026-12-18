"""
Fase 1 do Mini-PCM: relatório semanal em Excel.

Abas: Resumo, Equipamentos, Backlog, Qualidade dos dados e Log.
Visual sóbrio: cabeçalho cinza, uma cor de destaque só nos gráficos,
números com formato (%, horas, datas) e alinhados à direita.
"""

import pandas as pd
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

COR_DESTAQUE = "1F4E79"   # azul escuro: a única cor de destaque
CINZA = "A6A6A6"
CINZA_GRADE = "D9D9D9"
LARGURA_GRAFICO = 22      # cm
FUNDO_CABECALHO = PatternFill("solid", fgColor="F2F2F2")
BORDA_INFERIOR = Border(bottom=Side(style="thin", color="808080"))

PCT = "0.0%"
HORAS = "#,##0.0"
INTEIRO = "0"
DATA_HORA = "dd/mm/yyyy hh:mm"
DATA = "dd/mm/yyyy"

# Nome que aparece no Excel para cada coluna interna
NOMES = {
    "semana": "Semana", "inicio": "Início", "falhas": "Falhas", "mtbf_h": "MTBF (h)",
    "mttr_h": "MTTR (h)", "disponibilidade": "Disponibilidade", "backlog_semanas": "Backlog (semanas)",
    "perc_preventiva": "% preventiva", "aderencia_preventiva": "Aderência à preventiva",
    "cumprimento_programacao": "Cumprimento da programação",
    "posicao": "Posição", "tag": "TAG", "descricao": "Descrição", "tipo": "Tipo",
    "criticidade": "Criticidade", "tempo_parado_h": "Tempo parado (h)",
    "numero_os": "Nº OS", "prioridade": "Prioridade", "especialidade": "Especialidade",
    "status": "Status", "data_abertura": "Abertura", "idade_dias": "Idade (dias)",
    "horas_estimadas": "Horas estimadas", "problema": "Problema", "detalhe": "Detalhe",
    "regra": "Regra", "acao": "Ação", "linhas_afetadas": "Linhas afetadas", "exemplos": "Exemplos",
    "coluna": "Coluna", "vazios": "Vazios", "pct_vazios": "% vazios",
    "quantidade": "Quantidade",
    "id_plano": "Plano", "tarefa": "Tarefa", "periodicidade_dias": "Periodicidade (dias)",
    "ultima_execucao": "Última execução", "vencimento": "Vencimento", "situacao": "Situação",
    "dias_atraso": "Dias de atraso", "os_aberta": "OS já aberta",
    "horas_atrasadas": "Atrasadas (h)", "horas_vencendo": "Vencendo (h)",
    "horas_necessarias": "Necessárias (h)", "capacidade_h": "Capacidade (h/semana)", "ocupacao": "Ocupação",
    "id_tecnico": "Técnico", "nome": "Nome", "os_programadas": "OS programadas",
    "horas_programadas": "Horas programadas", "data": "Data", "dia": "Dia", "horas": "Horas",
    "valor": "Valor", "motivo": "Motivo", "versao": "Versão",
}

# Formato de número de cada coluna interna
FORMATOS = {
    "inicio": DATA, "falhas": INTEIRO, "mtbf_h": HORAS, "mttr_h": HORAS,
    "disponibilidade": PCT, "backlog_semanas": "0.00", "perc_preventiva": PCT,
    "aderencia_preventiva": PCT, "cumprimento_programacao": PCT,
    "tempo_parado_h": HORAS, "data_abertura": DATA_HORA, "horas_estimadas": HORAS,
    "pct_vazios": PCT,
    "ultima_execucao": DATA_HORA, "vencimento": DATA, "dias_atraso": INTEIRO, "os_aberta": INTEIRO,
    "horas_atrasadas": HORAS, "horas_vencendo": HORAS, "horas_necessarias": HORAS,
    "capacidade_h": HORAS, "ocupacao": PCT,
    "horas_programadas": HORAS, "horas": HORAS, "data": DATA, "valor": INTEIRO,
}


# ---------------------------------------------------------------------------
# Apoio: escrever e formatar
# ---------------------------------------------------------------------------

def escrever_titulo(ws, linha, texto, tamanho=12):
    celula = ws.cell(row=linha, column=1, value=texto)
    celula.font = Font(bold=True, size=tamanho)


def escrever_nota(ws, linha, texto):
    """Texto explicativo em itálico cinza, logo abaixo do título."""
    celula = ws.cell(row=linha, column=1, value=texto)
    celula.font = Font(italic=True, color="595959")


def eh_titulo_ou_nota(celula):
    """Títulos (fonte 12 ou maior) e notas (itálico) não contam para a largura da coluna."""
    return (celula.font.size or 11) >= 12 or celula.font.italic


def nao_sobrepor(grafico):
    """Título e legenda ficam fora da área do gráfico, sem cobrir as linhas."""
    grafico.title.overlay = False
    if grafico.legend is not None:
        grafico.legend.overlay = False


def grade_clara(eixo):
    """Linhas de grade em cinza claro, para não competir com os dados."""
    eixo.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill=CINZA_GRADE))


def escrever_tabela(writer, aba, tabela, linha, titulo=None, formatos_extra=None):
    """Escreve a tabela com o cabeçalho na 'linha' (contando do 1) e formata.

    Se houver título, ele vai na linha de cima. Devolve a última linha usada.
    """
    formatos = {**FORMATOS, **(formatos_extra or {})}
    colunas_internas = list(tabela.columns)
    tabela.rename(columns=NOMES).to_excel(writer, sheet_name=aba, startrow=linha - 1, index=False)
    ws = writer.sheets[aba]
    if titulo:
        escrever_titulo(ws, linha - 1, titulo)

    for numero, _ in enumerate(colunas_internas, start=1):
        celula = ws.cell(row=linha, column=numero)
        celula.font = Font(bold=True)
        celula.fill = FUNDO_CABECALHO
        celula.border = BORDA_INFERIOR

    ultima = linha + len(tabela)
    for numero, coluna in enumerate(colunas_internas, start=1):
        if coluna in formatos:
            for r in range(linha + 1, ultima + 1):
                ws.cell(row=r, column=numero).number_format = formatos[coluna]
    return ultima


def ajustar_larguras(ws, maximo=60):
    """Largura de cada coluna pelo maior texto das tabelas, com limite."""
    for coluna in ws.columns:
        textos = [str(c.value) for c in coluna if c.value is not None and not eh_titulo_ou_nota(c)]
        tamanho = max((len(t) for t in textos), default=8)
        ws.column_dimensions[get_column_letter(coluna[0].column)].width = min(max(tamanho + 2, 8), maximo)


def grafico_linha(ws, titulo, col_categorias, colunas_dados, linha_cab, linha_fim, formato_eixo, posicao):
    """Gráfico de linha: a primeira série na cor de destaque, as outras em cinza."""
    grafico = LineChart()
    grafico.title = titulo
    grafico.height, grafico.width = 7, LARGURA_GRAFICO
    for coluna in colunas_dados:
        grafico.add_data(Reference(ws, min_col=coluna, min_row=linha_cab, max_row=linha_fim), titles_from_data=True)
    grafico.set_categories(Reference(ws, min_col=col_categorias, min_row=linha_cab + 1, max_row=linha_fim))
    for i, serie in enumerate(grafico.series):
        serie.graphicalProperties.line.solidFill = COR_DESTAQUE if i == 0 else CINZA
        serie.graphicalProperties.line.width = 22000
        if i == 2:
            serie.graphicalProperties.line.dashStyle = "dash"  # distingue as duas séries cinza
        serie.smooth = False
    nao_sobrepor(grafico)
    grafico.y_axis.number_format = formato_eixo
    grafico.x_axis.delete = False
    grafico.y_axis.delete = False
    grade_clara(grafico.y_axis)
    grafico.legend.position = "t"
    if len(colunas_dados) == 1:
        grafico.legend = None
    ws.add_chart(grafico, posicao)


def grafico_barras(ws, titulo, col_categorias, col_dados, linha_cab, linha_fim, posicao):
    """Barras horizontais para ranking, na cor de destaque."""
    grafico = BarChart()
    grafico.type = "bar"
    grafico.title = titulo
    grafico.height, grafico.width = 8, 16
    grafico.add_data(Reference(ws, min_col=col_dados, min_row=linha_cab, max_row=linha_fim), titles_from_data=True)
    grafico.set_categories(Reference(ws, min_col=col_categorias, min_row=linha_cab + 1, max_row=linha_fim))
    grafico.series[0].graphicalProperties.solidFill = COR_DESTAQUE
    grafico.series[0].graphicalProperties.line.solidFill = COR_DESTAQUE
    grafico.x_axis.scaling.orientation = "maxMin"  # o pior fica em cima
    grafico.y_axis.crosses = "max"                 # e o eixo de horas fica embaixo
    nao_sobrepor(grafico)
    grafico.x_axis.delete = False
    grafico.y_axis.delete = False
    grade_clara(grafico.y_axis)
    grafico.legend = None
    ws.add_chart(grafico, posicao)


# ---------------------------------------------------------------------------
# Abas
# ---------------------------------------------------------------------------

INDICADORES_RESUMO = [
    ("falhas", "Falhas (nº)", INTEIRO),
    ("mtbf_h", "MTBF da planta (h)", HORAS),
    ("mttr_h", "MTTR da planta (h)", HORAS),
    ("disponibilidade", "Disponibilidade", PCT),
    ("backlog_semanas", "Backlog (semanas)", "0.00"),
    ("perc_preventiva", "% preventiva", PCT),
    ("aderencia_preventiva", "Aderência à preventiva", PCT),
    ("cumprimento_programacao", "Cumprimento da programação", PCT),
]


def aba_resumo(writer, semana, serie):
    aba = "Resumo"
    atual = serie.iloc[-1]
    media = serie.mean(numeric_only=True)
    quadro = pd.DataFrame({
        "Indicador": [nome for _, nome, _ in INDICADORES_RESUMO],
        "Semana": [atual[chave] for chave, _, _ in INDICADORES_RESUMO],
        "Média 12 semanas": [media[chave] for chave, _, _ in INDICADORES_RESUMO],
    })
    escrever_tabela(writer, aba, quadro, linha=5, titulo="Indicadores")
    ws = writer.sheets[aba]
    # Cada linha do quadro tem o seu formato (a média de falhas ganha uma casa decimal)
    for i, (_, _, formato) in enumerate(INDICADORES_RESUMO):
        ws.cell(row=6 + i, column=2).number_format = formato
        ws.cell(row=6 + i, column=3).number_format = "0.0" if formato == INTEIRO else formato

    escrever_titulo(ws, 1, "Relatório semanal de PCM - Lubrificantes Serra Azul (fictícia)", tamanho=14)
    fim = semana["fim"] - pd.Timedelta(days=1)
    escrever_nota(ws, 2, f"Semana {semana['rotulo']}: {semana['inicio']:%d/%m/%Y} a {fim:%d/%m/%Y}. "
                         "Dados 100% sintéticos.")

    linha_serie = 17
    ultima = escrever_tabela(writer, aba, serie, linha=linha_serie, titulo="Últimas 12 semanas")
    colunas = list(serie.columns)

    def numero(coluna):
        return colunas.index(coluna) + 1

    # Os três gráficos ficam empilhados à direita das tabelas
    coluna_graficos = get_column_letter(len(colunas) + 2)
    grafico_linha(ws, "Disponibilidade da planta", numero("semana"), [numero("disponibilidade")],
                  linha_serie, ultima, "0.0%", f"{coluna_graficos}2")
    grafico_linha(ws, "Aderência, cumprimento e % preventiva", numero("semana"),
                  [numero("aderencia_preventiva"), numero("cumprimento_programacao"), numero("perc_preventiva")],
                  linha_serie, ultima, "0%", f"{coluna_graficos}17")
    grafico_linha(ws, "Backlog (semanas)", numero("semana"), [numero("backlog_semanas")],
                  linha_serie, ultima, "0.0", f"{coluna_graficos}33")
    ajustar_larguras(ws)


def aba_equipamentos(writer, ranking, periodo):
    aba = "Equipamentos"
    tabela = ranking.sort_values(["disponibilidade", "falhas"], ascending=[True, False]).reset_index(drop=True)
    tabela.insert(0, "posicao", range(1, len(tabela) + 1))
    colunas = ["posicao", "tag", "descricao", "tipo", "criticidade", "falhas",
               "mtbf_h", "mttr_h", "tempo_parado_h", "disponibilidade"]
    tabela = tabela[colunas]
    ultima = escrever_tabela(writer, aba, tabela, linha=4, titulo="Ranking por disponibilidade (pior primeiro)")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Equipamentos", tamanho=14)
    escrever_nota(ws, 2, f"Período: {periodo[0]:%d/%m/%Y} a {periodo[1] - pd.Timedelta(days=1):%d/%m/%Y} "
                         "(histórico completo). Falha = corretiva com parada.")
    # Gráfico dos 10 piores, pelo tempo parado, à direita da tabela
    grafico_barras(ws, "10 equipamentos com mais horas paradas", colunas.index("tag") + 1,
                   colunas.index("tempo_parado_h") + 1, 4, min(4 + 10, ultima),
                   f"{get_column_letter(len(colunas) + 2)}4")
    ajustar_larguras(ws)


def aba_backlog(writer, resumo, lista, momento):
    aba = "Backlog"
    horas = {c: HORAS for c in resumo.columns if c.endswith("(h)") or c.endswith("(h/semana)")}
    ultima = escrever_tabela(writer, aba, resumo, linha=4, titulo="Horas em aberto por especialidade e prioridade",
                             formatos_extra={**horas, "Backlog (semanas)": "0.00"})
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Backlog", tamanho=14)
    escrever_nota(ws, 2, f"OS em aberto em {momento:%d/%m/%Y %H:%M}: {len(lista)} OS, "
                         f"{lista['horas_estimadas'].sum():,.1f} h estimadas.")
    escrever_tabela(writer, aba, lista, linha=ultima + 4, titulo="OS em aberto (prioridade e idade)")
    ajustar_larguras(ws)


def aba_preventivas(writer, horas, lista, referencia):
    aba = "Preventivas"
    ultima = escrever_tabela(writer, aba, horas, linha=4,
                             titulo="Horas de preventiva da semana x capacidade da equipe")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Preventivas da semana", tamanho=14)
    fim = referencia + pd.Timedelta(days=6)
    atrasadas = (lista["situacao"] == "Atrasada").sum()
    vencendo = (lista["situacao"] == "Vencendo").sum()
    escrever_nota(ws, 2, f"Semana de {referencia:%d/%m/%Y} a {fim:%d/%m/%Y}: {atrasadas} atrasadas e "
                         f"{vencendo} vencendo. A capacidade é dividida com corretivas e melhorias.")
    escrever_tabela(writer, aba, lista, linha=ultima + 4,
                    titulo="Planos atrasados e vencendo (vencimento = última execução + periodicidade)")
    ajustar_larguras(ws)


def aba_qualidade(writer, problemas):
    aba = "Qualidade dos dados"
    contagem = problemas.groupby("problema").size().rename("quantidade").reset_index()
    ultima = escrever_tabela(writer, aba, contagem, linha=4, titulo="Resumo")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Qualidade dos dados", tamanho=14)
    escrever_nota(ws, 2, "OS com problemas que precisam ser corrigidos no sistema de origem.")
    escrever_tabela(writer, aba, problemas, linha=ultima + 4, titulo="OS a corrigir")
    ajustar_larguras(ws)


def aba_log(writer, log, diagnostico, totais):
    aba = "Log"
    ultima = escrever_tabela(writer, aba, log, linha=4, titulo="Transformações aplicadas")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Log de limpeza", tamanho=14)
    escrever_nota(ws, 2, totais)
    escrever_tabela(writer, aba, diagnostico, linha=ultima + 4, titulo="Diagnóstico inicial (dados brutos)")
    ajustar_larguras(ws, maximo=80)


# ---------------------------------------------------------------------------
# Programação semanal (Fase 3): arquivo separado
# ---------------------------------------------------------------------------

def aba_comparacao(writer, comparacao, rotulo, inicio):
    aba = "Comparação"
    escrever_tabela(writer, aba, comparacao, linha=5, titulo="Regra simples x otimização")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, f"Programação semanal {rotulo}", tamanho=14)
    fim = inicio + pd.Timedelta(days=5)
    escrever_nota(ws, 2, f"Semana de {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}. Capacidade programável: 80% das "
                         "44 h de cada técnico. Valor da OS = peso da prioridade x peso da criticidade.")
    formato_linha = {"Horas programadas": HORAS, "% do valor possível": PCT}
    for r in range(6, 6 + len(comparacao)):
        formato = formato_linha.get(ws.cell(row=r, column=1).value, INTEIRO)
        for c in range(2, 2 + len(comparacao.columns) - 1):
            ws.cell(row=r, column=c).number_format = formato
    ajustar_larguras(ws)


def aba_por_tecnico(writer, aba, resumo, detalhe):
    ultima = escrever_tabela(writer, aba, resumo, linha=4, titulo="Carga por técnico")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, aba, tamanho=14)
    escrever_nota(ws, 2, "OS de cada técnico na ordem de execução: prioridade, criticidade e idade.")
    escrever_tabela(writer, aba, detalhe, linha=ultima + 4, titulo="OS programadas por técnico")
    ajustar_larguras(ws)


def aba_por_dia(writer, aba, por_dia):
    # Grade técnico x dia com as horas, para ver a semana de relance
    grade = por_dia.pivot_table(index=["id_tecnico", "nome"], columns="dia", values="horas",
                                aggfunc="sum", fill_value=0, sort=False).reset_index()
    grade.columns.name = None
    dias = [c for c in grade.columns if c not in ("id_tecnico", "nome")]
    ultima = escrever_tabela(writer, aba, grade, linha=4, titulo="Horas por técnico e dia",
                             formatos_extra={d: HORAS for d in dias})
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, aba, tamanho=14)
    escrever_nota(ws, 2, "Uma OS pode começar num dia e terminar no seguinte.")
    escrever_tabela(writer, aba, por_dia, linha=ultima + 4, titulo="Programação detalhada")
    ajustar_larguras(ws)


def gerar_programacao(caminho, rotulo, inicio, comparacao, versoes, nao_programadas):
    """Excel da programação: comparação, cada versão por técnico e por dia, e o que ficou de fora.

    versoes: {"V1": (resumo, detalhe, por_dia), "V2": (...)}
    """
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        aba_comparacao(writer, comparacao, rotulo, inicio)
        for sigla, (resumo, detalhe, por_dia) in versoes.items():
            aba_por_tecnico(writer, f"{sigla} Por técnico", resumo, detalhe)
            aba_por_dia(writer, f"{sigla} Por dia", por_dia)
        escrever_tabela(writer, "Não programadas", nao_programadas, linha=4, titulo="OS que ficaram de fora")
        ws = writer.sheets["Não programadas"]
        escrever_titulo(ws, 1, "Não programadas", tamanho=14)
        escrever_nota(ws, 2, "OS candidatas que não couberam na semana, em cada versão, com o motivo.")
        ajustar_larguras(ws)


# ---------------------------------------------------------------------------
# Relatório completo
# ---------------------------------------------------------------------------

def gerar_relatorio(caminho, semana, serie, ranking, periodo, backlog_resumo, backlog_lista,
                    preventivas_horas, preventivas_lista, problemas, log, diagnostico, totais):
    """Cria o arquivo Excel com as 6 abas."""
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        aba_resumo(writer, semana, serie)
        aba_equipamentos(writer, ranking, periodo)
        aba_backlog(writer, backlog_resumo, backlog_lista, semana["fim"])
        aba_preventivas(writer, preventivas_horas, preventivas_lista, semana["fim"])
        aba_qualidade(writer, problemas)
        aba_log(writer, log, diagnostico, totais)
