"""
Relatórios em Excel do Mini-PCM, feitos para o programador de PCM escolher, e não analisar.

Programação (azul), para montar a semana: Decidir, Quem faz o quê, Horas da equipe e Uma a uma. Ficam ocultas a
Comparação e dados_tecnicos (os dados da escolha do técnico).
Relatório semanal (verde), para ver como foi a semana: Resumo, Onde agir primeiro, Preventivas, Inspeções legais (NRs)
e Corrigir dados. Só para consulta: Serviço em aberto, 12 semanas e Dados (histórico).
Histórico de manutenções (roxo), para planejar o mês: Equipamentos, Causas e custo e Linha do tempo.

Este arquivo diz o que cada aba mostra. Os textos das decisões vêm de decisoes.py, os nomes das máquinas e dos
serviços, de frases.py, e as cores e tabelas, de visual.py.
"""

from collections import namedtuple

import numpy as np
import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from src import calendario, indicadores, inspecoes, preventivas
from src import configuracao as cfg
from src import decisoes as d
from src import frases as f
from src import historico as hist
from src import programacao as prog
from src import visual as v
from src.frases import quantas
from src.visual import Coluna

UM_DIA = pd.Timedelta(days=1)
SO_AQUI = ("Sua escolha fica só nesta planilha: o programa ainda não lê de volta. Se quiser outra saída, escreva na "
           "própria célula.")
ABA_DAS_INSPECOES = "Inspeções legais (NRs)"
ABRIR = "(clique no + à esquerda da linha para abrir)"
VERDE_CLARO, AZUL_CLARO, CINZA_CLARO, AMARELO_FORTE = "CFE6D9", "BFD7EE", "E7E7E7", "FFE9A8"


def numero_br(valor, casas=0):
    """1234.5 -> '1.234,50'."""
    return f.numero(valor, casas)


def na_programacao(numero):
    """Onde o programador decide: sempre na planilha de Programação, para não decidir em dois lugares."""
    return f"Decida na planilha de Programação, aba Decidir, decisão {numero}"


# ---------------------------------------------------------------------------
# Programação: Decidir
# ---------------------------------------------------------------------------

def aba_decidir(livro, decididas, comparacao, versao, periodo, posicoes):
    """Uma linha por assunto: o que está acontecendo, o recomendado, a outra saída e a escolha.

    posicoes: {assunto: linha em que ele começa na aba Uma a uma}.
    """
    numeros = comparacao.set_index("Indicador")[versao]
    lista = decididas["decisoes"]
    pronta = (f"A semana já está montada: {quantas(numeros['OS programadas'], 'serviço', 'serviços')}, "
              f"{f.numero(numeros['Horas programadas'])} h. ")
    if not numeros["OS programadas"]:
        pronta = "Nenhum serviço para programar nesta semana. "
    if len(lista) > 1:
        falta = f"Faltam estas {len(lista)} decisões, da mais urgente para a menos urgente."
    else:
        falta = "Falta só esta decisão." if lista else "Nada para decidir."
    ws = v.nova_aba(livro, "Decidir", f"o que decidir, semana de {periodo}", pronta + falta, [4, 74, 28, 26, 25, 12])
    ws.unmerge_cells("B2:G2")
    ws.merge_cells("B2:E2")           # o contador fica ao lado
    for linha, altura in [(1, 26), (2, 20), (3, 4)]:    # baixas, para as decisões caberem na tela
        ws.row_dimensions[linha].height = altura
    if not lista:
        return
    v.cabecalho(ws, 4, ["", "O que está acontecendo", "Recomendado", "Ou então", "Sua escolha", "Detalhe"])
    for linha, decisao in enumerate(lista, start=5):
        v.registro(ws, linha, [linha - 4, decisao["texto"], decisao["recomendado"], decisao["ou_entao"], None, None],
                   fortes=(0, 2), altura=22, folga=1)
        v.escolha(ws, linha, 6, [decisao["recomendado"], decisao["ou_entao"]])
        detalhe = v.escrever(ws, linha, 7, "no Relatório" if decisao["assunto"] in (d.FALHA_REPETIDA, d.CORRIGIR_DADOS) else None,
                             color=v.CINZA_REPETIDO)
        if decisao["assunto"] in posicoes:
            detalhe.value = f"ver os {decisao['itens']}" if decisao["itens"] > 1 else "ver"
            v.ir_para(detalhe, "Uma a uma", f"B{posicoes[decisao['assunto']]}")
        v.centralizar(detalhe)
        if decisao["grave"] or decisao["aviso"]:
            v.pintar(ws, linha, 2, 3, v.FUNDO_GRAVE if decisao["grave"] else v.FUNDO_AVISO)
    v.contador(ws, 2, 6, 5, 4 + len(lista))
    v.rodape(ws, 5 + len(lista), SO_AQUI)
    ws.freeze_panes = "A5"


IGUAL = "Igual à aba Decidir"


def aba_uma_a_uma(livro, decididas):
    """Os itens de cada decisão, para tratar um deles de um jeito diferente. Devolve {assunto: primeira linha}."""
    ws = v.nova_aba(livro, "Uma a uma", "uma a uma, se quiser decidir item por item", larguras=[24, 34, 40, 25, 25, 27, 11, 10])
    v.frase(ws, 2, "ATENÇÃO: primeiro escolha na aba Decidir. O que você escolher lá já vale para todos os itens daqui. Só mexa "
            "nesta aba para tratar um item de um jeito diferente.", 7, altura=58, size=18, bold=True, color="7A4B00")
    v.pintar(ws, 2, 2, 7, AMARELO_FORTE)
    voltar = v.escrever(ws, 3, 2, "Voltar para a aba Decidir")
    v.ir_para(voltar, "Decidir", size=13, bold=True)
    voltar.alignment = v.MEIO
    v.escrever(ws, 3, 4, f'Cada item começa com "{IGUAL}". Se mudar um, só ele muda.', size=12,
               color=v.CINZA_ESCURO).alignment = v.MEIO
    ws.row_dimensions[3].height = 26
    ws.freeze_panes = "A4"
    linha, posicoes = 5, {}
    for assunto, itens in decididas["itens"].items():
        posicoes[assunto] = linha
        v.secao(ws, linha, f"{d.ASSUNTOS[assunto].titulo if assunto in d.ASSUNTOS else assunto} ({len(itens)})")
        v.cabecalho(ws, linha + 1, ["Equipamento", "Serviço", "O que está acontecendo", "Recomendado", "Ou então",
                                    "Sua escolha", "OS", "TAG"])
        linha += 2
        for item in itens:
            v.registro(ws, linha, [item["maquina"], item["servico"], item["situacao"], item["recomendado"], item["ou_entao"],
                                   None, v.numero_ou_texto(item["numero_os"]), item["tag"]], fortes=(0,), cinzas=(6, 7))
            if len(d.que_decidem(itens)) > 1 and not item["segue"]:
                v.escolha(ws, linha, 7, [item["recomendado"], item["ou_entao"]], IGUAL)
            else:       # um item só: a decisão é a mesma, e escolher em dois lugares confunde
                numero = decididas["numero"][item["segue"] or assunto]
                celula = v.escrever(ws, linha, 7, f"Aba Decidir, decisão {numero}")
                v.ir_para(celula, "Decidir", f"F{4 + numero}")
                celula.alignment = v.MEIO
            linha += 1
        linha += 1
    v.rodape(ws, linha, SO_AQUI if decididas["itens"] else "Nenhum item para decidir.")
    return posicoes


# ---------------------------------------------------------------------------
# Programação: a equipe
# ---------------------------------------------------------------------------

DADOS = "dados_tecnicos"
PRIMEIRA_LINHA = 7       # da lista em Quem faz o quê


def servicos_de_cada_um(agenda):
    """Uma linha por técnico, dia e serviço, na ordem dos técnicos no cadastro."""
    ordem = {codigo: posicao for posicao, codigo in enumerate(agenda.nomes)}
    tabela = agenda.por_dia.assign(ordem=agenda.por_dia["id_tecnico"].map(ordem)).sort_values(["ordem", "data"], kind="stable")
    total = tabela.groupby(["id_tecnico", "data"])["horas"].sum()
    dias_escritos, ja_comecou, linhas = set(), set(), []
    for linha in tabela.to_dict("records"):
        quem, numero, dia = linha["id_tecnico"], linha["numero_os"], linha["data"]
        continua = (quem, numero) in ja_comecou
        linhas.append({
            "tecnico": agenda.nomes[quem], "dia": f.dia_curto(dia), "maquina": agenda.maquina(linha["tag"]),
            "servico": agenda.servico_da_os(numero) + (" (continuação)" if continua else ""), "horas": round(linha["horas"], 2),
            "total": None if (quem, dia) in dias_escritos else round(total[quem, dia], 1),
            "com_quem": f.juntar(agenda.nomes[outro] for outro in agenda.quem[numero] if outro != quem) or "–",
            "os": "abrir OS" if str(numero).startswith("NOVA-") else v.numero_ou_texto(numero), "tag": linha["tag"],
            "novo": 0 if continua else 1})
        ja_comecou.add((quem, numero))
        dias_escritos.add((quem, dia))
    return linhas


def aba_dos_dados(livro, linhas, agenda):
    """Aba oculta com todas as linhas. A coluna A numera as do técnico escolhido; a K é 1 na primeira vez do serviço."""
    ws = livro.create_sheet(DADOS)
    ws.sheet_state = "hidden"
    titulos = [0, "Técnico", "Dia", "Equipamento", "Serviço", "Horas", "Total do dia", "Com quem", "OS", "TAG",
               "Primeira vez", "Lista"]
    for coluna, titulo in enumerate(titulos, start=1):
        v.escrever(ws, 1, coluna, titulo)
    escolhido = "'Quem faz o quê'!$D$4"
    for r, linha in enumerate(linhas, start=2):
        v.formula(ws, r, 1, f'=IF(OR({escolhido}="{f.TODOS}",B{r}={escolhido}),MAX(A$1:A{r - 1})+1,"")', r - 1)
        for coluna, valor in enumerate(linha.values(), start=2):
            v.escrever(ws, r, coluna, valor)
    for r, nome in enumerate([f.TODOS, *agenda.nomes.values()], start=2):
        v.escrever(ws, r, 12, nome)


def aba_quem_faz(livro, agenda, periodo):
    """A lista de serviços do técnico escolhido na célula D4, ou de 'Todos'. Sem macro: fórmulas que leem a aba oculta."""
    linhas = servicos_de_cada_um(agenda)
    ws = v.nova_aba(livro, "Quem faz o quê", f"quem faz o quê, semana de {periodo}", "Clique no nome no quadro azul, depois na "
                    f'setinha ao lado, e escolha. "{f.TODOS}" mostra a equipe inteira.', [18, 13, 29, 46, 8, 11, 20, 11, 10])
    forte, claro = v.tema_de(ws).forte, v.tema_de(ws).claro
    ultima = len(linhas) + 1                  # última linha da aba de dados

    ws.merge_cells("B4:C4")
    v.escrever(ws, 4, 2, "Escolha o técnico:", size=14, bold=True, color=forte).alignment = v.Alignment(
        horizontal="right", vertical="center")
    nome = v.escrever(ws, 4, 4, f.TODOS, size=14, bold=True, color="FFFFFF")
    nome.fill, nome.number_format = PatternFill("solid", fgColor=forte), "@"      # texto: um código '007' não vira 7
    v.centralizar(nome)
    lista = DataValidation(type="list", formula1=f"{DADOS}!$L$2:$L${len(agenda.nomes) + 2}", allow_blank=False)
    ws.add_data_validation(lista)
    lista.add(nome)
    todos = (f"{quantas(len(agenda.quem), 'serviço', 'serviços')}  |  {f.numero(agenda.por_dia['horas'].sum())} h")
    ws.row_dimensions[4].height = 30
    if not linhas:
        v.escrever(ws, 4, 5, "Nenhum serviço programado nesta semana.", size=14, bold=True)
        return aba_dos_dados(livro, linhas, agenda)

    def dos_dados(letra):
        return f"{DADOS}!${letra}$2:${letra}${ultima}"
    conta = f"SUMPRODUCT(({dos_dados('B')}=$D$4)*{dos_dados('K')})"
    horas = f"SUMPRODUCT(({dos_dados('B')}=$D$4)*{dos_dados('F')})"
    v.formula(ws, 4, 5, f'=IF($D$4="{f.TODOS}","{todos}",{conta}&IF({conta}=1," serviço"," serviços")&"  |  "'
              f'&SUBSTITUTE(FIXED({horas},1,TRUE),".",",")&" h")', todos, size=14, bold=True,
              color=v.CINZA_ESCURO).alignment = v.Alignment(vertical="center", indent=1)

    v.cabecalho(ws, 6, ["Técnico", "Dia", "Equipamento", "Serviço", "Horas", "Total do dia", "Com quem", "OS", "TAG"])
    # O nome só aparece em "Todos": com um técnico escolhido, ele já está no quadro azul
    titulo = v.formula(ws, 6, 2, f'=IF($D$4="{f.TODOS}","Técnico","")', "Técnico", bold=True, color=forte)
    titulo.fill, titulo.border = PatternFill(), Border()
    traco = Side(style="thin", color=forte)
    ws.conditional_formatting.add("B6", FormulaRule(formula=[f'$D$4="{f.TODOS}"'], fill=PatternFill("solid", bgColor=claro),
                                                    border=Border(bottom=traco)))
    campos = ["tecnico", "dia", "maquina", "servico", "horas", "total", "com_quem", "os", "tag"]
    for r, linha in enumerate(linhas, start=PRIMEIRA_LINHA):
        for coluna, campo in enumerate(campos, start=2):
            buscar = (f"INDEX({dos_dados(get_column_letter(coluna))},"
                      f"MATCH(ROW()-{PRIMEIRA_LINHA - 1},{dos_dados('A')},0))")
            texto = f'IFERROR({buscar},"")'
            valor = linha[campo] if linha[campo] is not None else 0
            celula = v.formula(ws, r, coluna, f'=IF($D$4="{f.TODOS}",{texto},"")' if campo == "tecnico" else f"={texto}", valor,
                               bold=campo == "dia", color=v.CINZA_REPETIDO if campo in ("total", "os", "tag") else v.PRETO)
            celula.alignment = v.Alignment(horizontal="left", vertical="center")
            celula.number_format = {"horas": "0.0", "total": '0.0" h";;'}.get(campo, "General")
        ws.row_dimensions[r].height = 19
    # Um traço quando muda o dia ou o técnico
    fim = PRIMEIRA_LINHA + len(linhas) - 1
    mudou = "OR($C7<>$C6,$B7<>$B6)"
    ws.conditional_formatting.add(f"B7:B{fim}", FormulaRule(formula=[f'AND($D$4="{f.TODOS}",$C7<>"",{mudou})'],
                                                            border=Border(top=traco)))
    ws.conditional_formatting.add(f"C7:J{fim}", FormulaRule(formula=[f'AND($C7<>"",{mudou})'], border=Border(top=traco)))
    ws.freeze_panes = f"A{PRIMEIRA_LINHA}"
    aba_dos_dados(livro, linhas, agenda)


def horas_livres(agenda, dias):
    """{técnico: horas livres na semana}, só dos dias em que dá para encaixar alguma coisa."""
    return {t: sum(agenda.livres[t, dia] for dia in dias if agenda.livres[t, dia] >= cfg.HORAS_LIVRES_DO_DIA)
            for t in agenda.nomes}


def onde_ha_horas(agenda, tecnico, dias):
    """'seg 14/12: 5,6 h (3,6 h se antecipar a caldeira)     dom 20/12: 6,3 h'."""
    partes = []
    for dia in dias:
        livre = agenda.livres[tecnico, dia]
        if livre >= cfg.HORAS_LIVRES_DO_DIA:
            horas, maquinas = agenda.vagas.get((tecnico, dia), (0, []))
            maquinas = list(dict.fromkeys(maquinas))
            quais = f.juntar(map(f.com_artigo, maquinas)) if len(maquinas) <= 2 else f"as inspeções de {len(maquinas)} máquinas"
            antecipar = f" ({f.numero(max(livre - horas, 0))} h se antecipar {quais})" if horas else ""
            partes.append(f"{f.dia_curto(dia)}: {f.numero(livre)} h{antecipar}")
    return "     ".join(partes)


def aba_horas_da_equipe(livro, agenda, periodo, dias):
    ws = v.nova_aba(livro, "Horas da equipe", f"quem tem horas livres e quem está cheio, semana de {periodo}",
                    "Ache a especialidade do serviço e comece pelo primeiro nome dela.", [18, 18, 8, *[13] * len(dias), 15])
    livres = horas_livres(agenda, dias)
    equipe = agenda.tecnicos.set_index("id_tecnico")
    minimo = cfg.HORAS_PARA_PEGAR_SERVICO
    ultima_coluna = 5 + len(dias)

    v.secao(ws, 4, f"Quem pode pegar mais serviço ({minimo:g} h livres ou mais na semana)".replace(".", ","))
    v.cabecalho(ws, 5, ["Especialidade", "Técnico", "Turno", "Horas livres", "Em que dias", *[""] * (len(dias) - 1)])
    linha = 6
    especialidades = sorted(equipe["especialidade"].unique())
    podem = {e: sorted((t for t in equipe.index[equipe["especialidade"] == e] if livres[t] + prog.FOLGA >= minimo),
                       key=livres.get, reverse=True) for e in especialidades}
    for especialidade in sorted(especialidades, key=lambda e: not podem[e]):      # as sem ninguém vão para o fim
        for posicao, tecnico in enumerate(podem[especialidade]):
            v.registro(ws, linha, ["" if posicao else especialidade, agenda.nomes[tecnico], f.turno(equipe["turno"][tecnico]),
                                   round(livres[tecnico], 1), onde_ha_horas(agenda, tecnico, dias), *[None] * (len(dias) - 1)],
                       fortes=(0, 1, 3, 4), altura=25)
            ws.merge_cells(start_row=linha, end_row=linha, start_column=6, end_column=ultima_coluna)
            ws.row_dimensions[linha].height = max(25 * v.linhas_do_texto(ws.cell(linha, 6).value, 13 * len(dias), True),
                                                     15 * v.linhas_do_texto(agenda.nomes[tecnico], 18, True) + 6)
            ws.cell(linha, 5).number_format = '0.0" h"'
            linha += 1
        if not podem[especialidade]:
            v.registro(ws, linha, [especialidade, f"ninguém com {minimo:g} h livres".replace(".", ","), *[None] * (len(dias) + 1)],
                       fortes=(0,), altura=25)
            ws.merge_cells(start_row=linha, end_row=linha, start_column=3, end_column=ultima_coluna)
            linha += 1
    v.barras_na_celula(ws, 5, 6, 5 + sum(map(len, podem.values())))

    v.secao(ws, linha + 1, "Como está a semana de cada um")
    v.cabecalho(ws, linha + 2, ["Especialidade", "Técnico", "Turno", *[f.dia_curto(dia) for dia in dias], "Livre na semana"])
    linha, anterior = linha + 3, None
    for tecnico, dados in equipe.sort_values("especialidade", kind="stable").iterrows():
        v.registro(ws, linha, [dados["especialidade"], agenda.nomes[tecnico], f.turno(dados["turno"]), *[None] * len(dias),
                               f"{f.numero(livres[tecnico])} h"], fortes=(1, 3 + len(dias)), altura=27)
        for coluna, dia in enumerate(dias, start=5):
            quadro_do_dia(ws, linha, coluna, agenda.escala[tecnico, dia], agenda.livres[tecnico, dia])
        v.centralizar(ws.cell(linha, ultima_coluna))
        if anterior not in (None, dados["especialidade"]):
            for coluna in range(2, ultima_coluna + 1):
                celula = ws.cell(linha, coluna)
                borda = celula.border
                celula.border = Border(top=Side(style="thin", color=v.tema_de(ws).forte), bottom=borda.bottom,
                                       left=borda.left, right=borda.right)
        anterior = dados["especialidade"]
        linha += 1
    reserva = f"{(1 - cfg.FRACAO_PROGRAMAVEL) * 100:.0f}%"
    v.rodape(ws, linha + 1, f"Azul: dá para encaixar serviço. Cinza: dia cheio (menos de {cfg.HORAS_LIVRES_DO_DIA:g} h livre). Folga: o "
             f"técnico não trabalha no dia. Os {reserva} guardados para emergência já estão descontados.")


def quadro_do_dia(ws, linha, coluna, escala, livre):
    """'folga', 'cheio' ou 'livre 5,6 h', com a cor de cada um."""
    if escala <= 0:
        celula = v.escrever(ws, linha, coluna, "folga", size=10, italic=True, color="A6A6A6")
    elif livre < cfg.HORAS_LIVRES_DO_DIA:
        celula = v.escrever(ws, linha, coluna, "cheio", color="595959")
        celula.fill = PatternFill("solid", fgColor=CINZA_CLARO)
    else:
        celula = v.escrever(ws, linha, coluna, f"livre {f.numero(livre)} h", bold=True, color=v.tema_de(ws).forte)
        celula.fill = PatternFill("solid", fgColor=AZUL_CLARO)
    branco = Side(style="thin", color="FFFFFF")
    celula.border = Border(branco, branco, branco, branco)
    v.centralizar(celula)


def aba_comparacao(livro, comparacao, resumos, versao, jornada_txt):
    """Oculta: serve para conferir a otimização, e não para montar a semana."""
    ws = v.nova_aba(livro, "Comparação", "regra simples x otimização (só para consulta)", "Para conferência: o dia a dia não "
                    f"depende desta aba. Capacidade programável: {cfg.FRACAO_PROGRAMAVEL:.0%} {jornada_txt}.", consulta=True)
    ws.sheet_state = "hidden"
    versoes = list(resumos)
    colunas = [Coluna("Indicador", "Indicador", 38),
               *[Coluna(f"{nome} (usada)" if nome == versao else nome, nome, 21, v.INTEIRO) for nome in versoes]]
    v.definir_larguras(ws, [*colunas, Coluna("OS", None, 12)])
    ultima = v.escrever_tabela(ws, 4, colunas, comparacao)
    formatos = {"Horas programadas": v.HORAS, "Valor programado": v.UMA_CASA, "% do valor possível": v.PCT}
    for r in range(5, ultima + 1):
        for c in range(3, 3 + len(versoes)):
            ws.cell(row=r, column=c).number_format = formatos.get(ws.cell(row=r, column=2).value, v.INTEIRO)
    for nome, resumo in resumos.items():
        if nome == versao:
            continue       # a carga da versão usada é a aba Horas da equipe
        v.secao(ws, ultima + 2, f"Carga por técnico: {nome}")
        ultima = v.escrever_tabela(ws, ultima + 3, [
            Coluna("Técnico", "nome", None), Coluna("Horas", "horas_programadas", None, v.HORAS),
            Coluna("Ocupação", "ocupacao", None, v.PCT), Coluna("OS", "os_programadas", None, v.INTEIRO)], resumo)


def gerar_programacao(caminho, agenda, decididas, comparacao, resumos, versao, ultimo_dia=5, com_escala=False):
    """Excel da programação, na ordem em que o programador usa: o que decidir, quem faz o quê, quem tem horas livres e,
    se ele quiser, os itens um a um.

    agenda: decisoes.Semana. decididas: decisoes.montar(agenda). ultimo_dia: 5 = a semana vai até sábado; 6 = até domingo.
    """
    dias = agenda.dias[:ultimo_dia + 1]
    periodo = v.periodo(dias[0], dias[-1])
    livro = v.novo_livro(v.PROGRAMACAO)
    posicoes = aba_uma_a_uma(livro, decididas)
    aba_decidir(livro, decididas, comparacao, versao, periodo, posicoes)
    aba_quem_faz(livro, agenda, periodo)
    aba_horas_da_equipe(livro, agenda, periodo, dias)
    aba_comparacao(livro, comparacao, resumos, versao,
                   "das horas da escala de cada técnico" if com_escala else f"das {sum(cfg.JORNADA_DIA)} h")
    v.ordenar_abas(livro, ["Decidir", "Quem faz o quê", "Horas da equipe", "Uma a uma", "Comparação", DADOS])
    v.gravar(livro, caminho)


# ---------------------------------------------------------------------------
# Relatório semanal: Resumo
# ---------------------------------------------------------------------------

def em_dias(horas):
    """Horas de operação -> 'N dias' do calendário: numa planta de 16 h por dia, 96 h são 7 dias, e não 4."""
    dias = horas / (calendario.HORAS_POR_SEMANA / 7)
    if 0 < dias < 0.5:
        return "menos de 1 dia"
    return quantas(f.numero(dias, 0), "dia", "dias") if round(dias) != 1 else "1 dia"


def com_uma_casa(valor):
    """'2,1'. O que não é zero nunca aparece como '0,0': 'menos de 0,1'."""
    return "menos de 0,1" if 0 < valor < 0.05 else f.numero(valor)


def em_porcento(valor):
    if 0.9995 <= valor < 1:
        return "quase 100%"
    return f"{com_uma_casa(valor * 100)}%"


def em_paradas(valor):
    if 0 < valor < 0.5:
        return "menos de 1"
    return f.numero(valor, 0) if float(valor).is_integer() else f"cerca de {f.numero(valor, 0)}"


# nome: como aparece; sigla: o nome técnico, na aba 12 semanas; maior: é melhor quando sobe?; melhorou: a frase do Resumo
Indicador = namedtuple("Indicador", "chave nome sigla maior melhorou piorou escrever")
INDICADORES = [
    Indicador("falhas", "Paradas por defeito", "", False, "menos paradas", "mais paradas", em_paradas),
    Indicador("mttr_h", "Tempo para voltar a funcionar", "MTTR", False, "conserto mais rápido", "conserto mais demorado",
              lambda valor: f"{com_uma_casa(valor)} h"),
    Indicador("mtbf_h", "Tempo entre um defeito e outro, por máquina", "MTBF", True, "mais tempo entre defeitos",
              "menos tempo entre defeitos", em_dias),
    Indicador("disponibilidade", "Tempo em que a planta ficou disponível", "disponibilidade", True, "planta mais disponível",
              "planta menos disponível", em_porcento),
    Indicador("backlog_semanas", "Serviço acumulado na fila", "backlog", False, "menos serviço na fila", "mais serviço na fila",
              lambda valor: f"{com_uma_casa(valor)} semanas"),
    Indicador("cumprimento_programacao", "Programado que foi feito na semana", "cumprimento", True, "mais programado cumprido",
              "menos programado cumprido", em_porcento),
    Indicador("aderencia_preventiva", "Preventivas feitas no prazo", "aderência", True, "mais preventivas no prazo",
              "menos preventivas no prazo", em_porcento),
    Indicador("perc_preventiva", "Parte das horas gasta em preventiva", "% preventiva", True, "mais horas em preventiva",
              "menos horas em preventiva", em_porcento),
]
MELHOR, NORMAL, PIOR = "Melhor que o normal", "Normal", "Pior que o normal"
CONFERIR, SEM_COMPARACAO, SEM_DADOS = "Número a conferir", "Sem comparação ainda", "Sem dados na semana"
DAS_PARADAS = ("mttr_h", "mtbf_h")       # sem parada na semana, estes ficam vazios, e isso é normal
DO_TEMPO_PARADO = ("mttr_h", "mtbf_h", "disponibilidade")     # usam a duração das paradas


def escrever_indicador(indicador, valor, paradas=0):
    """paradas: quantas houve no mesmo período."""
    if pd.isna(valor) and pd.isna(paradas):       # a exportação não tem nenhuma corretiva
        return "sem dados"
    if pd.isna(valor):       # sem falha na semana, não há tempo de conserto nem entre defeitos
        if indicador.chave not in DAS_PARADAS:
            return "sem dados"
        return "duração não registrada" if paradas > 0 else "sem paradas"
    return indicador.escrever(valor)


def situacao_do_indicador(valores, maior_e_melhor):
    """A última semana comparada com as outras. 'Melhor': está entre as 2 melhores; 'Pior': entre as 2 piores.

    valores: um por semana, a última é a atual. Um empate que passe das 2 é normal. Com 4 semanas ou menos, toda semana
    estaria entre as 2 melhores ou as 2 piores: não há o que comparar.
    """
    if pd.isna(valores.iloc[-1]):
        return NORMAL if valores.isna().sum() > cfg.SEMANAS_EXTREMAS else SEM_COMPARACAO
    valores = valores.dropna()
    if len(valores) <= 2 * cfg.SEMANAS_EXTREMAS:
        return SEM_COMPARACAO
    atual = valores.iloc[-1]
    iguais = (valores == atual).sum()
    melhores, piores = (valores > atual).sum(), (valores < atual).sum()
    if not maior_e_melhor:
        melhores, piores = piores, melhores
    if melhores + iguais <= cfg.SEMANAS_EXTREMAS:
        return MELHOR
    return PIOR if piores + iguais <= cfg.SEMANAS_EXTREMAS else NORMAL


def parada_que_falta(serie):
    """(sem duração, fora do cadastro): quantas paradas de cada semana não entram por inteiro nos números."""
    zeros = pd.Series(0, index=serie.index)
    return serie.get("falhas_sem_duracao", zeros), serie.get("falhas_fora_do_cadastro", zeros)


def paradas_sem_conta(serie):
    """{indicador: aviso} da última semana, se alguma parada não entra por inteiro no número: ele parece melhor do que é."""
    sem_duracao, fora = (int(coluna.iloc[-1]) for coluna in parada_que_falta(serie))
    notas = {}
    for chave in ("falhas", *DO_TEMPO_PARADO):
        partes = []
        if sem_duracao and chave != "falhas":
            partes.append(quantas(sem_duracao, "parada sem duração registrada", "paradas sem duração registrada"))
        if fora:
            partes.append(quantas(fora, "parada em TAG fora do cadastro", "paradas em TAG fora do cadastro"))
        if partes and pd.notna(serie[chave].iloc[-1]):
            notas[chave] = f"O real pode ser pior: falta contar {f.juntar(partes)}"
    return notas


def comparaveis(serie, chave):
    """Os valores do indicador, em branco nas semanas em que faltou a duração de alguma parada."""
    valores, (sem_duracao, _) = serie[chave], parada_que_falta(serie)
    return valores if chave not in DO_TEMPO_PARADO or pd.isna(valores.iloc[-1]) else valores.where(sem_duracao == 0)


def situacoes(serie, observacoes, historico_desde):
    """{indicador: situação}. Sem 12 semanas de histórico, ou com dado ruim no número, não se compara."""
    observacoes = {**observacoes, **paradas_sem_conta(serie)}
    completas = historico_desde is not None and serie["inicio"].min() >= historico_desde

    def falta(chave):       # com parada na semana, o tempo vazio é dado que falta
        return pd.isna(serie[chave].iloc[-1]) and (chave not in DAS_PARADAS or serie["falhas"].iloc[-1] != 0)
    return {i.chave: CONFERIR if i.chave in observacoes else SEM_DADOS if falta(i.chave)
            else situacao_do_indicador(comparaveis(serie, i.chave), i.maior) if completas else SEM_COMPARACAO for i in INDICADORES}


def frase_dos_numeros(por_indicador):
    """'Números da semana: 3 melhores que o normal, 5 normais e nenhum pior. Melhorou: menos serviço na fila, ...'."""
    contagem = pd.Series(list(por_indicador.values())).value_counts()
    melhores, normais, piores = (int(contagem.get(s, 0)) for s in (MELHOR, NORMAL, PIOR))
    partes = []
    if melhores + normais + piores:
        partes.append(f"Números da semana: {melhores or 'nenhum'} {'melhores' if melhores > 1 else 'melhor'} que o normal, "
                      f"{normais or 'nenhum'} {'normais' if normais > 1 else 'normal'} e {piores or 'nenhum'} "
                      f"{'piores' if piores > 1 else 'pior'}.")
    melhorou = [i.melhorou for i in INDICADORES if por_indicador[i.chave] == MELHOR]
    piorou = [i.piorou for i in INDICADORES if por_indicador[i.chave] == PIOR]
    if piorou:
        partes.append(f"Piorou: {', '.join(piorou)}.")
    if melhorou:
        partes.append(f"Melhorou: {', '.join(melhorou)}.")
    if a_conferir := int(contagem.get(CONFERIR, 0)):
        partes.append(f"{quantas(a_conferir, 'número', 'números')} para conferir: há dado ruim na conta.")
    if sem := int(contagem.get(SEM_COMPARACAO, 0)):
        partes.append(f"{quantas(sem, 'número', 'números')} ainda sem comparação.")
    if vazios := int(contagem.get(SEM_DADOS, 0)):
        partes.append(f"{quantas(vazios, 'número', 'números')} sem dados nesta semana.")
    return " ".join(partes)


def alerta_das_inspecoes(legais, maquinas, referencia):
    """A primeira frase do Resumo enquanto houver inspeção legal (NRs) vencida ou sem vencimento conhecido, ou ''."""
    def quais(tabela):
        nomes = [f.com_artigo(f.no_meio_da_frase(f.nome_da_maquina(tag, maquinas)), "d") for tag in dict.fromkeys(tabela["tag"])]
        return f.juntar(nomes if len(nomes) <= 4 else [*nomes[:3], f"mais {quantas(len(nomes) - 3, 'máquina', 'máquinas')}"])
    vencidas = legais[legais["situacao"] == inspecoes.VENCIDA]
    desconhecidas = legais[legais["situacao"] == inspecoes.DESCONHECIDO]
    frases = []
    if len(vencidas) == 1:
        frases.append(f"Atenção: a inspeção legal (NRs) {quais(vencidas)} está vencida desde "
                      f"{f.data_curta(vencidas['vencimento'].iloc[0], referencia)}. Resolva isso primeiro.")
    elif len(vencidas):
        frases.append(f"Atenção: {len(vencidas)} inspeções legais (NRs) estão vencidas: {quais(vencidas)}. Resolva isso primeiro.")
    if len(desconhecidas):
        inicio = "Também não se sabe" if frases else "Atenção: não se sabe"
        frases.append(f"{inicio} quando {'vence a inspeção legal (NRs)' if len(desconhecidas) == 1 else 'vencem as inspeções legais (NRs)'} "
                      f"{quais(desconhecidas)}.")
    return " ".join(frases)


def o_que_fazer_agora(agenda, decididas, problemas_semana):
    """[(o que é, onde decidir, aba deste relatório, é grave?)], só do que existe."""
    numero, itens = decididas["numero"], decididas["itens"]
    itens = {assunto: d.que_decidem(lista) for assunto, lista in itens.items()}
    decididos = [assunto for assunto in d.DAS_INSPECOES if assunto in numero]
    linhas = []

    def nas_decisoes(assuntos):
        numeros = [str(numero[assunto]) for assunto in assuntos]
        return f"Programação, Decidir, {'decisão' if len(numeros) == 1 else 'decisões'} {f.juntar(numeros)}"
    if decididos:
        total = sum(len(itens[assunto]) for assunto in decididos)
        partes = [resumo_das_inspecoes(agenda, assunto, itens[assunto]) for assunto in decididos]
        linhas.append((f"{quantas(total, 'inspeção legal', 'inspeções legais')} (NRs): {f.juntar(partes)}",
                       nas_decisoes(decididos), ABA_DAS_INSPECOES, True))
    if d.URGENTE in numero:
        linhas.append((quantas(len(itens[d.URGENTE]), "serviço urgente fora da semana", "serviços urgentes fora da semana"),
                       nas_decisoes([d.URGENTE]), None, True))
    if d.NAO_CABE in numero:
        linhas.append((quantas(len(itens[d.NAO_CABE]), "serviço com data prometida que não cabe na semana",
                               "serviços com data prometida que não cabem na semana"), nas_decisoes([d.NAO_CABE]), None, False))
    if prog.AGUARDANDO_PECA in numero:
        tabela = agenda.decisoes[agenda.decisoes["assunto"] == prog.AGUARDANDO_PECA]
        linhas.append((f"{quantas(len(tabela), 'serviço parado', 'serviços parados')} por falta de peça "
                       f"({f.numero(tabela['horas_estimadas'].sum())} h)", nas_decisoes([prog.AGUARDANDO_PECA]), None, False))
    if d.ABRIR_PREVENTIVA in numero:
        linhas.append((f"{quantas(len(itens[d.ABRIR_PREVENTIVA]), 'preventiva', 'preventivas')} sem OS no sistema",
                       nas_decisoes([d.ABRIR_PREVENTIVA]), "Preventivas", False))
    if len(agenda.repetidos):
        n = min(len(agenda.repetidos), cfg.PRIMEIROS_DA_LISTA)
        linhas.append((quantas(n, "defeito que se repete", "defeitos repetidos que mais pesam"), "Aqui, aba Onde agir primeiro",
                       "Onde agir primeiro", False))
    if len(problemas_semana):
        linhas.append((quantas(len(problemas_semana), "informação errada no sistema", "informações erradas no sistema"),
                       "Aqui, aba Corrigir dados", "Corrigir dados", False))
    return linhas


def resumo_das_inspecoes(agenda, assunto, itens):
    """'1 vencida', '1 que vence na terça', '2 com vencimento desconhecido'."""
    n = len(itens)
    if assunto == inspecoes.JA_VENCIDA:
        return quantas(n, "vencida", "vencidas")
    if assunto == inspecoes.SEM_VENCIMENTO:
        return f"{n} com vencimento desconhecido"
    if n > 1:
        return f"{n} que vão passar do prazo" if assunto == inspecoes.FORA_DO_PRAZO else f"{n} ainda sem OS"
    vence = agenda.vencimento_legal(itens[0]["id_plano"])
    quando = f.no_dia(vence) if 0 <= (vence - agenda.inicio).days < 7 else f"em {f.data_curta(vence, agenda.inicio)}"
    return f"1 que vence {quando}" + (" e não tem OS" if assunto == inspecoes.ABRIR_OS else "")


def avisos_dos_numeros(semana):
    """Faixas do Resumo sobre os dados, só quando há o que dizer: o que muda ou falta nos números."""
    avisos = [f"ATENÇÃO, dados a conferir. {texto}" for texto in semana.get("avisos_dados", [])]
    na_semana, no_periodo = semana["ressalvas"]["semana"], semana["ressalvas"]["periodo"]
    for chave, inicio, efeito in [
            ("sem_duracao", "Falhas sem duração registrada", "Contam como parada, mas ficam fora do tempo parado e do tempo para "
             "voltar a funcionar: a planta pode ter ficado menos disponível do que aparece."),
            ("fora_do_cadastro", "Falhas em TAG fora do cadastro", "Não entram nos números até a TAG ser corrigida.")]:
        if na_semana[chave] or no_periodo[chave]:
            avisos.append(f"{inicio}: {na_semana[chave]} na semana, {no_periodo[chave]} nas 12 semanas. {efeito}")
    return avisos


def aba_resumo(livro, semana, agenda, decididas, serie, periodo_12, legais, problemas_semana):
    """periodo_12: indicadores das 12 semanas JUNTAS (somando falhas e horas), não a média das semanas."""
    ws = v.nova_aba(livro, "Resumo", f"como foi a semana de {v.periodo(semana['inicio'], semana['fim'] - UM_DIA)}",
                    larguras=[52, 34, 26, 26])
    alerta = alerta_das_inspecoes(legais, agenda.maquinas, semana["inicio"])
    linha = 2
    if alerta:
        v.frase(ws, linha, alerta, 5, altura=28, size=13, bold=True, color=v.VERMELHO)
        linha += 1
    v.frase(ws, linha, "Para decidir a semana, use a planilha de Programação, aba Decidir. Este relatório mostra como foi a semana "
            "passada.", 5)
    linha = v.faixas(ws, linha + 1, [(aviso, False) for aviso in avisos_dos_numeros(semana)], 5) + 1

    v.secao(ws, linha, "O que fazer agora")
    fazer = o_que_fazer_agora(agenda, decididas, problemas_semana)
    if fazer:
        v.cabecalho(ws, linha + 1, ["", "Onde decidir", "", ""])
    else:
        resto = len(decididas["decisoes"])       # decisões que não entram na lista de cima
        v.frase(ws, linha + 1, f"{quantas(resto, 'decisão espera', 'decisões esperam')} por você na planilha de Programação, "
                "aba Decidir." if resto else "Nada para fazer agora.", 5)
    linha += 2
    for texto, onde, aba, grave in fazer:
        v.registro(ws, linha, [texto, onde, None, None], fortes=(0,), altura=23)
        if aba:
            link = v.escrever(ws, linha, 4, "ir para a aba" if onde.startswith("Aqui") else "ver detalhes")
            v.ir_para(link, aba)
            link.alignment = v.MEIO
        if grave:
            v.pintar(ws, linha, 2, 3, v.FUNDO_GRAVE)
        linha += 1

    observacoes = dict(semana.get("observacoes", {}))
    for chave, aviso in paradas_sem_conta(serie).items():
        observacoes[chave] = ". ".join(filter(None, [observacoes.get(chave), aviso]))
    por_indicador = situacoes(serie, observacoes, semana["historico_desde"])
    v.secao(ws, linha + 1, "Como foi a semana")
    v.frase(ws, linha + 2, frase_dos_numeros(por_indicador), 5, altura=38, bold=True, color=v.PRETO)
    extremas, comparadas = cfg.SEMANAS_EXTREMAS, cfg.SEMANAS_COMPARADAS
    sem_comparacao = SEM_COMPARACAO in por_indicador.values()
    historico_curto = semana["historico_desde"] is None or serie["inicio"].min() < semana["historico_desde"]
    if sem_comparacao and historico_curto:
        explicacao = (f"A exportação ainda não tem {comparadas} semanas completas de histórico: com elas, o programa diz se cada "
                      "número foi melhor ou pior que o normal.")
    else:
        explicacao = (f"Normal: dentro do que costuma acontecer. Melhor ou pior: entre as {extremas} melhores ou as {extremas} piores "
                      f"das últimas {comparadas} semanas.")
        if sem_comparacao:
            faltou = parada_que_falta(serie)[0].gt(0).any()
            explicacao += f" Sem comparação: poucas semanas tiveram parada{' com a duração registrada' if faltou else ''}."
    v.frase(ws, linha + 3, explicacao, 5)
    v.cabecalho(ws, linha + 4, ["", "Nesta semana", f"Média das últimas {comparadas} semanas", "Situação"])
    linha += 5
    for indicador in INDICADORES:
        situacao = por_indicador[indicador.chave]
        nome = indicador.nome
        if indicador.chave in observacoes:      # o aviso que já está no alto da aba não se repete inteiro aqui
            aviso = observacoes[indicador.chave]
            no_alto = any(aviso in texto for texto in semana.get("avisos_dados", []))
            nome += ". ATENÇÃO: " + ("leia o aviso no alto desta aba" if no_alto else aviso)
        v.registro(ws, linha, [nome, escrever_indicador(indicador, serie.iloc[-1][indicador.chave], serie.iloc[-1]["falhas"]),
                               escrever_indicador(indicador, periodo_12[indicador.chave], periodo_12["falhas"]), situacao], fortes=(1,), altura=22)
        if situacao == MELHOR:
            v.pintar(ws, linha, 5, 5, VERDE_CLARO)
            ws.cell(linha, 5).font = Font(name=v.LETRA, size=11, bold=True, color=v.tema_de(ws).forte)
        elif situacao in (PIOR, CONFERIR):
            v.pintar(ws, linha, 2 if situacao == CONFERIR else 5, 5, v.FUNDO_AVISO)
        linha += 1
    v.rodape(ws, linha + 1, f"{cfg.NOME_PLANTA}. {cfg.AVISO_DADOS}".strip())


def aba_12_semanas(livro, serie, historico_desde):
    ws = v.nova_aba(livro, "12 semanas", f"últimas {len(serie)} semanas (só para consulta)",
                    "Os mesmos números do Resumo, semana a semana.", [17, *[19] * len(INDICADORES)], consulta=True)
    v.cabecalho(ws, 4, ["Semana", *[i.nome + (f" ({i.sigla})" if i.sigla else "") for i in INDICADORES]], altura=64)
    for linha, semana in enumerate(serie.to_dict("records"), start=5):
        inicio = semana["inicio"]
        conhecida = historico_desde is not None and inicio >= historico_desde

        def numero(indicador, semana=semana):
            texto = escrever_indicador(indicador, semana[indicador.chave], semana["falhas"])
            falta = semana.get("falhas_sem_duracao", 0) and indicador.chave in DO_TEMPO_PARADO and pd.notna(semana[indicador.chave])
            return f"{texto} (a conferir)" if falta else texto
        v.registro(ws, linha, [f"{inicio:%d/%m} a {inicio + 6 * UM_DIA:%d/%m}",
                               *[numero(i) if conhecida else "sem histórico" for i in INDICADORES]], fortes=(0,))


# ---------------------------------------------------------------------------
# Relatório semanal: as outras abas
# ---------------------------------------------------------------------------

NAO_DURA = d.JA_FEITO["troca"][1]


def frase_do_defeito(linha):
    """'10 defeitos em 90 dias, 3 com a máquina parada (5,4 h): 9 consertos feitos e 1 OS em aberto. Trocar não resolveu.'."""
    texto = d.frase_das_vezes(linha)
    if linha["parou"]:
        horas = f"{f.numero(linha['tempo_parado_h'])} h" if linha["tempo_parado_h"] > 0 else "tempo não registrado"
        texto += f", {linha['falhas']} com a máquina parada ({horas})"
    else:
        texto += ", sem parar a máquina"
    em_aberto = linha["corretivas"] - linha["feitos"]
    feitos = quantas(linha["feitos"], "conserto feito", "consertos feitos") if linha["feitos"] else "nenhum conserto feito"
    texto += f": {feitos}" + (f" e {em_aberto} OS em aberto" if em_aberto else "")
    return f"{texto}. {d.por_que(linha)}".rstrip()


def explicar_recomendados(recomendados):
    """A diferença entre os dois recomendados que se parecem, e o próximo passo. '' se nenhum deles está na aba."""
    explicacao = {NAO_DURA: "a peça já foi trocada e o defeito voltou.",
                  d.PROCURAR_A_CAUSA: "tentaram consertos diferentes, ou ainda não dá para saber se resolveram."}
    frases = [f"{nome}: {texto}" for nome, texto in explicacao.items() if nome in recomendados]
    if not frases:
        return ""
    inicio = "Nos dois casos, peça" if len(frases) > 1 else "Peça"
    return " ".join([*frases, f"{inicio} a quem fizer o próximo serviço para procurar a causa e escrevê-la na OS."])


def aba_onde_agir(livro, agenda, sem_componente):
    """Os defeitos que se repetem na mesma peça: os que mais pesam à vista, os outros recolhidos."""
    defeitos = agenda.repetidos.to_dict("records")
    a_vista, dias = defeitos[:cfg.PRIMEIROS_DA_LISTA], cfg.JANELA_REPETICAO_DIAS
    n = len(a_vista)
    if n:
        comeco = f"comece por {'estes ' if n > 1 else 'este '}{f'{n} defeitos' if n > 1 else 'defeito'}"
        parou = " e chegou a parar a máquina" if all(linha["parou"] for linha in a_vista) else ""
        texto = (f"Para esta semana, {comeco}. A mesma peça deu defeito {cfg.MINIMO_REPETICOES} vezes ou mais em {dias} dias{parou}.")
        if any("não resolv" in frase_do_defeito(defeito) for defeito in defeitos):
            texto += ' "Não resolveu" quer dizer que o defeito voltou depois daquele conserto.'
    else:
        texto = f"Nenhuma peça deu defeito {cfg.MINIMO_REPETICOES} vezes ou mais em {dias} dias."
        if not indicadores.tem_corretivas(agenda.tratada):
            texto = "Sem dados: a exportação não tem nenhuma OS corretiva, e é nelas que aparece o defeito que se repete."
    ws = v.nova_aba(livro, "Onde agir primeiro", "onde agir primeiro: defeitos que se repetem", texto, [4, 27, 44, 33, 31, 31])
    if n:
        v.cabecalho(ws, 4, ["", "Equipamento e peça", "O que está acontecendo", "Recomendado", "Ou então", "Sua escolha"])
        v.contador(ws, 3, 7, 5, 4 + n)
    linha = 5
    for posicao, defeito in enumerate(defeitos, start=1):
        if posicao == n + 1:
            outros = len(defeitos) - n
            titulo = f"Outros {outros} defeitos repetidos, menos urgentes" if outros > 1 else "Outro defeito repetido, menos urgente"
            v.secao(ws, linha + 1, f"{titulo} {ABRIR}")
            linha += 3
        recomendado, ou_entao = d.o_que_nao_resolveu(defeito)[1], d.ou_entao_do_defeito(defeito)
        v.registro(ws, linha, [posicao, f"{agenda.maquina(defeito['tag'])}: {defeito['componente']}", frase_do_defeito(defeito),
                               recomendado, ou_entao, None], fortes=(0, 1), altura=41 if posicao <= n else 33)
        v.escolha(ws, linha, 7, [recomendado, ou_entao])
        linha += 1
    if len(defeitos) > n:
        v.recolher_linhas(ws, linha - (len(defeitos) - n), linha - 1)
    if n:
        v.rodape(ws, linha + 1, SO_AQUI)
        if explicacao := explicar_recomendados({d.o_que_nao_resolveu(defeito)[1] for defeito in defeitos}):
            linha += 1
            v.frase(ws, linha + 1, explicacao, 7, size=10, italic=True, color=v.CINZA_REPETIDO)
    if sem_componente:
        v.rodape(ws, linha + (2 if n else -1), f"{'Outro' if sem_componente == 1 else 'Outros'} {sem_componente} "
                 f"{'defeito não diz' if sem_componente == 1 else 'defeitos não dizem'} qual foi a peça e não "
                 f"{'entra' if sem_componente == 1 else 'entram'} nesta lista.")


def prazo_da_preventiva(linha):
    """'vence terça 15/12', 'venceu há 9 dias'."""
    if pd.isna(linha["vencimento"]):
        return "sem data da última execução"
    if linha["situacao"] == "Atrasada":
        return f"venceu há {quantas(int(linha['dias_atraso']), 'dia', 'dias')}"
    return f"vence {f.dia_longo(linha['vencimento'])}"


def quando_sera_feita(agenda, numero):
    """'sexta 18/12, Marcos Lima (termina domingo 20/12)'."""
    comeca, termina = agenda.comeca[numero], agenda.termina[numero]
    texto = f"{f.dia_longo(comeca)}, {f.juntar(agenda.nomes[t] for t in agenda.quem[numero])}"
    return texto + (f" (termina {f.dia_longo(termina)})" if termina > comeca else "")


def separar_preventivas(agenda):
    """As preventivas da semana, cada uma num grupo só: {grupo: lista de linhas}."""
    grupos = {nome: [] for nome in ["sem_os", "conferir", "atrasadas", "depois", "fora", "no_prazo"]}
    for linha in agenda.preventivas.to_dict("records"):
        linha["os"] = None if pd.isna(linha["os_aberta"]) else d.numero_da_os(linha["os_aberta"])
        linha["numero"] = agenda.numero_na_programacao(linha["id_plano"], linha["os"])
        linha["legal"] = linha["id_plano"] in agenda.legais_por_plano
        if linha["os"] is None:
            grupo = "conferir" if linha["observacao"].startswith(preventivas.CONFERIR) else "sem_os"
        elif linha["numero"] is None:
            grupo = "fora"
        elif linha["situacao"] != "Vencendo":
            grupo = "atrasadas"
        else:
            grupo = "depois" if agenda.termina[linha["numero"]] > linha["vencimento"].normalize() else "no_prazo"
        grupos[grupo].append(linha)
    return grupos


def resumo_das_preventivas(grupos):
    """'2 ainda não têm OS. As outras 25 estão na programação, mas 3 já venceram e 9 serão feitas depois do vencimento.'."""
    n = {grupo: len(linhas) for grupo, linhas in grupos.items()}
    total, programadas = sum(n.values()), n["atrasadas"] + n["depois"] + n["no_prazo"]
    if not total:
        return "Nenhuma preventiva atrasada ou vencendo nesta semana."
    frases = []
    if n["sem_os"]:
        frases.append(f"{n['sem_os']} ainda não {'têm' if n['sem_os'] > 1 else 'tem'} OS.")
    if n["conferir"]:
        frases.append(f"{n['conferir']} para conferir antes de abrir.")
    if n["fora"]:
        frases.append(f"{n['fora']} com OS, mas fora da programação.")
    if programadas:
        quais = ("As outras " if programadas > 1 else "A outra ") if frases else ("As " if programadas > 1 else "")
        texto = f"{quais}{programadas if programadas > 1 or not frases else ''}".strip()
        texto = f"{texto} {'estão' if programadas > 1 else 'está'} na programação"
        ressalvas = ([f"{n['atrasadas']} já {'venceram' if n['atrasadas'] > 1 else 'venceu'}"] if n["atrasadas"] else []) + (
            [f"{n['depois']} {'serão feitas' if n['depois'] > 1 else 'será feita'} depois do vencimento"] if n["depois"] else [])
        frases.append(texto + (f", mas {f.juntar(ressalvas)}." if ressalvas else ", no prazo."))
    return " ".join(frases)


def aba_preventivas(livro, agenda, decididas, arquivo_para_abrir, aviso=""):
    grupos = separar_preventivas(agenda)
    ws = v.nova_aba(livro, "Preventivas", f"preventivas da semana de {v.periodo(agenda.dias[0], agenda.dias[-1])}",
                    resumo_das_preventivas(grupos), [28, 46, 34, 32, 34])
    linha = v.faixas(ws, 3, [(f"ATENÇÃO. {aviso}", True)] if aviso else [], 6) + 1
    onde = na_programacao(decididas["numero"][d.ABRIR_PREVENTIVA]) if d.ABRIR_PREVENTIVA in decididas["numero"] else ""
    # {plano: número da decisão} das inspeções legais (NRs) que precisam de decisão
    das_legais = {item["id_plano"]: decididas["numero"][assunto] for assunto in d.DAS_INSPECOES
                  for item in d.que_decidem(decididas["itens"].get(assunto, []))}

    def onde_decidir(item):
        return na_programacao(das_legais[item["id_plano"]]) if item["id_plano"] in das_legais else onde

    def tarefa(item):
        return item["tarefa"] + (": inspeção legal (NRs)" if item["legal"] and item["id_plano"] in das_legais else "")

    def escrever_grupo(linha, grupo, titulo, colunas, ultimas, fortes=(0,), cinzas=(4,), nota="", altura=25):
        """Uma seção da aba. ultimas: função que devolve os valores das duas últimas colunas. Devolve a próxima linha."""
        if not grupos[grupo]:
            return linha
        v.secao(ws, linha, titulo)
        linha += 1
        if nota:
            v.frase(ws, linha, nota, 6, bold=True, color=v.PRETO)
            linha += 1
        v.cabecalho(ws, linha, ["Equipamento", "Preventiva", "Prazo", *colunas])
        for item in grupos[grupo]:
            linha += 1
            v.registro(ws, linha, [agenda.maquina(item["tag"]), tarefa(item), prazo_da_preventiva(item), *ultimas(item)],
                       fortes=fortes, cinzas=cinzas, altura=altura)
        return linha + 2

    def na_agenda(item):
        return quando_sera_feita(agenda, item["numero"]), v.numero_ou_texto(item["os"])

    n = {grupo: len(linhas) for grupo, linhas in grupos.items()}
    linha = escrever_grupo(linha, "sem_os", f"Sem OS no sistema ({n['sem_os']})", ["Recomendado", "Onde decidir"],
                           lambda item: ("Abrir a OS", onde_decidir(item)), fortes=(0, 3), cinzas=())
    if n["sem_os"]:
        v.rodape(ws, linha - 1, f"Para abrir no sistema, use o arquivo {arquivo_para_abrir}, gerado junto com esta planilha.")
        linha += 1
    linha = escrever_grupo(linha, "conferir", f"Conferir antes de abrir ({n['conferir']})", ["Por quê", "Última execução"],
                           lambda item: (f.maiuscula(item["observacao"].removeprefix(f"{preventivas.CONFERIR}: ")),
                                         f"{item['ultima_execucao']:%d/%m/%Y}" if pd.notna(item["ultima_execucao"]) else "não registrada"),
                           cinzas=(), nota=f"{'Não está' if n['conferir'] == 1 else 'Não estão'} no arquivo {arquivo_para_abrir}: "
                           "abra a OS só se ela ainda não foi feita.")
    sem_data = any(pd.isna(item["vencimento"]) for item in grupos["atrasadas"])
    linha = escrever_grupo(linha, "atrasadas", f"Atrasadas{' ou sem data da última execução' if sem_data else ''}, mas já na "
                           f"programação ({n['atrasadas']})", ["Será feita em", "OS"], na_agenda)
    linha = escrever_grupo(linha, "fora", f"Com OS, mas fora da programação ({n['fora']})", ["Por quê", "OS"],
                           lambda item: (motivo_de_fora(agenda, item), v.numero_ou_texto(item["os"])))
    linha = escrever_grupo(linha, "depois", f"Serão feitas depois do vencimento ({n['depois']})", ["Será feita em", "OS"], na_agenda,
                           nota="Recomendado: antecipar se houver horas livres (Programação, aba Horas da equipe); se não, aceitar "
                                "o atraso." + onde_estao_as_outras(decididas, grupos["depois"])
                                + excecao_das_legais(agenda, decididas, grupos["depois"]), altura=21)
    if n["no_prazo"]:
        inicio = linha + 1
        linha = escrever_grupo(linha, "no_prazo", f"No prazo e já na programação: {n['no_prazo']}, nada a fazer {ABRIR}",
                               ["Será feita em", "OS"], na_agenda, fortes=(), altura=21)
        v.recolher_linhas(ws, inicio, linha - 2)


def motivo_de_fora(agenda, item):
    """Por que a OS da preventiva não está na semana."""
    if item["observacao"]:
        return item["observacao"]
    os_ = agenda.tratada[agenda.tratada["numero_os"].astype(str) == item["os"]]
    if prog.AGUARDANDO_PECA in set(os_["status"]):
        return "Esperando peça"
    return "Não coube na semana"


def onde_estao_as_outras(decididas, linhas):
    """' Destas 9, 3 mudaram de data e estão na decisão 6 da aba Decidir.': a decisão conta só as que mudaram de data."""
    mudaram = {item["numero_os"] for item in d.que_decidem(decididas["itens"].get(d.DATA_AJUSTADA, []))}
    n = sum(str(linha["numero"]) in mudaram for linha in linhas)
    if not n:
        return ""
    quais = "Ela" if len(linhas) == 1 else f"Destas {len(linhas)}, {n}" if n < len(linhas) else f"Estas {n}"
    return (f" {quais} {'mudou de data e está' if n == 1 else 'mudaram de data e estão'} na decisão "
            f"{decididas['numero'][d.DATA_AJUSTADA]} da aba Decidir.")


def excecao_das_legais(agenda, decididas, linhas):
    """A inspeção legal (NRs) não pode simplesmente aceitar o atraso: ' A caldeira é inspeção legal (NRs): decisão 2 ...'."""
    das_legais = {item["id_plano"] for item in decididas["itens"].get(inspecoes.FORA_DO_PRAZO, [])}
    maquinas = [f.com_artigo(f.nome_curto(item["tag"], agenda.maquinas)) for item in linhas if item["id_plano"] in das_legais]
    if not maquinas:
        return ""
    varias = len(maquinas) > 1
    quais = f.juntar(maquinas) if len(maquinas) <= 3 else f"{len(maquinas)} delas"
    return (f" {f.maiuscula(quais)} {'são inspeções legais' if varias else 'é inspeção legal'} (NRs): "
            f"decisão {decididas['numero'][inspecoes.FORA_DO_PRAZO]} da aba Decidir.")


def prazo_da_inspecao(linha, referencia):
    """'Vencida há 2 dias (12/12)', 'Vence amanhã, terça 15/12', 'Vence em 24 dias (07/01/2027)'."""
    dias, vence = linha["dias_para_vencer"], linha["vencimento"]
    if pd.isna(dias):
        return "Vencimento desconhecido"
    if dias < 0:
        return f"Vencida há {quantas(-int(dias), 'dia', 'dias')} ({f.data_curta(vence, referencia)})"
    if dias <= 1:
        return f"Vence {'amanhã' if dias else 'hoje'}, {f.dia_longo(vence)}"
    return f"Vence em {int(dias)} dias ({vence:%d/%m/%Y})"


def aba_inspecoes_legais(livro, agenda, decididas, aviso=""):
    """As que precisam de decisão em cima, depois as outras por prazo; as de mais de 90 dias ficam recolhidas."""
    decidir = {item["id_plano"]: (decididas["numero"][assunto], item["recomendado"])
               for assunto in [d.ABRIR_PREVENTIVA, prog.AGUARDANDO_PECA, *d.DAS_INSPECOES]
               for item in d.que_decidem(decididas["itens"].get(assunto, [])) if item["id_plano"] in agenda.legais_por_plano}
    linhas = agenda.legais.to_dict("records")
    agora = [linha for linha in linhas if linha["id_plano"] in decidir]
    perto = [linha for linha in linhas if linha["id_plano"] not in decidir and linha["situacao"] != inspecoes.DEPOIS]
    longe = [linha for linha in linhas if linha["id_plano"] not in decidir and linha["situacao"] == inspecoes.DEPOIS]
    em_dia = len(perto) + len(longe)
    if not linhas:
        texto = f"Nenhuma inspeção legal (NRs) marcada nos planos{f': {aviso}' if aviso else ''}."
    elif agora:
        texto = f"{len(agora)} {'precisam' if len(agora) > 1 else 'precisa'} de decisão agora."
        if em_dia:
            texto += f" {f'As outras {em_dia} estão' if em_dia > 1 else 'A outra está'} em dia."
    else:
        texto = f"Nenhuma precisa de decisão agora. {f'As {em_dia} estão' if em_dia > 1 else 'A única marcada está'} em dia."
    ws = v.nova_aba(livro, ABA_DAS_INSPECOES, f"inspeções legais (NRs), prazos contados de {agenda.hoje:%d/%m/%Y}", texto,
                    [28, 42, 32, 36, 36])
    if aviso and linhas:
        v.frase(ws, 3, f"ATENÇÃO: {aviso}.", 6, altura=36, bold=True, color=v.VERMELHO)
    linha = 4
    if linhas:
        v.cabecalho(ws, 4, ["Equipamento", "Inspeção legal (NRs)", "Prazo", "Recomendado", "Onde decidir"])
        linha = 5
    for item in [*agora, *perto, *longe]:
        if longe and item is longe[0]:
            v.secao(ws, linha + 1, f"{quantas(len(longe), 'vence', 'vencem')} depois de {inspecoes.FAIXAS[-1][0]} dias {ABRIR}")
            linha += 2
        numero, recomendado = decidir.get(item["id_plano"], (None, "Nada por enquanto"))
        extra = item["observacao"] if item["observacao"] not in ("", "Sem OS aberta") and numero is None else ""
        v.registro(ws, linha, [agenda.maquina(item["tag"]), item["tarefa"], prazo_da_inspecao(item, agenda.inicio), recomendado,
                               na_programacao(numero) if numero else extra], fortes=(0, 3) if numero else (0,), altura=36 if numero else 28)
        if numero:
            v.pintar(ws, linha, 2, 4, v.FUNDO_GRAVE)
        linha += 1
    if longe:
        v.recolher_linhas(ws, linha - len(longe), linha - 1)
    v.rodape(ws, linha + 1, "Quais máquinas entram nesta lista e os prazos são definidos pelo Profissional Habilitado.")


def erro_e_correcao(linha):
    """(o que está errado, o que fazer) de um problema da limpeza. O que não está aqui aparece com o texto da limpeza."""
    problema, detalhe = linha["problema"], str(linha["detalhe"])
    escrito = detalhe[detalhe.index("'") + 1:detalhe.rindex("'")] if detalhe.count("'") >= 2 else detalhe
    if problema == "TAG fora do padrão":
        if escrito.strip() == linha["tag"]:
            return f"TAG com espaço sobrando no {'começo' if escrito[:1].isspace() else 'fim'}", "Apagar o espaço"
        return f'TAG digitada como "{escrito.strip()}"', f"Trocar por {linha['tag']}"
    conhecidos = {
        "TAG não existe no cadastro": (f'A TAG "{escrito.strip()}" não está no cadastro de equipamentos', "Corrigir a TAG ou cadastrar o "
                                       "equipamento"),
        "Data de fim antes do início": ("A data de fim é anterior ao início", "As duas datas estão invertidas: troque uma pela outra"),
        "Descrição sem informação": (f'A descrição só diz "{escrito}"' if escrito.strip() else "A descrição está vazia",
                                     "Escrever o que foi feito"),
        "OS concluída sem horas reais": ("OS concluída sem as horas trabalhadas", "Preencher as horas trabalhadas"),
        "OS duplicada": ("A OS veio duas vezes na exportação", "Conferir se está repetida no sistema"),
        "Horas reais absurdas": (f"As horas trabalhadas não parecem certas: {detalhe.replace('.', ',')}", "Conferir as horas trabalhadas"),
        "Número de OS repetido": ("O mesmo número foi usado em OS diferentes", "Corrigir o número no sistema"),
    }
    return conhecidos.get(problema, (problema, f.maiuscula(detalhe)))


def aba_corrigir_dados(livro, agenda, novos):
    n = len(novos)
    texto = (f"{quantas(n, 'informação', 'informações')} para corrigir no sistema. Marque \"Sim\" quando corrigir." if n
             else "Nenhum erro novo nesta semana.")
    ws = v.nova_aba(livro, "Corrigir dados", "dados para corrigir: erros novos desta semana", texto, [29, 11, 48, 52, 14])
    if n:
        v.cabecalho(ws, 4, ["Equipamento", "OS", "O que está errado", "O que fazer", "Corrigido?"])
    for linha, problema in enumerate(novos.to_dict("records"), start=5):
        v.registro(ws, linha, [agenda.maquina(problema["tag"]), v.numero_ou_texto(problema["numero_os"]), *erro_e_correcao(problema), None],
                   fortes=(0,), altura=25)
        v.escolha(ws, linha, 6, ["Sim", "Não"])


def aba_servico_em_aberto(livro, agenda, resumo, lista, momento):
    ws = v.nova_aba(livro, "Serviço em aberto", "serviço em aberto (só para consulta)", f"{len(lista)} OS e "
                    f"{f.numero(lista['horas_estimadas'].sum())} h em aberto em {momento:%d/%m/%Y}.", consulta=True)
    planos = dict(zip(zip(agenda.tratada["numero_os"], agenda.tratada["tag"]), agenda.tratada["id_plano"]))
    lista = lista.assign(id_plano=[planos.get(chave) for chave in zip(lista["numero_os"], lista["tag"])])
    colunas = [
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 17),
        Coluna("Equipamento", lambda linha: agenda.maquina(linha["tag"]), 30),
        Coluna("Prioridade", "prioridade", 12, v.INTEIRO),
        Coluna("Serviço", agenda.servico, 50),
        Coluna("Idade (dias)", "idade_dias", 14, v.INTEIRO),
        Coluna("Horas", "horas_estimadas", 9, v.HORAS),
        Coluna("Situação no sistema", "status", 21),
        Coluna("Tipo", "tipo", 13, recolhida=True),
        Coluna("Especialidade", "especialidade", 17, recolhida=True),
        Coluna("Abertura", "data_abertura", 17, v.DATA_HORA, True),
        Coluna("Descrição original", "descricao", 80, recolhida=True),
        Coluna("TAG", "tag", 12, recolhida=True),
    ]
    sem_horas = (~(lista["horas_estimadas"] > 0)).sum()
    # As prioridades mudam com os dados (P2 (h), P3 (h)...): ficam recolhidas, com o que sobrar da tabela
    a_vista = ["especialidade", "Nº de OS", "Total (h)", "Backlog (semanas)"]
    resto = [nome for nome in resumo.columns if nome not in a_vista]
    larguras_livres = len(colunas) - 7                       # colunas recolhidas que a lista de baixo já abriu
    v.definir_larguras(ws, [*colunas, *[Coluna(None, None, 23, None, True)] * max(0, len(resto) - larguras_livres)])
    avisos = [(f"ATENÇÃO: {sem_horas} OS sem horas previstas somam zero, e a fila real é maior.", False)] if sem_horas else []
    linha = v.faixas(ws, 3, avisos, 8) + 1
    ultima = v.escrever_tabela(ws, linha, [
        Coluna("Especialidade", "especialidade", None), Coluna("OS", "Nº de OS", None, v.INTEIRO),
        Coluna("Horas", "Total (h)", None, v.HORAS),
        Coluna("Semanas de trabalho", "Backlog (semanas)", None, v.UMA_CASA_ESQUERDA), v.VAZIA, v.VAZIA, v.VAZIA,
        *[Coluna(nome, nome, None, v.HORAS) for nome in resto],
        ], resumo)
    v.secao(ws, ultima + 2, "OS em aberto, por prioridade e idade")
    v.escrever_tabela(ws, ultima + 3, colunas, lista, filtro=True)


def aba_dados_historico(livro, problemas, novos):
    ws = v.nova_aba(livro, "Dados (histórico)", "todos os erros desde o começo (só para consulta)", "Só para consulta.", consulta=True)
    contagem = pd.DataFrame({
        "novos_semana": novos.groupby("problema").size(),
        "historico": problemas.groupby("problema").size(),
    }).fillna(0).astype(int).rename_axis("problema").reset_index()
    colunas = [
        Coluna("Problema", "problema", 40),
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 11),
        Coluna("TAG", "tag", 12),
        Coluna("Detalhe", "detalhe", 82),
        Coluna("Tipo", "tipo", 13, recolhida=True),
        Coluna("Situação", "status", 16, recolhida=True),
        Coluna("Abertura", "data_abertura", 17, v.DATA_HORA, True),
        Coluna("Fim", "data_fim", 17, v.DATA_HORA, True),
    ]
    v.definir_larguras(ws, colunas)
    ultima = v.escrever_tabela(ws, 4, [
        Coluna("Problema", "problema", None), Coluna("Semana", "novos_semana", None, v.INTEIRO),
        Coluna("Total", "historico", None, v.INTEIRO)], contagem)
    v.secao(ws, ultima + 2, "Todas as OS com problema")
    v.escrever_tabela(ws, ultima + 3, colunas, problemas, filtro=True)


def gerar_relatorio(caminho, semana, agenda, decididas, serie, periodo_12, backlog_resumo, backlog_lista, problemas,
                    problemas_semana, sem_componente):
    """Cria o Excel da semana, com as abas do dia a dia na frente e as de consulta no fim.

    semana: dicionário com inicio, fim, ressalvas, avisos_dados, observacoes, historico_desde, aviso_preventivas e
    arquivo_para_abrir. agenda e decididas: os mesmos da Programação, para os números das decisões baterem.
    """
    livro = v.novo_livro(v.RELATORIO)
    aba_resumo(livro, semana, agenda, decididas, serie, periodo_12, agenda.legais, problemas_semana)
    aba_onde_agir(livro, agenda, sem_componente)
    aba_preventivas(livro, agenda, decididas, semana["arquivo_para_abrir"], semana.get("aviso_preventivas", ""))
    aba_inspecoes_legais(livro, agenda, decididas, semana.get("aviso_legais", ""))
    aba_corrigir_dados(livro, agenda, problemas_semana)
    aba_servico_em_aberto(livro, agenda, backlog_resumo, backlog_lista, semana["fim"])
    aba_12_semanas(livro, serie, semana["historico_desde"])
    aba_dados_historico(livro, problemas, problemas_semana)
    v.gravar(livro, caminho)


# ---------------------------------------------------------------------------
# Histórico de manutenções: arquivo separado
# ---------------------------------------------------------------------------

ACOMPANHAR, MAIS_UM_MES, SEM_CAUSA = "Acompanhar", "Acompanhar mais um mês", "desconhecida"
# Causa com mais horas paradas -> o que se recomenda
POR_CAUSA = {"desgaste": "Ver se a peça precisa ser trocada mais cedo", "elétrica": "Inspecionar a parte elétrica",
             "lubrificação": "Rever o plano de lubrificação", "operação": "Orientar os operadores",
             SEM_CAUSA: "Registrar a causa nas OS", hist.NAO_INFORMADA: "Registrar a causa nas OS"}


def por_que_parou(linha):
    """'Parou 22 vezes. Causa principal: desgaste (50% das horas).'."""
    if not linha["falhas"] > 0:
        return "Fora do cadastro de equipamentos" if linha["descricao"] == hist.FORA_DO_CADASTRO else "Não parou por defeito"
    texto = f"Parou {quantas(int(linha['falhas']), 'vez', 'vezes')}."
    causa, parte = linha["principal_causa"], linha["pct_principal"]
    sem_causa = causa in (SEM_CAUSA, hist.NAO_INFORMADA)
    if pd.isna(parte):
        texto += " Sem tempo parado registrado."
    else:
        quanto = f"({f.numero(parte * 100, 0)}% das horas)"
        texto += (f" A maior parte sem causa registrada {quanto}." if sem_causa and parte > 0.5
                  else f" Causa principal: {'não registrada' if sem_causa else causa} {quanto}.")
    return texto + ("" if linha["base_mtbf"] == "ok" else " Poucas paradas para concluir.")


def recomendado_do_equipamento(linha):
    if not linha["falhas"] > 0:
        return "Corrigir a TAG nas OS" if linha["descricao"] == hist.FORA_DO_CADASTRO else "Nada por enquanto"
    return ACOMPANHAR if linha["base_mtbf"] != "ok" else POR_CAUSA.get(linha["principal_causa"], ACOMPANHAR)


def nomes_do_historico(tabela):
    """{TAG: nome}. Fora do cadastro: 'XX-999 (fora do cadastro)'."""
    nomes = f.nomes_dos_equipamentos(tabela[tabela["descricao"] != hist.FORA_DO_CADASTRO])
    fora = tabela.loc[tabela["descricao"] == hist.FORA_DO_CADASTRO, "tag"]
    return {**nomes, **{tag: f"{tag} (fora do cadastro)" for tag in fora}}


SEM_CORRETIVAS = "Sem dados: a exportação não tem nenhuma OS corretiva."


def aba_equipamentos(livro, historico, nomes, tem_corretivas=True):
    ficha = historico["ficha"].to_dict("records")
    inicio, fim = historico["periodo"]
    em = f"em {f.duracao(inicio, fim)}"
    primeiros = [linha for linha in ficha[:cfg.PRIMEIROS_DA_LISTA] if linha["falhas"] > 0]
    outros = ficha[len(primeiros):]
    n = len(primeiros)
    quais = f"as {n} máquinas que mais ficaram paradas {em}" if n > 1 else f"a máquina que mais ficou parada {em}"
    texto = (f'Para planejar o mês: {quais}. Para decidir a semana, use "Onde agir primeiro", no Relatório.' if n
             else f"Nenhuma máquina parou por defeito {em}." if tem_corretivas else SEM_CORRETIVAS)
    ws = v.nova_aba(livro, "Equipamentos", f"equipamentos que mais pararam {em}", texto, [4, 26, 14, 44, 31, 25, 27])
    titulos = ["", "Equipamento", "Horas paradas", "Por quê", "Recomendado", "Ou então", "Sua escolha"]

    def escrever_equipamento(linha, posicao, equipamento, altura, fortes, ou_entao=""):
        horas = equipamento["tempo_parado_h"] if tem_corretivas else np.nan
        sem_dados = not tem_corretivas and equipamento["descricao"] != hist.FORA_DO_CADASTRO
        v.registro(ws, linha, [posicao, nomes[equipamento["tag"]], None if pd.isna(horas) else round(horas, 1),
                               "Sem dados de parada" if sem_dados else por_que_parou(equipamento),
                               d.SEM_CORRETIVAS if sem_dados else recomendado_do_equipamento(equipamento), ou_entao, None],
                   fortes=fortes, altura=altura)
        ws.cell(linha, 4).number_format = "#,##0.0"

    linha = 5
    if n:
        v.cabecalho(ws, 4, titulos)
        v.contador(ws, 3, 8, 5, 4 + n)
        v.barras_na_celula(ws, 4, 5, 4 + n)
    for posicao, equipamento in enumerate(primeiros, start=1):
        # Quando o recomendado já é acompanhar, a outra saída é agir
        ou_entao = "Procurar a causa agora" if recomendado_do_equipamento(equipamento) == ACOMPANHAR else MAIS_UM_MES
        escrever_equipamento(linha, posicao, equipamento, 41, (0, 1), ou_entao)
        v.escolha(ws, linha, 8, [recomendado_do_equipamento(equipamento), ou_entao])
        linha += 1
    if outros:
        v.secao(ws, linha + 1, (f"{'Os outros' if n else 'Os'} {len(outros)} equipamentos" if len(outros) > 1 else
                                "O outro equipamento" if n else "O equipamento") + f" {ABRIR}")
        v.cabecalho(ws, linha + 2, titulos)
        primeira = linha + 2
        linha += 3
        for posicao, equipamento in enumerate(outros, start=n + 1):
            escrever_equipamento(linha, posicao, equipamento, 33, ())
            linha += 1
        v.recolher_linhas(ws, primeira, linha - 1)
    notas = [SO_AQUI] if n else []
    if historico["depois_do_periodo"]:
        notas.append(f"{f.numero(historico['depois_do_periodo'], 0)} OS abertas depois do período entram no custo, mas não nas paradas.")
    for posicao, texto in enumerate(notas, start=1):
        v.rodape(ws, linha + posicao, texto)


def frase_das_causas(causas, custos, total, nomes, em):
    """'Em 2 anos, desgaste causou 40% das horas paradas. As 3 envasadoras são os equipamentos que mais gastam material...'."""
    frases = []
    if len(causas) and causas["tempo_parado_h"].sum() > 0:
        maior = causas.iloc[0]
        parte = f"{f.numero(maior['pct_total'] * 100, 0)}% das horas paradas"
        if maior["causa_falha"] in (SEM_CAUSA, hist.NAO_INFORMADA):
            frases.append(f"{em}, {parte} não têm causa registrada.")
        elif maior["causa_falha"] == hist.VARIAS_CAUSAS:
            frases.append(f"{em}, {parte} têm mais de uma causa.")
        else:
            frases.append(f"{em}, {maior['causa_falha']} causou {parte}.")
    gastam = [nomes[tag] for tag in custos.loc[custos["custo_material"] > 0, "tag"].head(3)]
    if len(gastam) == 3 and len({nome.split()[0] for nome in gastam}) == 1 and not f.so_codigo(gastam[0]):
        tipo = gastam[0].split()[0].lower()
        iguais = sum(nome.split()[0].lower() == tipo for nome in nomes.values())
        quais = f"{'As' if f.feminino(tipo) else 'Os'} 3 {f.plural(tipo)}" if iguais == 3 else None
        frases.append(f"{quais or f.maiuscula(f.juntar(gastam))} são os equipamentos que mais gastam material.")
    elif gastam:
        frases.append(f"{f.juntar(gastam)} {'são os equipamentos que mais gastam' if len(gastam) > 1 else 'é o equipamento que mais gasta'} "
                      "material.")
    sem_custo = int(total["custo_zero"] + total["custo_vazio"])
    if sem_custo:
        frases.append(f"O gasto real pode ser maior: {f.numero(sem_custo, 0)} de {f.numero(total['total_os'], 0)} ordens não têm custo "
                      "lançado.")
    return " ".join(frases)


def aba_causas_e_custo(livro, historico, nomes, tem_corretivas=True):
    causas, custos, status = historico["causas"], historico["custos"], historico["custo_status"]
    periodo = f.duracao(*historico["periodo"])       # o mesmo da aba Equipamentos
    frase = frase_das_causas(causas, custos, status.iloc[-1], nomes, f"Em {periodo}") or "Nenhuma parada e nenhum custo no período."
    if not tem_corretivas:
        frase = f"{SEM_CORRETIVAS} O custo também não conta o delas. {frase}"
    ws = v.nova_aba(livro, "Causas e custo", "por que param e quanto custam", frase, [32, 18, 20, 42])

    def sem_custo(linha):
        return f"{linha['custo_zero'] + linha['custo_vazio']} de {linha['total_os']}"

    def escrever_linha(linha, valores, fortes, altura, formato):
        v.registro(ws, linha, valores, fortes=fortes, altura=altura)
        ws.cell(linha, 3).number_format, ws.cell(linha, 4).number_format = formato, "0%"

    v.secao(ws, 4, "Por que as máquinas param")
    v.cabecalho(ws, 5, ["Causa", "Horas paradas", "Parte do total", "O que fazer"])
    nomes_das_causas = {SEM_CAUSA: "Causa não registrada", hist.NAO_INFORMADA: "Causa não informada (campo vazio)"}
    linha = 6
    for causa in causas.to_dict("records"):
        nome = causa["causa_falha"]
        escrever_linha(linha, [nomes_das_causas.get(nome, f.maiuscula(nome)), round(causa["tempo_parado_h"], 1), causa["pct_total"],
                               POR_CAUSA.get(nome, ACOMPANHAR)], (0,), 23, "#,##0.0")
        linha += 1
    if not tem_corretivas:
        v.registro(ws, linha, ["Sem dados", None, None, d.SEM_CORRETIVAS], fortes=(0,), altura=23)
        linha += 1
    v.barras_na_celula(ws, 3, 6, linha - 1)
    if fora := historico["falhas_fora_do_cadastro"]:
        v.rodape(ws, linha, f"{quantas(fora, 'parada', 'paradas')} em TAG fora do cadastro {'fica' if fora == 1 else 'ficam'} de fora, como no "
                 "Relatório.")
        linha += 1

    linha += 1
    v.secao(ws, linha, f"Onde o material custa mais (total de R$ {f.numero(custos['custo_material'].sum(), 2)} em {periodo})")
    v.cabecalho(ws, linha + 1, ["Equipamento", "Custo (R$)", "Parte do total", "Ordens sem custo lançado"])
    primeira, primeiros = linha + 2, cfg.PRIMEIROS_DA_LISTA
    linha = primeira
    for posicao, custo in enumerate(custos.to_dict("records")):
        if posicao == primeiros:
            outros = len(custos) - primeiros
            v.secao(ws, linha + 1, f"{f'Os outros {outros} equipamentos' if outros > 1 else 'O outro equipamento'} {ABRIR}")
            linha += 2
        escrever_linha(linha, [nomes.get(custo["tag"], custo["tag"]), custo["custo_material"], custo["pct_total"], sem_custo(custo)],
                       (0,) if posicao < primeiros else (), 23, "#,##0")
        linha += 1
    v.barras_na_celula(ws, 3, primeira, primeira + min(len(custos), primeiros) - 1)
    if len(custos) > primeiros:
        v.recolher_linhas(ws, primeira + primeiros + 2, linha - 1)

    v.secao(ws, linha + 1, "Custo por situação da OS (clique no + para abrir)")
    linha += 2
    for situacao in status.to_dict("records"):
        escrever_linha(linha, [situacao["status"], situacao["custo_material"], None, sem_custo(situacao)], (), 21, "#,##0")
        linha += 1
    v.recolher_linhas(ws, linha - len(status), linha - 1)


def aba_linha_do_tempo(livro, historico, nomes):
    linha_do_tempo = historico["linha_do_tempo"]
    ws = v.nova_aba(livro, "Linha do tempo", "todas as ordens (só para consulta)", f"{f.numero(len(linha_do_tempo), 0)} OS. Escolha o "
                    "equipamento no filtro da coluna Equipamento.", consulta=True)
    sem_observacao = linha_do_tempo["observacao"].fillna("").eq("").all()       # só ocupa espaço quando há alguma
    colunas = [
        Coluna("Equipamento", lambda linha: nomes.get(linha["tag"], linha["tag"]), 30),
        Coluna("Abertura", "data_abertura", 13, v.DATA),
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 10),
        Coluna("Tipo", "tipo", 13),
        Coluna("Serviço", lambda linha: v.texto_normal(linha["descricao"]), 82),
        Coluna("Parada (h)", "parado_relogio_h", 13, v.HORAS),
        Coluna("Causa", "causa_falha", 16),
        Coluna("Observação", "observacao", 40, recolhida=sem_observacao),
        Coluna("Situação", "status", 17, recolhida=True),
        Coluna("Especialidade", "especialidade", 17, recolhida=True),
        Coluna("Parou?", "parada_equipamento", 10, recolhida=True),
        Coluna("Material (R$)", "custo_material", 15, v.CENTAVOS, True),
        Coluna("Abertura com hora", "data_abertura", 19, v.DATA_HORA, True),
        Coluna("Fim", "data_fim", 18, v.DATA_HORA, True),
        Coluna("Descrição original", "descricao", 80, recolhida=True),
        Coluna("TAG", "tag", 10, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)
    v.escrever_tabela(ws, 4, colunas, linha_do_tempo, filtro=True, congelar=True)


def gerar_historico(caminho, historico, tem_corretivas=True):
    """Excel do histórico. tem_corretivas=False: a exportação não trouxe nenhuma, e as paradas ficam sem dados, e não com zero."""
    livro = v.novo_livro(v.HISTORICO)
    nomes = nomes_do_historico(pd.concat([historico["ficha"], historico["custos"]])[["tag", "descricao"]].drop_duplicates("tag"))
    aba_equipamentos(livro, historico, nomes, tem_corretivas)
    aba_causas_e_custo(livro, historico, nomes, tem_corretivas)
    aba_linha_do_tempo(livro, historico, nomes)
    v.gravar(livro, caminho)


# ---------------------------------------------------------------------------
# Visual antigo: só a preditiva usa (é um estudo, fora da rotina da semana)
# ---------------------------------------------------------------------------

FUNDO_CABECALHO = PatternFill("solid", fgColor="F2F2F2")
BORDA_INFERIOR = Border(bottom=Side(style="thin", color="808080"))

# Nome que aparece no Excel para cada coluna interna
NOMES = {
    "versao": "Versão", "falhas_no_teste": "Falhas no teste", "falhas_pegas": "Falhas pegas",
    "falhas_perdidas": "Falhas perdidas", "alarmes": "Alarmes", "alarmes_falsos": "Alarmes falsos",
    "pct_falhas_pegas": "% das falhas pegas", "pct_alarmes_certos": "% dos alarmes certos", "modo": "Modo de falha",
    "regra_alerta": "Regra de alerta", "casos_treino": "Casos no treino", "falhas_treino": "Falhas no treino",
    "pct_falha": "% de falha", "variavel": "Variável", "regra_real": "Regra real (página da base)",
    "limites_da_arvore": "Limites da árvore",
}
FORMATOS = {"pct_falhas_pegas": v.PCT, "pct_alarmes_certos": v.PCT, "pct_falha": v.PCT}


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
