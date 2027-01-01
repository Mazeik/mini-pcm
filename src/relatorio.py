"""
Relatórios em Excel do Mini-PCM, feitos para o programador de PCM.

Programação (Fase 3): Para decidir, Quem faz o quê, Horas da equipe e Comparação.
Relatório semanal (Fases 1, 2 e 4): Resumo, O que mais quebra, Backlog, Preventivas, Inspeções legais (NRs),
Corrigir dados, 12 semanas, Dados (histórico) e Log.
Histórico de manutenções: Equipamentos, Causas e custo e Linha do tempo.

Este arquivo diz o que cada aba mostra; cores, tabelas e gráficos estão em visual.py. À vista ficam poucas
colunas: o resto continua na mesma aba, recolhido no botão + do Excel.
"""

import re

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src import configuracao as cfg
from src import inspecoes, ressalvas
from src import programacao as prog
from src import visual as v
from src.visual import Coluna

DIAS = prog.NOMES_DIAS

# Assuntos de "Para decidir" que têm a lista no relatório semanal, e não na própria aba
FALHA_REPETIDA = "Analisar falha repetida"
CORRIGIR_DADOS = "Corrigir dados no sistema de origem"
SEM_HISTORICO = "Conferir preventivas sem histórico"


def novo_livro():
    livro = Workbook()
    livro.remove(livro.active)
    return livro


def numero_br(valor, casas=0):
    """1234.5 -> '1.234,50': o Python escreve milhar com vírgula, então os dois são trocados."""
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def tudo_vazio(tabela, coluna):
    """A coluna de observação só ocupa espaço à vista quando há alguma."""
    return tabela[coluna].fillna("").eq("").all()


def quantas(quantidade, singular, plural):
    return f"{quantidade} {singular if quantidade == 1 else plural}"


# ---------------------------------------------------------------------------
# Programação: Para decidir
# ---------------------------------------------------------------------------

VER_LISTA = "Ver a situação na lista abaixo"

# O que fazer em cada assunto da lista. Os que não estão aqui já dizem o que fazer no próprio nome
O_QUE_FAZER = {
    inspecoes.JA_VENCIDA: "Fazer o quanto antes",
    inspecoes.FORA_DO_PRAZO: "Combinar outra data, antes do vencimento",
    inspecoes.SEM_VENCIMENTO: "Conferir o último laudo",
    inspecoes.ABRIR_OS: "Abrir a OS no sistema",
    "Urgente fora da semana": "Arrumar vaga nesta semana: é prioridade 1 ou 2",
    "Data prometida não cabe": "Combinar outra data com quem pediu",
    "Parada aberta com falha nova": "Encerrar a parada antiga, se o equipamento já voltou",
    prog.AGUARDANDO_PECA: "Cobrar a compra",
    "Dupla em turnos diferentes": "Combinar o horário dos dois",
    "Dupla em dias diferentes": "Ajustar o dia de um dos dois",
    "Data prometida ajustada": "Validar a nova data",
    "Preventiva mudou de dia": "Validar o novo dia",
    "Abrir preventiva no sistema": "Abrir no sistema (arquivo preventivas_para_abrir)",
    "Fica para a próxima semana": "Aceitar ou trocar por outra OS",
    FALHA_REPETIDA: "Procurar a causa",
    CORRIGIR_DADOS: "Corrigir no sistema",
}

# A frase do assunto não serve para toda OS: nestes assuntos, a situação de cada uma vale mais
SEGUEM_A_SITUACAO = [inspecoes.JA_VENCIDA, inspecoes.FORA_DO_PRAZO, inspecoes.ABRIR_OS, "Urgente fora da semana",
                     "Fica para a próxima semana"]
PELA_SITUACAO = [      # (trecho do detalhe, o que fazer): vale o primeiro que aparecer
    ("concluída sem data de fim", "Conferir antes a OS concluída sem data de fim"),
    ("aguardando peça", "Cobrar a compra da peça"),
    (prog.DIVIDIR, "Dividir em etapas"),
    (prog.SEM_ESTIMATIVA, "Estimar as horas da OS"),
    ("trocar de lugar com uma delas", "Trocar de lugar com uma OS comum"),
    # Falta gente ou escala: arrumar vaga, trocar por outra OS ou adiantar não resolve
    *[(trecho, VER_LISTA) for trecho in [
        "nenhum técnico da especialidade", "precisa de ", prog.SEM_EQUIPE_NA_SEMANA, prog.SEM_DIA_COMUM,
        "ninguém da especialidade trabalha até", "a escala não tem dupla", "o prazo acaba antes desta semana"]],
]


def o_que_fazer(assunto, detalhes):
    """A frase do assunto, ou a que a situação de cada OS pede: 'Dividir em etapas (2); Arrumar vaga nesta semana (1)'."""
    padrao = O_QUE_FAZER.get(assunto, VER_LISTA)
    if assunto not in SEGUEM_A_SITUACAO:
        return padrao
    acoes = pd.Series([next((acao for trecho, acao in PELA_SITUACAO if trecho in detalhe), padrao) for detalhe in detalhes])
    contagem = acoes.value_counts()
    return contagem.index[0] if len(contagem) == 1 else "; ".join(f"{acao} ({n})" for acao, n in contagem.items())


# Vão na faixa vermelha, no topo: risco legal ou serviço urgente que ficou de fora
GRAVES = [inspecoes.JA_VENCIDA, inspecoes.FORA_DO_PRAZO, inspecoes.SEM_VENCIMENTO, inspecoes.ABRIR_OS,
          "Urgente fora da semana"]
# Vão na faixa amarela: dado ruim que pode mudar a programação
DADO_RUIM = ["Parada aberta com falha nova", *dict.fromkeys(ressalvas.PARA_DECIDIR.values()), "Estimar horas da OS",
             "Conferir TAG no cadastro", "Número de OS repetido"]

MOTIVOS_CURTOS = {prog.SEM_DUPLA_NO_TURNO: "Falta dupla livre no mesmo turno",
                  prog.SEM_HORAS: "Especialidade sem horas livres"}


def nomes_curtos(carga):
    """{código: primeiro nome}; quem tem o primeiro nome repetido fica com o nome inteiro."""
    nomes = carga.set_index("id_tecnico")["nome"].astype(str)
    primeiros = nomes.str.split().str[0].fillna(nomes)
    return nomes.where(primeiros.duplicated(keep=False), primeiros).to_dict()


def aviso_de_data_curto(trecho):
    """'começa em 16/12, depois do dia prometido (15/12): dia já cheio' -> 'Adiada de 15/12 para 16/12: dia já cheio'."""
    if achou := re.fullmatch(r"data prometida \((.+?)\) já passou: colocada na segunda", trecho):
        return f"Era para {achou[1]}, já passou: ficou na segunda"
    if achou := re.fullmatch(r"começa em (\S+), depois do dia prometido \((\S+)\)(.*)", trecho):
        return f"Adiada de {achou[2]} para {achou[1]}{achou[3]}"
    if achou := re.fullmatch(r"adiantada para (\S+) para terminar na semana \(prometida (\S+)\)(.*)", trecho):
        return f"Adiantada de {achou[2]} para {achou[1]}{achou[3]}"
    return trecho


def situacao_curta(linha, nomes, ano):
    """O detalhe da OS em poucas palavras, sem repetir o assunto. O texto completo fica na coluna recolhida.

    Um texto que esta função não conhece aparece inteiro: nunca some.
    """
    assunto, texto = linha["assunto"], linha["detalhe"]
    if texto in MOTIVOS_CURTOS:
        texto = MOTIVOS_CURTOS[texto]
    elif assunto == prog.AGUARDANDO_PECA:
        texto = texto.removesuffix(": fora da programação até a peça chegar, cobrar a compra")
        if linha["idade_dias"] > 1:
            texto = re.sub(r"^(aberta em \S{10})", rf"\1, há {linha['idade_dias']:.0f} dias", texto)
    elif assunto == "Dupla em turnos diferentes":
        texto = texto.removesuffix(": combinar o horário")
        for codigo, nome in nomes.items():     # só o código antes de " no ", para não trocar outro número
            texto = re.sub(rf"(^| e ){re.escape(str(codigo))} no ", lambda achou: f"{achou[1]}{nome} no ", texto)
    elif assunto == "Data prometida ajustada":
        texto = "; ".join(aviso_de_data_curto(trecho) for trecho in texto.split("; "))
    elif assunto == "Abrir preventiva no sistema":
        texto = texto.removesuffix(" (CSV de OS a abrir)")
    elif assunto in GRAVES:
        texto = re.sub(r"^plano \S+: ", "", texto)
        texto = re.sub(r"^(vence em \S+); programada, termina em (.+?), depois do vencimento",
                       r"\1, mas só termina em \2", texto)
        texto = re.sub(r": a data prometida \(\S+\) já é depois do vencimento, combinar outra$", "", texto)
    # O ano da semana não precisa aparecer; os outros, sim. Só em data: a OS 15376/2026 fica inteira
    texto = re.sub(rf"(?<![\d/])(\d\d/\d\d)/{ano}(?!\d)", r"\1", texto)
    return texto[:1].upper() + texto[1:]


def contar_assuntos(tabela, assuntos):
    """'Conferir data programada: 2; Estimar horas da OS: 1', só dos que existem."""
    contagem = tabela.groupby("assunto", sort=False)["quantidade"].sum()
    return "; ".join(f"{assunto}: {contagem[assunto]}" if contagem[assunto] else assunto
                     for assunto in assuntos if assunto in contagem.index)


def aba_para_decidir(livro, decisoes, outros, inicio, fim, comparacao, versao, carga, falta_de_peca=""):
    """Primeira aba: só o que a ferramenta não resolve e depende do programador.

    falta_de_peca: quantas OS e horas estão paradas por falta de peça (pecas.resumo).
    """
    numeros = comparacao.set_index("Indicador")[versao]
    ws = v.nova_aba(livro, "Para decidir", f"O que depende de você na semana de {v.periodo(inicio, fim)}",
                    f"A semana já está montada: {numeros['OS programadas']} OS, "
                    f"{numero_br(numeros['Horas programadas'], 1)} h, {numeros['OS prometidas mantidas']} datas "
                    f"prometidas mantidas. {v.MAIS_COLUNAS}")
    nomes = nomes_curtos(carga)
    colunas = [
        Coluna("Assunto", "assunto", 38),
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 11),
        Coluna("TAG", "tag", 11),
        Coluna("Situação", lambda linha: situacao_curta(linha, nomes, inicio.year), 58),
        Coluna("Horas", "horas_estimadas", 10, v.HORAS),
        Coluna("Especialidade", "especialidade", 17),
        Coluna("Tipo", "tipo", 13, recolhida=True),
        Coluna("Prioridade", "prioridade", 12, v.INTEIRO, True),
        Coluna("Prioridade com idade", "prioridade_efetiva", 21, v.INTEIRO, True),
        Coluna("Idade (dias)", "idade_dias", 13, v.INTEIRO, True),
        Coluna("Criticidade", "criticidade", 13, recolhida=True),
        Coluna("Técnicos na OS", "executantes", 16, v.INTEIRO, True),
        Coluna("Texto completo", "detalhe", 90, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)

    resumo = decisoes.groupby("assunto", sort=False).size().rename("quantidade").reset_index()
    # O relatório já avisa da falta de peça com todos os detalhes; aqui bastam a quantidade e as horas
    pecas_curto = re.sub(r" em \S+; a mais antiga foi aberta em [\d/]+", "", falta_de_peca)
    resumo["fazer"] = [f"{O_QUE_FAZER[assunto]}: {pecas_curto}" if assunto == prog.AGUARDANDO_PECA and falta_de_peca
                       else o_que_fazer(assunto, decisoes.loc[decisoes["assunto"] == assunto, "detalhe"])
                       for assunto in resumo["assunto"]]
    if SEM_HISTORICO in set(outros.loc[outros["quantidade"] > 0, "assunto"]):    # algumas das que estão para abrir podem já ter sido feitas
        resumo.loc[resumo["assunto"] == "Abrir preventiva no sistema", "fazer"] += "; conferir antes as sem histórico"
    outros = outros.assign(fazer=[f"{O_QUE_FAZER[assunto]}: {onde}" if assunto in O_QUE_FAZER else onde
                                  for assunto, onde in zip(outros["assunto"], outros["onde_ver"])])
    resumo = pd.concat([resumo, outros], ignore_index=True)

    # Da exportação inteira (escala, marcação das NRs, exportação curta...), e não de uma OS
    da_exportacao = [a for a in outros["assunto"] if a not in (FALHA_REPETIDA, CORRIGIR_DADOS)]
    avisos = []
    if graves := contar_assuntos(resumo, GRAVES):
        avisos.append((f"ATENÇÃO. {graves}.", True))
    if ruins := contar_assuntos(resumo, da_exportacao + DADO_RUIM):
        avisos.append((f"ATENÇÃO, pode mudar a programação. {ruins}.", False))
    linha = v.faixas(ws, 3, avisos, 7) + 1

    ultima = v.escrever_tabela(ws, linha, [Coluna("Assunto", "assunto", 38), Coluna("Quantos", "quantidade", 11, v.INTEIRO),
                                           Coluna("O que fazer", "fazer", None), v.VAZIA, v.VAZIA, v.VAZIA], resumo)
    for r in range(linha + 1, ultima + 1):
        v.juntar_e_quebrar(ws, r, 4, 7)
    v.escrever(ws, ultima + 1, 2, "Total", bold=True).alignment = v.alinhamento(colunas[0])
    v.escrever(ws, ultima + 1, 3, int(resumo["quantidade"].sum()), bold=True).alignment = v.Alignment(
        horizontal="right", indent=1)
    v.secao(ws, ultima + 3, "Lista, do mais urgente para o menos")
    v.escrever_tabela(ws, ultima + 4, colunas, decisoes, agrupar="assunto", filtro=True)


# ---------------------------------------------------------------------------
# Programação: a equipe
# ---------------------------------------------------------------------------

def observacao_da_os(linha):
    """O que o técnico ou o programador precisa saber da OS, numa linha só."""
    partes = []
    if linha["inspecao_legal"]:
        partes.append("inspeção legal (NRs)")
    if pd.notna(linha["data_prometida"]) and linha["comeca"] != linha["data_prometida"]:
        partes.append(f"prometida para {linha['data_prometida']:%d/%m}")
    if linha["executantes"] > 1:
        partes.append("dupla" if linha["executantes"] == 2 else f"{linha['executantes']:.0f} técnicos")
    texto = ", ".join(partes)
    return texto[:1].upper() + texto[1:]


def aba_quem_faz(livro, por_dia, detalhe, periodo):
    """Uma linha por técnico, dia e OS. Junta a programação por dia com os dados da OS."""
    dados_da_os = ["id_tecnico", "numero_os", "especialidade", "tipo", "prioridade", "prioridade_efetiva", "criticidade",
                   "idade_dias", "executantes", "horas_estimadas", "horas_por_tecnico", "valor", "inspecao_legal"]
    if "inspecao_legal" not in detalhe.columns:      # nenhuma na semana
        detalhe = detalhe.assign(inspecao_legal=False)
    tabela = por_dia.merge(detalhe[dados_da_os], on=["id_tecnico", "numero_os"], how="left", validate="many_to_one")
    tabela["comeca"] = tabela.groupby("numero_os")["data"].transform("min")
    ws = v.nova_aba(livro, "Quem faz o quê", f"Quem faz o quê, de {periodo}",
                    f"Use o filtro para ver só um técnico ou só um dia. {v.MAIS_COLUNAS}")
    colunas = [
        Coluna("Técnico", "nome", 19),
        Coluna("Dia", "data", 12, v.DIA),
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 11),
        Coluna("TAG", "tag", 11),
        Coluna("Serviço", lambda linha: v.texto_normal(linha["descricao"]), 78),
        Coluna("Horas", "horas", 9, v.HORAS),
        Coluna("Observação", observacao_da_os, 32),
        Coluna("Código", "id_tecnico", 10, recolhida=True),
        Coluna("Especialidade", "especialidade", 17, recolhida=True),
        Coluna("Turno", lambda linha: turno_curto(linha.get("turno")), 9, recolhida=True),
        Coluna("Data prometida", "data_prometida", 16, v.DATA, True),
        Coluna("Tipo", "tipo", 13, recolhida=True),
        Coluna("Prioridade", "prioridade", 12, v.INTEIRO, True),
        Coluna("Prioridade com idade", "prioridade_efetiva", 21, v.INTEIRO, True),
        Coluna("Criticidade", "criticidade", 13, recolhida=True),
        Coluna("Idade (dias)", "idade_dias", 13, v.INTEIRO, True),
        Coluna("Técnicos na OS", "executantes", 16, v.INTEIRO, True),
        Coluna("Horas estimadas", "horas_estimadas", 17, v.HORAS, True),
        Coluna("Horas por técnico", "horas_por_tecnico", 18, v.HORAS, True),
        Coluna("Valor", "valor", 9, v.UMA_CASA, True),
        Coluna("Descrição original", "descricao", 80, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)
    v.escrever_tabela(ws, 4, colunas, tabela, agrupar="nome", filtro=True, congelar=True)


def turno_curto(turno):
    """1 -> '1º'; 'NOITE' fica 'NOITE'."""
    if turno is None or pd.isna(turno):
        return None
    return f"{turno}º" if str(turno).isdigit() else str(turno)


def aba_horas_da_equipe(livro, carga, por_dia, inicio, fim):
    horas = por_dia.groupby(["id_tecnico", "data"])["horas"].sum()
    ws = v.nova_aba(livro, "Horas da equipe", f"Horas da equipe, de {v.periodo(inicio, fim)}",
                    f"Horas programadas por dia. O traço é dia sem serviço programado. {v.MAIS_COLUNAS}")

    def coluna_do_dia(data):
        return Coluna(f"{DIAS[data.weekday()]} {data:%d/%m}",
                      lambda linha: float(horas.get((linha["id_tecnico"], data), 0)), 11, v.HORAS)
    colunas = [
        Coluna("Técnico", "nome", 19),
        Coluna("Especialidade", "especialidade", 17),
        *([Coluna("Turno", lambda linha: turno_curto(linha["turno"]), 9)] if "turno" in carga.columns else []),
        *[coluna_do_dia(data) for data in pd.date_range(inicio, fim)],
        Coluna("Total", "horas_programadas", 10, v.HORAS),
        Coluna("Ocupação", "ocupacao", 12, v.PCT),
        Coluna("Código", "id_tecnico", 10, recolhida=True),
        Coluna("Capacidade (h)", "capacidade_h", 16, v.HORAS, True),
        Coluna("OS", "os_programadas", 8, v.INTEIRO, True),
    ]
    v.definir_larguras(ws, colunas)
    v.escrever_tabela(ws, 4, colunas, carga)


def aba_comparacao(livro, comparacao, resumos, versao, jornada_txt):
    ws = v.nova_aba(livro, "Comparação", "Regra simples x otimização", "Para conferência: o dia a dia não depende desta aba. "
                    f"Capacidade programável: {cfg.FRACAO_PROGRAMAVEL:.0%} {jornada_txt}.", consulta=True)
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


def gerar_programacao(caminho, inicio, versao, decisoes, outros, resumo, detalhe, por_dia,
                      comparacao, resumos, ultimo_dia=5, com_escala=False, falta_de_peca=""):
    """Excel da programação, na ordem em que o programador usa: o que decidir, quem faz o quê, as horas da
    equipe e, por último, a comparação das versões.

    ultimo_dia: 5 = a semana vai até sábado; 6 = até domingo.
    """
    fim = inicio + pd.Timedelta(days=ultimo_dia)
    livro = novo_livro()
    aba_para_decidir(livro, decisoes, outros, inicio, fim, comparacao, versao, resumo, falta_de_peca)
    aba_quem_faz(livro, por_dia, detalhe, v.periodo(inicio, fim))
    aba_horas_da_equipe(livro, resumo, por_dia, inicio, fim)
    aba_comparacao(livro, comparacao, resumos, versao,
                   "das horas da escala de cada técnico" if com_escala else f"das {sum(cfg.JORNADA_DIA)} h")
    livro.save(caminho)


# ---------------------------------------------------------------------------
# Relatório semanal
# ---------------------------------------------------------------------------

INDICADORES_RESUMO = [
    ("falhas", "Falhas", v.INTEIRO, "Quebras que pararam equipamento (nas 12 semanas, a média por semana)"),
    ("disponibilidade", "Disponibilidade da planta", v.PCT,
     "Parte do tempo em que os equipamentos estiveram prontos para operar"),
    ("mttr_h", "MTTR (h)", v.UMA_CASA, "Horas paradas, em média, a cada falha"),
    ("mtbf_h", "MTBF (h)", v.UMA_CASA, "Horas de operação entre uma falha e outra, somando todos os equipamentos"),
    ("backlog_semanas", "Backlog (semanas)", v.UMA_CASA, "Semanas de trabalho da equipe para zerar as OS em aberto"),
    ("cumprimento_programacao", "Cumprimento da programação", v.PCT,
     "OS programadas que foram concluídas na semana, sem emergências"),
    ("aderencia_preventiva", "Aderência à preventiva", v.PCT, "Preventivas concluídas até o dia programado"),
    ("perc_preventiva", "% preventiva", v.PCT, "Parte das horas trabalhadas que foi em preventiva"),
]


def avisos_do_resumo(semana, legais_resumo, problemas_novos):
    """Lista de (texto, é grave?) para as faixas do Resumo. Só entra o que existe: nada de 'zero falhas sem duração'."""
    quantos = legais_resumo.set_index("situacao")["quantidade"]
    legais = [f"{nome}: {quantos[situacao]}" for situacao, nome in
              [(inspecoes.VENCIDA, "vencida"), (inspecoes.DESCONHECIDO, "com vencimento desconhecido")] if quantos[situacao]]
    avisos = []
    if legais:
        avisos.append((f"ATENÇÃO. Inspeção legal (NRs) {'; '.join(legais)}. Ver a aba Inspeções legais (NRs).", True))
    avisos += [(f"ATENÇÃO, dados a conferir. {texto}", False) for texto in semana.get("avisos_dados", [])]
    na_semana, no_periodo = semana["ressalvas"]["semana"], semana["ressalvas"]["periodo"]
    for chave, inicio, efeito in [
            ("sem_duracao", "Falhas sem duração registrada", "Contam como falha, mas ficam fora do tempo parado e do MTTR."),
            ("fora_do_cadastro", "Falhas em TAG fora do cadastro", "Não entram nos indicadores até a TAG ser corrigida.")]:
        if na_semana[chave] or no_periodo[chave]:
            avisos.append((f"{inicio}: {na_semana[chave]} na semana, {no_periodo[chave]} nas 12 semanas. {efeito}", False))
    if semana.get("falta_de_peca"):
        avisos.append((f"Falta de peça: {semana['falta_de_peca']}. Lista na aba Para decidir da programação.", False))
    if problemas_novos:
        avisos.append((f"{quantas(problemas_novos, 'problema novo', 'problemas novos')} nos dados para corrigir no sistema. "
                       "Ver a aba Corrigir dados.", False))
    return avisos


def aba_resumo(livro, semana, serie, periodo_12, legais_resumo, problemas_novos):
    """periodo_12: indicadores das 12 semanas JUNTAS (somando falhas e horas), não a média das semanas.

    Devolve (aba, linha livre embaixo da tabela), para os gráficos.
    """
    ws = v.nova_aba(livro, "Resumo", f"Como foi a semana de {v.periodo(semana['inicio'], semana['fim'] - pd.Timedelta(days=1))}",
                    f"{cfg.NOME_PLANTA}. {cfg.AVISO_DADOS}".strip())
    colunas = [Coluna("Indicador", "nome", 32), Coluna("Esta semana", "semana", 15, v.UMA_CASA),
               Coluna("12 semanas", "periodo", 15, v.UMA_CASA), Coluna("O que quer dizer", "explicacao", 76)]
    v.definir_larguras(ws, colunas)
    linha = v.faixas(ws, 3, avisos_do_resumo(semana, legais_resumo, problemas_novos), 5) + 1

    atual, observacoes = serie.iloc[-1], semana.get("observacoes", {})
    quadro = [{"nome": nome, "semana": atual[chave], "periodo": periodo_12[chave],
               # o indicador que um dado ruim distorce troca a explicação pelo aviso
               "explicacao": f"ATENÇÃO. {observacoes[chave]}" if chave in observacoes else explicacao}
              for chave, nome, _, explicacao in INDICADORES_RESUMO]
    ultima = v.escrever_tabela(ws, linha, colunas, quadro)
    for r, (chave, _, formato, _) in enumerate(INDICADORES_RESUMO, start=linha + 1):
        ws.cell(row=r, column=3).number_format = formato
        ws.cell(row=r, column=3).font = v.Font(name=v.LETRA, size=12, bold=True, color=v.PRETO)
        ws.cell(row=r, column=4).number_format = v.UMA_CASA if formato == v.INTEIRO else formato
        ws.cell(row=r, column=5).font = v.Font(name=v.LETRA, size=11, color=v.VERMELHO if chave in observacoes else v.CINZA)
    return ws, ultima + 2


def aba_12_semanas(livro, serie):
    """Os números de cada semana. Devolve (aba, linha do cabeçalho, última linha, coluna de cada indicador)."""
    ws = v.nova_aba(livro, "12 semanas", "Últimas 12 semanas",
                    "Cada linha é uma semana, identificada pela segunda-feira em que começa.", consulta=True)
    colunas = [
        Coluna("Semana de", lambda linha: f"{linha['inicio']:%d/%m}", 13),
        Coluna("Falhas", "falhas", 9, v.INTEIRO),
        Coluna("Disponibilidade", "disponibilidade", 16, v.PCT),
        Coluna("MTTR (h)", "mttr_h", 11, v.UMA_CASA),
        Coluna("MTBF (h)", "mtbf_h", 11, v.UMA_CASA),
        Coluna("Backlog (semanas)", "backlog_semanas", 19, v.CENTAVOS),
        Coluna("Cumprimento", "cumprimento_programacao", 14, v.PCT),
        Coluna("Aderência", "aderencia_preventiva", 12, v.PCT),
        Coluna("% preventiva", "perc_preventiva", 14, v.PCT),
        Coluna("Data de início", "inicio", 14, v.DATA, True),
        Coluna("Número da semana", "semana", 18, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)
    ultima = v.escrever_tabela(ws, 4, colunas, serie)
    posicao = {coluna.origem: i for i, coluna in enumerate(colunas, start=v.PRIMEIRA) if isinstance(coluna.origem, str)}
    v.grafico_linha(ws, f"B{ultima + 2}", "Backlog, em semanas de trabalho", ws, posicao["backlog_semanas"], 4, ultima,
                    "0.0", 0, None, 11)
    v.grafico_linha(ws, f"G{ultima + 2}", "Aderência à preventiva", ws, posicao["aderencia_preventiva"], 4, ultima,
                    "0%", 0, 1, 12)
    return ws, 4, ultima, posicao


def graficos_do_resumo(ws, linha, serie, fonte, cabecalho, ultima, posicao):
    """Lado a lado, embaixo da tabela: à direita dela, ficavam fora da tela."""
    # O eixo de 95% a 100% mostra uma planta estável; se ela cair abaixo disso, o Excel escolhe a escala
    minimo, maximo = (0.95, 1) if serie["disponibilidade"].min() >= 0.95 else (None, None)
    v.grafico_linha(ws, f"B{linha}", "Disponibilidade da planta, por semana", fonte, posicao["disponibilidade"],
                    cabecalho, ultima, "0%", minimo, maximo, 11.8)
    v.grafico_linha(ws, f"E{linha}", "Cumprimento da programação, por semana", fonte,
                    posicao["cumprimento_programacao"], cabecalho, ultima, "0%", 0, 1, 15)
    v.nota(ws, linha + 14, "Cada ponto é uma semana; a data é a segunda-feira em que ela começa. "
                           "Os números estão na aba 12 semanas.")


def aba_o_que_mais_quebra(livro, tabela, sem_componente, fim, dias, minimo):
    """Fase 4: o que mais quebra, por equipamento e componente, lido das descrições das OS."""
    repetidas = int((tabela["repetida"] == "Sim").sum())
    tabela = tabela.sort_values("repetida", key=lambda c: c != "Sim", kind="stable")     # as repetidas em cima
    ws = v.nova_aba(livro, "O que mais quebra", "O que mais quebra",
                    f"{quantas(repetidas, 'falha repetida', 'falhas repetidas')} ({minimo} ou mais corretivas no mesmo "
                    f"componente) de {v.periodo(fim - pd.Timedelta(days=dias), fim - pd.Timedelta(days=1))}: procurar a causa.")
    if sem_componente:
        v.nota(ws, 3, f"{quantas(sem_componente, 'corretiva não diz', 'corretivas não dizem')} o componente e não "
                      "entram na conta. O + à esquerda mostra os componentes com menos repetições.")
    colunas = [
        Coluna("TAG", "tag", 11),
        Coluna("Componente", "componente", 26),
        Coluna("Corretivas", "corretivas", 12, v.INTEIRO),
        Coluna("Com parada", "falhas", 13, v.INTEIRO),
        Coluna("Horas paradas", "tempo_parado_h", 15, v.HORAS),
        Coluna("Última", "ultima", 13, v.DATA),
        Coluna("Repetida", "repetida", 12, recolhida=True),
        Coluna("Problema mais comum", "problema", 24, recolhida=True),
        Coluna("Ação mais comum", "acao", 20, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)
    ultima = v.escrever_tabela(ws, 5, colunas, tabela, filtro=True, congelar=True)
    v.recolher_linhas(ws, 6 + repetidas, ultima)


def aba_backlog(livro, resumo, lista, momento):
    ws = v.nova_aba(livro, "Backlog", "Serviço em aberto (backlog)",
                    f"{len(lista)} OS e {numero_br(lista['horas_estimadas'].sum(), 1)} h em aberto em {momento:%d/%m/%Y}.")
    colunas = [
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 17),
        Coluna("TAG", "tag", 11),
        Coluna("Prioridade", "prioridade", 12, v.INTEIRO),
        Coluna("Serviço", lambda linha: v.texto_normal(linha["descricao"]), 78),
        Coluna("Idade (dias)", "idade_dias", 14, v.INTEIRO),
        Coluna("Horas", "horas_estimadas", 9, v.HORAS),
        Coluna("Situação", "status", 18),
        Coluna("Tipo", "tipo", 13, recolhida=True),
        Coluna("Especialidade", "especialidade", 17, recolhida=True),
        Coluna("Abertura", "data_abertura", 17, v.DATA_HORA, True),
        Coluna("Descrição original", "descricao", 80, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)
    sem_horas = (~(lista["horas_estimadas"] > 0)).sum()
    avisos = [(f"ATENÇÃO: {sem_horas} OS sem horas previstas somam zero, e o backlog real é maior.", False)] if sem_horas else []
    linha = v.faixas(ws, 3, avisos, 8) + 1

    # As prioridades mudam com os dados (P2 (h), P3 (h)...): ficam recolhidas, com o que sobrar da tabela
    a_vista = ["especialidade", "Nº de OS", "Total (h)", "Backlog (semanas)"]
    resto = [nome for nome in resumo.columns if nome not in a_vista]
    larguras_livres = len(colunas) - 7                       # colunas recolhidas que a lista de baixo já abriu
    v.definir_larguras(ws, [*colunas, *[Coluna(None, None, 23, None, True)] * max(0, len(resto) - larguras_livres)])
    ultima = v.escrever_tabela(ws, linha, [
        Coluna("Especialidade", "especialidade", None), Coluna("OS", "Nº de OS", None, v.INTEIRO),
        Coluna("Horas", "Total (h)", None, v.HORAS),
        Coluna("Semanas de trabalho", "Backlog (semanas)", None, v.UMA_CASA_ESQUERDA), v.VAZIA, v.VAZIA, v.VAZIA,
        *[Coluna(nome, nome, None, v.HORAS) for nome in resto],
        ], resumo)
    v.secao(ws, ultima + 2, "OS em aberto, por prioridade e idade")
    v.escrever_tabela(ws, ultima + 3, colunas, lista, filtro=True)


def aba_preventivas(livro, horas, lista, referencia, aviso=""):
    def os_da_preventiva(linha):
        if pd.notna(linha["os_aberta"]):
            return v.numero_ou_texto(linha["os_aberta"])
        return "conferir" if linha["observacao"].startswith("Conferir antes de abrir") else "abrir OS"

    lista = lista.assign(os=[os_da_preventiva(linha) for linha in lista.to_dict("records")])
    contagem = lista["situacao"].value_counts()
    nomes = {"Sem execução registrada": "sem execução registrada", "Atrasada": "atrasadas", "Vencendo": "vencendo"}
    partes = [f"{contagem[situacao]} {nome}" for situacao, nome in nomes.items() if situacao in contagem]
    ws = v.nova_aba(livro, "Preventivas", f"Preventivas da semana de {v.periodo(referencia, referencia + pd.Timedelta(days=6))}",
                    f"{', '.join(partes)}." if partes else "Nenhuma atrasada ou vencendo.")
    colunas = [
        Coluna("Situação", "situacao", 24 if "Sem execução registrada" in contagem else 17),
        Coluna("Vencimento", "vencimento", 18, v.DIA_E_ANO),      # com o ano: a atrasada pode ser de muito antes
        Coluna("TAG", "tag", 11),
        Coluna("Tarefa", "tarefa", 52),
        Coluna("Horas", "horas_estimadas", 9, v.HORAS),
        Coluna("OS", "os", 12),
        Coluna("Observação", "observacao", 48, recolhida=tudo_vazio(lista, "observacao")),
        Coluna("Plano", "id_plano", 11, recolhida=True),
        Coluna("Especialidade", "especialidade", 17, recolhida=True),
        Coluna("Periodicidade (dias)", "periodicidade_dias", 21, v.INTEIRO, True),
        Coluna("Última execução", "ultima_execucao", 18, v.DATA_HORA, True),
        Coluna("Dias de atraso", "dias_atraso", 15, v.INTEIRO, True),
    ]
    v.definir_larguras(ws, colunas)
    abrir = int((lista["os"] == "abrir OS").sum())
    avisos = [(f"ATENÇÃO. {aviso}", True)] if aviso else []
    if abrir:
        avisos.append((f"{abrir} sem OS aberta: abrir no sistema (arquivo preventivas_para_abrir).", False))
    conferir = int((lista["os"] == "conferir").sum())
    if conferir:
        avisos.append((f"{conferir} para conferir antes de abrir: o motivo está na coluna Observação.", False))
    linha = v.faixas(ws, 3, avisos, 7) + 1
    ultima = v.escrever_tabela(ws, linha, colunas, lista, agrupar="situacao", filtro=True)
    for r in range(linha + 1, ultima + 1):
        if ws.cell(row=r, column=7).value in ("abrir OS", "conferir"):
            v.em_vermelho(ws.cell(row=r, column=7))
        if ws.cell(row=r, column=2).value != "Vencendo":
            v.em_vermelho(ws.cell(row=r, column=2))
    v.secao(ws, ultima + 2, "Horas de preventiva x capacidade da equipe")
    v.escrever_tabela(ws, ultima + 3, [
        Coluna("Especialidade", "especialidade", None), Coluna("Ocupação", "ocupacao", None, v.PCT),
        Coluna("Horas", "horas_necessarias", None, v.HORAS), v.VAZIA, v.VAZIA, v.VAZIA, v.VAZIA,
        Coluna("Atrasadas", "horas_atrasadas", None, v.HORAS), Coluna("Vencendo (h)", "horas_vencendo", None, v.HORAS),
        Coluna("Capacidade (h)", "capacidade_h", None, v.HORAS)], horas)


def prazo_da_inspecao(linha):
    dias = linha["dias_para_vencer"]
    if pd.isna(dias):
        return "Vencimento desconhecido"
    if dias == 0:
        return "Vence hoje"
    texto = quantas(abs(int(dias)), "dia", "dias")
    return f"Vencida há {texto}" if dias < 0 else f"Vence em {texto}"


def aba_inspecoes_legais(livro, resumo, tabela, aviso, exportacao):
    """Vencidas primeiro, depois as de vencimento desconhecido e as que vencem em 30, 60 e 90 dias."""
    contagem = resumo[resumo["quantidade"] > 0].iloc[:-1]     # a última linha é o total
    partes = "; ".join(f"{linha.situacao.lower()}: {linha.quantidade}" for linha in contagem.itertuples())
    ws = v.nova_aba(livro, "Inspeções legais (NRs)", "Inspeções legais (NRs)",
                    f"{quantas(len(tabela), 'inspeção marcada', 'inspeções marcadas')}, com o prazo contado de "
                    f"{exportacao:%d/%m/%Y}. A lista vai até 90 dias.")
    if partes:
        v.nota(ws, 3, partes[:1].upper() + partes[1:] + ".")
    ate_90_dias = tabela[tabela["situacao"] != inspecoes.DEPOIS]
    colunas = [
        Coluna("Prazo", prazo_da_inspecao, 25),
        Coluna("Vencimento", "vencimento", 14, v.DATA),
        Coluna("TAG", "tag", 11),
        Coluna("Inspeção", "tarefa", 46),
        Coluna("OS", lambda linha: "sem OS" if pd.isna(linha["os_aberta"]) else v.numero_ou_texto(linha["os_aberta"]), 11),
        # "Sem OS aberta" já está na coluna OS
        Coluna("Observação", lambda linha: None if linha["observacao"] == "Sem OS aberta" else linha["observacao"], 42),
        Coluna("Plano", "id_plano", 11, recolhida=True),
        Coluna("Especialidade", "especialidade", 17, recolhida=True),
        Coluna("Periodicidade (dias)", "periodicidade_dias", 21, v.INTEIRO, True),
        Coluna("Última execução", "ultima_execucao", 18, v.DATA_HORA, True),
        Coluna("Data prometida", "data_prometida", 16, v.DATA, True),
        Coluna("Faixa", "situacao", 26, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)
    avisos = [(f"ATENÇÃO. {aviso}.", True)] if aviso else []
    linha = v.faixas(ws, 4, avisos, 7) + 1
    ultima = v.escrever_tabela(ws, linha, colunas, ate_90_dias)
    for r, situacao in enumerate(ate_90_dias["situacao"], start=linha + 1):
        if situacao in (inspecoes.VENCIDA, inspecoes.DESCONHECIDO):
            for c in range(2, 8):
                v.em_vermelho(ws.cell(row=r, column=c))
    v.nota(ws, ultima + 2, "Quem define o que é inspeção legal (NRs) e o prazo é o Profissional Habilitado.")


def colunas_dos_problemas():
    return [
        Coluna("Problema", "problema", 40),
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 11),
        Coluna("TAG", "tag", 12),
        Coluna("Detalhe", "detalhe", 52),
        Coluna("Tipo", "tipo", 13, recolhida=True),
        Coluna("Situação", "status", 16, recolhida=True),
        Coluna("Abertura", "data_abertura", 17, v.DATA_HORA, True),
        Coluna("Fim", "data_fim", 17, v.DATA_HORA, True),
    ]


def aba_corrigir_dados(livro, novos, inicio, fim):
    ws = v.nova_aba(livro, "Corrigir dados", "Dados para corrigir no sistema",
                    f"{quantas(len(novos), 'problema novo', 'problemas novos')}, em OS abertas ou concluídas de "
                    f"{v.periodo(inicio, fim - pd.Timedelta(days=1))}.")
    v.definir_larguras(ws, colunas_dos_problemas())
    v.escrever_tabela(ws, 4, colunas_dos_problemas(), novos, agrupar="problema", filtro=True)


def aba_dados_historico(livro, problemas, novos):
    ws = v.nova_aba(livro, "Dados (histórico)", "Problemas nos dados desde o começo", "Só para consulta.", consulta=True)
    contagem = pd.DataFrame({
        "novos_semana": novos.groupby("problema").size(),
        "historico": problemas.groupby("problema").size(),
    }).fillna(0).astype(int).rename_axis("problema").reset_index()
    v.definir_larguras(ws, colunas_dos_problemas())
    ultima = v.escrever_tabela(ws, 4, [
        Coluna("Problema", "problema", None), Coluna("Semana", "novos_semana", None, v.INTEIRO),
        Coluna("Total", "historico", None, v.INTEIRO)], contagem)
    v.secao(ws, ultima + 2, "Todas as OS com problema")
    v.escrever_tabela(ws, ultima + 3, colunas_dos_problemas(), problemas, filtro=True)


def aba_log(livro, log, diagnostico, totais):
    ws = v.nova_aba(livro, "Log", "O que a limpeza mudou nos dados", totais, consulta=True)
    colunas = [Coluna("Regra", "regra", 64), Coluna("Ação", "acao", 37), Coluna("Linhas", "linhas_afetadas", 11, v.INTEIRO),
               Coluna("Exemplos", "exemplos", 80)]
    v.definir_larguras(ws, colunas)
    ultima = v.escrever_tabela(ws, 4, colunas, log)
    v.secao(ws, ultima + 2, "Diagnóstico dos dados de entrada")
    v.escrever_tabela(ws, ultima + 3, [
        Coluna("Coluna", "coluna", None), Coluna("Tipo", "tipo", None), Coluna("Vazios", "vazios", None, v.INTEIRO),
        Coluna("% vazios", "pct_vazios", None, v.PCT_ESQUERDA)], diagnostico)


def gerar_relatorio(caminho, semana, serie, periodo_12, backlog_resumo, backlog_lista,
                    preventivas_horas, preventivas_lista, problemas, problemas_semana, log, diagnostico, totais,
                    inspecoes_legais, mais_quebra):
    """Cria o Excel da semana, com as abas do dia a dia na frente e as de consulta no fim.

    inspecoes_legais: (resumo, tabela, aviso) de src/inspecoes.py.
    mais_quebra: (tabela, sem_componente, dias, minimo) da Fase 4.
    """
    livro = novo_livro()
    resumo, linha = aba_resumo(livro, semana, serie, periodo_12, inspecoes_legais[0], len(problemas_semana))
    tabela, sem_componente, dias, minimo = mais_quebra
    aba_o_que_mais_quebra(livro, tabela, sem_componente, semana["fim"], dias, minimo)
    aba_backlog(livro, backlog_resumo, backlog_lista, semana["fim"])
    aba_preventivas(livro, preventivas_horas, preventivas_lista, semana["programada"], semana.get("aviso_preventivas", ""))
    aba_inspecoes_legais(livro, *inspecoes_legais, semana["exportacao"])
    aba_corrigir_dados(livro, problemas_semana, semana["inicio"], semana["fim"])
    graficos_do_resumo(resumo, linha, serie, *aba_12_semanas(livro, serie))
    aba_dados_historico(livro, problemas, problemas_semana)
    aba_log(livro, log, diagnostico, totais)
    livro.save(caminho)


# ---------------------------------------------------------------------------
# Histórico de manutenções: arquivo separado
# ---------------------------------------------------------------------------

def nota_custo(custo_status):
    """Frase com o custo total e quantas OS estão sem custo."""
    total = custo_status.iloc[-1]   # a última linha é o total
    texto = f"Custo de material: R$ {numero_br(total['custo_material'], 2)} em {numero_br(total['total_os'])} OS."
    sem_custo = [f"{numero_br(total[coluna])} com custo {nome}" for coluna, nome in
                 [("custo_zero", "zero"), ("custo_vazio", "vazio")] if total[coluna]]
    if sem_custo:
        texto += f" Atenção: {' e '.join(sem_custo)} (sem material ou não lançado)."
    return texto


def aba_equipamentos(livro, historico):
    ficha = historico["ficha"].merge(
        historico["custos"][["tag", "custo_em_aberto", "pct_total"]], on="tag", how="left")
    inicio, fim = historico["periodo"]
    ws = v.nova_aba(livro, "Equipamentos", "Equipamentos, do que mais parou para o que menos parou",
                    f"{cfg.NOME_PLANTA}, {v.periodo(inicio, fim - pd.Timedelta(days=1))}. {cfg.AVISO_DADOS} {v.MAIS_COLUNAS}")
    v.nota(ws, 3, nota_custo(historico["custo_status"]))

    def causa(linha):
        poucas = linha["base_mtbf"] == "poucas falhas" and linha["falhas"] > 0
        return f"{linha['principal_causa']} (poucas falhas)" if poucas else linha["principal_causa"]
    colunas = [
        Coluna("TAG", "tag", 10),
        Coluna("Equipamento", "descricao", 31),
        Coluna("Falhas", "falhas", 10, v.INTEIRO),
        Coluna("Horas paradas", "tempo_parado_h", 16, v.HORAS),
        Coluna("Disponibilidade", "disponibilidade", 17, v.PCT),
        Coluna("Principal causa", causa, 33),
        Coluna("Material (R$)", "custo_material", 16, v.DINHEIRO),
        Coluna("Criticidade", "criticidade", 13, recolhida=True),
        Coluna("Tipo", "tipo", 23, recolhida=True),
        Coluna("MTBF (h)", "mtbf_h", 12, v.UMA_CASA, True),
        Coluna("MTTR (h)", "mttr_h", 12, v.UMA_CASA, True),
        Coluna("Base do MTBF", "base_mtbf", 16, recolhida=True),
        Coluna("% das horas na causa", "pct_principal", 22, v.PCT, True),
        Coluna("Total de OS", "total_os", 13, v.INTEIRO, True),
        Coluna("OS com custo zero", "custo_zero", 19, v.INTEIRO, True),
        Coluna("OS com custo vazio", "custo_vazio", 20, v.INTEIRO, True),
        Coluna("Custo em OS em aberto (R$)", "custo_em_aberto", 28, v.CENTAVOS, True),
        Coluna("% do custo total", "pct_total", 18, v.PCT, True),
    ]
    v.definir_larguras(ws, colunas)
    if historico["depois_do_periodo"]:
        v.nota(ws, 4, f"{numero_br(historico['depois_do_periodo'])} OS abertas depois do período entram no "
                      "total de OS e no custo, mas não nas falhas nem nas horas paradas.")
    ultima = v.escrever_tabela(ws, 5, colunas, ficha, filtro=True, congelar=True)
    v.nota(ws, ultima + 2, f"Poucas falhas = menos de {cfg.MINIMO_FALHAS_MTBF}: a causa e o MTBF são só indício.")
    # Embaixo da tabela: à direita dela, ficava fora da tela
    v.grafico_barras(ws, f"B{ultima + 4}", "10 com mais horas paradas", 5, 5,
                     min(ultima, 15), "0")


def aba_causas_e_custo(livro, historico):
    causas, custos, status = historico["causas"], historico["custos"].head(10), historico["custo_status"]
    ws = v.nova_aba(livro, "Causas e custo", "Por que param e quanto custam", nota_custo(status))
    if historico["falhas_fora_do_cadastro"]:
        v.nota(ws, 3, f"{historico['falhas_fora_do_cadastro']} falhas em TAG fora do cadastro não entram nas falhas nem "
                      "nas horas, como no relatório semanal.")
    colunas = [
        Coluna("Causa", "causa_falha", 22),
        Coluna("Horas paradas", "tempo_parado_h", 16, v.HORAS),
        Coluna("% das horas", "pct_total", 14, v.PCT),
        Coluna("Falhas", "falhas", 12, v.INTEIRO),
        Coluna("% acumulado", "pct_acumulado", 20, v.PCT, True),
        Coluna("Falhas sem duração", "falhas_sem_duracao", 20, v.INTEIRO, True),
        Coluna("Corretivas", "corretivas", 12, v.INTEIRO, True),
    ]
    v.definir_larguras(ws, colunas)
    ultima = v.escrever_tabela(ws, 4, colunas, causas)
    v.nota(ws, ultima + 1, "Desconhecida = procurada e não encontrada. Não informada = campo vazio.")
    v.grafico_barras(ws, "J4", "Horas paradas por causa", 3, 4, ultima, "0", 6.5)

    linha = max(ultima + 4, 20)        # embaixo do primeiro gráfico
    v.secao(ws, linha, f"Os {len(custos)} com maior custo de material" if len(custos) > 1 else "Custo de material")
    ultima = v.escrever_tabela(ws, linha + 1, [
        Coluna("TAG", "tag", None), Coluna("Material (R$)", "custo_material", None, v.DINHEIRO),
        Coluna("% do custo", "pct_total", None, v.PCT)], custos)
    v.grafico_barras(ws, f"J{linha}", "Material por equipamento (R$)", 3, linha + 1, ultima, "#,##0", 8)
    v.secao(ws, ultima + 2, "De onde vem o custo: situação da OS")
    v.escrever_tabela(ws, ultima + 3, [
        Coluna("Situação da OS", "status", None), Coluna("Material (R$)", "custo_material", None, v.DINHEIRO),
        Coluna("OS", "total_os", None, v.INTEIRO), Coluna("Custo zero", "custo_zero", None, v.INTEIRO),
        Coluna("OS com custo vazio", "custo_vazio", None, v.INTEIRO)], status)


def aba_linha_do_tempo(livro, historico, removidas):
    linha_do_tempo = historico["linha_do_tempo"]
    repetidas = f" {removidas} linhas duplicadas saíram na limpeza." if removidas else ""
    ws = v.nova_aba(livro, "Linha do tempo", "Todas as OS, por equipamento",
                    f"{numero_br(len(linha_do_tempo))} OS. Escolha o equipamento no filtro da coluna TAG. Parada (h) é o "
                    f"tempo escrito na OS.{repetidas}", consulta=True)
    colunas = [
        Coluna("TAG", "tag", 10),
        Coluna("Abertura", "data_abertura", 13, v.DATA),
        Coluna("OS", lambda linha: v.numero_ou_texto(linha["numero_os"]), 10),
        Coluna("Tipo", "tipo", 13),
        Coluna("Serviço", lambda linha: v.texto_normal(linha["descricao"]), 82),
        Coluna("Parada (h)", "parado_relogio_h", 13, v.HORAS),
        Coluna("Causa", "causa_falha", 16),
        Coluna("Observação", "observacao", 40, recolhida=tudo_vazio(linha_do_tempo, "observacao")),
        Coluna("Situação", "status", 17, recolhida=True),
        Coluna("Especialidade", "especialidade", 17, recolhida=True),
        Coluna("Parou?", "parada_equipamento", 10, recolhida=True),
        Coluna("Material (R$)", "custo_material", 15, v.CENTAVOS, True),
        Coluna("Abertura com hora", "data_abertura", 19, v.DATA_HORA, True),
        Coluna("Fim", "data_fim", 18, v.DATA_HORA, True),
        Coluna("Descrição original", "descricao", 80, recolhida=True),
    ]
    v.definir_larguras(ws, colunas)
    v.escrever_tabela(ws, 4, colunas, linha_do_tempo, filtro=True, congelar=True)


def gerar_historico(caminho, historico, removidas):
    """Excel do histórico. removidas: quantas linhas duplicadas a limpeza tirou."""
    livro = novo_livro()
    aba_equipamentos(livro, historico)
    aba_causas_e_custo(livro, historico)
    aba_linha_do_tempo(livro, historico, removidas)
    livro.save(caminho)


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
