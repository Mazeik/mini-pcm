"""
O visual das três planilhas: cores, letras, tabelas, faixas de aviso e gráficos.

As regras, para qualquer aba nova:
  - poucas colunas à vista; as outras ficam recolhidas na mesma aba (botão + do Excel);
  - número à direita, texto à esquerda, e o cabeçalho alinhado com a coluna;
  - aviso numa faixa logo abaixo do título, e só quando há o que avisar;
  - semana escrita como data, nunca como "2026-39".

Aqui não há conta nem regra de manutenção: só como mostrar. O que cada aba mostra está em relatorio.py.
"""

import math
import re
from collections import namedtuple
from copy import copy

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.text import RichText
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.text import CharacterProperties, Paragraph, ParagraphProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

LETRA = "Calibri"
AZUL, PRETO, CINZA, CINZA_REPETIDO, VERMELHO = "1F4E79", "262626", "737373", "7F7F7F", "B3261E"
FUNDO_GRAVE = PatternFill("solid", fgColor="FBE9E7")
FUNDO_AVISO = PatternFill("solid", fgColor="FFF6DD")
LINHA_FINA = Border(bottom=Side(style="hair", color="D9D9D9"))
LINHA_CABECALHO = Border(bottom=Side(style="medium", color=AZUL))
LINHA_GRUPO = Border(top=Side(style="thin", color="A6A6A6"), bottom=Side(style="hair", color="D9D9D9"))

# Formatos de número. O terceiro trecho é o do zero: um traço pesa menos que "0,0"
HORAS = '#,##0.0;-#,##0.0;"–"'
INTEIRO = "#,##0"
UMA_CASA = "#,##0.0"
PCT = "0.0%"
DINHEIRO = "#,##0"
CENTAVOS = "#,##0.00"
DATA = "dd/mm/yyyy"
DATA_HORA = "dd/mm/yyyy hh:mm"
DIA = "[$-416]ddd dd/mm"      # seg 14/12 ([$-416] = em português). Só para datas da semana que está no título
DIA_E_ANO = "[$-416]ddd dd/mm/yyyy"
# Numa coluna muito larga, o número à direita ficaria longe do resto da tabela
UMA_CASA_ESQUERDA = "#,##0.0;-#,##0.0"
PCT_ESQUERDA = "0.0%;-0.0%"
A_DIREITA = {HORAS, INTEIRO, UMA_CASA, PCT, CENTAVOS}

ALTURA_LINHA = 18
PRIMEIRA = 2                  # as tabelas começam na coluna B; a A é só margem
MAIS_COLUNAS = "Mais colunas: + no alto da planilha."

# Uma coluna da tabela. origem: nome da coluna nos dados ou função que recebe a linha (um dicionário).
# recolhida: continua na aba, mas só aparece ao clicar no +
Coluna = namedtuple("Coluna", "titulo origem largura formato recolhida", defaults=(None, False))

# Só continua o traço da tabela, para ela ficar da largura da outra que está na mesma aba
VAZIA = Coluna(None, lambda linha: None, None)


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------

# Palavra curta (até 3 letras) só vai para minúscula se estiver aqui: fora da lista pode ser sigla ou TAG (CLP, NR, TQ)
CURTAS = set("""a o e é à as os ao aos às um uma de do da dos das no na nos nas em com sem por sob pra que se ou nem
    não nao foi ser ver tem há ha já ja só so ok mau mal bom mais seu sua ele até ate pé pe pó pás fio gás gas uso fim vez dia
    ar cor som rua mec mot bba elé ele cab rol sub lub""".split())
# Siglas compridas que têm vogal; sem vogal (SPDT, MTBF), a palavra fica em maiúsculas de qualquer jeito
SIGLAS = {"abnt", "ansi", "asme", "astm", "cipa", "epis", "hart", "ihms", "loto", "nema", "pcmso", "scada", "spda", "ssma"}
DE_VERDADE = {"de", "com", "por"}        # antes de um número de 3 ou 4 algarismos, as outras curtas são TAG (EM 501)


def letra_normal(achado):
    """Uma palavra do texto em maiúsculas, em letra normal; a que pode ser sigla ou TAG fica como está."""
    palavra, antes, depois = achado[0], achado.string[:achado.start()], achado.string[achado.end():]
    minuscula = palavra.lower()
    if depois.startswith("/") and minuscula in ("c", "p", "s"):       # "C/ FOLGA"
        return minuscula
    if len(palavra) <= 2 and re.search(r"[^\W\d_]{3}\.$", antes):     # o plural de uma abreviação: "VALV.S", "SENS.ES"
        return minuscula
    if len(palavra) <= 3:
        seria_tag = minuscula not in DE_VERDADE and re.match(r" \d{3,4}[A-Z]?\b", depois)
        return minuscula if minuscula in CURTAS and not seria_tag else palavra
    return palavra if minuscula in SIGLAS or not re.search(r"[aeiouáéíóúâêôãõà]", minuscula) else minuscula


def texto_normal(texto):
    """'TROCADO MOTOR B-101' -> 'Trocado motor B-101'. Só mexe no texto todo em maiúsculas.

    Preserva as palavras com número (B-101, NR-13) e as que podem ser sigla ou TAG (CLP, NR 13, B 101). Na dúvida,
    a palavra curta fica em maiúsculas. O original fica sempre numa coluna recolhida.
    """
    if not isinstance(texto, str) or texto != texto.upper():
        return texto
    normal = re.sub(r"\S*\d\S*|[^\W\d_]+", lambda p: p[0] if re.search(r"\d", p[0]) else letra_normal(p), texto)
    return normal[:1].upper() + normal[1:]


def numero_ou_texto(valor):
    """Nº da OS como número (como texto, o Excel marca cada célula com um triângulo verde).

    '15410/1', 'NOVA-1' e '00123' continuam texto: como número, mudariam.
    """
    if isinstance(valor, str) and valor.isascii() and valor.isdigit() and str(int(valor)) == valor and len(valor) <= 15:
        return int(valor)
    return valor


def periodo(inicio, fim):
    """'14 a 20/12/2026', '28/12/2026 a 03/01/2027'. fim: o último dia, incluído."""
    if inicio.year != fim.year:
        return f"{inicio:%d/%m/%Y} a {fim:%d/%m/%Y}"
    if inicio.month != fim.month:
        return f"{inicio:%d/%m} a {fim:%d/%m/%Y}"
    return f"{inicio.day} a {fim:%d/%m/%Y}"


def valor_para_celula(valor):
    """Vazio do pandas vira célula vazia, e saem os caracteres de controle que o Excel não aceita."""
    if isinstance(valor, str):
        return ILLEGAL_CHARACTERS_RE.sub(" ", valor)
    return None if pd.isna(valor) else valor


# ---------------------------------------------------------------------------
# Partes da aba
# ---------------------------------------------------------------------------

def escrever(ws, linha, coluna, valor, **letra):
    """Escreve um valor. Texto que começa com '=' continua texto: o projeto não grava fórmulas."""
    celula = ws.cell(row=linha, column=coluna, value=valor_para_celula(valor))
    if celula.data_type in ("f", "e"):
        celula.data_type = "s"
        celula.quotePrefix = True
    celula.font = Font(name=LETRA, **{"size": 11, "color": PRETO, **letra})
    return celula


def nova_aba(livro, nome, titulo, subtitulo="", consulta=False):
    """Aba com título. consulta=True: orelha cinza, para as que não são do dia a dia."""
    ws = livro.create_sheet(nome)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = "BFBFBF" if consulta else AZUL
    ws.sheet_properties.outlinePr.summaryRight = False    # o + fica antes do que está recolhido
    ws.sheet_properties.outlinePr.summaryBelow = False
    ws.column_dimensions["A"].width = 2
    escrever(ws, 1, PRIMEIRA, titulo, size=16, bold=True, color=AZUL)
    ws.row_dimensions[1].height = 28
    if subtitulo:
        nota(ws, 2, subtitulo)
    return ws


def nota(ws, linha, texto):
    escrever(ws, linha, PRIMEIRA, texto, color=CINZA)


def secao(ws, linha, texto):
    escrever(ws, linha, PRIMEIRA, texto, size=12, bold=True, color=AZUL)
    ws.row_dimensions[linha].height = 22


def altura_do_texto(texto, largura):
    """Altura da linha para o texto caber na largura da coluna sem ser cortado.

    Conta aproximada: a largura é medida em algarismos, a letra minúscula ocupa menos e a maiúscula, mais.
    """
    texto = str(texto)
    espaco = len(texto) * 0.9 + sum(letra.isupper() for letra in texto) * 0.3
    return ALTURA_LINHA * max(1, math.ceil(espaco / max(largura - 1, 1)))


def largura_de(ws, primeira, ultima):
    return sum(ws.column_dimensions[get_column_letter(c)].width for c in range(primeira, ultima + 1))


def juntar_e_quebrar(ws, linha, primeira, ultima):
    """Junta as células da linha e quebra o texto, para um aviso longo aparecer inteiro."""
    celula = ws.cell(row=linha, column=primeira)
    ws.merge_cells(start_row=linha, end_row=linha, start_column=primeira, end_column=ultima)
    celula.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    altura = altura_do_texto(celula.value, largura_de(ws, primeira, ultima))
    ws.row_dimensions[linha].height = max(altura, ws.row_dimensions[linha].height or 0)


def definir_larguras(ws, colunas):
    for posicao, coluna in enumerate(colunas, start=PRIMEIRA):
        dimensao = ws.column_dimensions[get_column_letter(posicao)]
        dimensao.width = coluna.largura
        if coluna.recolhida:
            dimensao.outlineLevel, dimensao.hidden = 1, True


def faixas(ws, linha, avisos, ultima_coluna):
    """Faixas de aviso logo abaixo do título. avisos: lista de (texto, é grave?). Devolve a próxima linha livre.

    Chame depois de definir_larguras: a altura da faixa depende da largura das colunas.
    """
    for texto, grave in avisos:
        escrever(ws, linha, PRIMEIRA, texto, bold=grave, color=VERMELHO if grave else PRETO)
        for coluna in range(PRIMEIRA, ultima_coluna + 1):
            ws.cell(row=linha, column=coluna).fill = FUNDO_GRAVE if grave else FUNDO_AVISO
        juntar_e_quebrar(ws, linha, PRIMEIRA, ultima_coluna)
        linha += 1
    return linha


def escrever_tabela(ws, linha, colunas, dados, agrupar=None, filtro=False, congelar=False):
    """Tabela com o cabeçalho na 'linha'. dados: DataFrame ou lista de dicionários. Devolve a última linha.

    agrupar: coluna dos dados cujo valor repetido fica em cinza, com um traço quando muda. Não junta
    células nem apaga o valor: o filtro continua funcionando.
    """
    linhas = dados.to_dict("records") if isinstance(dados, pd.DataFrame) else dados
    for posicao, coluna in enumerate(colunas, start=PRIMEIRA):
        celula = escrever(ws, linha, posicao, coluna.titulo, bold=True, color=AZUL)
        celula.border = LINHA_CABECALHO
        celula.alignment = alinhamento(coluna)
    ws.row_dimensions[linha].height = 22

    # O estilo é igual na coluna toda: cada combinação é montada uma vez e reaproveitada.
    # Sem isso, a Linha do tempo (milhares de OS) demoraria várias vezes mais
    estilos = {}
    anterior = object()
    for numero, registro in enumerate(linhas, start=linha + 1):
        novo_grupo = agrupar is not None and registro[agrupar] != anterior
        altura = ALTURA_LINHA
        for posicao, coluna in enumerate(colunas, start=PRIMEIRA):
            valor = coluna.origem(registro) if callable(coluna.origem) else registro[coluna.origem]
            if (posicao, novo_grupo) not in estilos:
                repetido = agrupar is not None and posicao == PRIMEIRA and not novo_grupo
                celula = escrever(ws, numero, posicao, None, bold=novo_grupo and posicao == PRIMEIRA,
                                  color=CINZA_REPETIDO if repetido else PRETO)
                celula.border = LINHA_GRUPO if novo_grupo else LINHA_FINA
                celula.alignment = alinhamento(coluna, quebrar=True)
                celula.number_format = coluna.formato or "General"
                estilos[posicao, novo_grupo] = celula._style
            celula = ws.cell(row=numero, column=posicao, value=valor_para_celula(valor))
            if celula.data_type in ("f", "e"):
                celula.data_type = "s"
            celula._style = copy(estilos[posicao, novo_grupo])   # cópia: quem muda uma célula não muda as outras
            if isinstance(valor, str) and coluna.largura and not coluna.recolhida:
                altura = max(altura, altura_do_texto(valor, coluna.largura))
        ws.row_dimensions[numero].height = altura
        anterior = registro[agrupar] if agrupar is not None else None

    ultima = linha + len(linhas)
    if filtro:
        ws.auto_filter.ref = (f"{get_column_letter(PRIMEIRA)}{linha}:"
                              f"{get_column_letter(PRIMEIRA + len(colunas) - 1)}{max(ultima, linha + 1)}")
    if congelar:
        ws.freeze_panes = ws.cell(row=linha + 1, column=1)
    return ultima


def alinhamento(coluna, quebrar=False):
    return Alignment(horizontal="right" if coluna.formato in A_DIREITA else "left", vertical="center", indent=1,
                     wrap_text=quebrar and coluna.formato is None and not coluna.recolhida)


def recolher_linhas(ws, primeira, ultima):
    """Linhas que continuam na aba, mas só aparecem ao clicar no + à esquerda."""
    for linha in range(primeira, ultima + 1):
        ws.row_dimensions[linha].outlineLevel = 1
        ws.row_dimensions[linha].hidden = True


def em_vermelho(celula):
    celula.font = Font(name=LETRA, size=11, bold=True, color=VERMELHO)


# ---------------------------------------------------------------------------
# Gráficos: uma série por gráfico, na cor de destaque, sem legenda
# ---------------------------------------------------------------------------

def preparar_grafico(grafico, titulo, altura, largura):
    grafico.title = titulo
    grafico.title.overlay = False
    letra = CharacterProperties(sz=1200, b=True, solidFill=AZUL)
    paragrafo = grafico.title.tx.rich.p[0]
    paragrafo.pPr = ParagraphProperties(defRPr=letra)
    for trecho in paragrafo.r:
        trecho.rPr = letra
    grafico.height, grafico.width = altura, largura
    grafico.legend = None
    grafico.roundedCorners = False


def letra_do_eixo(eixo):
    eixo.delete = False
    eixo.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(
        defRPr=CharacterProperties(sz=900, solidFill="595959")), endParaRPr=CharacterProperties())])


def grafico_linha(ws, posicao, titulo, fonte, coluna, cabecalho, ultima, formato, minimo=None, maximo=None, largura=12):
    """Evolução no tempo. fonte: a aba com os números; as datas estão na primeira coluna dela."""
    grafico = LineChart()
    preparar_grafico(grafico, titulo, 6.5, largura)
    grafico.add_data(Reference(fonte, min_col=coluna, min_row=cabecalho, max_row=ultima), titles_from_data=True)
    grafico.set_categories(Reference(fonte, min_col=PRIMEIRA, min_row=cabecalho + 1, max_row=ultima))
    serie = grafico.series[0]
    serie.graphicalProperties.line.solidFill = AZUL
    serie.graphicalProperties.line.width = 25000
    serie.smooth = False
    letra_do_eixo(grafico.x_axis)
    letra_do_eixo(grafico.y_axis)
    grafico.y_axis.number_format = formato
    grafico.y_axis.scaling.min, grafico.y_axis.scaling.max = minimo, maximo
    grafico.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E5E5E5"))
    ws.add_chart(grafico, posicao)


def grafico_barras(ws, posicao, titulo, coluna, cabecalho, ultima, formato, altura=8.5):
    """Ranking em barras, com o valor escrito em cada uma. Os nomes estão na primeira coluna da tabela."""
    if ultima <= cabecalho:
        return      # tabela vazia: nada para desenhar
    grafico = BarChart()
    grafico.type = "bar"
    preparar_grafico(grafico, titulo, altura, 15)
    grafico.gapWidth = 60
    grafico.add_data(Reference(ws, min_col=coluna, min_row=cabecalho, max_row=ultima), titles_from_data=True)
    grafico.set_categories(Reference(ws, min_col=PRIMEIRA, min_row=cabecalho + 1, max_row=ultima))
    grafico.series[0].graphicalProperties.solidFill = AZUL
    grafico.dataLabels = DataLabelList()
    grafico.dataLabels.showVal = True
    grafico.dataLabels.numFmt = formato
    for outro in ["showSerName", "showCatName", "showLegendKey", "showPercent"]:
        setattr(grafico.dataLabels, outro, False)
    grafico.x_axis.scaling.orientation = "maxMin"   # o maior fica em cima
    letra_do_eixo(grafico.x_axis)
    grafico.y_axis.delete = True                    # o valor já está na barra
    grafico.y_axis.majorGridlines = None
    ws.add_chart(grafico, posicao)
