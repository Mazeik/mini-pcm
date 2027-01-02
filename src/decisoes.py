"""
Transforma a lista de pendências da semana em decisões prontas: o que está acontecendo, o que se recomenda e qual é
a outra saída. O programador escolhe uma das duas na aba "Decidir".

Cada assunto de programacao.para_decidir vira uma decisão; os itens dele ficam na aba "Uma a uma". Aqui não muda
nada na programação: é só texto, tirado dos dados da semana. A vaga sugerida para a inspeção legal (NRs) também é
só sugestão.
"""

import re
from collections import namedtuple

import pandas as pd

from src import configuracao as cfg
from src import frases as f
from src import inspecoes, pecas, preventivas, ressalvas
from src import programacao as prog
from src.preventivas import sinais_de_execucao, ultima_execucao_por_plano

UM_DIA = pd.Timedelta(days=1)
DIAS_DA_SEMANA = 7

# Assuntos que têm a lista no relatório semanal
FALHA_REPETIDA = "Analisar falha repetida"
CORRIGIR_DADOS = "Corrigir dados no sistema de origem"
# Problemas da exportação inteira, e não de uma OS. O nome do assunto já diz o que fazer
SEM_HISTORICO = "Conferir preventivas sem histórico"
SEM_PROVA = "Programação sem prova de ser a melhor"
SEM_CORRETIVAS = "Exportar as OS corretivas"
SEM_PREVENTIVAS = "Exportar as OS preventivas"
DA_EXPORTACAO = [SEM_PREVENTIVAS, SEM_CORRETIVAS, "Informar a escala dos técnicos", "Completar a escala dos técnicos",
                 "Marcar inspeções legais (NRs) nos planos", "Exportar as datas com hora",
                 "Exportar todas as OS em aberto", SEM_HISTORICO, "Informar executantes da OS", SEM_PROVA]

ABRIR_PREVENTIVA = "Abrir preventiva no sistema"
NAO_CABE = "Data prometida não cabe"
DUPLA_TURNOS = "Dupla em turnos diferentes"
DATA_AJUSTADA = "Data prometida ajustada"
PROXIMA_SEMANA = "Fica para a próxima semana"
URGENTE = "Urgente fora da semana"

ANTECIPAR, MAQUINA_PARADA = "Antecipar", "Máquina parada"
DEIXAR = ("Deixar para a próxima semana", "Deixar para próxima semana")    # na aba Uma a uma e, mais curto, na Decidir
SEGUIR = "Seguir assim nesta semana"
CORRIGIR = "Corrigir no sistema"

# Como falar de cada assunto. um/varios: o que está acontecendo ({n} = quantos, {exemplo} = o serviço e a máquina).
# item: (recomendado, ou então) de cada linha da aba Uma a uma. Os da Decidir são iguais, se não houver 'na_decidir'
# (o plural, para quando a decisão vale para mais de um)
Assunto = namedtuple("Assunto", "titulo um varios item na_decidir", defaults=(None,))
ASSUNTOS = {
    URGENTE: Assunto(
        "Urgentes fora da semana", "1 serviço urgente (prioridade 1 ou 2) não coube na semana: {exemplo}.",
        "{n} serviços urgentes (prioridade 1 ou 2) não couberam na semana.", ("Arrumar vaga nesta semana", DEIXAR[0])),
    "Data prometida não cabe": Assunto(
        "Data prometida que não cabe", "1 serviço com data prometida não cabe na semana: {exemplo}.",
        "{n} serviços com data prometida não cabem na semana.", ("Combinar outra data", "Arrumar vaga nesta semana"),
        ("Combinar outras datas", "Arrumar vaga nesta semana")),
    "Parada aberta com falha nova": Assunto(
        "Paradas antigas ainda abertas", "1 parada antiga continua aberta em máquina que já voltou a falhar: {exemplo}.",
        "{n} paradas antigas continuam abertas em máquinas que já voltaram a falhar.",
        ("Encerrar a parada antiga", "Manter: ainda está parada"),
        ("Encerrar as paradas antigas", "Manter: ainda estão paradas")),
    "Estimar horas da OS": Assunto(
        "Sem horas previstas", "1 serviço sem horas previstas, que a programação não consegue encaixar: {exemplo}.",
        "{n} serviços sem horas previstas: a programação não consegue encaixar.", ("Estimar as horas da OS", DEIXAR[0]),
        ("Estimar as horas das OS", DEIXAR[0])),
    "Conferir TAG no cadastro": Assunto(
        "TAG fora do cadastro", f"1 serviço em TAG fora do cadastro entrou com criticidade {cfg.CRITICIDADE_PROVISORIA} "
        "provisória.", f"{{n}} serviços em TAG fora do cadastro entraram com criticidade {cfg.CRITICIDADE_PROVISORIA} "
        "provisória.", ("Corrigir a TAG ou o cadastro", SEGUIR)),
    "Número de OS repetido": Assunto(
        "Número de OS repetido", "1 serviço usa um número de OS repetido.",
        "{n} serviços usam números de OS repetidos.", (CORRIGIR, SEGUIR)),
    "Sem técnicos suficientes na especialidade": Assunto(
        "Sem técnicos suficientes", "1 serviço precisa de mais técnicos do que a especialidade tem: {exemplo}.",
        "{n} serviços precisam de mais técnicos do que a especialidade tem.", ("Buscar reforço", DEIXAR[0])),
    "Dividir em etapas": Assunto(
        "Maiores que a semana de um técnico", "1 serviço é maior que a semana de um técnico: {exemplo}.",
        "{n} serviços são maiores que a semana de um técnico.", ("Dividir em etapas", DEIXAR[0])),
    "Dupla em dias diferentes": Assunto(
        "Dupla em dias diferentes", "1 dupla ficou em dias diferentes: {exemplo}.", "{n} duplas ficaram em dias diferentes.",
        ("Ajustar o dia de um dos dois", DEIXAR[0])),
    "Preventiva mudou de dia": Assunto(
        "Preventivas que mudaram de dia", "1 preventiva nova não ficou no dia previsto: {exemplo}.",
        "{n} preventivas novas não ficaram no dia previsto.", ("Aceitar o novo dia", "Combinar outro dia"),
        ("Aceitar os novos dias", "Combinar outros dias")),
    PROXIMA_SEMANA: Assunto(
        "Ficam para a próxima semana", "1 serviço não coube e fica para a próxima semana.",
        "{n} serviços não couberam e ficam para a próxima semana.",
        (DEIXAR[0], "Trocar por um serviço desta semana"), (DEIXAR[1], "Trocar por um desta semana")),
    # Estes têm frase própria, nas funções de baixo
    prog.AGUARDANDO_PECA: Assunto("Parados por falta de peça", "", "", ("Cobrar a compra", "Rever se ainda precisa")),
    ABRIR_PREVENTIVA: Assunto("Preventivas sem OS", "", "", ("Abrir a OS", DEIXAR[0])),
    DUPLA_TURNOS: Assunto("Dois técnicos de turnos diferentes", "", "", ("Combinar um horário", DEIXAR[0])),
    DATA_AJUSTADA: Assunto("Mudaram de data", "", "", ("Aceitar a nova data", "Combinar outra data")),
    # Dados contraditórios
    "Conferir OS cancelada com serviço": Assunto(
        "OS cancelada com serviço feito", "1 OS cancelada tem serviço feito: a preventiva pode ser aberta de novo.",
        "{n} OS canceladas têm serviço feito: a preventiva pode ser aberta de novo.", (CORRIGIR, SEGUIR)),
    "Conferir tipo da OS": Assunto(
        "Tipo que não combina com o plano", "1 OS tem um tipo que não combina com o código do plano.",
        "{n} OS têm um tipo que não combina com o código do plano.", (CORRIGIR, SEGUIR)),
    "Conferir data programada": Assunto(
        "Data programada para conferir", "1 OS tem uma data programada que não parece certa.",
        "{n} OS têm uma data programada que não parece certa.", (CORRIGIR, SEGUIR)),
    "Conferir data de abertura": Assunto(
        "Data de abertura para conferir", "1 OS tem uma data de abertura que não parece certa.",
        "{n} OS têm uma data de abertura que não parece certa.", (CORRIGIR, SEGUIR)),
}

# Risco legal ou serviço urgente de fora: em vermelho
GRAVES = [inspecoes.JA_VENCIDA, inspecoes.FORA_DO_PRAZO, inspecoes.SEM_VENCIMENTO, URGENTE, inspecoes.ABRIR_OS]
# Dado ruim que pode mudar a programação: em amarelo
DADO_RUIM = ["Parada aberta com falha nova", *dict.fromkeys(ressalvas.PARA_DECIDIR.values()), "Estimar horas da OS",
             "Conferir TAG no cadastro", "Número de OS repetido", *DA_EXPORTACAO]
# Da mais urgente para a menos urgente
ORDEM = [inspecoes.JA_VENCIDA, inspecoes.FORA_DO_PRAZO, inspecoes.SEM_VENCIMENTO, URGENTE, NAO_CABE,
         inspecoes.ABRIR_OS, *DA_EXPORTACAO, prog.AGUARDANDO_PECA, ABRIR_PREVENTIVA, *DADO_RUIM,
         "Sem técnicos suficientes na especialidade", "Dividir em etapas", DUPLA_TURNOS, "Dupla em dias diferentes",
         DATA_AJUSTADA, "Preventiva mudou de dia", PROXIMA_SEMANA, FALHA_REPETIDA, CORRIGIR_DADOS]

# Assuntos de OS que não entraram na semana: se a máquina está parada, a decisão avisa
DE_FORA = [URGENTE, NAO_CABE, PROXIMA_SEMANA, "Estimar horas da OS", "Dividir em etapas",
           "Sem técnicos suficientes na especialidade"]
# Assuntos sobre quando ou como fazer o serviço. A inspeção legal (NRs) que já tem decisão própria não recebe outra aqui:
# a linha dela manda seguir aquela. Corrigir dados e cobrar peça são outra tarefa, e continuam
SOBRE_A_PROGRAMACAO = [*DE_FORA, DUPLA_TURNOS, "Dupla em dias diferentes", DATA_AJUSTADA, "Preventiva mudou de dia",
                       inspecoes.ABRIR_OS]
ANTES_DO_VENCIMENTO = "Combinar outra data, antes do vencimento"

REFORCO, REFORCO_OU_DATA = "Buscar reforço", "Buscar reforço ou outra data"

# O motivo de a OS ter ficado de fora vale mais que o assunto: (trecho do detalhe, o que fazer). Vale o primeiro
PELA_SITUACAO = [
    ("concluída sem data de fim", "Conferir antes a OS concluída sem data de fim"),
    ("aguardando peça", "Cobrar a compra da peça"),
    (prog.DIVIDIR, "Dividir em etapas"),
    (prog.SEM_ESTIMATIVA, "Estimar as horas da OS"),
    ("trocar de lugar com uma delas", "Trocar de lugar com um serviço comum"),
    *[(trecho, REFORCO_OU_DATA) for trecho in [
        "nenhum técnico da especialidade", "precisa de ", prog.SEM_EQUIPE_NA_SEMANA, prog.SEM_DIA_COMUM,
        "ninguém da especialidade trabalha até", "a escala não tem dupla", "o prazo acaba antes desta semana"]],
]
SEGUEM_A_SITUACAO = [URGENTE, PROXIMA_SEMANA, inspecoes.ABRIR_OS]

# Ação mais comum nos consertos repetidos -> (o que já se fez, o que se recomenda)
JA_FEITO = {
    "troca": ("Trocar", "Descobrir por que a peça não dura"),
    "ajuste": ("Ajustar", "Trocar a peça em vez de ajustar"),
    "lubrificação": ("Lubrificar", "Trocar a peça em vez de lubrificar"),
    "reparo de conexão": ("Refazer a conexão", "Revisar a parte elétrica"),
}
PROCURAR_A_CAUSA = "Procurar a causa do defeito"      # as outras ações, que não têm recomendação própria
ESPERAR = "Esperar mais uma semana"


def frase_das_vezes(defeito):
    """'3 defeitos em 90 dias'. Conta sempre defeitos: '3 consertos, 1 com a máquina parada' parecia dizer como foi o conserto."""
    return f"{defeito['corretivas']} defeitos em {cfg.JANELA_REPETICAO_DIAS} dias"


def o_que_nao_resolveu(defeito):
    """(o que se fez e não resolveu, o que se recomenda). Sem prova de que o defeito voltou depois: (None, procurar a causa).

    Se a peça acabou de ser trocada e o defeito não voltou, é esperar (classificador.trocada_sem_voltar).
    Se uma troca já falhou e a ação mais comum é outra, também é procurar a causa: 'Trocar a peça' seria repetir o que não resolveu.
    """
    if pd.notna(defeito.get("trocada_em")):
        return None, ESPERAR
    if defeito["acao"] != "troca" and "troca" in defeito["falharam"]:
        return None, PROCURAR_A_CAUSA
    return JA_FEITO.get(defeito["acao"] if defeito["voltou"] else None, (None, PROCURAR_A_CAUSA))


def ou_entao_do_defeito(defeito):
    """A outra saída: esperar ou, se esperar já é o recomendado, procurar a causa."""
    return PROCURAR_A_CAUSA if o_que_nao_resolveu(defeito)[1] == ESPERAR else ESPERAR


def nomes_das_acoes(acoes):
    return [JA_FEITO[acao][0] for acao in acoes if acao in JA_FEITO]


def quais_nao_resolveram(nomes):
    return f"{f.maiuscula(f.juntar(nome.lower() for nome in nomes))} não {'resolveu' if len(nomes) == 1 else 'resolveram'}."


def por_que(defeito):
    """O motivo do recomendado, na linguagem do programador."""
    nao_resolveu, recomendado = o_que_nao_resolveu(defeito)
    if recomendado == ESPERAR:
        falharam = nomes_das_acoes(defeito["falharam"])
        return (f"{quais_nao_resolveram(falharam)} " if falharam else "") + (
            f"A peça foi trocada em {defeito['trocada_em']:%d/%m}, e o defeito não voltou desde então.")
    return f"{nao_resolveu} não resolveu." if nao_resolveu else por_que_procurar_a_causa(defeito)


def por_que_procurar_a_causa(defeito):
    """O motivo de 'Procurar a causa do defeito': o que já falhou, e o que ainda não dá para saber.

    'Trocar e ajustar não resolveram.' Só entra aqui a ação depois da qual o defeito voltou.
    """
    if not defeito["feitos"]:
        return ""
    varios = defeito["feitos"] > 1
    falharam, sem_prova = nomes_das_acoes(defeito["falharam"]), nomes_das_acoes(defeito["sem_prova"])
    nao_se_sabe = f" {f.maiuscula(f.juntar(nome.lower() for nome in sem_prova))}: ainda não dá para saber." if sem_prova else ""
    if falharam:
        return quais_nao_resolveram(falharam) + nao_se_sabe
    if len(defeito["falharam"]):       # a ação não tem nome próprio, ou a OS não diz o que foi feito
        return f"O defeito voltou depois {'de um dos consertos' if varios else 'do conserto'}.{nao_se_sabe}"
    em_aberto = defeito["corretivas"] - defeito["feitos"]
    if defeito["sem_data_fim"]:
        motivo = "falta a data do fim"
    elif em_aberto:
        motivo = (f"{'a OS em aberto é' if em_aberto == 1 else f'as {em_aberto} OS em aberto são'} de antes de "
                  f"{'os consertos terminarem' if varios else 'o conserto terminar'}")
    else:
        motivo = "o defeito não voltou depois"
    return f"Ainda não dá para saber se {'resolveram' if varios else 'resolveu'}: {motivo}."


def pela_situacao(detalhe, padrao, tem_prazo=False):
    """tem_prazo: a inspeção legal (NRs) não pode esperar outra data. Sem técnico para ela, só o reforço resolve."""
    acao = next((acao for trecho, acao in PELA_SITUACAO if trecho in detalhe), padrao)
    return REFORCO if tem_prazo and acao == REFORCO_OU_DATA else acao


# ---------------------------------------------------------------------------
# A semana: quem faz, quando, e quem tem horas livres
# ---------------------------------------------------------------------------

class Semana:
    """Os dados da semana programada, prontos para consulta.

    grades: {código do técnico: horas que ele pode receber em cada dia} (programacao.grades_da_semana).
    preventivas: preventivas.lista_da_semana. legais: inspecoes.tabela_de_vencimentos.
    """

    def __init__(self, decisoes, outros, candidatas, por_dia, tecnicos, grades, tratada, plano, equipamentos, preventivas, legais,
                 mais_quebra, inicio, exportacao):
        self.decisoes, self.outros, self.por_dia, self.tratada = decisoes.copy(), outros, por_dia, tratada
        self.preventivas, self.legais = preventivas, legais
        self.sinais = sinais_de_execucao(plano, tratada, ultima_execucao_por_plano(tratada))    # {plano: por que parece já feito}
        self.inicio, self.hoje = inicio, pd.Timestamp(exportacao).normalize()
        self.dias = list(pd.date_range(inicio, periods=DIAS_DA_SEMANA))
        self.maquinas = f.nomes_dos_equipamentos(equipamentos)
        self.servicos = f.Servicos(plano, tratada["descricao"])
        self.repetidos = defeitos_repetidos(mais_quebra)

        self.plano_da_os = dict(zip(candidatas["numero_os"], candidatas["id_plano"]))
        self.servicos_da_programacao = {linha["numero_os"]: self.servico(linha) for linha in candidatas.to_dict("records")}
        self.legais_por_plano = dict(zip(legais["id_plano"], legais["vencimento"]))

        # A inspeção legal (NRs) sem OS não é uma preventiva comum: vai para a decisão dela
        legal = self.decisoes["id_plano"].isin(self.legais_por_plano) & self.decisoes["tipo"].eq("Preventiva")
        self.decisoes.loc[legal & (self.decisoes["assunto"] == ABRIR_PREVENTIVA), "assunto"] = inspecoes.ABRIR_OS
        self.decisoes["legal"] = legal
        # segue: o assunto em que a inspeção já tem decisão própria ("" na linha que decide)
        proprias = self.decisoes[self.decisoes["assunto"].isin(DAS_INSPECOES)].drop_duplicates("id_plano")
        decidida_em = dict(zip(proprias["id_plano"], proprias["assunto"]))
        self.decisoes["segue"] = [
            decidida_em[plano] if da_lei and plano in decidida_em and assunto in SOBRE_A_PROGRAMACAO and decidida_em[plano] != assunto
            else "" for plano, da_lei, assunto in zip(self.decisoes["id_plano"], legal, self.decisoes["assunto"])]
        paradas = tratada[pecas.equipamento_parado(tratada)]
        self.paradas = set(zip(paradas["numero_os"].astype(str), paradas["tag"]))
        self.decisoes["parada"] = [
            assunto in DE_FORA and self.maquina_parada(str(numero), tag)
            for assunto, numero, tag in zip(self.decisoes["assunto"], self.decisoes["numero_os"], self.decisoes["tag"])]

        self.tecnicos = tecnicos
        self.nomes = f.nomes_dos_tecnicos(tecnicos)
        self.primeiros = f.primeiros_nomes(self.nomes)
        self.comeca = por_dia.groupby("numero_os")["data"].min().to_dict()
        self.termina = por_dia.groupby("numero_os")["data"].max().to_dict()
        self.quem = por_dia.groupby("numero_os")["id_tecnico"].unique().to_dict()
        usadas = por_dia.groupby(["id_tecnico", "data"])["horas"].sum().to_dict()
        # Sem domingo na jornada, a grade tem 6 dias
        self.escala = {(t, dia): horas for t, grade in grades.items()
                       for dia, horas in zip(self.dias, [*grade, *[0.0] * DIAS_DA_SEMANA])}
        self.livres = {chave: horas - usadas.get(chave, 0) for chave, horas in self.escala.items()}
        self.vagas = {}        # {(técnico, dia): (horas, [máquinas])} das vagas já sugeridas

    def maquina_parada(self, numero, tag):
        """A OS é de uma falha que ainda não terminou? O número repetido no sistema tem /1, /2 só na programação."""
        return (numero, tag) in self.paradas or (numero.rsplit("/", 1)[0], tag) in self.paradas

    def maquina(self, tag):
        return f.nome_da_maquina(tag, self.maquinas)

    def servico_da_os(self, numero):
        """O serviço de uma OS da programação."""
        return self.servicos_da_programacao[numero]

    def numero_na_programacao(self, id_plano, numero):
        """O número da OS como está na programação, ou None se ela ficou de fora.

        Um número repetido no sistema ganha /1, /2 na programação: nesse caso, procura a do mesmo plano.
        """
        if numero in self.comeca:
            return numero
        return next((n for n, plano in self.plano_da_os.items() if plano == id_plano and n in self.comeca
                     and numero is not None and str(n).startswith(f"{numero}/")), None)

    def vencimento_legal(self, id_plano):
        return self.legais_por_plano.get(id_plano, pd.NaT)

    def servico(self, linha):
        """Nome curto do serviço de uma linha (dicionário) com tipo, descrição, plano e TAG."""
        return self.servicos.nome(linha["tipo"], linha.get("descricao"), linha.get("id_plano"), linha["tag"])

    def turno_no_dia(self, tecnico, dia):
        linha = self.tecnicos[self.tecnicos["id_tecnico"] == tecnico].iloc[0]
        return linha["turnos_dia"][self.dias.index(dia)] if "turnos_dia" in linha.index else linha["turno"]

    def horas_sugeridas(self, tecnico, dia):
        """Horas que já foram sugeridas para outras inspeções."""
        return self.vagas.get((tecnico, dia), (0, []))[0]

    def procurar_vaga(self, especialidade, horas, executantes, prazo):
        """(dia, técnicos) do primeiro dia, até o prazo, em que a inspeção cabe inteira nas horas livres, ou None.

        Só sugere: a programação não muda. Uma vaga já sugerida para outra inspeção não é oferecida de novo.
        """
        da_especialidade = self.tecnicos.loc[self.tecnicos["especialidade"] == especialidade, "id_tecnico"]
        for dia in self.dias:
            if not (self.hoje <= dia <= prazo):
                continue
            livres = {t: self.livres[t, dia] - self.horas_sugeridas(t, dia) for t in da_especialidade}
            com_espaco = sorted((t for t in livres if livres[t] + prog.FOLGA >= horas), key=livres.get, reverse=True)
            for primeiro in com_espaco:      # quem tem mais horas livres e, na dupla, os do mesmo turno que ele
                equipe = [t for t in com_espaco if self.turno_no_dia(t, dia) == self.turno_no_dia(primeiro, dia)][:executantes]
                if len(equipe) == executantes:
                    return dia, equipe
        return None


def montar(semana):
    """As decisões da semana: {"decisoes": lista, "itens": {assunto: lista}, "numero": {assunto: nº da decisão}}."""
    itens = {assunto: [] for assunto in semana.decisoes["assunto"].unique()}
    for linha in semana.decisoes.to_dict("records"):
        da_decisao, situacao, recomendado, ou_entao = textos_do_item(semana, linha)
        itens[linha["assunto"]].append({
            "da_decisao": da_decisao, "segue": linha["segue"],
            "maquina": semana.maquina(linha["tag"]), "servico": semana.servico(linha), "situacao": situacao,
            "recomendado": recomendado, "ou_entao": ou_entao, "id_plano": linha.get("id_plano"), "tag": linha["tag"],
            "numero_os": "abrir OS" if str(linha["numero_os"]).startswith("NOVA-") else str(linha["numero_os"])})

    quantos = {assunto: len(lista) for assunto, lista in itens.items()}
    da_lista = {linha["assunto"]: linha for linha in semana.outros.to_dict("records") if linha["quantidade"]}
    decisoes = []
    for assunto in dict.fromkeys(ORDEM):
        if assunto in itens:
            if all(item["segue"] for item in itens[assunto]):      # tudo já se decide nas inspeções legais (NRs)
                continue
            texto, recomendado, ou_entao = textos_da_decisao(semana, assunto, itens[assunto])
        elif assunto in da_lista:
            texto, recomendado, ou_entao = textos_dos_outros(semana, da_lista[assunto])
        else:
            continue
        decisoes.append({"assunto": assunto, "texto": texto, "recomendado": recomendado, "ou_entao": ou_entao,
                         "itens": quantos.get(assunto, 0), "grave": assunto in GRAVES,
                         "aviso": assunto in DADO_RUIM or (assunto == PROXIMA_SEMANA and MAQUINA_PARADA in texto)})
    esquecidos = (set(itens) | set(da_lista)) - set(ORDEM)
    if esquecidos:       # assunto novo que ninguém ensinou a mostrar: melhor parar do que sumir com ele
        raise ValueError(f"Assuntos sem decisão: {sorted(esquecidos)}")
    numero = {decisao["assunto"]: posicao for posicao, decisao in enumerate(decisoes, start=1)}
    for lista in itens.values():
        for item in lista:
            if item["segue"]:
                item["recomendado"], item["ou_entao"] = f"Seguir a decisão {numero[item['segue']]}", "–"
    return {"decisoes": decisoes, "itens": itens, "numero": numero}


def que_decidem(itens):
    """Os itens, menos os que seguem a decisão de uma inspeção legal (NRs): esses já foram contados lá."""
    return [item for item in itens if not item["segue"]]


# ---------------------------------------------------------------------------
# Inspeções legais (NRs)
# ---------------------------------------------------------------------------

def sem_os(linha):
    """A inspeção é nova: está na programação, mas a OS ainda precisa ser aberta no sistema?"""
    return str(linha["numero_os"]).startswith("NOVA-")


def quando_vence(semana, vence):
    """'ence na quarta 16/12' (na semana programada) ou 'ence em 26/12', sem o V, que muda com a posição na frase."""
    da_semana = semana.inicio <= vence < semana.inicio + DIAS_DA_SEMANA * UM_DIA
    return f"ence {f.no_dia(vence)} {vence:%d/%m}" if da_semana else f"ence em {f.data_curta(vence, semana.inicio)}"


def nao_pode_esperar(semana, vence):
    """Deixar para a próxima semana é arriscado? Sim, se ela vence até o fim da próxima semana."""
    return pd.notna(vence) and vence < semana.inicio + 2 * DIAS_DA_SEMANA * UM_DIA


def consertos_em_aberto(semana, tag):
    """[(o que tem, quando será feito, é da máquina inteira?)] das corretivas em aberto na mesma máquina."""
    os_ = semana.tratada
    abertas = os_[(os_["tag"] == tag) & (os_["tipo"] == "Corretiva") & ~os_["status"].isin(["Concluída", "Cancelada"])]
    adiadas = set(semana.decisoes.loc[semana.decisoes["assunto"] == PROXIMA_SEMANA, "numero_os"].astype(str))
    consertos = []
    for linha in abertas.to_dict("records"):
        numero, servico = str(linha["numero_os"]), semana.servico(linha)
        if numero in semana.comeca:
            quando = f.DIAS_LONGOS[semana.comeca[numero].weekday()]
        elif linha["status"] == prog.AGUARDANDO_PECA:
            quando = "esperando peça"
        else:
            quando = "próxima semana" if numero in adiadas else "sem data"
        da_maquina = next((verbo for verbo in f.DA_MAQUINA.values()
                           if servico.startswith(verbo) and verbo != f.DA_MAQUINA["alarme"]), None)
        consertos.append((servico[:1].lower() + servico[1:], quando, da_maquina))
    return consertos


def frase_dos_consertos(semana, tag):
    """' Atenção: ela não liga (conserto só na próxima semana) e tem garfo com dano (sexta).', ou ''."""
    consertos = consertos_em_aberto(semana, tag)
    if not consertos:
        return ""
    ela = "ela" if f.feminino(semana.maquina(tag)) else "ele"
    if len(consertos) > 3:
        return f" Atenção: há {len(consertos)} consertos em aberto n{ela}."
    quando_dela = {"próxima semana": "conserto só na próxima semana", "esperando peça": "conserto esperando peça",
                   "sem data": "conserto ainda sem data"}
    partes = [f"{da_maquina[:1].lower()}{da_maquina[1:]} ({quando_dela.get(quando, 'conserto: ' + quando)})"
              for _, quando, da_maquina in consertos if da_maquina]
    pecas = [f"{servico} ({quando})" for servico, quando, da_maquina in consertos if not da_maquina]
    if pecas:
        partes.append("tem " + f.juntar(pecas))
    return f" Atenção: {ela} {f.juntar(partes)}."


def quem_faz(semana, numero):
    """'Paulo Teixeira faz na segunda'."""
    equipe = [semana.nomes[t] for t in semana.quem[numero]]
    comeca, termina = semana.comeca[numero], semana.termina[numero]
    fim = f" e termina{'m' if len(equipe) > 1 else ''} {f.no_dia(termina)}" if termina > comeca else ""
    return f"{f.juntar(equipe)} {'fazem' if len(equipe) > 1 else 'faz'} {f.no_dia(comeca)}{fim}"


def destino_da_inspecao(semana, linha):
    """(está na programação?, frase, o que fazer) de uma inspeção, lidos do detalhe de inspecoes.itens_para_decidir."""
    detalhe, numero = linha["detalhe"], str(linha["numero_os"])
    if "; programada, termina em" in detalhe and numero in semana.comeca:
        return True, quem_faz(semana, numero), ""
    destino = detalhe.split("; ", 1)[-1]
    if "concluída sem data de fim" in destino:
        return False, f"A OS {numero} foi concluída sem data de fim: pode já ter sido feita", "conferir a OS concluída"
    if "aguardando peça" in destino:
        return False, f"A OS {numero} está esperando peça", "cobrar a compra da peça"
    if destino.startswith("OS prometida para"):
        data = re.search(r"\d\d/\d\d/\d{4}", destino)[0]
        return False, f"A OS está prometida para {data}", "antecipar a data prometida"
    if destino.startswith("não coube na semana: "):
        motivo = destino.removeprefix("não coube na semana: ")
        acao = pela_situacao(motivo, "arrumar vaga nesta semana", tem_prazo=True)
        return False, f"Não coube na semana: {motivo}", acao[:1].lower() + acao[1:]
    return False, "Ainda não tem dia na programação", "arrumar vaga nesta semana"


def textos_da_vencida(semana, linha):
    """(frase da decisão, situação na aba Uma a uma, recomendado, ou então)."""
    vence = semana.vencimento_legal(linha["id_plano"])
    na_semana, frase, acao = destino_da_inspecao(semana, linha)
    if sem_os(linha):
        frase += ". Ainda não tem OS aberta"
    venceu = f"enceu em {f.data_curta(vence, semana.inicio)}. {frase}."
    consertos = consertos_em_aberto(semana, linha["tag"])
    nela = "nela" if f.feminino(semana.maquina(linha["tag"])) else "nele"
    lista = f" Consertos em aberto {nela}: " + ", ".join(f"{servico} ({quando})" for servico, quando, _ in consertos)
    if na_semana:
        acao = f"fazer {f.no_dia(semana.comeca[str(linha['numero_os'])])}"
    abrir = ", abrir a OS" if sem_os(linha) else ""
    recomendado = f"Não usar até inspecionar{abrir} e {acao}"
    ou_entao = "Não usar e inspecionar depois dos consertos" if consertos else "Não usar e combinar outra data"
    maquina = f.com_artigo(f.nome_curto(linha["tag"], semana.maquinas), "d")
    return (f"Inspeção legal (NRs) {maquina} v{venceu}{frase_dos_consertos(semana, linha['tag'])}",
            f"V{venceu}{lista}" if consertos else f"V{venceu}", recomendado, ou_entao)


def textos_do_prazo(semana, linha):
    """Inspeção que ainda não venceu, mas não termina até o vencimento. Procura uma vaga antes dele."""
    vence, numero = semana.vencimento_legal(linha["id_plano"]), str(linha["numero_os"])
    na_semana, frase, acao = destino_da_inspecao(semana, linha)
    texto = quando_vence(semana, vence)
    if na_semana:
        so_termina = semana.comeca[numero] <= vence
        fica = semana.termina[numero] if so_termina else semana.comeca[numero]
        mas = f", mas {'só termina' if so_termina else 'está marcada para'} {f.no_dia(fica) if so_termina else f.DIAS_LONGOS[fica.weekday()]}"
        ou_entao = f"Manter {f.no_dia(fica)} {fica:%d/%m}"
    else:
        mas, ou_entao = f". {frase}", ANTES_DO_VENCIMENTO

    horas = linha["horas_estimadas"]
    executantes = int(linha["executantes"]) if linha["executantes"] >= 1 else 1
    # Sem peça, ou talvez já feita, não adianta procurar vaga: o que falta é outra coisa
    falta_outra_coisa = "aguardando peça" in linha["detalhe"] or "concluída sem data de fim" in linha["detalhe"]
    vaga = None
    if horas > 0 and not falta_outra_coisa:
        vaga = semana.procurar_vaga(linha["especialidade"], horas / executantes, executantes, vence)
    if vaga:
        dia, equipe = vaga
        livre = min(semana.livres[t, dia] - semana.horas_sugeridas(t, dia) for t in equipe)
        # As horas já sugeridas para outra inspeção saem da conta, e a frase diz isso
        descontadas = any(semana.horas_sugeridas(t, dia) for t in equipe)
        for tecnico in equipe:
            usadas, maquinas = semana.vagas.get((tecnico, dia), (0, []))
            semana.vagas[tecnico, dia] = (usadas + horas / executantes, [*maquinas, f.nome_curto(linha["tag"], semana.maquinas)])
        cabe = (f"{f.juntar(semana.nomes[t] for t in equipe)} {'têm' if len(equipe) > 1 else 'tem'} "
                f"{f.numero(livre)} h livres{' cada um' if len(equipe) > 1 else ''} {f.no_dia(dia)}"
                f"{', já sem as horas das outras inspeções' if descontadas else ''}")
        recomendado = f"{'Abrir a OS e antecipar' if sem_os(linha) else ANTECIPAR} para {f.dia_longo(dia)}"
    else:
        cabe = "não há vaga inteira antes do vencimento"
        recomendado = pela_situacao(linha["detalhe"], "Arrumar vaga antes do vencimento" if na_semana else f.maiuscula(acao), tem_prazo=True)
        if sem_os(linha) and recomendado[0].isupper():
            recomendado = f"Abrir a OS e {recomendado[0].lower()}{recomendado[1:]}"
    maquina = f.com_artigo(f.nome_curto(linha["tag"], semana.maquinas), "d")
    marcada = f" {fica:%d/%m}" if na_semana else ""
    if falta_outra_coisa:
        return f"Inspeção legal (NRs) {maquina} v{texto}{mas}.", f"V{texto}{mas}{marcada}", recomendado, ou_entao
    abrir = " Ainda não tem OS aberta." if sem_os(linha) else ""
    cada_um = f" ({f.horas_curtas(round(horas / executantes, 2))} h para cada um)" if executantes > 1 else ""
    leva = f"Leva {f.horas_curtas(horas)} h{cada_um}, e {cabe}." if horas > 0 else "Está sem horas previstas."
    return (f"Inspeção legal (NRs) {maquina} v{texto}{mas}.{abrir} {leva}", f"V{texto}{mas}{marcada}.{abrir} {f.maiuscula(cabe)}",
            recomendado, ou_entao)


def textos_sem_vencimento(semana, linha):
    _, frase, _ = destino_da_inspecao(semana, linha)
    maquina = f.com_artigo(f.nome_curto(linha["tag"], semana.maquinas), "d")
    curta = " (a exportação não cobre a periodicidade)" if "não cobre a periodicidade" in linha["detalhe"] else ""
    falta = f"falta a data da última inspeção{curta}"
    if sem_os(linha):
        frase += ". Ainda não tem OS aberta"
    return (f"Não se sabe quando vence a inspeção legal (NRs) {maquina}: {falta}. {frase}.",
            f"{f.maiuscula(falta)}. {frase}", "Conferir o último laudo" + (" antes de abrir a OS" if sem_os(linha) else ""), "Tratar como vencida e não usar")


def textos_sem_os(semana, linha):
    """Inspeção que vence na semana ou logo depois dela e ainda não tem OS."""
    vence, numero = semana.vencimento_legal(linha["id_plano"]), str(linha["numero_os"])
    texto, faz = quando_vence(semana, vence), f". {quem_faz(semana, numero)}" if numero in semana.comeca else ""
    maquina = f.com_artigo(f.nome_curto(linha["tag"], semana.maquinas), "d")
    recomendado = pela_situacao(linha["detalhe"], "Abrir a OS no sistema", tem_prazo=True)
    if recomendado == REFORCO:
        recomendado = f"Abrir a OS e {REFORCO.lower()}"
    feita = f". A OS {linha['numero_os']} foi concluída sem data de fim" if "concluída sem data de fim" in linha["detalhe"] else ""
    return (f"Inspeção legal (NRs) {maquina} v{texto} e ainda não tem OS aberta{feita}{faz}.",
            f"V{texto} e ainda não tem OS aberta{feita}{faz}", recomendado,
            ANTES_DO_VENCIMENTO if nao_pode_esperar(semana, vence) else DEIXAR[1])


DAS_INSPECOES = {inspecoes.JA_VENCIDA: textos_da_vencida, inspecoes.FORA_DO_PRAZO: textos_do_prazo,
                 inspecoes.SEM_VENCIMENTO: textos_sem_vencimento, inspecoes.ABRIR_OS: textos_sem_os}


JA_FOI_FEITA = "se já foi feita"       # fim do recomendado das inspeções que parecem feitas


def conferir_a_inspecao(semana, linha, textos):
    """Os textos da inspeção ou, se há sinal de que ela já foi feita, os mesmos sem mandar abrir a OS."""
    ja_diz = linha["assunto"] == inspecoes.SEM_VENCIMENTO or "concluída sem data de fim" in linha["detalhe"]
    motivo = semana.sinais.get(linha["id_plano"]) or por_que_conferir(semana, linha["id_plano"])
    if ja_diz or not motivo or not (sem_os(linha) or linha["assunto"] == inspecoes.ABRIR_OS):
        return textos
    motivo = motivo.removeprefix(f"{preventivas.CONFERIR}: ")
    conferir = "Não usar até conferir" if linha["assunto"] == inspecoes.JA_VENCIDA else "Conferir antes"
    return (f"{textos[0].rstrip('.')}. Mas {motivo}.", f"{textos[1].rstrip('.')}. Mas {motivo}", f"{conferir} {JA_FOI_FEITA}", textos[3])


def decisao_das_inspecoes(semana, assunto, linhas, itens):
    """Uma decisão para várias inspeções do mesmo assunto; a escolha de cada uma fica na aba Uma a uma."""
    n = len(linhas)
    maquinas = [f.nome_curto(linha["tag"], semana.maquinas) for linha in linhas]
    vencimentos = [semana.vencimento_legal(linha["id_plano"]) for linha in linhas]
    com_data = [maquina if pd.isna(vence) else f"{maquina} ({f.data_curta(vence, semana.inicio)})"
                for maquina, vence in zip(maquinas, vencimentos)]
    quais = f.juntar(com_data if n <= 4 else [*com_data[:3], f"mais {n - 3}"])
    conferir = sum(item["recomendado"].endswith(JA_FOI_FEITA) for item in itens)
    novas = sum(map(sem_os, linhas))
    sem_abrir = f" {f.quantas(novas, 'ainda não tem', 'ainda não têm')} OS aberta." if novas else ""
    sem_abrir += f" {f.quantas(conferir, 'pode já ter sido feita', 'podem já ter sido feitas')}." if conferir else ""
    novas -= min(conferir, novas)       # essas não são para abrir ainda
    abrir = f"abrir {'a OS' if novas == 1 else 'as OS'} que {'falta' if novas == 1 else 'faltam'}" if novas else ""
    if assunto == inspecoes.JA_VENCIDA:
        com_conserto = sum(bool(consertos_em_aberto(semana, tag)) for tag in {linha["tag"] for linha in linhas})
        atencao = f" Atenção: {f.quantas(com_conserto, 'máquina tem', 'máquinas têm')} conserto em aberto." if com_conserto else ""
        return (f"{n} inspeções legais (NRs) já venceram: {quais}.{sem_abrir}{atencao}",
                "Não usar até inspecionar" + (" ou confirmar que já foi feita" if conferir else "") + (f" e {abrir}" if novas else ""),
                "Não usar e combinar outras datas")
    if conferir == n:
        return (f"{n} inspeções legais (NRs) {'vão passar do prazo' if assunto == inspecoes.FORA_DO_PRAZO else 'vencem logo'}: "
                f"{quais}.{sem_abrir}", f"Conferir se as {n} já foram feitas", "Combinar outras datas, antes do vencimento")
    if assunto == inspecoes.FORA_DO_PRAZO:
        com_vaga = sum("ntecipar para" in item["recomendado"] for item in itens)
        todas = com_vaga == n
        vagas = "Todas têm vaga antes." if todas else f"{com_vaga or 'Nenhuma'} {'têm' if com_vaga > 1 else 'tem'} vaga antes."
        so_reforco = all(REFORCO.lower() in item["recomendado"].lower() for item in itens)
        recomendado = (f"Antecipar as {n}" if todas else "Antecipar as que têm vaga" if com_vaga
                       else REFORCO if so_reforco else "Arrumar vaga antes do vencimento")
        return (f"{n} inspeções legais (NRs) vão passar do prazo: {quais}. {vagas}{sem_abrir}",
                recomendado + (f" e {abrir}" if novas else "") + (f" / Conferir se já foi feita ({conferir})" if conferir else ""),
                "Manter as datas")
    if assunto == inspecoes.SEM_VENCIMENTO:
        return (f"Não se sabe quando vencem {n} inspeções legais (NRs): {quais}. Falta a data da última.{sem_abrir}",
                "Conferir os últimos laudos", "Tratar como vencidas e não usar")
    so_da_semana = max(vencimentos) < semana.inicio + DIAS_DA_SEMANA * UM_DIA
    return (f"{n} inspeções legais (NRs) {'vencem nesta semana' if so_da_semana else 'vencem logo'} e ainda não têm OS aberta: {quais}.",
            resumir_acoes([item["recomendado"] for item in itens]) if len({i["recomendado"] for i in itens}) > 1
            else f"Abrir as {n} OS e {REFORCO.lower()}" if REFORCO.lower() in itens[0]["recomendado"] else f"Abrir as {n} OS no sistema",
            "Combinar outras datas, antes do vencimento" if nao_pode_esperar(semana, min(vencimentos)) else DEIXAR[1])


# ---------------------------------------------------------------------------
# Os outros assuntos
# ---------------------------------------------------------------------------

def resumir_acoes(acoes):
    """['Dividir', 'Dividir', 'Estimar'] -> 'Dividir (2) / Estimar (1)'."""
    contagem = pd.Series(acoes, dtype=object).value_counts()
    return contagem.index[0] if len(contagem) == 1 else " / ".join(f"{acao} ({n})" for acao, n in contagem.items())


def textos_do_item(semana, linha):
    """(frase da aba Decidir, se for de uma OS só; frase da Uma a uma; recomendado; ou então) de uma linha."""
    assunto = linha["assunto"]
    if assunto == inspecoes.ABRIR_OS and linha.get("segue"):      # o vencimento e o dia já estão na decisão dela
        return None, "Inspeção legal (NRs). Ainda não tem OS aberta", "", ""
    if assunto in DAS_INSPECOES:
        return conferir_a_inspecao(semana, linha, DAS_INSPECOES[assunto](semana, linha))
    recomendado, ou_entao = ASSUNTOS[assunto].item
    if assunto in SEGUEM_A_SITUACAO and assunto != PROXIMA_SEMANA:
        tem_prazo = bool(linha.get("legal")) and nao_pode_esperar(semana, semana.vencimento_legal(linha["id_plano"]))
        recomendado = pela_situacao(linha["detalhe"], recomendado, tem_prazo)
    escrever = {prog.AGUARDANDO_PECA: situacao_sem_peca, DUPLA_TURNOS: situacao_da_dupla, DATA_AJUSTADA: situacao_da_data,
                ABRIR_PREVENTIVA: situacao_da_preventiva, PROXIMA_SEMANA: situacao_de_fora, URGENTE: situacao_de_fora}
    texto = escrever[assunto](semana, linha) if assunto in escrever else linha["detalhe"]
    if assunto == ABRIR_PREVENTIVA and manda_conferir(semana, linha["id_plano"]):
        recomendado = "Conferir antes se já foi feita"
    texto = f.maiuscula(com_nomes(semana, texto))
    if assunto == DATA_AJUSTADA and not linha.get("segue"):      # quais são as que a decisão conta
        texto += passa_do_vencimento(semana, str(linha["numero_os"]))
    if linha.get("parada"):
        texto += f". {MAQUINA_PARADA}"
    if linha.get("legal") and "(NRs)" not in texto:       # aqui ela não é a preventiva comum que pode esperar
        vence = semana.vencimento_legal(linha["id_plano"])
        texto += ". Inspeção legal (NRs)" + ("" if pd.isna(vence) else f", venc{'eu' if vence < semana.hoje else 'e'} em {f.data_curta(vence, semana.inicio)}")
        if ou_entao == DEIXAR[0] and nao_pode_esperar(semana, vence):
            ou_entao = ANTES_DO_VENCIMENTO
    return None, texto, recomendado, ou_entao


def com_nomes(semana, texto):
    """Troca o código do técnico pelo nome no texto que fala de um só ('sem espaço na agenda de T07')."""
    for codigo, nome in semana.nomes.items():
        texto = re.sub(rf"(agenda de |: ){re.escape(str(codigo))}(?= nesse dia|, que ficou)", lambda a, nome=nome: a[1] + nome, texto)
    return texto


def situacao_sem_peca(semana, linha):
    dias = linha["idade_dias"]
    if dias >= 1:
        aberto = f"Aberto há {f.quantas(int(dias), 'dia', 'dias')}"
    else:
        achado = re.search(r"aberta em (\d\d/\d\d)", linha["detalhe"])
        aberto = f"Aberto em {achado[1]}" if achado else "Aberto sem data"
    legal = re.search(r"inspeção legal \(NRs\) do plano \S+, [^,:]+", linha["detalhe"])
    return (aberto + ", esperando peça" + (f". {MAQUINA_PARADA}" if "equipamento parado" in linha["detalhe"] else "")
            + (f". {f.maiuscula(legal[0])}" if legal else ""))


def situacao_da_dupla(semana, linha):
    """'Juliana é do 1º turno e Rafael, do 2º. Começa segunda 14/12'."""
    pares = re.findall(r"(?:^| e )(.+?) no (?:(\S+)º turno|turno (.+?))(?= e |:|$)", linha["detalhe"])
    comeca = semana.comeca.get(str(linha["numero_os"]))
    if not pares or comeca is None:
        return linha["detalhe"]
    nomes = {str(codigo): nome for codigo, nome in semana.primeiros.items()}
    quem = [(nomes.get(codigo, codigo), f"{numero}º" if numero else texto) for codigo, numero, texto in pares]
    if len(quem) == 2 and all(turno.endswith("º") for _, turno in quem):
        frase = f"{quem[0][0]} é do {quem[0][1]} turno e {quem[1][0]}, do {quem[1][1]}"
    else:
        frase = f.juntar(f"{nome} é do turno {turno}" for nome, turno in quem)
    return f"{frase}. Começa {f.dia_longo(comeca)}"


def por_que_mudou(linha):
    """O motivo da data ajustada, na conversa."""
    detalhe = linha["detalhe"]
    if "dia já cheio" in detalhe:
        return "o dia já estava cheio"
    if achado := re.search(r"só (\d+) técnico", detalhe):
        return f"só {f.quantas(int(achado[1]), 'técnico trabalha', 'técnicos trabalham')} nesse dia"
    if "feriado" in detalhe:
        return "é feriado"
    if "turnos diferentes" in detalhe:
        return "os técnicos desse dia são de turnos diferentes"
    if "para a OS inteira" in detalhe:
        return "quem tem horas livres nesse dia não dá conta do serviço inteiro"
    if "de folga" in detalhe or "sem equipe" in detalhe or "cai no domingo" in detalhe:
        return f"a {linha['especialidade']} folga nesse dia"
    return None


def situacao_da_data(semana, linha):
    """'Era 15/12, mas o dia já estava cheio. Ficou para quarta 16/12'. Detalhe desconhecido aparece inteiro."""
    detalhe, comeca = linha["detalhe"], semana.comeca.get(str(linha["numero_os"]))
    era = re.search(r"prometid[ao] (?:para )?\(?(\d\d/\d\d(?:/\d{4})?)", detalhe)
    if era is None or comeca is None:
        return detalhe
    ficou = f"Ficou para {f.dia_longo(comeca)}"
    if "já passou" in detalhe:
        return f"Era {era[1]}, a data passou. {ficou}"
    motivo = por_que_mudou(linha)
    return f"Era {era[1]}, mas {motivo}. {ficou}" if motivo else detalhe


def preventiva_do_plano(semana, id_plano):
    """A linha da preventiva em preventivas.lista_da_semana, ou None."""
    linhas = semana.preventivas[semana.preventivas["id_plano"] == id_plano]
    return None if linhas.empty else linhas.iloc[0]


def manda_conferir(semana, id_plano):
    """A preventiva pode já ter sido feita? É a mesma marca da aba Preventivas e do arquivo de OS a abrir."""
    linha = preventiva_do_plano(semana, id_plano)
    return linha is not None and linha["observacao"].startswith(preventivas.CONFERIR)


def por_que_conferir(semana, id_plano):
    """'a OS 900, deste plano, foi concluída como Corretiva', 'pode já ter sido feita' ou '' (nada a conferir)."""
    if not manda_conferir(semana, id_plano):
        return ""
    observacao = preventiva_do_plano(semana, id_plano)["observacao"]
    return "pode já ter sido feita" if observacao == preventivas.ATRASADA else observacao.removeprefix(f"{preventivas.CONFERIR}: ")


def situacao_da_preventiva(semana, linha):
    legal = "Inspeção legal (NRs). " if "inspeção legal (NRs)" in linha["detalhe"] else ""
    preventiva = preventiva_do_plano(semana, linha["id_plano"])
    if preventiva is None or pd.isna(preventiva["vencimento"]):
        return f"{legal}Sem data da última execução e ainda não tem OS"
    vence = preventiva["vencimento"]
    verbo = "Venceu" if vence < semana.inicio else "Vence"
    motivo = por_que_conferir(semana, linha["id_plano"])
    return f"{legal}{verbo} em {f.data_curta(vence, semana.inicio)} e ainda não tem OS{f', mas {motivo}' if motivo else ''}"


def situacao_de_fora(semana, linha):
    """Por que o serviço não coube."""
    detalhe, especialidade, horas = linha["detalhe"], linha["especialidade"], linha["horas_estimadas"]
    if detalhe == prog.SEM_DUPLA_NO_TURNO:
        pessoas = int(linha["executantes"])
        return (f"Precisa de {pessoas} técnicos do mesmo turno, e não há "
                f"{'dupla' if pessoas == 2 else 'equipe'} livre")
    if detalhe == prog.SEM_HORAS:
        da_especialidade = set(semana.tecnicos.loc[semana.tecnicos["especialidade"] == especialidade, "id_tecnico"])
        sobra = sum(livre for (tecnico, _), livre in semana.livres.items() if tecnico in da_especialidade)
        if sobra < horas:
            return f"Precisa de {f.numero(horas)} h, e a {especialidade} só tem {f.numero(max(sobra, 0))} h livres"
        return f"Precisa de {f.numero(horas)} h, e ninguém da {especialidade} tem tudo isso livre"
    return detalhe


def textos_da_decisao(semana, assunto, itens):
    """(o que está acontecendo, recomendado, ou então) de uma decisão sobre OS.

    Só conta quem se decide nela; as inspeções legais (NRs) com decisão própria são lembradas no fim da frase.
    """
    tabela = semana.decisoes[semana.decisoes["assunto"] == assunto]
    seguem, tabela = int((tabela["segue"] != "").sum()), tabela[tabela["segue"] == ""]
    frase, recomendado, ou_entao = textos_dos_que_decidem(semana, assunto, tabela, que_decidem(itens))
    if assunto not in DAS_INSPECOES:
        frase += lembrar_das_legais(semana, tabela[tabela["legal"]], ou_entao == DEIXAR[1])
        if seguem:
            frase += (" Outra inspeção legal (NRs) já se decide acima." if seguem == 1
                      else f" Outras {seguem} inspeções legais (NRs) já se decidem acima.")
    return frase, recomendado, ou_entao


def lembrar_das_legais(semana, tabela, pode_deixar):
    """' 1 é inspeção legal (NRs) e vence em 22/12.', quando há uma entre os serviços comuns. pode_deixar: a outra saída é adiar?"""
    if tabela.empty:
        return ""
    n, vencimentos = len(tabela), tabela["id_plano"].map(semana.legais_por_plano)
    frase = f" {n} {'é inspeção legal' if n == 1 else 'são inspeções legais'} (NRs)"
    if vencimentos.notna().any():
        primeira = vencimentos.min()
        frase += f"{' e vence' if n == 1 else '; a primeira vence'} em {f.data_curta(primeira, semana.inicio)}"
        if pode_deixar and nao_pode_esperar(semana, primeira):
            frase += ": não adiar"
    return frase + "."


def aviso_das_paradas(tabela, assunto):
    """' 1 com a máquina parada.': prioridade baixa não quer dizer que pode esperar. Sem nenhuma, nenhum é urgente."""
    paradas = int(tabela["parada"].sum())
    if paradas:
        return f" {MAQUINA_PARADA}." if len(tabela) == 1 else f" {MAQUINA_PARADA} em {paradas} deles."
    if assunto != PROXIMA_SEMANA:
        return ""
    return " Não é urgente." if len(tabela) == 1 else " Nenhum é urgente."


def textos_dos_que_decidem(semana, assunto, tabela, itens):
    linhas = tabela.to_dict("records")
    if assunto in DAS_INSPECOES:
        if len(linhas) == 1:
            return itens[0]["da_decisao"], itens[0]["recomendado"], itens[0]["ou_entao"]
        return decisao_das_inspecoes(semana, assunto, linhas, itens)
    proprias = {prog.AGUARDANDO_PECA: decisao_sem_peca, ABRIR_PREVENTIVA: decisao_das_preventivas,
                DUPLA_TURNOS: decisao_das_duplas, DATA_AJUSTADA: decisao_das_datas}
    if assunto in proprias:
        return proprias[assunto](semana, tabela)
    textos, n = ASSUNTOS[assunto], len(linhas)
    exemplo = f"{itens[0]['servico'][:1].lower()}{itens[0]['servico'][1:]}, " + f.com_artigo(
        f.no_meio_da_frase(itens[0]["maquina"]), "n")
    frase = textos.um.format(exemplo=exemplo) if n == 1 else textos.varios.format(n=n)
    if assunto in DE_FORA:
        frase += aviso_das_paradas(tabela, assunto)
    recomendado, ou_entao = textos.na_decidir if textos.na_decidir and n > 1 else textos.item
    if assunto in SEGUEM_A_SITUACAO and assunto != PROXIMA_SEMANA:
        recomendado = resumir_acoes([item["recomendado"] for item in itens])
    return frase, recomendado, DEIXAR[1] if ou_entao == DEIXAR[0] else ou_entao


def decisao_sem_peca(semana, tabela):
    n, horas = len(tabela), tabela["horas_estimadas"].sum()
    antiga = tabela.loc[tabela["idade_dias"].idxmax()] if tabela["idade_dias"].notna().any() else tabela.iloc[0]
    onde = f.com_artigo(f.no_meio_da_frase(semana.maquina(antiga["tag"])), "n")
    aberto = f"foi aberto há {f.quantas(int(antiga['idade_dias']), 'dia', 'dias')}" if antiga["idade_dias"] >= 1 else "é desta semana"
    parados = int(tabela["detalhe"].str.contains("equipamento parado").sum())
    sem_horas = int((~(tabela["horas_estimadas"] > 0)).sum())
    extra = (f" {parados} com a máquina parada." if parados else "") + (f" {sem_horas} sem horas previstas." if sem_horas else "")
    if n == 1:
        frase = f"1 serviço parado por falta de peça ({f.numero(horas)} h), {onde}: {aberto}.{extra}"
    else:
        frase = f"{n} serviços parados por falta de peça ({f.numero(horas)} h). O mais antigo, {onde}, {aberto}.{extra}"
    return frase, "Cobrar a compra da peça" if n == 1 else f"Cobrar a compra das {n} peças", "Rever se ainda precisa"


def decisao_das_preventivas(semana, tabela):
    n = len(tabela)
    linhas = [preventiva_do_plano(semana, codigo) for codigo in tabela["id_plano"]]
    situacoes = pd.Series(["Sem execução registrada" if linha is None else linha["situacao"] for linha in linhas]).value_counts()
    maquinas = [f.no_meio_da_frase(nome) for nome in dict.fromkeys(map(semana.maquina, tabela["tag"]))]
    de_quem = f" {f.com_artigo(maquinas[0], 'd')}" if len(maquinas) == 1 else ""
    nomes = f" ({f.juntar(maquinas)})" if 1 < len(maquinas) <= 3 else ""
    if set(situacoes.index) == {"Vencendo"}:
        frase = (f"{f.quantas(n, 'preventiva', 'preventivas')}{de_quem}{nomes} {'vence' if n == 1 else 'vencem'} nesta semana "
                 f"e ainda não {'tem' if n == 1 else 'têm'} OS.")
    else:
        partes = [f"{situacoes[situacao]} {texto}" for situacao, texto in [
            ("Vencendo", "para vencer nesta semana"), ("Atrasada", "já vencidas" if situacoes.get("Atrasada", 0) > 1 else "já vencida"),
            ("Sem execução registrada", "sem data da última execução")] if situacao in situacoes]
        frase = f"{f.quantas(n, 'preventiva', 'preventivas')}{de_quem}{nomes} ainda sem OS: {f.juntar(partes)}."
    conferir = sum(manda_conferir(semana, codigo) for codigo in tabela["id_plano"])
    if conferir:       # a exportação é curta: a última execução pode só ter ficado de fora
        sem_data = int(situacoes.get("Sem execução registrada", 0))
        quais = "As sem data podem" if conferir == sem_data > 1 else f"{conferir} podem" if conferir > 1 else (
            "Ela pode" if n == 1 else "A sem data pode" if sem_data == 1 else "1 pode")
        frase += f" {quais} já ter sido {'feitas' if conferir > 1 else 'feita'}."
        todas = "Conferir se já foi feita" if n == 1 else f"Conferir se as {n} já foram feitas"
        return frase, todas if conferir == n else f"Abrir {n - conferir} OS e conferir {conferir}", DEIXAR[1]
    return frase, "Abrir a OS no sistema" if n == 1 else f"Abrir as {n} OS no sistema", DEIXAR[1]


def decisao_das_duplas(semana, tabela):
    n = len(tabela)
    equipes = {tuple(semana.quem.get(str(numero), ())) for numero in tabela["numero_os"]}
    precisa = f.quantas(n, "serviço precisa", "serviços precisam")
    if len(equipes) == 1 and len(next(iter(equipes))) == 2:
        dia = semana.comeca[str(tabela["numero_os"].iloc[0])]
        nomes = f.juntar(f"{semana.nomes[t]} ({f.nome_do_turno(semana.turno_no_dia(t, dia))})" for t in next(iter(equipes)))
        return f"{precisa} de {nomes} juntos.", "Combinar horário com os dois", DEIXAR[1]
    return f"{precisa} de técnicos de turnos diferentes juntos.", "Combinar horário com as duplas", DEIXAR[1]


def dias_depois_do_vencimento(semana, numeros):
    """({nº da OS: dias}, [nº da OS]): preventivas que terminam depois de vencer e as que já estavam vencidas."""
    com_os = semana.preventivas[semana.preventivas["os_aberta"].notna() & semana.preventivas["vencimento"].notna()]
    vence = dict(zip(com_os["os_aberta"].map(numero_da_os), com_os["vencimento"].dt.normalize()))
    atrasam = {n: (semana.termina[n] - vence[n]).days for n in numeros if n in vence and n in semana.termina
               and semana.termina[n] > vence[n]}
    vencidas = [n for n in atrasam if vence[n] < semana.inicio]
    return {n: dias for n, dias in atrasam.items() if n not in vencidas}, vencidas


def passa_do_vencimento(semana, numero):
    """'. Passa 1 dia do vencimento', '. Já estava vencida' ou ''."""
    atrasam, vencidas = dias_depois_do_vencimento(semana, [numero])
    if vencidas:
        return ". Já estava vencida"
    return f". Passa {f.quantas(atrasam[numero], 'dia', 'dias')} do vencimento" if atrasam else ""


def numero_da_os(valor):
    """15410.0 -> '15410': a coluna com vazios vira número com casas decimais."""
    return str(int(valor)) if isinstance(valor, float) and valor.is_integer() else str(valor)


def decisao_das_datas(semana, tabela):
    n = len(tabela)
    passou = int(tabela["detalhe"].str.contains("já passou").sum())
    motivos = []
    for trecho, nome in [("folga|sem equipe|só \\d+ técnico|domingo", "folga"), ("feriado", "feriado"),
                         ("turnos diferentes", "turnos diferentes"), ("cheio|para a OS inteira", "dia cheio")]:
        if tabela.loc[~tabela["detalhe"].str.contains("já passou"), "detalhe"].str.contains(trecho).any():
            motivos.append(nome)
    por_que = ([f"{passou} por data já passada"] if passou else []) + (
        [f"{n - passou} por {' ou '.join(motivos) or 'falta de espaço'}"] if n > passou else [])
    frase = f"{f.quantas(n, 'serviço mudou', 'serviços mudaram')} de data: {f.juntar(por_que)}. " + (
        "Continua nesta semana." if n == 1 else "Todos ficam nesta semana.")

    atrasam, vencidas = dias_depois_do_vencimento(semana, tabela["numero_os"].astype(str))
    if atrasam:
        menor, maior = min(atrasam.values()), max(atrasam.values())
        dias = f.quantas(maior, "dia", "dias") if menor == maior else f"de {menor} a {maior} dias"
        frase += f" {f.quantas(len(atrasam), 'preventiva passa', 'preventivas passam')} {dias} do vencimento"
        frase += f", e {f.quantas(len(vencidas), 'já estava vencida', 'já estavam vencidas')}." if vencidas else "."
    elif vencidas:
        frase += f" {f.quantas(len(vencidas), 'preventiva já estava vencida', 'preventivas já estavam vencidas')}."
    return (frase, "Aceitar a nova data" if n == 1 else "Aceitar as novas datas",
            "Combinar outra data" if n == 1 else "Combinar outras datas")


def textos_dos_outros(semana, linha):
    """Decisões que não são sobre uma OS da programação: exportação, defeitos repetidos e dados a corrigir."""
    assunto, n = linha["assunto"], int(linha["quantidade"])
    if assunto == FALHA_REPETIDA:
        return textos_dos_defeitos(semana, n)
    if assunto == CORRIGIR_DADOS:
        if n == 1:
            return "1 informação errada no sistema atrapalha os números da semana.", "Pedir a correção", "Deixar para depois"
        return (f"{n} informações erradas no sistema atrapalham os números da semana.", f"Pedir a correção das {n}",
                "Deixar para depois")
    texto = f.maiuscula(linha["onde_ver"]).rstrip(".") + "."
    if assunto == SEM_PROVA:
        return texto, "Usar esta programação", "Rodar de novo com mais tempo"
    return texto, assunto, SEGUIR


def textos_dos_defeitos(semana, n):
    """A decisão dos defeitos repetidos. A peça recém-trocada, com o defeito ainda sem voltar, não se ataca: espera-se."""
    pior, a_vista = semana.repetidos.iloc[0], semana.repetidos.head(cfg.PRIMEIROS_DA_LISTA)
    qual = f"{f.com_artigo(pior['componente'])} {f.com_artigo(f.no_meio_da_frase(semana.maquina(pior['tag'])), 'd')}"
    vezes = f"{cfg.MINIMO_REPETICOES} vezes ou mais em {cfg.JANELA_REPETICAO_DIAS} dias"
    esperam = int(a_vista["trocada_em"].notna().sum())
    if n == 1:
        frase = f"1 peça deu defeito {vezes}: {qual}, com {pior['corretivas']} defeitos."
        if esperam:
            return f"{frase} {por_que(pior)}", ESPERAR, PROCURAR_A_CAUSA
        return frase, "Atacar este defeito", ESPERAR
    frase = f"{n} peças deram defeito {vezes}. A pior é {qual}: {pior['corretivas']} defeitos."
    if not esperam:
        primeiros = f"Atacar as {cfg.PRIMEIROS_DA_LISTA} piores primeiro" if n > cfg.PRIMEIROS_DA_LISTA else f"Atacar as {n}"
        return frase, primeiros, "Atacar só a pior"
    resto, grupo = len(a_vista) - esperam, f"das {len(a_vista)} piores" if n > len(a_vista) else f"das {n}"
    quantas = f"Em {esperam} {grupo}" if resto else "Nessas" if n == len(a_vista) else f"Nas {len(a_vista)} piores"
    frase += f" {quantas}, a peça já foi trocada e o defeito não voltou."
    if not resto:
        return frase, ESPERAR, "Procurar a causa dos defeitos"
    return frase, "Atacar a outra" if resto == 1 else f"Atacar as outras {resto}", ESPERAR


def defeitos_repetidos(mais_quebra):
    """Os defeitos que se repetem na mesma peça, do que pesa mais para o que pesa menos.

    Primeiro os que pararam a máquina; depois, mais corretivas e mais horas paradas.
    """
    repetidos = mais_quebra[mais_quebra["repetida"] == "Sim"]
    parou = repetidos["falhas"] > 0
    return repetidos.assign(parou=parou).sort_values(["parou", "corretivas", "tempo_parado_h"], ascending=False,
                                                     kind="stable").reset_index(drop=True)
