"""
Textos simples para quem lê as planilhas: nome da máquina no lugar da TAG, serviço em poucas palavras, dia da
semana por extenso e singular ou plural certos.

Nenhum texto depende da planta de exemplo: tudo vem do cadastro, dos planos e das descrições das OS.
"""

import re
import unicodedata

import pandas as pd

from src import classificador
from src import visual as v

DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
DIAS_LONGOS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


# ---------------------------------------------------------------------------
# Números, datas e listas
# ---------------------------------------------------------------------------

def numero(valor, casas=1):
    """1234.5 -> '1.234,5': o Python escreve milhar com vírgula, então os dois são trocados."""
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def horas_curtas(valor):
    """2.0 -> '2'; 2.5 -> '2,5'."""
    return numero(valor, 0 if float(valor).is_integer() else 1)


def quantas(quantidade, singular, plural):
    return f"{quantidade} {singular if quantidade == 1 else plural}"


def maiuscula(texto):
    return texto[:1].upper() + texto[1:]


def juntar(itens):
    """['a', 'b', 'c'] -> 'a, b e c'."""
    itens = list(itens)
    return " e ".join([", ".join(itens[:-1]), itens[-1]] if len(itens) > 1 else itens)


def dia_curto(data):
    """'seg 14/12'."""
    return f"{DIAS[data.weekday()]} {data:%d/%m}"


def dia_longo(data):
    """'segunda 14/12'."""
    return f"{DIAS_LONGOS[data.weekday()]} {data:%d/%m}"


def no_dia(data):
    """'na segunda', 'no sábado'."""
    return ("no " if data.weekday() >= 5 else "na ") + DIAS_LONGOS[data.weekday()]


def data_curta(data, referencia):
    """'12/12' ou, se for de outro ano, '12/12/2025': sem o ano, pareceria recente."""
    return f"{data:%d/%m}" if data.year == referencia.year else f"{data:%d/%m/%Y}"


def duracao(inicio, fim):
    """'2 anos', '5 meses', '6 semanas'."""
    dias = (fim - inicio).days
    anos = round(dias / 365.25)
    if anos and abs(dias / 365.25 - anos) < 0.05:
        return quantas(anos, "ano", "anos")
    if dias >= 60:
        return quantas(round(dias / 30.4), "mês", "meses")
    return quantas(max(round(dias / 7), 1), "semana", "semanas")


# ---------------------------------------------------------------------------
# Nomes das máquinas
# ---------------------------------------------------------------------------

SEM_TAG = "(sem TAG)"

# O gênero sai da última sílaba da primeira palavra; estas fogem da regra
FEMININAS = {"torre", "chave", "ponte", "base", "fonte", "prensa", "rede", "ups", "grade", "válvula"}
MASCULINAS = {"sistema", "diafragma", "programa", "telefone", "caminhão", "galpão", "portão", "vagão"}


def nomes_dos_equipamentos(equipamentos):
    """{TAG: nome para mostrar}. Sem nome no cadastro, fica a TAG; nome repetido ganha a TAG ao lado."""
    cadastro = equipamentos.drop_duplicates("tag").set_index("tag")["descricao"]
    nomes = {tag: " ".join(str(v.texto_normal(nome)).split()) if isinstance(nome, str) and nome.strip() else str(tag)
             for tag, nome in cadastro.items()}
    vezes = pd.Series([nome.casefold() for nome in nomes.values()], dtype=object).value_counts()
    return {tag: f"{nome} ({tag})" if vezes[nome.casefold()] > 1 else nome for tag, nome in nomes.items()}


def nome_da_maquina(tag, nomes):
    """O nome da TAG. Fora do cadastro, a própria TAG."""
    if not isinstance(tag, str) or not tag.strip():
        return SEM_TAG
    return nomes.get(tag, tag)


def no_meio_da_frase(nome):
    """'Torre de resfriamento' -> 'torre de resfriamento'. Com número, é nome próprio: 'Envasadora 3'."""
    if re.search(r"\d", nome) or nome[:2].isupper():
        return nome
    return nome[:1].lower() + nome[1:]


def nome_curto(tag, nomes):
    """Só a primeira palavra, se nenhuma outra máquina começa com ela: 'Empilhadeira elétrica' -> 'empilhadeira'."""
    nome = nome_da_maquina(tag, nomes)
    primeira = nome.split()[0]
    iguais = sum(outro.split()[0].casefold() == primeira.casefold() for outro in nomes.values())
    if iguais == 1 and len(primeira) >= 5 and primeira.isalpha():
        nome = primeira
    return no_meio_da_frase(nome)


def feminino(nome):
    primeira = re.split(r"[\s:]", nome.strip().lower())[0]
    if primeira in MASCULINAS:
        return False
    return primeira in FEMININAS or primeira.endswith(("a", "ção", "são", "xão", "gem", "dade"))


def plural(palavra):
    """'envasadora' -> 'envasadoras', 'misturador' -> 'misturadores', 'prensa' -> 'prensas'."""
    for fim, troca in [("ção", "ções"), ("ão", "ões"), ("m", "ns"), ("al", "ais"), ("el", "éis"), ("r", "res"), ("z", "zes")]:
        if palavra.endswith(fim):
            return palavra.removesuffix(fim) + troca
    return palavra if palavra.endswith("s") else palavra + "s"


def so_codigo(nome):
    """'EV-403' não é nome: na frase, vira 'equipamento EV-403'."""
    return nome.startswith("(") or not re.match(r"[^\W\d_]{3}", nome) or nome.split()[0].isupper()


def com_artigo(nome, preposicao=""):
    """'caldeira' -> 'a caldeira', 'da caldeira', 'na caldeira'; 'motor' -> 'o motor'... preposicao: '', 'd' ou 'n'."""
    if so_codigo(nome):
        return f"{preposicao}o equipamento {nome}"
    return f"{preposicao}{'a' if feminino(nome) else 'o'} {nome}"


# ---------------------------------------------------------------------------
# Nomes dos técnicos
# ---------------------------------------------------------------------------

TODOS = "Todos"


def nomes_dos_tecnicos(tecnicos):
    """{código: nome para mostrar}. Cada nome aparece uma vez só, para a escolha do técnico não misturar dois.

    Sem nome, fica o código. Nome repetido (ou igual à opção 'Todos') ganha o código ao lado.
    """
    nomes = {}
    for codigo, nome in zip(tecnicos["id_tecnico"], tecnicos["nome"]):
        limpo = " ".join(str(v.valor_para_celula(nome)).split()) if isinstance(nome, str) else ""
        nomes[codigo] = limpo or str(codigo)
    # O Excel não diferencia maiúsculas de minúsculas quando compara dois textos
    vezes = pd.Series([nome.casefold() for nome in nomes.values()], dtype=object).value_counts()
    repetido = {codigo: vezes[nome.casefold()] > 1 or nome.casefold() == TODOS.casefold() for codigo, nome in nomes.items()}
    return {codigo: f"{nome} ({codigo})" if repetido[codigo] and nome != str(codigo) else nome
            for codigo, nome in nomes.items()}


def primeiros_nomes(nomes):
    """{código: primeiro nome}; quem tem o primeiro nome repetido fica com o nome inteiro."""
    primeiros = {codigo: nome.split()[0] for codigo, nome in nomes.items()}
    vezes = pd.Series([nome.casefold() for nome in primeiros.values()], dtype=object).value_counts()
    return {codigo: primeiros[codigo] if vezes[primeiros[codigo].casefold()] == 1 else nome for codigo, nome in nomes.items()}


def turno(valor):
    """1 -> '1º'; 'NOITE' fica 'NOITE'; vazio fica vazio."""
    if valor is None or pd.isna(valor):
        return ""
    return f"{valor}º" if str(valor).isdigit() else str(valor)


def nome_do_turno(valor):
    return f"{valor}º turno" if str(valor).isdigit() else f"turno {valor}"


# ---------------------------------------------------------------------------
# O serviço em poucas palavras
# ---------------------------------------------------------------------------

# Problema do classificador -> como se fala dele. Com o componente: 'selo mecânico com vazamento'
COM_A_PECA = {"ruído": "com ruído", "vibração": "com vibração", "vazamento": "com vazamento", "dano": "com dano",
              "folga": "com folga", "aquecimento": "aquecendo", "desalinhamento": "com desalinhamento",
              "mau contato": "com mau contato", "travamento": "travando", "queima": "queimando",
              "entupimento": "com entupimento", "rompimento": "com rompimento", "perda de pressão": "perdendo pressão",
              "falha de leitura": "com falha de leitura", "sobrecorrente": "com sobrecorrente",
              "incrustação": "com incrustação", "cavitação": "com cavitação", "empeno": "com empeno",
              "desgaste": "com desgaste"}
# Estes são da máquina, e não da peça: 'Não liga (contator)'
DA_MAQUINA = {"não liga": "Não liga", "desarme do disjuntor": "Desarma o disjuntor",
              "falha intermitente": "Falha de vez em quando", "alarme": "Alarme aparecendo",
              "parada sem causa aparente": "Parou sem causa aparente"}
SEM_DESCRICAO = "Serviço sem descrição"


def texto_do_problema(componente, problema):
    if problema in DA_MAQUINA:
        return DA_MAQUINA[problema] + (f" ({componente})" if componente else "")
    return maiuscula(f"{componente} {COM_A_PECA.get(problema, problema)}".strip())


def sem_acento(texto):
    return "".join(letra for letra in unicodedata.normalize("NFD", texto) if not unicodedata.combining(letra))


PALAVRA = re.compile(r"[^\W\d_]+")
VEZES_MAIS_COMUM = 5      # a grafia certa aparece pelo menos 5 vezes mais do que a que tem letras trocadas
COM_ACENTO_MINIMO = 0.1   # a grafia com acento vale se aparece pelo menos 1 vez para cada 10 sem ele


def grafias_certas(descricoes):
    """{palavra escrita errado: a grafia certa}, tirado das próprias descrições.

    'protecao' e 'prtoeção' viram 'proteção' se 'proteção' também aparece na base: são as mesmas letras, sem o
    acento ou com duas trocadas de lugar. Só em palavras de 6 letras ou mais.
    """
    vezes = {}
    for descricao in descricoes:
        if isinstance(descricao, str):
            for palavra in PALAVRA.findall(descricao.lower()):
                if len(palavra) >= 6:
                    vezes[palavra] = vezes.get(palavra, 0) + 1
    grupos = {}
    for palavra in vezes:
        grupos.setdefault("".join(sorted(sem_acento(palavra))), []).append(palavra)
    trocas = {}
    for iguais in grupos.values():
        comum = max(iguais, key=lambda palavra: (vezes[palavra], palavra))
        com_acento = [palavra for palavra in iguais if sem_acento(palavra) == sem_acento(comum) and palavra != sem_acento(comum)
                      and vezes[palavra] >= COM_ACENTO_MINIMO * vezes[comum]]
        certa = max(com_acento, key=vezes.get) if com_acento else comum
        for palavra in iguais:
            if palavra == certa:
                continue
            if sem_acento(palavra) == sem_acento(certa) or (
                    vezes[comum] >= VEZES_MAIS_COMUM * vezes[palavra]
                    and classificador.letras_trocadas(sem_acento(palavra), sem_acento(certa))):
                trocas[palavra] = certa
    return trocas


def padrao_da_tag(tag):
    """'B-101' também encontra 'B101', 'b 101' e 'B_101'."""
    partes = re.findall(r"[^\W\d_]+|\d+", tag)
    return re.compile(r"\b" + r"[\s\-_.–]*".join(map(re.escape, partes)) + r"\b", re.IGNORECASE) if partes else None


# O que o técnico escreve no fim sem dizer nada do serviço
FIM_SEM_INFORMACAO = re.compile(r"[\s\-–:,]*\b(ok|feito|sem anormalidades?|(realizad[oa] )?conforme (o )?plano)[\s.]*$", re.IGNORECASE)


def sem_a_tag(texto, tag):
    """'Análise de vibração M-204 ok' -> 'Análise de vibração': a máquina já está na coluna ao lado."""
    padrao = padrao_da_tag(tag) if isinstance(tag, str) else None
    achado = padrao.search(texto) if padrao else None
    if not achado:
        return texto
    antes, depois = texto[:achado.start()].rstrip(" -–:,"), texto[achado.end():].strip(" .")
    if antes and (not depois or depois[0] in "-–" or FIM_SEM_INFORMACAO.fullmatch(depois)):
        return antes
    return re.sub(r"\s+", " ", f"{antes} {depois.lstrip(' -–:,')}").strip()


class Servicos:
    """Diz o serviço de cada OS em poucas palavras. Guarda os planos e as grafias da base, para não refazer a cada OS."""

    def __init__(self, plano, descricoes=()):
        self.tarefas = dict(zip(plano["id_plano"], plano["tarefa"]))
        self.grafias = grafias_certas(descricoes)

    def corrigir(self, texto):
        def trocar(achado):
            certa = self.grafias.get(achado[0].lower())
            if certa is None:
                return achado[0]
            return maiuscula(certa) if achado[0][0].isupper() else certa

        def por_extenso(achado):       # 'selo mec.' -> 'selo mecanico'; o acento vem na troca seguinte
            return classificador.ABREVIACOES.get(achado[1].lower(), achado[0])
        return PALAVRA.sub(trocar, re.sub(r"\b([^\W\d_]{3,6})\.", por_extenso, texto))

    def nome(self, tipo, descricao, id_plano=None, tag=None):
        """Preventiva: a tarefa do plano. Corretiva: a peça e o problema. As outras: a descrição, sem a TAG."""
        if tipo == "Preventiva" and isinstance(self.tarefas.get(id_plano), str):
            return self.tarefas[id_plano]
        if tipo == "Corretiva":
            classe = classificador.classificar(descricao) if isinstance(descricao, str) else {}
            if classe.get("problema"):
                return texto_do_problema(classe["componente"], classe["problema"])
        texto = sem_a_tag(" ".join(str(v.texto_normal(descricao)).split()), tag) if isinstance(descricao, str) else ""
        texto = FIM_SEM_INFORMACAO.sub("", texto) or texto
        return maiuscula(self.corrigir(texto)) or SEM_DESCRICAO
