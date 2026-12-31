"""
Relatórios em Excel do Mini-PCM, feitos para o programador de PCM.

Relatório semanal (Fases 1, 2 e 4): Resumo, Equipamentos, O que mais quebra, Backlog, Preventivas,
Inspeções legais (NRs), Qualidade dos dados (só o que é novo), Qualidade (histórico) e Log.
Programação (Fase 3): Para decidir, Por técnico, Por dia e Comparação.
Histórico de manutenções: Ficha por equipamento, Linha do tempo e Causas e custo.
Visual sóbrio: cabeçalho cinza, uma cor de destaque só nos gráficos,
números com formato (%, horas, datas) e alinhados à direita.
"""

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src import calendario
from src import configuracao as cfg
from src.inspecoes import DEPOIS
from src.programacao import AGUARDANDO_PECA

COR_DESTAQUE = "1F4E79"   # azul escuro: a única cor de destaque
CINZA = "A6A6A6"
CINZA_GRADE = "D9D9D9"
LARGURA_GRAFICO = 22      # cm
FUNDO_CABECALHO = PatternFill("solid", fgColor="F2F2F2")
BORDA_INFERIOR = Border(bottom=Side(style="thin", color="808080"))

PCT = "0.0%"
HORAS = "#,##0.0"
INTEIRO = "0"
DINHEIRO = "#,##0.00"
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
    "turno": "Turno", "id_tecnico": "Técnico", "nome": "Nome", "os_programadas": "OS programadas",
    "horas_programadas": "Horas programadas", "data": "Data", "dia": "Dia", "horas": "Horas",
    "valor": "Valor", "motivo": "Motivo", "versao": "Versão",
    "data_fim": "Fim", "observacao": "Observação", "novos_semana": "Novos na semana", "historico": "No histórico",
    "assunto": "Assunto", "data_prometida": "Data prometida", "dia_fixo": "Dia prometido",
    "onde_ver": "Onde ver", "base_mtbf": "Base do MTBF",
    "prioridade_efetiva": "Prioridade com idade", "executantes": "Técnicos na OS",
    "horas_por_tecnico": "Horas por técnico",
    "componente": "Componente", "corretivas": "Corretivas", "ultima": "Última", "repetida": "Falha repetida",
    "os_conferidas": "OS conferidas", "acertos": "Acertos", "acerto": "% de acerto", "campo": "Campo",
    "falhas_no_teste": "Falhas no teste", "falhas_pegas": "Falhas pegas", "falhas_perdidas": "Falhas perdidas",
    "alarmes": "Alarmes", "alarmes_falsos": "Alarmes falsos", "pct_falhas_pegas": "% das falhas pegas",
    "pct_alarmes_certos": "% dos alarmes certos", "modo": "Modo de falha", "regra_alerta": "Regra de alerta",
    "casos_treino": "Casos no treino", "falhas_treino": "Falhas no treino", "pct_falha": "% de falha",
    "variavel": "Variável", "regra_real": "Regra real (página da base)", "limites_da_arvore": "Limites da árvore",
    "causa_falha": "Causa da falha", "principal_causa": "Principal causa",
    "pct_principal": "% das horas na principal causa", "custo_material": "Custo de material (R$)",
    "custo_em_aberto": "Desse custo, em OS em aberto (R$)", "custo_zero": "OS com custo zero",
    "custo_vazio": "OS com custo vazio", "total_os": "Total de OS", "parada_equipamento": "Parou?",
    "parado_relogio_h": "Parado no relógio (h)", "pct_total": "% do total", "pct_acumulado": "% acumulado",
    "falhas_sem_duracao": "Falhas sem duração",
    "inspecao_legal": "Inspeção legal (NRs)", "dias_para_vencer": "Dias para vencer",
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
    "horas_programadas": HORAS, "horas": HORAS, "horas_por_tecnico": HORAS, "data": DATA, "valor": INTEIRO,
    "pct_falhas_pegas": PCT, "pct_alarmes_certos": PCT, "pct_falha": PCT,
    "corretivas": INTEIRO, "ultima": DATA_HORA, "acertos": INTEIRO, "acerto": PCT, "os_conferidas": INTEIRO,
    "data_fim": DATA_HORA, "novos_semana": INTEIRO, "historico": INTEIRO, "data_prometida": DATA,
    "custo_material": DINHEIRO, "custo_em_aberto": DINHEIRO, "custo_zero": INTEIRO, "custo_vazio": INTEIRO,
    "total_os": INTEIRO, "parado_relogio_h": HORAS, "pct_principal": PCT, "pct_total": PCT,
    "pct_acumulado": PCT, "falhas_sem_duracao": INTEIRO, "dias_para_vencer": INTEIRO,
}

DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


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


def tirar_caracteres_invalidos(tabela):
    """Tira caracteres de controle que o Excel não aceita (vêm de textos colados no sistema)."""
    def limpar(valor):
        return ILLEGAL_CHARACTERS_RE.sub(" ", valor) if isinstance(valor, str) else valor

    # duas colunas podem ter o mesmo nome no relatório: trabalha pela posição
    return pd.concat([tabela.iloc[:, i].map(limpar, na_action="ignore")
                      if tabela.dtypes.iloc[i] in ("object", "str", "string") else tabela.iloc[:, i]
                      for i in range(tabela.shape[1])], axis=1)


def formula_vira_texto(celula):
    """O projeto não grava fórmulas: '=...' só pode ter vindo de um texto digitado na OS."""
    if celula.data_type in ("f", "e"):
        celula.data_type = "s"
        celula.quotePrefix = True   # continua texto mesmo se alguém editar a célula


def escrever_tabela(writer, aba, tabela, linha, titulo=None, formatos_extra=None):
    """Escreve a tabela com o cabeçalho na 'linha' (contando do 1) e formata.

    Se houver título, ele vai na linha de cima. Devolve a última linha usada.
    """
    formatos = {**FORMATOS, **(formatos_extra or {})}
    colunas_internas = list(tabela.columns)
    tirar_caracteres_invalidos(tabela).rename(columns=NOMES).to_excel(writer, sheet_name=aba, startrow=linha - 1, index=False)
    ws = writer.sheets[aba]
    if titulo:
        escrever_titulo(ws, linha - 1, titulo)

    for numero, _ in enumerate(colunas_internas, start=1):
        celula = ws.cell(row=linha, column=numero)
        celula.font = Font(bold=True)
        celula.fill = FUNDO_CABECALHO
        celula.border = BORDA_INFERIOR

    ultima = linha + len(tabela)
    for celulas in ws.iter_rows(min_row=linha + 1, max_row=ultima, max_col=len(colunas_internas)):
        for celula in celulas:
            formula_vira_texto(celula)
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
    ("falhas", "Falhas (nº; 12 semanas = média por semana)", INTEIRO),
    ("mtbf_h", "MTBF da planta (h)", HORAS),
    ("mttr_h", "MTTR da planta (h)", HORAS),
    ("disponibilidade", "Disponibilidade", PCT),
    ("backlog_semanas", "Backlog (semanas)", "0.00"),
    ("perc_preventiva", "% preventiva", PCT),
    ("aderencia_preventiva", "Aderência à preventiva", PCT),
    ("cumprimento_programacao", "Cumprimento da programação", PCT),
]


def aba_resumo(writer, semana, serie, periodo_12):
    """periodo_12: indicadores das 12 semanas JUNTAS (somando falhas e horas), não a média das semanas."""
    aba = "Resumo"
    atual = serie.iloc[-1]
    quadro = pd.DataFrame({
        "Indicador": [nome for _, nome, _ in INDICADORES_RESUMO],
        "Semana": [atual[chave] for chave, _, _ in INDICADORES_RESUMO],
        "Últimas 12 semanas": [periodo_12[chave] for chave, _, _ in INDICADORES_RESUMO],
    })
    escrever_tabela(writer, aba, quadro, linha=5, titulo="Indicadores")
    ws = writer.sheets[aba]
    # Ao lado do indicador que o dado ruim distorce (nada, se estiver tudo certo)
    for i, (chave, _, _) in enumerate(INDICADORES_RESUMO):
        if chave in semana.get("observacoes", {}):
            ws.cell(row=6 + i, column=4, value=semana["observacoes"][chave]).font = Font(italic=True, color="595959")
    # Cada linha do quadro tem o seu formato (a média de falhas ganha uma casa decimal)
    for i, (_, _, formato) in enumerate(INDICADORES_RESUMO):
        ws.cell(row=6 + i, column=2).number_format = formato
        ws.cell(row=6 + i, column=3).number_format = "0.0" if formato == INTEIRO else formato

    escrever_titulo(ws, 1, f"Relatório semanal de PCM - {cfg.NOME_PLANTA}", tamanho=14)
    fim = semana["fim"] - pd.Timedelta(days=1)
    escrever_nota(ws, 2, f"Semana {semana['rotulo']}: {semana['inicio']:%d/%m/%Y} a {fim:%d/%m/%Y}. "
                         f"{cfg.AVISO_DADOS}".strip())
    escrever_nota(ws, 3, f"MTBF e disponibilidade em horas de operação (seg a {DIAS[cfg.DIAS_DE_OPERACAO - 1].lower()}, "
                         f"{cfg.HORA_INICIO:02d}h às {cfg.HORA_FIM}h). Numa semana há "
                         "poucas falhas: para tendência, use a coluna das 12 semanas.")

    na_semana, no_periodo = semana["ressalvas"]["semana"], semana["ressalvas"]["periodo"]
    linha_nota = 6 + len(INDICADORES_RESUMO) + 1
    escrever_nota(ws, linha_nota,
                  f"Falhas sem duração registrada: {na_semana['sem_duracao']} na semana, {no_periodo['sem_duracao']} "
                  "nas 12 semanas. Contam como falha, mas ficam fora do tempo parado e do MTTR.")
    escrever_nota(ws, linha_nota + 1,
                  f"Falhas em TAG fora do cadastro: {na_semana['fora_do_cadastro']} na semana, "
                  f"{no_periodo['fora_do_cadastro']} nas 12 semanas. Não entram nos indicadores até a TAG ser corrigida.")
    pecas = semana.get("falta_de_peca")
    escrever_nota(ws, linha_nota + 2, f"Falta de peça: {pecas}. Lista na aba 'Para decidir' da programação." if pecas
                  else "Falta de peça: nenhuma OS.")

    # Uma linha por problema encontrado nos dados (nenhuma, se estiver tudo certo)
    avisos = semana.get("avisos_dados", [])
    for i, texto in enumerate(avisos, start=3):
        escrever_nota(ws, linha_nota + i, "ATENÇÃO, dados a conferir. " + texto)

    linha_serie = linha_nota + 5 + len(avisos)   # uma linha em branco, o título e o cabeçalho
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
    colunas = ["posicao", "tag", "descricao", "tipo", "criticidade", "falhas", "base_mtbf",
               "mtbf_h", "mttr_h", "tempo_parado_h", "disponibilidade"]
    tabela = tabela[colunas]
    ultima = escrever_tabela(writer, aba, tabela, linha=4, titulo="Ranking por disponibilidade (pior primeiro)")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Equipamentos", tamanho=14)
    escrever_nota(ws, 2, f"Período: {periodo[0]:%d/%m/%Y} a {periodo[1] - pd.Timedelta(days=1):%d/%m/%Y} "
                         "(histórico completo). Falha = corretiva com parada. Horas de operação.")
    escrever_nota(ws, 3, "Base do MTBF = 'poucas falhas' quando há menos de 10: o número pode errar mais de 30%.")
    # Gráfico dos 10 piores, pelo tempo parado, à direita da tabela
    grafico_barras(ws, "10 equipamentos com mais horas paradas", colunas.index("tag") + 1,
                   colunas.index("tempo_parado_h") + 1, 4, min(4 + 10, ultima),
                   f"{get_column_letter(len(colunas) + 2)}4")
    ajustar_larguras(ws)


def aba_o_que_mais_quebra(writer, tabela, sem_componente, fim, dias, minimo):
    """Fase 4: o que mais quebra, por equipamento e componente, lido das descrições das OS."""
    aba = "O que mais quebra"
    repetidas = tabela[tabela["repetida"] == "Sim"].drop(columns="repetida")
    ultima = escrever_tabela(writer, aba, repetidas, linha=5,
                             titulo=f"Falhas repetidas: {minimo} ou mais corretivas no mesmo componente")
    ws = writer.sheets[aba]
    inicio = fim - pd.Timedelta(days=dias)
    escrever_titulo(ws, 1, "O que mais quebra", tamanho=14)
    escrever_nota(ws, 2, f"Corretivas de {inicio:%d/%m/%Y} a {fim - pd.Timedelta(days=1):%d/%m/%Y} ({dias} dias), "
                         "com componente, problema e ação lidos da descrição livre pelo classificador.")
    escrever_nota(ws, 3, f"{len(repetidas)} falhas repetidas pedem análise de causa. {sem_componente} corretivas "
                         "não citam o componente (falha sem causa aparente ou descrição inútil).")
    escrever_tabela(writer, aba, tabela.drop(columns="repetida"), linha=ultima + 4,
                    titulo="Todas as corretivas do período, por equipamento e componente")
    ajustar_larguras(ws)


def aba_backlog(writer, resumo, lista, momento):
    aba = "Backlog"
    horas = {c: HORAS for c in resumo.columns if c.endswith("(h)") or c.endswith("(h/semana)")}
    ultima = escrever_tabela(writer, aba, resumo, linha=4, titulo="Horas em aberto por especialidade e prioridade",
                             formatos_extra={**horas, "Backlog (semanas)": "0.00"})
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Backlog", tamanho=14)
    sem_horas = (~(lista["horas_estimadas"] > 0)).sum()
    aviso = f" ATENÇÃO: {sem_horas} OS sem horas previstas somam zero, e o backlog real é maior." if sem_horas else ""
    escrever_nota(ws, 2, f"OS em aberto em {momento:%d/%m/%Y %H:%M}: {len(lista)} OS, "
                         f"{lista['horas_estimadas'].sum():,.1f} h estimadas.{aviso}")
    escrever_tabela(writer, aba, lista, linha=ultima + 4, titulo="OS em aberto (prioridade e idade)")
    ajustar_larguras(ws)


def aba_preventivas(writer, horas, lista, referencia, aviso=""):
    aba = "Preventivas"
    ultima = escrever_tabela(writer, aba, horas, linha=4,
                             titulo="Horas de preventiva da semana x capacidade da equipe")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Preventivas da semana", tamanho=14)
    fim = referencia + pd.Timedelta(days=6)
    atrasadas = (lista["situacao"] == "Atrasada").sum()
    vencendo = (lista["situacao"] == "Vencendo").sum()
    escrever_nota(ws, 2, f"Semana de {referencia:%d/%m/%Y} a {fim:%d/%m/%Y}: {atrasadas} atrasadas e "
                         f"{vencendo} vencendo. A capacidade é dividida com corretivas e melhorias."
                         + (f" ATENÇÃO. {aviso}" if aviso else ""))
    escrever_tabela(writer, aba, lista, linha=ultima + 4,
                    titulo="Planos atrasados e vencendo (vencimento = última execução + periodicidade)")
    ajustar_larguras(ws)


def aba_inspecoes_legais(writer, resumo, tabela, aviso, exportacao):
    """Vencidas primeiro, depois as de vencimento desconhecido e as que vencem em 30, 60 e 90 dias."""
    aba = "Inspeções legais (NRs)"
    ultima = escrever_tabela(writer, aba, resumo, linha=6, titulo="Resumo")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, aba, tamanho=14)
    escrever_nota(ws, 2, f"Prazos contados a partir da exportação ({exportacao:%d/%m/%Y}). Vencimento = última execução + "
                         "periodicidade do plano. Dias para vencer negativo = já venceu.")
    escrever_nota(ws, 3, "Quais planos são inspeção legal (NRs), e com que prazo, é definição do Profissional Habilitado: este "
                         "controle só lê a coluna 'inspeção legal (NRs)' de plano_preventiva.csv. Na programação, têm "
                         f"prioridade as vencidas, as de vencimento desconhecido e as que vencem em até {cfg.DIAS_PRIORIDADE_LEGAL} dias.")
    if aviso:
        escrever_nota(ws, 4, f"ATENÇÃO. {aviso}.")
    ate_90_dias = tabela[tabela["situacao"] != DEPOIS]
    escrever_tabela(writer, aba, ate_90_dias, linha=ultima + 4,
                    titulo="Vencidas, com vencimento desconhecido e que vencem em até 90 dias")
    ajustar_larguras(ws)


def aba_qualidade(writer, problemas, novos):
    # Resumo: quantos são novos na semana e quantos existem no histórico
    contagem = pd.DataFrame({
        "novos_semana": novos.groupby("problema").size(),
        "historico": problemas.groupby("problema").size(),
    }).fillna(0).astype(int).rename_axis("problema").reset_index()

    aba = "Qualidade dos dados"
    ultima = escrever_tabela(writer, aba, contagem, linha=4, titulo="Resumo")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Qualidade dos dados", tamanho=14)
    escrever_nota(ws, 2, f"{len(novos)} problemas novos (OS abertas ou concluídas na semana) para corrigir "
                         "no sistema de origem. Os anteriores estão na aba 'Qualidade (histórico)'.")
    escrever_tabela(writer, aba, novos, linha=ultima + 4, titulo="OS a corrigir nesta semana")
    ajustar_larguras(ws)

    aba = "Qualidade (histórico)"
    escrever_tabela(writer, aba, problemas, linha=4, titulo="Todas as OS com problema nos dados")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, aba, tamanho=14)
    escrever_nota(ws, 2, "Referência: problemas de semanas anteriores, que já apareceram em relatórios passados.")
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

def aba_para_decidir(writer, decisoes, outros, rotulo, inicio, versao, ultimo_dia=5, falta_de_peca=""):
    """Primeira aba: só o que a ferramenta não resolve e depende do programador.

    ultimo_dia: 5 = a semana vai até sábado; 6 = até domingo.
    falta_de_peca: quantas OS e horas estão paradas por falta de peça (pecas.resumo).
    """
    resumo = decisoes.groupby("assunto", sort=False).size().rename("quantidade").reset_index()
    resumo["onde_ver"] = "lista abaixo"
    if falta_de_peca:
        resumo.loc[resumo["assunto"] == AGUARDANDO_PECA, "onde_ver"] = f"lista abaixo. No total: {falta_de_peca}"
    resumo = pd.concat([resumo, outros], ignore_index=True)

    aba = "Para decidir"
    ultima = escrever_tabela(writer, aba, resumo, linha=5, titulo="Resumo")
    ws = writer.sheets[aba]
    fim = inicio + pd.Timedelta(days=ultimo_dia)
    escrever_titulo(ws, 1, f"Programação {rotulo}: o que depende de você", tamanho=14)
    escrever_nota(ws, 2, f"Semana de {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}. A programação já está montada "
                         f"({versao}) nas abas 'Por técnico' e 'Por dia'.")
    escrever_nota(ws, 3, "Aqui ficam só os itens que a ferramenta não decide sozinha, do mais urgente para o menos.")
    escrever_tabela(writer, aba, decisoes, linha=ultima + 4, titulo="Itens para decidir")
    ajustar_larguras(ws)


def aba_por_tecnico(writer, aba, resumo, detalhe):
    detalhe = detalhe.drop(columns=["dias", "ordem_de_entrada"], errors="ignore")   # uso interno
    if "inspecao_legal" in detalhe.columns:
        detalhe = detalhe.assign(inspecao_legal=detalhe["inspecao_legal"].map({True: "Sim", False: ""}))
    detalhe = detalhe.assign(dia_fixo=detalhe["dia_fixo"].map(lambda d: "" if pd.isna(d) else DIAS[int(d)]))
    ultima = escrever_tabela(writer, aba, resumo, linha=4, titulo="Carga por técnico")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, aba, tamanho=14)
    escrever_nota(ws, 2, "OS de cada técnico na ordem da regra: prioridade com idade, criticidade e idade. "
                         "'Dia prometido' preenchido = OS que já tinha data combinada.")
    escrever_nota(ws, 3, "Prioridade com idade: a OS sobe 1 nível a cada 4 semanas na fila, até P2. "
                         "OS de dupla aparece nos dois técnicos, cada um com metade das horas.")
    escrever_tabela(writer, aba, detalhe, linha=ultima + 4, titulo="OS programadas por técnico")
    ajustar_larguras(ws)


def aba_por_dia(writer, aba, por_dia):
    com_escala = "turno" in por_dia.columns
    # Grade técnico x dia com as horas, para ver a semana de relance
    grade = por_dia.pivot_table(index=["id_tecnico", "nome"], columns="dia", values="horas",
                                aggfunc="sum", fill_value=0, sort=False).reset_index()
    grade.columns.name = None
    dias = [d for d in DIAS if d in grade.columns]
    grade = grade[["id_tecnico", "nome"] + dias]
    ultima = escrever_tabela(writer, aba, grade, linha=4, titulo="Horas por técnico e dia",
                             formatos_extra={d: HORAS for d in dias})
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, aba, tamanho=14)
    escrever_nota(ws, 2, "OS com data prometida ficam no dia prometido; as outras ocupam os horários livres. "
                         "Uma OS pode continuar em outro dia."
                         + (" O turno que atravessa a meia-noite fica no dia em que começa." if com_escala else ""))
    escrever_tabela(writer, aba, por_dia, linha=ultima + 4, titulo="Programação detalhada")
    ajustar_larguras(ws)


def aba_comparacao(writer, comparacao, resumos, jornada_txt):
    aba = "Comparação"
    ultima = escrever_tabela(writer, aba, comparacao, linha=5, titulo="Regra simples x otimização")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Comparação das duas versões", tamanho=14)
    escrever_nota(ws, 2, "As OS prometidas entram iguais nas duas; elas só diferem no resto das horas. "
                         f"Capacidade programável: {cfg.FRACAO_PROGRAMAVEL:.0%} {jornada_txt}. Valor da OS = peso da prioridade x peso da criticidade.")
    escrever_nota(ws, 3, "A otimização garante primeiro as OS de prioridade 1, depois as inspeções legais (NRs) "
                         f"vencidas, de vencimento desconhecido ou que vencem em até {cfg.DIAS_PRIORIDADE_LEGAL} dias, as de prioridade 2 e só então o valor total.")
    formato_linha = {"Horas programadas": HORAS, "% do valor possível": PCT}
    for r in range(6, 6 + len(comparacao)):
        formato = formato_linha.get(ws.cell(row=r, column=1).value, INTEIRO)
        for c in range(2, 2 + len(comparacao.columns) - 1):
            ws.cell(row=r, column=c).number_format = formato
    for nome, resumo in resumos.items():
        ultima = escrever_tabela(writer, aba, resumo, linha=ultima + 4, titulo=f"Carga por técnico: {nome}")
    ajustar_larguras(ws)


def gerar_programacao(caminho, rotulo, inicio, versao, decisoes, outros, resumo, detalhe, por_dia,
                      comparacao, resumos, ultimo_dia=5, com_escala=False, falta_de_peca=""):
    """Excel da programação, na ordem em que o programador usa:
    o que decidir, a semana por técnico e por dia, e por último a comparação das versões.
    """
    jornada_txt = "das horas da escala de cada técnico" if com_escala else f"das {sum(cfg.JORNADA_DIA)} h"
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        aba_para_decidir(writer, decisoes, outros, rotulo, inicio, versao, ultimo_dia, falta_de_peca)
        aba_por_tecnico(writer, "Por técnico", resumo, detalhe)
        aba_por_dia(writer, "Por dia", por_dia)
        aba_comparacao(writer, comparacao, resumos, jornada_txt)


# ---------------------------------------------------------------------------
# Relatório completo
# ---------------------------------------------------------------------------

def gerar_relatorio(caminho, semana, serie, periodo_12, ranking, periodo, backlog_resumo, backlog_lista,
                    preventivas_horas, preventivas_lista, problemas, problemas_semana, log, diagnostico, totais,
                    inspecoes_legais, mais_quebra):
    """Cria o arquivo Excel com as 9 abas.

    inspecoes_legais: (resumo, tabela, aviso) de src/inspecoes.py.
    mais_quebra: (tabela, sem_componente, dias, minimo) da Fase 4.
    """
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        aba_resumo(writer, semana, serie, periodo_12)
        aba_equipamentos(writer, ranking, periodo)
        tabela, sem_componente, dias, minimo = mais_quebra
        aba_o_que_mais_quebra(writer, tabela, sem_componente, semana["fim"], dias, minimo)
        aba_backlog(writer, backlog_resumo, backlog_lista, semana["fim"])
        aba_preventivas(writer, preventivas_horas, preventivas_lista, semana["programada"],
                         semana.get("aviso_preventivas", ""))
        aba_inspecoes_legais(writer, *inspecoes_legais, semana["exportacao"])
        aba_qualidade(writer, problemas, problemas_semana)
        aba_log(writer, log, diagnostico, totais)


# ---------------------------------------------------------------------------
# Histórico de manutenções: arquivo separado
# ---------------------------------------------------------------------------

def numero_br(valor, casas=0):
    """1234.5 -> '1.234,50': o Python escreve milhar com vírgula, então os dois são trocados."""
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def nota_custo(custo_status):
    """Frase com o custo total e quantas OS estão sem custo."""
    total = custo_status.iloc[-1]   # a última linha é o total
    return (f"Custo de material: R$ {numero_br(total['custo_material'], 2)} em {numero_br(total['total_os'])} OS. "
            f"{numero_br(total['custo_zero'])} têm custo zero e {numero_br(total['custo_vazio'])} têm custo vazio: "
            "não dá para saber se não houve material ou se ninguém lançou.")


def aba_ficha(writer, historico):
    aba = "Ficha por equipamento"
    ficha = historico["ficha"]
    ultima = escrever_tabela(writer, aba, ficha, linha=7, titulo="Do que mais parou para o que menos parou")
    ws = writer.sheets[aba]
    inicio, fim = historico["periodo"]
    escrever_titulo(ws, 1, f"Histórico de manutenções - {cfg.NOME_PLANTA}", tamanho=14)
    escrever_nota(ws, 2, f"Falhas, horas paradas, MTBF e MTTR de {inicio:%d/%m/%Y} a "
                         f"{fim - pd.Timedelta(days=1):%d/%m/%Y}, em horas de operação: os mesmos números da aba "
                         f"Equipamentos do relatório semanal. {cfg.AVISO_DADOS}".strip())
    escrever_nota(ws, 3, nota_custo(historico["custo_status"]))
    escrever_nota(ws, 4, "Principal causa = a que somou mais horas paradas no equipamento. "
                         f"Com 'poucas falhas' (menos de {cfg.MINIMO_FALHAS_MTBF}), o MTBF e a causa são só indício.")
    if historico["depois_do_periodo"]:
        escrever_nota(ws, 5, f"{numero_br(historico['depois_do_periodo'])} OS abertas depois do período entram no "
                             "total de OS e no custo, mas não nas falhas nem nas horas paradas.")
    ws.auto_filter.ref = f"A7:{get_column_letter(len(ficha.columns))}{ultima}"
    ws.freeze_panes = "B8"
    ajustar_larguras(ws)


def aba_linha_do_tempo(writer, historico, removidas):
    aba = "Linha do tempo"
    linha_do_tempo = historico["linha_do_tempo"]
    ultima = escrever_tabela(writer, aba, linha_do_tempo, linha=5)
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Linha do tempo", tamanho=14)
    escrever_nota(ws, 2, f"{numero_br(len(linha_do_tempo))} OS, todas as da base tratada. Use o filtro da coluna TAG "
                         f"para ver um equipamento. {removidas} linhas duplicadas saíram na limpeza: a lista está na "
                         "aba Qualidade (histórico) do relatório semanal.")
    if calendario.sempre_em_operacao():
        escrever_nota(ws, 3, "Parado no relógio = como está na OS. A planta opera 24 h por dia: só passa das horas "
                             "paradas da ficha quando duas OS são da mesma parada ou ela continua depois do período.")
    else:
        escrever_nota(ws, 3, "Parado no relógio = como está na OS, com noite e domingo. Por isso pode passar das "
                             "horas paradas da ficha, que contam só o horário de operação.")
    ws.auto_filter.ref = f"A5:{get_column_letter(len(linha_do_tempo.columns))}{ultima}"
    ws.freeze_panes = "D6"
    ajustar_larguras(ws)


def aba_causas_e_custo(writer, historico):
    aba = "Causas e custo"
    causas, custos = historico["causas"], historico["custos"]
    fim_causas = escrever_tabela(writer, aba, causas, linha=6, titulo="Causas por horas paradas")
    ws = writer.sheets[aba]
    escrever_titulo(ws, 1, "Causas e custo", tamanho=14)
    texto = ("Horas paradas em horas de operação. 'Não informada' = campo vazio; 'desconhecida' = causa procurada e "
             "não encontrada. Corretivas = todas, com ou sem parada, menos as canceladas.")
    if historico["falhas_fora_do_cadastro"]:
        texto += (f" {historico['falhas_fora_do_cadastro']} falhas em TAG fora do cadastro não entram nas falhas nem "
                  "nas horas, como no relatório semanal.")
    escrever_nota(ws, 2, texto)
    escrever_nota(ws, 3, nota_custo(historico["custo_status"]))

    cab_custos = fim_causas + 4
    fim_custos = escrever_tabela(writer, aba, custos, linha=cab_custos, titulo="Equipamentos por custo de material")
    escrever_tabela(writer, aba, historico["custo_status"], linha=fim_custos + 4,
                    titulo="De onde vem o custo: situação da OS")

    # Barras à direita das tabelas: as causas em cima, os 10 equipamentos mais caros embaixo
    coluna_graficos = get_column_letter(len(custos.columns) + 2)
    grafico_barras(ws, "Horas paradas por causa", 1, list(causas.columns).index("tempo_parado_h") + 1,
                   6, fim_causas, f"{coluna_graficos}5")
    grafico_barras(ws, "10 maiores custos de material (R$)", 1,
                   list(custos.columns).index("custo_material") + 1,
                   cab_custos, min(cab_custos + 10, fim_custos), f"{coluna_graficos}22")
    ajustar_larguras(ws)


def gerar_historico(caminho, historico, removidas):
    """Excel do histórico. removidas: quantas linhas duplicadas a limpeza tirou."""
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        aba_ficha(writer, historico)
        aba_linha_do_tempo(writer, historico, removidas)
        aba_causas_e_custo(writer, historico)


# ---------------------------------------------------------------------------
# Preditiva (Fase 5, opcional): arquivo separado, base pública AI4I 2020
# ---------------------------------------------------------------------------

def gerar_preditiva(caminho, resultados, regras, por_modo, comparacao, texto_arvore, linhas_base):
    """Excel da preditiva: resultado, regras de alerta em português e conferência com as regras reais."""
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        aba = "Resultado"
        ultima = escrever_tabela(writer, aba, resultados, linha=6, titulo="Teste com 30% da base (o modelo não viu)")
        ws = writer.sheets[aba]
        escrever_titulo(ws, 1, "Preditiva: árvore de decisão na base AI4I 2020", tamanho=14)
        escrever_nota(ws, 2, f"Base pública e SINTÉTICA ({linhas_base} processos de uma máquina), muito usada em "
                             f"cursos. Não é da planta {cfg.NOME_CURTO}: é um estudo.")
        escrever_nota(ws, 3, "Fonte: AI4I 2020 Predictive Maintenance Dataset, UCI Machine Learning Repository, "
                             "DOI 10.24432/C5HS5C, licença CC BY 4.0.")
        escrever_nota(ws, 4, "Alarme falso = inspeção que o programador programaria à toa.")
        escrever_tabela(writer, aba, por_modo, linha=ultima + 4, titulo="Falhas pegas por modo de falha")
        ajustar_larguras(ws)

        aba = "Regras de alerta"
        # 'regra' no Log é a regra de limpeza; aqui é a regra de alerta da árvore
        escrever_tabela(writer, aba, regras.rename(columns={"regra": "regra_alerta"}), linha=4,
                        titulo="Quando alertar (versão com variáveis de engenharia)")
        ws = writer.sheets[aba]
        escrever_titulo(ws, 1, "Regras de alerta", tamanho=14)
        escrever_nota(ws, 2, "Cada linha é um caminho da árvore que termina em falha. potencia_w = torque x rotação; "
                             "esforco_min_nm = desgaste x torque; dif_temperatura_k = processo - ar.")
        ajustar_larguras(ws, maximo=110)

        aba = "Regras reais x árvore"
        escrever_tabela(writer, aba, comparacao, linha=4, titulo="Regras publicadas x limites que a árvore achou sozinha")
        ws = writer.sheets[aba]
        escrever_titulo(ws, 1, "Conferência com as regras reais", tamanho=14)
        escrever_nota(ws, 2, "A página da base publica as regras que geraram as falhas: servem de gabarito.")
        ajustar_larguras(ws)

        aba = "Árvore completa"
        linhas = pd.DataFrame({"arvore": texto_arvore.splitlines()})
        linhas.to_excel(writer, sheet_name=aba, startrow=3, index=False, header=False)
        ws = writer.sheets[aba]
        escrever_titulo(ws, 1, "Árvore completa (texto do scikit-learn)", tamanho=14)
        escrever_nota(ws, 2, "class: 1 = falha; class: 0 = sem falha.")
        ws.column_dimensions["A"].width = 90
