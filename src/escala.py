"""
Escala da equipe: que técnico trabalha em que dia, e por quantas horas (dados/brutos/escala.csv).

Planta 24 h não quer dizer técnico 24 h: sem a escala, a programação daria serviço a quem está de folga.

Colunas do arquivo:
  - id_tecnico: o mesmo código de tecnicos.csv;
  - data: o dia em que o turno COMEÇA;
  - horas: duração do turno (0 = folga);
  - turno (opcional): se faltar, vale o turno de tecnicos.csv. Serve para quem reveza dia e noite.

O turno da noite que atravessa a meia-noite fica inteiro no dia em que começa: das 19h de segunda às
7h de terça são 12 h na segunda. Assim, uma dupla da noite trabalha "no mesmo dia" do começo ao fim.

Nenhuma escala fica fixa no código: 12x36, 6x2 ou turno fixo mudam só as linhas do arquivo.
"""

import pandas as pd

from src import configuracao as cfg
from src.limpeza import converter_numeros, ler_csv, parar

ARQUIVO = "escala.csv"
COLUNAS = ["id_tecnico", "data", "horas"]
DIAS_DA_SEMANA = 7
UM_DIA = pd.Timedelta(days=1)


def chave(codigo):
    """Código do técnico (ou turno) sem o que muda de um arquivo para outro: ' t01' -> 'T01', 1.0 -> '1'."""
    if isinstance(codigo, float) and codigo.is_integer():
        codigo = int(codigo)
    return str(codigo).strip().upper()


def vazio(coluna):
    return coluna.isna() | (coluna.astype("string").str.strip() == "").fillna(True)


def ler(pasta):
    """A escala como está no arquivo, ou None se ele não existe."""
    caminho = pasta / ARQUIVO
    if not caminho.exists():
        return None
    escala = ler_csv(caminho, ["data"], COLUNAS, cfg.COLUNAS_DA_EMPRESA.get("escala"),
                     se_vazio="preencha a escala, ou tire o arquivo da pasta para usar a jornada de configuracao.py")
    escala["horas"] = converter_numeros(escala["horas"], ARQUIVO)
    if "turno" not in escala.columns:
        escala["turno"] = None
    return escala


def da_semana(escala, tecnicos, inicio_semana):
    """Confere a escala da semana que começa em 'inicio_semana' (segunda-feira).

    Devolve (tabela, avisos). A tabela tem uma linha por técnico: 'jornada' (7 valores, de segunda
    a domingo) e 'turnos' (o turno de cada dia). avisos: {id_tecnico: dias que faltam na escala}.

    Para a rotina se houver técnico desconhecido, horas vazias ou fora de 0 a 24, dia repetido, semana
    acima do máximo por técnico, ou horas para quem está de férias em tecnicos.csv. Dia que falta conta
    como folga e gera aviso: programar quem não está na planta seria pior do que deixar de programar.
    As linhas de outras semanas não são conferidas (podem ter gente que já saiu).
    """
    sem_data = escala.index[escala["data"].isna()]
    if len(sem_data):
        parar(f"{ARQUIVO}: linhas sem data.", [f"linha {i + 2}" for i in sem_data])

    dias = (escala["data"].dt.normalize() - inicio_semana).dt.days
    semana = escala[dias.between(0, DIAS_DA_SEMANA - 1)].copy()
    fim_semana = inicio_semana + (DIAS_DA_SEMANA - 1) * UM_DIA
    if semana.empty:
        parar(f"{ARQUIVO}: não há nenhuma linha da semana a programar ({inicio_semana:%d/%m/%Y} a "
              f"{fim_semana:%d/%m/%Y}).", ["acrescente a escala dessa semana, ou tire o arquivo da pasta "
                                           "para usar a jornada de configuracao.py"])

    semana["dia"] = dias   # depois do teste de vazio: o pandas encheria uma tabela vazia com linhas em branco
    semana["chave"] = semana["id_tecnico"].map(chave)
    conhecidos = {chave(codigo): codigo for codigo in tecnicos["id_tecnico"]}
    ferias = {chave(t.id_tecnico) for t in tecnicos.itertuples() if t.horas_semana == 0}
    sem_codigo = vazio(semana["id_tecnico"])

    problemas = [f"linha {i + 2}: id_tecnico vazio" for i in semana.index[sem_codigo]]
    problemas += [f"técnico {codigo} não está em tecnicos.csv"
                  for codigo in dict.fromkeys(semana.loc[~sem_codigo & ~semana["chave"].isin(conhecidos), "id_tecnico"])]
    # between dá False para vazio, então o campo em branco também é pego
    ruins = semana[~semana["horas"].between(0, 24)]
    problemas += [f"{t.id_tecnico} em {t.data:%d/%m/%Y}: horas '{'' if pd.isna(t.horas) else format(t.horas, 'g')}' "
                  "(use de 0, folga, a 24)" for t in ruins.itertuples()]
    repetidas = semana[semana.duplicated(["chave", "dia"]) & ~sem_codigo]
    problemas += [f"{t.id_tecnico} em {t.data:%d/%m/%Y}: dia repetido (o turno que atravessa a meia-noite "
                  "fica numa linha só, no dia em que começa)" for t in repetidas.itertuples()]
    por_tecnico = semana[~sem_codigo].groupby("chave", sort=False)["horas"].sum()
    problemas += [f"{codigo}: {horas:g} h na semana (máximo {cfg.HORAS_SEMANA_MAXIMA})"
                  for codigo, horas in por_tecnico.items() if horas > cfg.HORAS_SEMANA_MAXIMA]
    problemas += [f"{codigo}: {horas:g} h na escala, mas horas_semana = 0 (férias) em tecnicos.csv"
                  for codigo, horas in por_tecnico.items() if horas > 0 and codigo in ferias]
    if problemas:
        parar(f"{ARQUIVO}: corrija a escala da semana de {inicio_semana:%d/%m/%Y}.", problemas)
    if semana["horas"].sum() == 0:
        parar(f"{ARQUIVO}: ninguém trabalha na semana de {inicio_semana:%d/%m/%Y}.", ["preencha as horas"])

    # Uma linha por técnico, com os 7 dias
    turno_do_cadastro = tecnicos["turno"] if "turno" in tecnicos.columns else [1] * len(tecnicos)
    semana["sem_turno"] = vazio(semana["turno"])
    linhas, faltas = [], {}
    for codigo, turno in zip(tecnicos["id_tecnico"], turno_do_cadastro):
        jornada, turnos = [0.0] * DIAS_DA_SEMANA, [chave(turno)] * DIAS_DA_SEMANA
        do_tecnico = semana[semana["chave"] == chave(codigo)]
        for t in do_tecnico.itertuples():
            jornada[t.dia] = float(t.horas)
            if not t.sem_turno:
                turnos[t.dia] = chave(t.turno)
        linhas.append({"id_tecnico": codigo, "jornada": jornada, "turnos": turnos})
        faltando = sorted(set(range(DIAS_DA_SEMANA)) - set(do_tecnico["dia"]))
        if faltando and chave(codigo) not in ferias:   # quem está de férias não precisa estar na escala
            faltas[codigo] = [inicio_semana + dia * UM_DIA for dia in faltando]
    return pd.DataFrame(linhas), faltas


def texto_das_faltas(faltas):
    """Frase com os dias que faltam na escala, por técnico."""
    partes = [f"{codigo} ({', '.join(f'{dia:%d/%m}' for dia in dias)})" for codigo, dias in faltas.items()]
    return "Dias que faltam na escala contam como folga: " + "; ".join(partes) + "."
