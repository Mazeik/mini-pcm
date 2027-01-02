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

Se a OS descreve mais de um serviço ("trocada válvula, testado e liberado"), vale o que diz como
a peça foi consertada: a troca primeiro, e teste ou inspeção só quando não há conserto.

Só classifica corretivas: é nelas que está "o que quebrou". Preventivas e
preditivas já têm a tarefa padronizada no plano.
"""

import difflib
import re
from collections import namedtuple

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
    # 'realizada a limpeza' virava 'realinhada' e contava como ajuste
    "realizado", "realizada", "realizados", "realizadas",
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

# OS com mais de um serviço ("trocada válvula, testado e liberado"): teste e inspeção conferem o conserto, não consertam
CONFERENCIAS = {"teste", "inspeção"}
# Antes da ação, dizem que ela ainda não foi feita ("precisa ser trocado", "aguardando troca")
AINDA_NAO = {"precisa", "precisando", "necessario", "necessaria", "necessidade", "necessita", "aguardando", "aguarda", "falta", "faltando",
             "faltou", "programar", "programada", "agendar", "agendada", "solicitar", "solicitada", "solicitado", "sera", "serao", "ser",
             "para", "recomendo", "recomendada", "recomendado", "sugiro", "sugerida", "prever", "prevista", "previsto", "pendente",
             "providenciar", "proxima", "avaliar", "deve", "devera"}
# Depois de "troca", "ajuste"..., também ("troca pendente")
AINDA_NAO_DEPOIS = {"pendente", "programada", "agendada", "necessaria", "recomendada", "solicitada", "sugerida", "prevista"}
ARTIGOS = {"a", "o", "as", "os", "de", "da", "do", "das", "dos", "uma", "um", "foi", "foram"}
# "Troca" e "ajuste" só dizem que o serviço foi feito no começo do trecho, depois de "e" ou depois de uma destas:
# em "sensor falhando na troca de turno", não houve conserto
FOI_FEITO = {"e", "com", "feito", "feita", "feitos", "feitas", "realizado", "realizada", "realizados", "realizadas", "efetuado",
             "efetuada", "executado", "executada", "fez", "realizou"}
# "Trocada a peça", "trocado o mesmo": é a peça da OS
A_PROPRIA_PECA = {"peca", "pecas", "componente", "item", "conjunto", "mesmo", "mesma", "novo", "nova", "novamente", "kit"}
# Troca que não é de peça: "trocado óleo", "troca de formato". Em "troc. de calor", é o trocador abreviado
NAO_E_PECA = {"calor", "formato", "produto", "turno", "lote", "oleo", "graxa"}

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


def separar_coladas(descricao):
    """'selo,testado' -> 'selo, testado'; 'selo/testado' -> 'selo e testado'. Sem isso, as duas viravam uma palavra só.

    Só separa palavras conhecidas: em 'não lig,a' e 'rol,amento', a vírgula é erro de digitação.
    """
    def separar(achado):
        antes, sinal, depois = achado.groups()
        if not {normalizar_texto(antes), normalizar_texto(depois)} <= CONHECIDAS:
            return achado[0]
        if sinal == "." and normalizar_texto(antes) in ABREVIACOES:      # 'TROC.SELO'
            return f"{antes} "
        return f"{antes} e " if sinal in "/+" else f"{antes}, "
    return re.sub(r"([^\W\d_]{3,})([,;./+])(?=([^\W\d_]{3,}))", separar, str(descricao))


def separar_trechos(descricao):
    """Os trechos da descrição, entre vírgulas, pontos e linhas, já normalizados: [['trocado', 'selo'], ['testado']]."""
    def ponto(achado):       # 'SELO MEC. TROCADO' é abreviação, e não fim de frase
        return achado[1] + (" " if normalizar_texto(achado[1]) in ABREVIACOES else ", ")
    texto = re.sub(r"(\w{3,})\.(?=\s)", ponto, str(descricao))
    return [normalizar_texto(parte).split() for parte in re.split(r"[,;](?=\s|$)|\n", texto)]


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
    descricao = separar_coladas(descricao)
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
    componente, acao = o_servico_que_vale(descricao, componente, acao)
    problema = encontrar(depois, PROBLEMAS, ignorar_negados=True)
    return {"componente": componente, "problema": problema, "acao": acao}


# Um serviço feito: a ação, a peça ligada a ela ("" se não diz) e se ela foi em outra peça, que não está no dicionário
Servico = namedtuple("Servico", "acao componente outra_peca")


def o_servico_que_vale(descricao, componente, acao):
    """(componente, ação) da OS que descreve mais de um serviço; com um só, fica o que já foi achado.

    A troca vale mais que os outros: é ela que diz se trocar a peça resolve. Teste e inspeção no fim da frase
    não escondem o conserto que veio antes.
    """
    citadas, feitos = servicos_da_os(descricao)
    if len(citadas) < 2 and (acao in citadas or not citadas):
        return componente, acao
    if acao not in {"troca", *CONFERENCIAS} and acao in {servico.acao for servico in feitos}:
        # "trocado cabo, ajustado rolamento": a troca de outra peça não esconde o ajuste desta
        feitos = [servico for servico in feitos if not (servico.acao == "troca" and servico.outra_peca)]
    trocas = [servico for servico in feitos if servico.acao == "troca"]
    consertos = [servico for servico in feitos if servico.acao not in CONFERENCIAS]
    if trocas:
        return trocas[-1].componente or componente, "troca"
    if acao not in {"troca", *CONFERENCIAS}:
        return componente, acao
    if consertos:
        return consertos[-1].componente or componente, consertos[-1].acao
    # "testado, precisa trocar o selo": a troca ainda não foi feita
    return componente, feitos[-1].acao if feitos else acao


def servicos_da_os(descricao):
    """({ações citadas}, [Servico feito, na ordem do texto]) de uma descrição."""
    citadas, feitos = set(), []
    peca_da_os = encontrar(preparar_texto(descricao)[0], COMPONENTES, mais_longo=True)
    for numero, palavras in enumerate(separar_trechos(descricao)):
        # A TAG separa: antes dela costuma vir só o nome do equipamento, e ali só vale a palavra inteira ("trocado")
        tag = next((i for i, palavra in enumerate(palavras) if PADRAO_TAG.match(palavra)), None)
        antes, depois = ([], palavras) if tag is None else (palavras[:tag], palavras[tag + 1:])
        for trecho, so_inteira in [(antes, numero == 0), (depois, False)]:
            achadas = acoes_do_trecho(trecho, so_inteira)
            citadas |= {acao for _, _, acao, _ in achadas}
            feitos += [Servico(acao, *peca_do_servico(trecho, achadas, i, peca_da_os))
                       for i, (_, _, acao, feita) in enumerate(achadas) if feita]
    return citadas, feitos


def ja_feito(variante):
    """'trocado', 'trocou' e 'limpo' dizem que foi feito; 'troca' e 'limpeza' dependem do resto da frase."""
    return forma(variante) == "particípio" or variante.endswith("ou") or variante in ("limpo", "limpa")


def acoes_do_trecho(palavras, so_inteira=False):
    """[(começo, fim, ação, foi feita?)] das ações não negadas de um trecho. so_inteira: sem abreviação nem correção."""
    corrigidas = palavras if so_inteira else [corrigir_palavra(palavra) for palavra in palavras]
    achadas = []
    for acao, variantes in ACOES.items():
        for variante in variantes:
            tamanho = len(variante.split())
            for i in range(len(palavras) - tamanho + 1):
                if (" ".join(corrigidas[i:i + tamanho]) != variante or negado(corrigidas[:i], variante, ACOES)
                        or (so_inteira and not ja_feito(variante))):
                    continue
                seguintes = [palavra for palavra in corrigidas[i + tamanho:] if palavra not in ARTIGOS]
                if acao == "troca" and seguintes and seguintes[0] in NAO_E_PECA:
                    continue
                achadas.append((i, i + tamanho, acao, foi_feita(palavras, i, variante)))
    return sorted(achadas)


def foi_feita(palavras, i, variante):
    """A ação que começa na palavra i foi feita? 'trocado' e 'feita a troca', sim; 'trocar' e 'aguardando troca', não."""
    if re.search(r"[aei]r$", palavras[i]):       # infinitivo: a correção de digitação transforma 'trocar' em 'troca'
        return False
    antes = [palavra for palavra in palavras[:i] if palavra not in ARTIGOS]
    if antes and antes[-1] in AINDA_NAO:
        return False
    if ja_feito(variante):
        return True
    return (not antes or antes[-1] in FOI_FEITO) and not AINDA_NAO_DEPOIS & set(palavras[i + 1:])


def peca_do_servico(palavras, achadas, i, peca_da_os):
    """(componente ligado à ação, é outra peça que não está no dicionário?). '' = o texto não diz, vale a peça da OS.

    Procura depois da ação ('trocada a válvula'), antes dela ('válvula trocada') e, em 'trocado e ajustado rolamento',
    depois da ação seguinte.
    """
    corrigidas = [corrigir_palavra(palavra) for palavra in palavras]

    def peca_entre(inicio, fim):
        return encontrar(" ".join(corrigidas[inicio:fim]), COMPONENTES, mais_longo=True)
    comeco, fim, _, _ = achadas[i]
    seguinte = achadas[i + 1][0] if i + 1 < len(achadas) else len(palavras)
    if peca := peca_entre(fim, seguinte):
        # 'trocado sensor' na OS do sensor de presença: fica o nome mais específico
        return (peca_da_os if peca_da_os.startswith(peca + " ") else peca), False
    objeto = [palavra for palavra in corrigidas[fim:seguinte] if palavra not in ARTIGOS]
    if objeto and objeto[0] not in {"e", "com", "em", "na", "no", "por", "conforme"}:
        return "", objeto[0] not in A_PROPRIA_PECA | set(normalizar_texto(peca_da_os).split())
    anterior = achadas[i - 1][1] if i else 0
    return peca_entre(anterior, comeco) or (peca_entre(seguinte, None) if objeto == ["e"] else "") or peca_entre(0, anterior), False


def classificar_os(os_):
    """Classifica as corretivas. Descrição marcada como inútil na limpeza fica sem classificação."""
    corretivas = os_[os_["tipo"] == "Corretiva"].copy()
    # As colunas vêm escritas: numa base sem nenhuma corretiva, a lista vazia não as criaria
    corretivas[["componente", "problema", "acao"]] = pd.DataFrame(
        [classificar(d) for d in corretivas["descricao"]], index=corretivas.index, columns=["componente", "problema", "acao"])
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


def trocada_sem_voltar(defeitos, depois):
    """Quando a peça foi trocada, se o defeito não voltou desde então; senão, vazio.

    Só vale se o último conserto foi a troca, se não há nenhum defeito nem OS em aberto depois dela e se nenhuma troca
    anterior da mesma peça falhou: repetir o que já não resolveu não é motivo para esperar.
    depois: corretivas da mesma peça abertas depois do período da lista (exportação no meio da semana).
    """
    consertos = defeitos[defeitos["feita"] & defeitos["data_fim"].notna()].sort_values("data_fim", kind="stable")
    if consertos.empty or consertos["acao"].iloc[-1] != "troca" or not defeitos["feita"].all() or len(depois):
        return pd.NaT
    trocada = consertos["data_fim"].iloc[-1]
    return pd.NaT if (defeitos["data_abertura"] > trocada).any() or voltou_depois(defeitos, "troca") else trocada


def o_que_mais_quebra(classificadas, fim, dias=JANELA_REPETICAO_DIAS, minimo=MINIMO_REPETICOES):
    """Corretivas dos últimos 'dias' por equipamento e componente, das mais frequentes para as menos.

    OS cancelada não conta: o serviço não foi feito. OS em aberto conta como defeito, mas não como conserto:
    'corretivas' tem as duas, 'feitos' só as concluídas, e 'acao' é a mais comum entre as concluídas.
    'falharam' e 'sem_prova' (separar_acoes), 'sem_data_fim' (consertos sem a data do fim) e 'trocada_em'
    (trocada_sem_voltar) explicam o recomendado.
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
    mais_novas = classificadas[classificadas["data_abertura"] >= fim]
    if "status" in mais_novas.columns:
        mais_novas = mais_novas[mais_novas["status"] != "Cancelada"]
    acoes, voltou, separadas, sem_data, trocadas = [], [], [], [], []
    for linha in tabela.itertuples():
        defeitos = com_componente[(com_componente["tag"] == linha.tag) & (com_componente["componente"] == linha.componente)]
        acoes.append(acao_mais_comum(defeitos.loc[defeitos["feita"], "acao"]))
        voltou.append(voltou_depois(defeitos, acoes[-1]))
        separadas.append(separar_acoes(defeitos))
        sem_data.append(int((defeitos["feita"] & defeitos["data_fim"].isna()).sum()))
        trocadas.append(trocada_sem_voltar(
            defeitos, mais_novas[(mais_novas["tag"] == linha.tag) & (mais_novas["componente"] == linha.componente)]))
    tabela["acao"], tabela["voltou"], tabela["sem_data_fim"] = acoes, voltou, sem_data
    tabela["falharam"], tabela["sem_prova"] = [s[0] for s in separadas], [s[1] for s in separadas]
    tabela["trocada_em"] = pd.Series(trocadas, index=tabela.index, dtype="datetime64[us]")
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
