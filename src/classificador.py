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
  4. procura cada categoria num dicionário de palavras-chave e sinônimos, ignorando
     problema e ação negados ("sem vazamento", "não foi necessário trocar").

Só classifica corretivas: é nelas que está "o que quebrou". Preventivas e
preditivas já têm a tarefa padronizada no plano.
"""

import difflib
import re

import pandas as pd

from src.configuracao import JANELA_REPETICAO_DIAS, MINIMO_REPETICOES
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
    "sensor de nível": ["sensor de nivel", "indicador de nivel"],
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
    # Acrescentados depois da medição com as 30 frases novas (2026-12-20)
    "retentor": ["retentor", "retentores"],
    "radiador": ["radiador"],
    "dreno": ["dreno", "dreno automatico"],
    "o-ring": ["oring", "o ring", "anel de vedacao"],
    "lâmina de corte": ["lamina de corte", "lamina"],
    "mangueira pneumática": ["mangueira pneumatica", "mangueira"],
    "inversor de frequência": ["inversor de frequencia", "inversor"],
    "placas": ["placas", "pacote de placas"],
    "filtro de sucção": ["filtro de succao"],
    "válvula solenoide": ["valvula solenoide", "solenoide"],
    # Componentes elétricos que aparecem na ação
    "contator": ["contator", "contatora"],
    "bornes do painel": ["bornes do painel", "bornes"],
    "conexão elétrica": ["conexao"],
}

PROBLEMAS = {
    "vazamento": ["vazando", "vazamento", "vaza", "pingando", "dando passagem", "furada", "furado"],
    "ruído": ["ruido", "barulho", "rangendo", "rangido"],
    "vibração": ["vibrando", "vibracao"],
    "folga": ["folga", "folgado", "folgada", "frouxa", "frouxo"],
    "aquecimento": ["aquecendo", "aquecido", "aquecida", "superaquecendo", "esquentando", "alta temperatura"],
    "travamento": ["travado", "travada", "travou", "travando", "agarrando", "preso", "presa", "sem retorno"],
    "desalinhamento": ["desalinhado", "desalinhada", "desalinhamento"],
    "dano": ["danificado", "danificada", "quebrado", "quebrada"],
    "não liga": ["nao liga", "nao ligou", "nao acende", "nao parte"],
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
    "descarregada": ["descarregada", "descarregado", "sem carga", "nao segura carga"],
    "desregulado": ["torta", "torto", "desregulado", "desregulada", "fora de posicao", "fora do volume",
                    "abrindo antes"],
    "falha de leitura": ["nao detecta", "nao le", "sem leitura"],
    "sobrecorrente": ["sobrecorrente", "sobrecarga"],
    "incrustação": ["incrustacao", "incrustado", "perda de eficiencia"],
    "cavitação": ["cavitando", "cavitacao"],
    "empeno": ["empenado", "empenada", "empeno"],
    "desgaste": ["desgastado", "desgastada", "gasto", "gasta"],
}

ACOES = {
    "troca": ["trocado", "trocada", "trocou", "troca", "substituido", "substituida", "substituicao"],
    "lubrificação": ["lubrificado", "lubrificada", "lubrificacao", "engraxado", "engraxada",
                     "completado nivel", "completado oleo"],
    "ajuste": ["ajustado", "ajustada", "ajuste", "regulado", "regulada", "regulagem", "realinhado",
               "realinhada", "esticamento", "esticada"],
    "calibração": ["calibrado", "calibrada", "calibracao", "recalibracao", "recalibrado"],
    "reaperto": ["reapertados", "reapertado", "reaperto"],
    "reparo de conexão": ["refeita conexao", "conexao refeita"],
    "reset": ["resetado", "resetada", "reset"],
    "teste": ["feito teste", "testado", "testada"],
    "inspeção": ["inspecionado", "inspecionada", "inspecao"],
    "limpeza": ["limpeza", "limpo", "limpa", "desentupido"],
    "recuperação": ["rebobinado", "rebobinada", "recuperado", "recuperada", "soldado", "soldada", "usinagem",
                    "usinado"],
    "balanceamento": ["balanceado", "balanceada", "balanceamento"],
    "recarga": ["carregada", "carregado", "recarregada", "recarga", "equalizacao"],
}

# Palavras comuns que NÃO devem ser "corrigidas" para uma palavra do dicionário
# (ex.: 'trocador' é o trocador de calor, não 'trocado' com erro de digitação)
PALAVRAS_COMUNS = {
    "tanque", "bomba", "misturador", "trocador", "caldeira", "compressor", "torre",
    "envasadora", "esteira", "rotuladora", "empilhadeira", "paletizadora",
    "liberado", "liberada", "operacao", "motivo", "aparente", "anormalidade",
    "apresentando", "parou", "feito", "falha", "teste", "contato", "painel",
    "disjuntor", "liga", "erro", "sem", "com",
    # 'isolamento' virava 'rolamento' pela semelhança; estas não devem ser corrigidas
    "isolamento", "patinando", "nivel", "oleo", "temperatura", "pressao", "frasco", "corrente", "medido", "medida",
}

SEM_INFORMACAO = ""   # o texto não diz (ex.: "feito", ou falha sem componente citado)

# Negação: "sem vazamento" não é vazamento, "não foi necessário trocar" não é troca
NEGACOES = {"sem", "nao", "nem", "nenhum", "nenhuma"}
# Palavras que podem ficar entre a negação e o termo ("não foi necessário trocar").
PALAVRAS_DE_LIGACAO = {"apresenta", "apresentando", "apresentou", "apresentava", "ha", "havia", "houve",
                       "tem", "teve", "foi", "foram", "esta", "estava", "estao", "estar", "mais",
                       "encontrado", "encontrada", "constatado", "constatada", "identificado", "identificada",
                       "detectado", "detectada", "observado", "observada", "verificado", "verificada",
                       "ser", "necessario", "necessaria", "necessidade", "precisou", "precisa", "possivel",
                       "de", "o", "a", "qualquer", "sinal", "sinais", "indicio", "indicios"}

# Vírgula ou ponto e vírgula no texto preparado: a negação não atravessa
# ("causa não encontrada, vazamento no selo" é um vazamento de verdade)
SEPARADOR = "|"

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
    # As palavras da negação ficam como estão ('precisa' virava 'presa')
    if palavra in NEGACOES or palavra in PALAVRAS_DE_LIGACAO:
        return palavra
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
    """'BBA B-102 vazndo no SELO MEC., TROC. SELO' -> (texto inteiro, depois da TAG, último trecho).

    O componente é procurado no texto inteiro ('Motor do misturador M-201 queimado'
    cita o motor antes da TAG); problema e ação, só depois da TAG.
    O último trecho (depois da última vírgula) costuma dizer o que o técnico FEZ.
    """
    # Só vírgula seguida de espaço separa: em 'não lig,a' ela é erro de digitação
    partes = [normalizar_texto(parte) for parte in re.split(r"[,;](?=\s|$)", str(descricao))]
    palavras = f" {SEPARADOR} ".join(parte for parte in partes if parte).split()
    resto = depois_da_tag(palavras)
    inicio = palavras[:len(palavras) - len(resto)]
    corrigidas = [corrigir_palavra(p) for p in resto]
    inteiro = " ".join([corrigir_palavra(p) for p in inicio if not PADRAO_TAG.match(p)] + corrigidas)

    trechos = [t for t in str(descricao).split(",") if normalizar_texto(t)]
    ultimo = trechos[-1] if len(trechos) > 1 else ""
    ultimo = " ".join(corrigir_palavra(p) for p in normalizar_texto(ultimo).split() if not PADRAO_TAG.match(p))
    return inteiro, " ".join(corrigidas), ultimo


# ---------------------------------------------------------------------------
# Classificação
# ---------------------------------------------------------------------------

def forma(termo):
    """Forma da palavra: 'gerúndio' (vazando), 'particípio' (trocado) ou 'nome' (ruído, vibração)."""
    palavra = termo.split()[0]
    if palavra.endswith("ndo"):
        return "gerúndio"
    if re.search(r"[ai]d[oa]s?$", palavra) and palavra != "ruido":
        return "particípio"
    return "nome"


def negado(antes, termo, dicionario):
    """True se o 'termo', que vem depois das palavras 'antes', está negado.

    Olha só a palavra anterior (pulando as de ligação): em "parou sem motivo
    aparente, vazando", o vazamento é real. Em "sem ruído e vibração", a negação
    vale para os dois termos, desde que sejam do mesmo dicionário e da mesma forma:
    em "sem ruído e lubrificado", a lubrificação foi feita; em "sem ruído e vazando",
    o vazamento é real.
    """
    fim = len(antes)
    while fim and antes[fim - 1] in PALAVRAS_DE_LIGACAO:
        fim -= 1
    if not fim:
        return False
    if antes[fim - 1] in NEGACOES:
        return True
    if antes[fim - 1] not in ("e", "ou"):
        return False
    trecho = " " + " ".join(antes[:fim - 1])
    for variantes in dicionario.values():
        for variante in variantes:
            if trecho.endswith(" " + variante) and forma(variante) == forma(termo):
                return negado(antes[:fim - 1 - len(variante.split())], variante, dicionario)
    return False


def encontrar(texto, dicionario, mais_longo=False, ignorar_negados=False):
    """Nome padronizado do termo do dicionário encontrado no texto.

    mais_longo=True: prefere o termo mais comprido ('motor de passo' em vez de 'motor').
    Senão, fica com o que aparece primeiro no texto.
    ignorar_negados=True (problema e ação): pula as ocorrências negadas. Termos que já
    começam com negação ("sem pressão", "não liga") são problemas de verdade.
    """
    achados = []
    for nome, variantes in dicionario.items():
        for variante in variantes:
            pode_negar = ignorar_negados and variante.split()[0] not in NEGACOES
            for busca in re.finditer(rf"\b{re.escape(variante)}\b", texto):
                if pode_negar and negado(texto[:busca.start()].split(), variante, dicionario):
                    continue   # esta está negada; pode haver outra mais à frente
                achados.append((busca.start(), -len(variante), nome))
                break
    if not achados:
        return SEM_INFORMACAO
    if mais_longo:
        return min(achados, key=lambda a: (a[1], a[0]))[2]
    return min(achados)[2]


def classificar(descricao):
    """Uma descrição -> {'componente', 'problema', 'acao'} (vazio quando o texto não diz)."""
    inteiro, depois, ultimo = preparar_texto(descricao)
    # Componente e ação: primeiro no último trecho ("..., subst. retentor"), onde está o que
    # foi feito; se ele não citar nenhum, no resto do texto.
    no_ultimo = encontrar(ultimo, COMPONENTES, mais_longo=True)
    no_inteiro = encontrar(inteiro, COMPONENTES, mais_longo=True)
    componente = no_ultimo or no_inteiro
    # 'sensor' no fim e 'sensor de presença' no texto: fica o nome mais específico
    if no_ultimo and no_inteiro.startswith(no_ultimo + " "):
        componente = no_inteiro
    acao = (encontrar(ultimo, ACOES, ignorar_negados=True)
            or encontrar(depois, ACOES, ignorar_negados=True))
    problema = encontrar(depois, PROBLEMAS, ignorar_negados=True)
    return {"componente": componente, "problema": problema, "acao": acao}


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


# ---------------------------------------------------------------------------
# O que mais quebra: o resumo que o programador usa
# ---------------------------------------------------------------------------

# Falha repetida = mesmo equipamento e mesmo componente com 3 ou mais corretivas em 90 dias
ACOES_DIFERENTES = "ações diferentes"


def mais_comum(valores):
    """Valor que mais aparece (o primeiro em ordem alfabética, se empatar)."""
    contagem = valores[valores != SEM_INFORMACAO].value_counts()
    if contagem.empty:
        return SEM_INFORMACAO
    maior = contagem.max()
    return sorted(contagem[contagem == maior].index)[0]


def acao_mais_comum(valores):
    """A ação que mais aparece, ou ACOES_DIFERENTES se duas ou mais empatam: nenhuma delas foi 'a' tentativa."""
    contagem = valores[valores != SEM_INFORMACAO].value_counts()
    return ACOES_DIFERENTES if (contagem == contagem.max()).sum() > 1 else mais_comum(valores)


def separar_acoes(defeitos):
    """As ações já feitas, na ordem em que terminaram: (as que não resolveram, as que ainda não dá para saber)."""
    feitas = defeitos[defeitos["feita"]].sort_values("data_fim", kind="stable")
    falharam, sem_prova = [], []
    for acao in feitas["acao"].unique():
        (falharam if voltou_depois(defeitos, acao) else sem_prova).append(acao)
    return falharam, sem_prova


def voltou_depois(defeitos, acao):
    """O defeito voltou depois de um conserto com esta ação? Só então dá para dizer que ela não resolveu.

    defeitos: as OS de um equipamento e componente, com a coluna 'feita'. Sem a data do fim do conserto
    não dá para saber: fica False (toda comparação com data vazia é False).
    """
    consertos = defeitos[defeitos["feita"] & (defeitos["acao"] == acao)]
    return any(((defeitos["data_abertura"] > conserto.data_fim) & (defeitos["data_abertura"] > conserto.data_abertura)).any()
               for conserto in consertos.itertuples())


def o_que_mais_quebra(classificadas, fim, dias=JANELA_REPETICAO_DIAS, minimo=MINIMO_REPETICOES):
    """Corretivas dos últimos 'dias' por equipamento e componente, das mais frequentes para as menos.

    OS cancelada não conta: o serviço não foi feito. OS em aberto conta como defeito, mas não como conserto:
    'corretivas' tem as duas, 'feitos' só as concluídas, e 'acao' é a mais comum entre as concluídas.
    'falharam' e 'sem_prova' (separar_acoes) e 'sem_data_fim' (consertos sem a data do fim) explicam o recomendado.
    Devolve (tabela, sem_componente): sem_componente = corretivas da janela cujo texto
    não diz o componente (falha sem causa aparente ou descrição inútil).
    """
    inicio = fim - pd.Timedelta(days=dias)
    janela = classificadas[(classificadas["data_abertura"] >= inicio) & (classificadas["data_abertura"] < fim)]
    if "status" in janela.columns:
        janela = janela[janela["status"] != "Cancelada"]
        feita = janela["status"] == "Concluída"
    else:                      # tabela sem a situação da OS: todas contam como feitas
        feita = True
    janela = janela.assign(feita=feita)
    if "data_fim" not in janela.columns:
        janela["data_fim"] = pd.NaT
    com_componente = janela[janela["componente"] != SEM_INFORMACAO]

    tabela = com_componente.groupby(["tag", "componente"]).agg(
        corretivas=("numero_os", "count"),
        feitos=("feita", "sum"),
        falhas=("parada_equipamento", lambda s: int((s == "S").sum())),
        tempo_parado_h=("tempo_parado_h", "sum"),
        problema=("problema", mais_comum),
        ultima=("data_abertura", "max"),
    ).reset_index()
    acoes, voltou, separadas, sem_data = [], [], [], []
    for linha in tabela.itertuples():
        defeitos = com_componente[(com_componente["tag"] == linha.tag) & (com_componente["componente"] == linha.componente)]
        acoes.append(acao_mais_comum(defeitos.loc[defeitos["feita"], "acao"]))
        voltou.append(voltou_depois(defeitos, acoes[-1]))
        separadas.append(separar_acoes(defeitos))
        sem_data.append(int((defeitos["feita"] & defeitos["data_fim"].isna()).sum()))
    tabela["acao"], tabela["voltou"], tabela["sem_data_fim"] = acoes, voltou, sem_data
    tabela["falharam"], tabela["sem_prova"] = [s[0] for s in separadas], [s[1] for s in separadas]
    tabela["repetida"] = (tabela["corretivas"] >= minimo).map({True: "Sim", False: "Não"})
    tabela = tabela.sort_values(["corretivas", "tempo_parado_h", "tag"], ascending=[False, False, True])
    return tabela.reset_index(drop=True), len(janela) - len(com_componente)


# ---------------------------------------------------------------------------
# Conferência em texto novo (decisão D5)
# ---------------------------------------------------------------------------

FRASES_NOVAS = "tests/dados/frases_novas.csv"


def conferir_frases_novas(caminho=FRASES_NOVAS):
    """Acerto do classificador em descrições que o gerador não produz.

    O gabarito do gerador usa as mesmas palavras do dicionário (acerto de 100% "de graça").
    Estas 30 frases foram escritas no estilo de técnicos e planejadores, com palavras
    que o gerador não usa. Devolve (acerto por campo, tabela frase a frase).
    """
    frases = pd.read_csv(caminho, sep=";", encoding="utf-8-sig")
    resultado = pd.DataFrame([classificar(d) for d in frases["descricao"]])
    tabela = frases.join(resultado, rsuffix="_classificador")
    linhas = []
    for campo in ["componente", "problema", "acao"]:
        certo = tabela[campo] == tabela[f"{campo}_classificador"]
        linhas.append({"campo": campo, "os_conferidas": len(tabela), "acertos": int(certo.sum()),
                       "acerto": certo.mean()})
    tudo = ((tabela["componente"] == tabela["componente_classificador"])
            & (tabela["problema"] == tabela["problema_classificador"])
            & (tabela["acao"] == tabela["acao_classificador"]))
    linhas.append({"campo": "os três campos", "os_conferidas": len(tabela), "acertos": int(tudo.sum()),
                   "acerto": tudo.mean()})
    return pd.DataFrame(linhas), tabela
