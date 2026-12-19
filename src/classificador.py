"""
Fase 4 do Mini-PCM: classificador de texto das OS (versão por regras).

Objetivo para o programador: não precisar ler descrição por descrição para saber
o que mais quebra. Cada descrição livre vira três campos padronizados:

    "BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC."
        -> componente = selo mecânico, problema = vazamento, ação = troca

Como funciona, em 4 passos:
  1. normaliza o texto (minúsculas, sem acento, sem pontuação);
  2. expande as abreviações dos técnicos ("rolam" -> "rolamento");
  3. corrige erros de digitação pequenos, comparando com as palavras conhecidas;
  4. procura cada categoria num dicionário de palavras-chave e sinônimos.

Só classifica corretivas: é nelas que está "o que quebrou". Preventivas e
preditivas já têm a tarefa padronizada no plano.
"""

import difflib
import re

import pandas as pd

from src.limpeza import normalizar_texto

# ---------------------------------------------------------------------------
# Dicionários (nome padronizado -> jeitos de escrever, já sem acento)
# ---------------------------------------------------------------------------

ABREVIACOES = {
    "rolam": "rolamento", "valv": "valvula", "mot": "motor", "sens": "sensor",
    "bba": "bomba", "mec": "mecanico", "troc": "trocado", "subst": "substituido",
    "lubrif": "lubrificado", "insp": "inspecao", "elet": "eletrico",
}

COMPONENTES = {
    "válvula de fundo": ["valvula de fundo"],
    "sensor de nível": ["sensor de nivel"],
    "respiro": ["respiro"],
    "boca de visita": ["boca de visita"],
    "selo mecânico": ["selo mecanico", "selo"],
    "rolamento": ["rolamento", "rolamentos"],
    "acoplamento": ["acoplamento"],
    "motor": ["motor", "motor eletrico"],
    "impelidor": ["impelidor", "impulsor", "rotor da bomba"],
    "agitador": ["agitador"],
    "redutor": ["redutor", "caixa de reducao"],
    "gaxeta": ["gaxeta", "gaxetas"],
    "válvula de controle": ["valvula de controle"],
    "sensor de temperatura": ["sensor de temperatura"],
    "queimador": ["queimador"],
    "bomba de alimentação": ["bomba de alimentacao"],
    "pressostato": ["pressostato"],
    "válvula de segurança": ["valvula de seguranca", "psv"],
    "unidade compressora": ["unidade compressora"],
    "filtro de ar": ["filtro de ar"],
    "válvula de alívio": ["valvula de alivio"],
    "correia": ["correia", "correias"],
    "ventilador": ["ventilador"],
    "bomba de recirculação": ["bomba de recirculacao"],
    "boia": ["boia"],
    "bico de envase": ["bico de envase", "bico"],
    "sensor de presença": ["sensor de presenca"],
    "cilindro pneumático": ["cilindro pneumatico"],
    "válvula dosadora": ["valvula dosadora"],
    "rolete": ["rolete", "roletes"],
    "cabeçote": ["cabecote"],
    "sensor de etiqueta": ["sensor de etiqueta"],
    "rolo": ["rolo"],
    "motor de passo": ["motor de passo"],
    "bateria": ["bateria"],
    "garfo": ["garfo", "garfos"],
    "cilindro hidráulico": ["cilindro hidraulico"],
    "freio": ["freio", "freios"],
    "pneu": ["pneu", "pneus"],
    "garra": ["garra", "garras"],
    "sensor": ["sensor"],
    "mancal": ["mancal", "mancais"],
    # Componentes elétricos que aparecem na ação
    "contator": ["contator", "contatora"],
    "bornes do painel": ["bornes do painel", "bornes"],
    "conexão elétrica": ["conexao"],
}

PROBLEMAS = {
    "vazamento": ["vazando", "vazamento", "vaza"],
    "ruído": ["ruido", "barulho", "rangendo", "rangido"],
    "vibração": ["vibrando", "vibracao"],
    "folga": ["folga", "folgado", "folgada"],
    "aquecimento": ["aquecendo", "aquecido", "aquecida", "superaquecendo", "esquentando"],
    "travamento": ["travado", "travada", "travou", "travando"],
    "desalinhamento": ["desalinhado", "desalinhada", "desalinhamento"],
    "dano": ["danificado", "danificada", "quebrado", "quebrada"],
    "não liga": ["nao liga", "nao ligou"],
    "desarme do disjuntor": ["desarmando", "desarmou", "desarme"],
    "mau contato": ["mau contato"],
    "parada sem causa aparente": ["sem motivo aparente", "parou sem motivo"],
    "falha intermitente": ["intermitente"],
    "alarme": ["alarme", "alarmando"],
    # Palavras comuns em OS reais que o gerador não usa (acrescentadas na revisão da Fase 4)
    "queima": ["queimado", "queimada", "queimou"],
    "entupimento": ["entupido", "entupida", "entupimento", "obstruido"],
    "rompimento": ["rasgada", "rasgado", "rompida", "rompido", "partida", "partido"],
    "perda de pressão": ["sem pressao", "baixa pressao", "perdendo pressao"],
    "descarregada": ["descarregada", "descarregado", "sem carga"],
    "desregulado": ["torta", "torto", "desregulado", "desregulada", "fora de posicao"],
}

ACOES = {
    "troca": ["trocado", "trocada", "trocou", "troca", "substituido", "substituida", "substituicao"],
    "lubrificação": ["lubrificado", "lubrificada", "lubrificacao", "engraxado", "engraxada"],
    "ajuste": ["ajustado", "ajustada", "ajuste"],
    "reaperto": ["reapertados", "reapertado", "reaperto"],
    "reparo de conexão": ["refeita conexao", "conexao refeita"],
    "reset": ["resetado", "resetada", "reset"],
    "teste": ["feito teste", "testado", "testada"],
    "inspeção": ["inspecionado", "inspecionada", "inspecao"],
    "limpeza": ["limpeza", "limpo", "limpa", "desentupido"],
    "recuperação": ["rebobinado", "rebobinada", "recuperado", "recuperada", "soldado", "soldada"],
    "balanceamento": ["balanceado", "balanceada", "balanceamento"],
    "recarga": ["carregada", "carregado", "recarregada", "recarga"],
}

# Palavras comuns que NÃO devem ser "corrigidas" para uma palavra do dicionário
# (ex.: 'trocador' é o trocador de calor, não 'trocado' com erro de digitação)
PALAVRAS_COMUNS = {
    "tanque", "bomba", "misturador", "trocador", "caldeira", "compressor", "torre",
    "envasadora", "esteira", "rotuladora", "empilhadeira", "paletizadora",
    "liberado", "liberada", "operacao", "motivo", "aparente", "anormalidade",
    "apresentando", "parou", "feito", "falha", "teste", "contato", "painel",
    "disjuntor", "liga", "erro", "sem", "com",
}

SEM_INFORMACAO = ""   # o texto não diz (ex.: "feito", ou falha sem componente citado)

# Similaridade mínima para considerar uma palavra como erro de digitação de outra
SIMILARIDADE_MINIMA = 0.8


# ---------------------------------------------------------------------------
# Preparação do texto
# ---------------------------------------------------------------------------

def vocabulario():
    """Todas as palavras que aparecem nos dicionários e nas palavras comuns."""
    palavras = set(PALAVRAS_COMUNS) | set(ABREVIACOES.values())
    for dicionario in (COMPONENTES, PROBLEMAS, ACOES):
        for variantes in dicionario.values():
            for variante in variantes:
                palavras.update(variante.split())
    return palavras


VOCABULARIO = vocabulario()


CONHECIDAS = VOCABULARIO | set(ABREVIACOES)

# TAG depois da normalização: 'B-101' -> 'b101', 'TQ-103' -> 'tq103'
PADRAO_TAG = re.compile(r"^[a-z]{1,3}\d{3}$")


def letras_trocadas(palavra, conhecida):
    """True se 'palavra' é 'conhecida' com duas letras vizinhas invertidas ('orlo' -> 'rolo')."""
    if len(palavra) != len(conhecida) or palavra == conhecida:
        return False
    diferentes = [i for i in range(len(palavra)) if palavra[i] != conhecida[i]]
    return (len(diferentes) == 2 and diferentes[1] == diferentes[0] + 1
            and palavra[diferentes[0]] == conhecida[diferentes[1]]
            and palavra[diferentes[1]] == conhecida[diferentes[0]])


def corrigir_palavra(palavra):
    """Abreviação vira palavra inteira; erro de digitação vira a palavra conhecida certa.

    Dois tipos de erro de digitação:
      - duas letras vizinhas invertidas ('lburif' -> 'lubrif'), em qualquer tamanho de palavra;
      - palavra parecida (80% ou mais), só em palavras de 5 letras ou mais.
    """
    if palavra in VOCABULARIO or any(c.isdigit() for c in palavra):
        return palavra
    if palavra not in ABREVIACOES and len(palavra) >= 3:
        for conhecida in CONHECIDAS:
            if letras_trocadas(palavra, conhecida):
                palavra = conhecida
                break
    if palavra in ABREVIACOES:
        return ABREVIACOES[palavra]
    if palavra in VOCABULARIO or len(palavra) < 5:
        return palavra
    parecidas = difflib.get_close_matches(palavra, VOCABULARIO, n=1, cutoff=SIMILARIDADE_MINIMA)
    return parecidas[0] if parecidas else palavra


def depois_da_tag(palavras):
    """Palavras depois da TAG. O começo ('bomba B-102 ...') costuma só identificar o equipamento.

    Usado na busca de problema e ação, para não ler o nome do equipamento como ação
    (ex.: 'troc.r', o trocador abreviado). Sem TAG no texto, devolve tudo.
    """
    for i, palavra in enumerate(palavras[:4]):
        if PADRAO_TAG.match(palavra):
            return palavras[i + 1:]
    return palavras


def preparar_texto(descricao):
    """'BBA B-102 vazndo no SELO MEC.' -> (texto inteiro corrigido, texto depois da TAG).

    O componente é procurado no texto inteiro ('Motor do misturador M-201 queimado'
    cita o motor antes da TAG); problema e ação, só depois da TAG.
    """
    palavras = normalizar_texto(descricao).split()
    resto = depois_da_tag(palavras)
    inicio = palavras[:len(palavras) - len(resto)]
    corrigidas = [corrigir_palavra(p) for p in resto]
    inteiro = " ".join([corrigir_palavra(p) for p in inicio if not PADRAO_TAG.match(p)] + corrigidas)
    return inteiro, " ".join(corrigidas)


# ---------------------------------------------------------------------------
# Classificação
# ---------------------------------------------------------------------------

def encontrar(texto, dicionario, mais_longo=False):
    """Nome padronizado do termo do dicionário encontrado no texto.

    mais_longo=True: prefere o termo mais comprido ('motor de passo' em vez de 'motor').
    Senão, fica com o que aparece primeiro no texto.
    """
    achados = []
    for nome, variantes in dicionario.items():
        for variante in variantes:
            busca = re.search(rf"\b{re.escape(variante)}\b", texto)
            if busca:
                achados.append((busca.start(), -len(variante), nome))
    if not achados:
        return SEM_INFORMACAO
    if mais_longo:
        return min(achados, key=lambda a: (a[1], a[0]))[2]
    return min(achados)[2]


def classificar(descricao):
    """Uma descrição -> {'componente', 'problema', 'acao'} (vazio quando o texto não diz)."""
    inteiro, depois = preparar_texto(descricao)
    return {
        "componente": encontrar(inteiro, COMPONENTES, mais_longo=True),
        "problema": encontrar(depois, PROBLEMAS),
        "acao": encontrar(depois, ACOES),
    }


def classificar_os(os_):
    """Classifica as corretivas. Descrição marcada como inútil na limpeza fica sem classificação."""
    corretivas = os_[os_["tipo"] == "Corretiva"].copy()
    campos = pd.DataFrame([classificar(d) for d in corretivas["descricao"]], index=corretivas.index)
    corretivas[["componente", "problema", "acao"]] = campos
    if "descricao_inutil" in corretivas.columns:
        corretivas.loc[corretivas["descricao_inutil"], ["componente", "problema", "acao"]] = SEM_INFORMACAO
    return corretivas


# ---------------------------------------------------------------------------
# Conferência com o gabarito
# ---------------------------------------------------------------------------

def comparar_com_gabarito(classificadas, gabarito):
    """Acerto por campo, só nas descrições úteis (as inúteis não têm o que classificar)."""
    uteis = gabarito[gabarito["descricao_inutil"] == "N"].fillna(SEM_INFORMACAO)
    junta = classificadas[["numero_os", "componente", "problema", "acao", "descricao"]].merge(
        uteis, on="numero_os", suffixes=("", "_verdade"))
    linhas = []
    for campo in ["componente", "problema", "acao"]:
        certo = junta[campo] == junta[f"{campo}_verdade"]
        linhas.append({"campo": campo, "os_conferidas": len(junta), "acertos": int(certo.sum()),
                       "acerto": certo.mean()})
    tudo_certo = ((junta["componente"] == junta["componente_verdade"])
                  & (junta["problema"] == junta["problema_verdade"])
                  & (junta["acao"] == junta["acao_verdade"]))
    linhas.append({"campo": "os três campos", "os_conferidas": len(junta), "acertos": int(tudo_certo.sum()),
                   "acerto": tudo_certo.mean()})
    erros = junta[~tudo_certo]
    return pd.DataFrame(linhas), erros


def conferir_frases_novas(caminho):
    """Acerto em frases escritas à mão, fora do dicionário (a medida de generalização).

    O arquivo tem as colunas descricao, componente, problema e acao (veja tests/dados/LEIA-ME.md).
    Devolve (tabela de acerto, frases erradas), ou None se o arquivo não tiver nenhuma frase.
    """
    frases = pd.read_csv(caminho, sep=";", encoding="utf-8-sig").fillna(SEM_INFORMACAO)
    if frases.empty:
        return None
    previstas = pd.DataFrame([classificar(d) for d in frases["descricao"]])
    certo = {campo: previstas[campo].to_numpy() == frases[campo].to_numpy()
             for campo in ["componente", "problema", "acao"]}
    certo["os três campos"] = certo["componente"] & certo["problema"] & certo["acao"]
    acerto = pd.DataFrame([{"campo": campo, "frases": len(frases), "acertos": int(valor.sum()),
                            "acerto": valor.mean()} for campo, valor in certo.items()])
    erros = frases[~certo["os três campos"]].copy()
    for campo in ["componente", "problema", "acao"]:
        erros[f"{campo}_previsto"] = previstas.loc[erros.index, campo]
    return acerto, erros


# ---------------------------------------------------------------------------
# O que mais quebra: o resumo que o programador usa
# ---------------------------------------------------------------------------

# Falha repetida = mesmo equipamento e mesmo componente com 3 ou mais corretivas em 90 dias
JANELA_REPETICAO_DIAS = 90
MINIMO_REPETICOES = 3


def mais_comum(valores):
    """Valor que mais aparece (o primeiro em ordem alfabética, se empatar)."""
    contagem = valores[valores != SEM_INFORMACAO].value_counts()
    if contagem.empty:
        return SEM_INFORMACAO
    maior = contagem.max()
    return sorted(contagem[contagem == maior].index)[0]


def o_que_mais_quebra(classificadas, fim, dias=JANELA_REPETICAO_DIAS, minimo=MINIMO_REPETICOES):
    """Corretivas dos últimos 'dias' por equipamento e componente, das mais frequentes para as menos.

    Devolve (tabela, sem_componente): sem_componente = corretivas da janela cujo texto
    não diz o componente (falha sem causa aparente ou descrição inútil).
    """
    inicio = fim - pd.Timedelta(days=dias)
    janela = classificadas[(classificadas["data_abertura"] >= inicio) & (classificadas["data_abertura"] < fim)]
    com_componente = janela[janela["componente"] != SEM_INFORMACAO]

    tabela = com_componente.groupby(["tag", "componente"]).agg(
        corretivas=("numero_os", "count"),
        falhas=("parada_equipamento", lambda s: int((s == "S").sum())),
        tempo_parado_h=("tempo_parado_h", "sum"),
        problema=("problema", mais_comum),
        acao=("acao", mais_comum),
        ultima=("data_abertura", "max"),
    ).reset_index()
    tabela["repetida"] = (tabela["corretivas"] >= minimo).map({True: "Sim", False: "Não"})
    tabela = tabela.sort_values(["corretivas", "tempo_parado_h", "tag"], ascending=[False, False, True])
    return tabela.reset_index(drop=True), len(janela) - len(com_componente)
