"""
O visual das três planilhas: cores, letras, tabelas, avisos, escolhas e links.

As regras, para qualquer aba nova:
  - cada planilha tem a sua cor (o tema): azul na Programação, verde no Relatório, roxo no Histórico;
  - aba do dia a dia: o que está acontecendo, o recomendado, a outra saída e a escolha, lado a lado e sem rolar a tela;
  - o que não é urgente fica recolhido na mesma aba (botão + do Excel), e a aba de consulta tem a orelha cinza;
  - semana escrita como data, nunca como "2026-39".

Fórmula do Excel, só na escolha do técnico e nos contadores, e sempre por formula(): ela guarda também o resultado,
para a planilha abrir pronta no Modo Protegido. O resto é valor. Sem macro.

Aqui não há conta nem regra de manutenção: só como mostrar. O que cada aba mostra está em relatorio.py.
"""

import math
import re
import unicodedata
import zipfile
from collections import namedtuple
from copy import copy
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.properties import PageSetupProperties

LETRA = "Calibri"
PRETO, CINZA, CINZA_REPETIDO, VERMELHO = "262626", "737373", "7F7F7F", "9C1C1C"
CINZA_ESCURO = "404040"

# Cada planilha tem um nome e uma cor, para ninguém confundir as três. forte: faixa do título e letras; claro: o fundo
# do cabeçalho; barra: as barras dentro das células
Tema = namedtuple("Tema", "nome forte claro barra")
PROGRAMACAO = Tema("PROGRAMAÇÃO", "1F4E79", "DDE8F3", "8DB9E2")
RELATORIO = Tema("RELATÓRIO", "2E6B4F", "DFEFE6", "A9D3BD")
HISTORICO = Tema("HISTÓRICO", "5B3A82", "E9E1F3", "C9B6E4")

FUNDO_GRAVE = PatternFill("solid", fgColor="FBE9E7")
FUNDO_AVISO = PatternFill("solid", fgColor="FFF6DD")
LINHA_FINA = Border(bottom=Side(style="hair", color="D9D9D9"))
LINHA_SIMPLES = Border(bottom=Side(style="hair", color="C9C9C9"))
LINHA_GRUPO = Border(top=Side(style="thin", color="A6A6A6"), bottom=Side(style="hair", color="D9D9D9"))

# Formatos de número. O terceiro trecho é o do zero: um traço pesa menos que "0,0"
HORAS = '#,##0.0;-#,##0.0;"–"'
INTEIRO = "#,##0"
UMA_CASA = "#,##0.0"
PCT = "0.0%"
CENTAVOS = "#,##0.00"
DATA = "dd/mm/yyyy"
DATA_HORA = "dd/mm/yyyy hh:mm"
# Numa coluna muito larga, o número à direita ficaria longe do resto da tabela
UMA_CASA_ESQUERDA = "#,##0.0;-#,##0.0"
A_DIREITA = {HORAS, INTEIRO, UMA_CASA, PCT, CENTAVOS}

MEIO = Alignment(vertical="center")
MEIO_QUEBRANDO = Alignment(vertical="center", wrap_text=True)
ESQUERDA_QUEBRANDO = Alignment(horizontal="left", vertical="center", wrap_text=True)

ALTURA_LINHA = 18
PRIMEIRA = 2                  # as tabelas começam na coluna B; a A é só margem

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
# A planilha: tema, fórmulas e gravação
# ---------------------------------------------------------------------------

def novo_livro(tema=PROGRAMACAO):
    livro = Workbook()
    livro.remove(livro.active)
    livro.tema = tema
    livro.resultados = {}        # {(aba, célula): resultado da fórmula}
    return livro


def tema_de(ws):
    return ws.parent.tema


def formula(ws, linha, coluna, texto, resultado, **letra):
    """Escreve uma fórmula e guarda o resultado dela, já calculado aqui (ver gravar)."""
    celula = escrever(ws, linha, coluna, None, **letra)
    celula.value = texto
    ws.parent.resultados[ws.title, celula.coordinate] = resultado
    return celula


def ordenar_abas(livro, nomes):
    """A primeira é a que aparece ao abrir."""
    livro._sheets = [livro[nome] for nome in nomes]
    livro.active = 0
    for ws in livro:
        ws.sheet_view.tabSelected = ws.title == nomes[0]


CELULA_COM_FORMULA = re.compile(r'<c r="([A-Z]+\d+)"((?: s="\d+")?)><f>(.*?)</f><v\s*(?:/>|></v>)</c>', re.DOTALL)


def gravar(livro, caminho):
    """Grava o Excel com o resultado de cada fórmula dentro dele.

    O openpyxl grava a fórmula sem o resultado. O Excel calcula ao abrir, mas não no Modo Protegido (arquivo que veio
    por e-mail ou da internet): a aba apareceria vazia. Por isso, o resultado é escrito no arquivo, que é um zip de XML.
    """
    livro.calculation.fullCalcOnLoad = True
    livro.save(caminho)
    if not livro.resultados:
        return
    partes = {f"xl/worksheets/sheet{numero}.xml": ws.title for numero, ws in enumerate(livro.worksheets, start=1)}
    pronto = Path(f"{caminho}.pronto")
    with zipfile.ZipFile(caminho) as origem, zipfile.ZipFile(pronto, "w", zipfile.ZIP_DEFLATED) as destino:
        for parte in origem.infolist():
            conteudo = origem.read(parte)
            if parte.filename in partes:
                conteudo = por_resultados(conteudo.decode("utf-8"), partes[parte.filename], livro.resultados).encode("utf-8")
            destino.writestr(parte, conteudo)
    pronto.replace(caminho)


def por_resultados(xml, aba, resultados):
    def completar(achado):
        celula, estilo, texto = achado.groups()
        valor = resultados.get((aba, celula))
        if valor is None or isinstance(valor, str):
            return f'<c r="{celula}"{estilo} t="str"><f>{texto}</f><v>{escape(valor_para_celula(valor or ""))}</v></c>'
        return f'<c r="{celula}"{estilo}><f>{texto}</f><v>{valor}</v></c>'
    return CELULA_COM_FORMULA.sub(completar, xml)


# ---------------------------------------------------------------------------
# Partes da aba
# ---------------------------------------------------------------------------

def escrever(ws, linha, coluna, valor, **letra):
    """Escreve um valor. Texto que começa com '=' continua texto: fórmula, só por formula()."""
    celula = ws.cell(row=linha, column=coluna, value=valor_para_celula(valor))
    if celula.data_type in ("f", "e"):
        celula.data_type = "s"
        celula.quotePrefix = True
    celula.font = Font(name=LETRA, **{"size": 11, "color": PRETO, **letra})
    return celula


def pintar(ws, linha, primeira, ultima, cor):
    for coluna in range(primeira, ultima + 1):
        ws.cell(row=linha, column=coluna).fill = PatternFill("solid", fgColor=cor) if isinstance(cor, str) else cor


def nova_aba(livro, nome, titulo, subtitulo="", larguras=(), consulta=False):
    """Aba com a faixa do título na cor da planilha. consulta=True: orelha cinza, para as que não são do dia a dia.

    larguras: as das colunas, a partir da B. As abas de tabela (Coluna) usam definir_larguras no lugar.
    """
    ws = livro.create_sheet(nome)
    tema = tema_de(ws)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = "BFBFBF" if consulta else tema.forte
    ws.sheet_properties.outlinePr.summaryRight = False    # o + fica antes do que está recolhido
    ws.sheet_properties.outlinePr.summaryBelow = False
    ws.column_dimensions["A"].width = 2
    for coluna, largura in enumerate(larguras, start=PRIMEIRA):
        ws.column_dimensions[get_column_letter(coluna)].width = largura
    pintar(ws, 1, 1, (len(larguras) or 7) + 1, tema.forte)
    escrever(ws, 1, PRIMEIRA, f"{tema.nome}  |  {titulo}", size=16, bold=True, color="FFFFFF").alignment = MEIO
    ws.row_dimensions[1].height = 32
    if subtitulo and larguras:
        frase(ws, 2, subtitulo, len(larguras) + 1, altura=27)
    elif subtitulo:
        nota(ws, 2, subtitulo)
    # Na impressão, a aba inteira cabe na largura de uma folha A4 deitada
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    return ws


def nota(ws, linha, texto):
    escrever(ws, linha, PRIMEIRA, texto, color=CINZA)


def rodape(ws, linha, texto):
    escrever(ws, linha, PRIMEIRA, texto, size=10, italic=True, color=CINZA_REPETIDO).alignment = MEIO


def secao(ws, linha, texto):
    escrever(ws, linha, PRIMEIRA, texto, size=13, bold=True, color=tema_de(ws).forte).alignment = MEIO
    ws.row_dimensions[linha].height = 24


def frase(ws, linha, texto, ultima, altura=20, **letra):
    """Um texto que ocupa a largura da aba (da coluna B até a 'ultima') e quebra de linha se precisar."""
    letra = {"size": 12, "color": CINZA_ESCURO, **letra}
    celula = escrever(ws, linha, PRIMEIRA, texto, **letra)
    ws.merge_cells(start_row=linha, end_row=linha, start_column=PRIMEIRA, end_column=ultima)
    celula.alignment = MEIO_QUEBRANDO
    linhas = linhas_do_texto(texto, largura_de(ws, PRIMEIRA, ultima) * 11 / letra["size"], letra.get("bold"))
    ws.row_dimensions[linha].height = max(altura, linhas * letra["size"] * 1.45 + 4)
    return celula


def cabecalho(ws, linha, titulos, altura=22):
    """altura: a mínima; um título comprido para a coluna ocupa mais linhas."""
    tema, linhas = tema_de(ws), 1
    for coluna, titulo in enumerate(titulos, start=PRIMEIRA):
        celula = escrever(ws, linha, coluna, titulo, bold=True, color=tema.forte)
        celula.fill = PatternFill("solid", fgColor=tema.claro)
        celula.alignment = MEIO_QUEBRANDO
        celula.border = Border(bottom=Side(style="medium", color=tema.forte))
        linhas = max(linhas, linhas_do_texto(titulo, ws.column_dimensions[get_column_letter(coluna)].width, True))
    ws.row_dimensions[linha].height = max(altura, 15 * linhas + 4)


def registro(ws, linha, valores, fortes=(), cinzas=(), altura=21, folga=6):
    """Uma linha de texto, a partir da coluna B, com a altura que o texto pede.

    fortes e cinzas: posições (0 = coluna B) em negrito e em cinza. altura: a mínima.
    """
    linhas = 1
    for posicao, valor in enumerate(valores):
        forte = posicao in fortes
        celula = escrever(ws, linha, PRIMEIRA + posicao, valor, bold=forte, color=CINZA_REPETIDO if posicao in cinzas else PRETO)
        celula.alignment, celula.border = ESQUERDA_QUEBRANDO, LINHA_SIMPLES
        if isinstance(valor, str):
            linhas = max(linhas, linhas_do_texto(valor, ws.column_dimensions[get_column_letter(PRIMEIRA + posicao)].width, forte))
    ws.row_dimensions[linha].height = max(altura, 15 * linhas + folga)


def centralizar(celula):
    celula.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def ir_para(celula, aba, destino="A1", **letra):
    """Link para outra aba da mesma planilha."""
    celula.hyperlink = Hyperlink(ref=celula.coordinate, location=f"'{aba}'!{destino}")
    celula.font = Font(name=LETRA, **{"size": 11, "underline": "single", "color": tema_de(celula.parent).forte, **letra})


ESCOLHER = "Escolher"
LIMITE_DA_LISTA = 255      # o Excel não aceita uma lista escrita na própria célula com mais letras do que isso


def escolha(ws, linha, coluna, opcoes, inicial=ESCOLHER):
    """Célula com a lista de opções. Aceita outro texto; quando alguém escolhe, ela fica na cor da planilha."""
    opcoes = [opcao.replace(",", ";").replace('"', "'") for opcao in opcoes]      # a vírgula separa as opções
    if len(",".join([*opcoes, inicial])) > LIMITE_DA_LISTA:
        opcoes = ["Recomendado", "Ou então"]
    lista = '"' + ",".join([*opcoes, inicial]) + '"'
    regra = next((regra for regra in ws.data_validations.dataValidation if regra.formula1 == lista), None)
    if regra is None:
        regra = DataValidation(type="list", formula1=lista, allow_blank=True, showErrorMessage=False)
        ws.add_data_validation(regra)
    cor = tema_de(ws).forte
    celula = escrever(ws, linha, coluna, inicial, color=cor)
    regra.add(celula)
    lado = Side(style="thin", color=cor)
    celula.border = Border(lado, lado, lado, lado)
    centralizar(celula)
    escolhida = f'AND({celula.coordinate}<>"{inicial}",{celula.coordinate}<>"")'
    ws.conditional_formatting.add(celula.coordinate, FormulaRule(
        formula=[escolhida], fill=PatternFill("solid", bgColor=cor), font=Font(color="FFFFFF", bold=True)))


def contador(ws, linha, coluna, primeira, ultima):
    """'Decididas: 0 de 9', que muda conforme as escolhas das linhas 'primeira' a 'ultima' da mesma coluna."""
    letra, total = get_column_letter(coluna), ultima - primeira + 1
    faixa = f"{letra}{primeira}:{letra}{ultima}"
    centralizar(formula(ws, linha, coluna,
                        f'="Decididas: "&SUMPRODUCT((LEN({faixa})>0)*({faixa}<>"{ESCOLHER}"))&" de {total}"',
                        f"Decididas: 0 de {total}", size=12, bold=True, color=tema_de(ws).forte))


def barras_na_celula(ws, coluna, primeira, ultima):
    """Uma barra dentro de cada célula, do tamanho do número."""
    if ultima >= primeira:
        letra = get_column_letter(coluna)
        ws.conditional_formatting.add(f"{letra}{primeira}:{letra}{ultima}", DataBarRule(
            start_type="num", start_value=0, end_type="max", color=tema_de(ws).barra))


# Largura de cada letra da Calibri 11, em pixels (a coluna tem 7 pixels para cada unidade de largura). As outras: 7,5
PIXELS = {letra: pixels for letras, pixels in [(" 'iljI.,:;", 3.8), ("()-ftrJ", 5), ('sczL/"', 6.2), ("xvykgFSZ|", 6.9),
                                               ("CBRVAD", 8.7), ("HGUNOQ", 9.7), ("mw%", 11.7), ("MW", 13)] for letra in letras}
MARGEM_DA_COLUNA = 5          # pixels que o Excel deixa vazios dos dois lados do texto
FOLGA_DA_LETRA = 1.05         # o Excel desenha a letra um pouco maior do que a medida; o negrito, mais ainda


def largura_do_texto(texto, forte=False):
    """Largura aproximada, em pixels, com folga: é melhor sobrar uma linha do que cortar o texto."""
    sem_acento = (unicodedata.normalize("NFD", letra)[0] for letra in texto)
    return sum(PIXELS.get(letra, 7.5) for letra in sem_acento) * FOLGA_DA_LETRA * (1.03 if forte else 1)


def linhas_do_texto(texto, largura, forte=False):
    """Quantas linhas o texto ocupa na coluna, quebrando entre as palavras, como o Excel."""
    disponivel = max(largura * 7 - MARGEM_DA_COLUNA, 7)
    linhas = 0
    for paragrafo in str(texto).split("\n"):
        linhas, usado = linhas + 1, 0
        for palavra in paragrafo.split(" "):
            tamanho = largura_do_texto(palavra, forte)
            if usado and usado + tamanho > disponivel:
                linhas, usado = linhas + 1, 0
            if tamanho > disponivel:          # palavra maior que a coluna: o Excel a corta em pedaços
                linhas += math.ceil(tamanho / disponivel) - 1
                tamanho %= disponivel
            usado += tamanho + largura_do_texto(" ", forte)
    return linhas


RECUO = 1.5                   # o recuo de um nível (indent=1) das tabelas e das faixas, em unidades de largura


def altura_do_texto(texto, largura, forte=False):
    """Altura da linha para o texto caber na largura da coluna sem ser cortado."""
    return ALTURA_LINHA * linhas_do_texto(texto, largura - RECUO, forte)


def largura_de(ws, primeira, ultima):
    return sum(ws.column_dimensions[get_column_letter(c)].width for c in range(primeira, ultima + 1))


def juntar_e_quebrar(ws, linha, primeira, ultima):
    """Junta as células da linha e quebra o texto, para um aviso longo aparecer inteiro."""
    celula = ws.cell(row=linha, column=primeira)
    ws.merge_cells(start_row=linha, end_row=linha, start_column=primeira, end_column=ultima)
    celula.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    altura = altura_do_texto(celula.value, largura_de(ws, primeira, ultima), bool(celula.font.bold))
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
        celula = escrever(ws, linha, posicao, coluna.titulo, bold=True, color=tema_de(ws).forte)
        celula.border = Border(bottom=Side(style="medium", color=tema_de(ws).forte))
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
