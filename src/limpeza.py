"""
Fase 1 do Mini-PCM: limpeza das ordens de serviço.

Lê o CSV bruto, aplica as regras de limpeza e devolve:
  - a tabela tratada (com colunas de marcação dos problemas),
  - as linhas removidas (duplicadas),
  - o log de limpeza (regra, ação, linhas afetadas, exemplos).

Regra de ouro: nada em dados/brutos/ é alterado. Outliers são MARCADOS, nunca excluídos.
"""

import argparse
import re
import unicodedata

import pandas as pd

from src import ressalvas
from src.configuracao import (COLUNAS_DA_EMPRESA, LIMITE_HORAS, PESO_CRITICIDADE, PESO_PRIORIDADE,
                              VALORES_DA_EMPRESA)

COLUNAS_DATA = ["data_abertura", "data_programada", "data_inicio", "data_fim"]

# Padrão do Excel em português. A codificação é testada: UTF-8 e, se falhar, ANSI
FORMATO_LEITURA = {"sep": ";", "decimal": ","}
CODIFICACOES = ["utf-8-sig", "cp1252"]

# Formato de gravação igual ao dos dados brutos (abre direto no Excel em português)
FORMATO_CSV = {"sep": ";", "decimal": ",", "encoding": "utf-8-sig", "index": False,
               "date_format": "%Y-%m-%d %H:%M"}

# Datas aceitas, com ou sem hora. O formato é sempre declarado: se o pandas
# adivinhasse, 03/04 poderia virar 4 de março.
DATA_VALIDA = r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{4})( \d{1,2}:\d{2}(:\d{2})?)?"
FORMATOS_DATA = [dia + hora for dia in ("%Y-%m-%d", "%d/%m/%Y") for hora in (" %H:%M", " %H:%M:%S", "")]

# Colunas sem as quais a rotina não funciona, por arquivo
COLUNAS_OBRIGATORIAS = {
    "equipamentos": ["tag", "descricao", "tipo", "criticidade"],
    "tecnicos": ["id_tecnico", "nome", "especialidade", "horas_semana"],
    "plano_preventiva": ["id_plano", "tag", "tarefa", "especialidade", "periodicidade_dias", "horas_estimadas"],
    "ordens_servico": ["numero_os", "tag", "tipo", "id_plano", "prioridade", "especialidade", "descricao",
                       *COLUNAS_DATA, "horas_estimadas", "horas_reais", "status", "parada_equipamento",
                       "tempo_parado_h"],
}

# Palavras que, sozinhas, não dizem nada (já sem acento e em minúsculas).
# Descrição feita SÓ dessas palavras é inútil: "feito", "executado ok", "serviço realizado".
PALAVRAS_GENERICAS = {"feito", "feita", "ok", "manutencao", "realizado", "realizada", "servico",
                      "executado", "executada", "concluido", "concluida", "na", "nd"}

# Colunas numéricas: se vierem como texto (ex.: "8.5" num arquivo com vírgula decimal), são convertidas
COLUNAS_NUMERICAS = ["horas_estimadas", "horas_reais", "tempo_parado_h", "custo_material", "executantes"]

# Grafias aceitas de cada valor (já sem acento e em minúsculas) -> como o projeto escreve.
# Status ou tipo fora destas listas param a rotina: contariam errado sem ninguém perceber.
STATUS = {"aberta": "Aberta", "programada": "Programada", "em execucao": "Em execução",
          "aguardando peca": "Aguardando peça", "concluida": "Concluída", "cancelada": "Cancelada"}
TIPOS = {"preventiva": "Preventiva", "corretiva": "Corretiva", "preditiva": "Preditiva", "melhoria": "Melhoria"}
PARADA = {"s": "S", "sim": "S", "n": "N", "nao": "N"}
NOMES_INSPECAO_LEGAL = {"inspecao legal", "inspecao legal nr", "inspecao legal nrs"}   # coluna dos planos
ESPECIALIDADES = {"mecanica": "mecânica", "eletrica": "elétrica", "instrumentacao": "instrumentação",
                  "lubrificacao": "lubrificação"}

# TAG: letras, um separador qualquer (ou nenhum) e números, com uma letra opcional no fim.
# Separadores aceitos: hífen, travessão, espaço, sublinhado e ponto. 'b.101' -> 'B-101'
PADRAO_TAG = r"^([A-Z]+)\s*[-–—_.\s]?\s*(\d+[A-Z]?)$"

# Colunas de marcação criadas pela limpeza: (coluna, nome do problema na aba Corrigir dados)
MARCACOES = [
    ("tag_corrigida", "TAG fora do padrão"),
    ("tag_desconhecida", "TAG não existe no cadastro"),
    ("datas_invertidas", "Data de fim antes do início"),
    ("horas_absurdas", "Horas reais absurdas"),
    ("horas_vazias", "OS concluída sem horas reais"),
    ("descricao_inutil", "Descrição sem informação"),
    ("sem_horas_estimadas", "OS em aberto sem horas estimadas"),
    ("numero_os_repetido", "Número de OS repetido"),
    ("parada_sem_duracao", "Parada sem duração registrada"),
    ("sem_data_fim", "OS concluída sem data de fim"),
    *[(coluna, textos[0]) for coluna, textos in ressalvas.RESSALVAS.items()],
]


# Por quantas semanas a OS concluída sem data de fim continua na aba da semana
SEMANAS_SEM_DATA_FIM = 12


# ---------------------------------------------------------------------------
# Leitura e diagnóstico
# ---------------------------------------------------------------------------

class ErroDeDados(ValueError):
    """Problema no arquivo de entrada que o programador precisa corrigir."""


def parar(mensagem, problemas):
    """Para a rotina listando os primeiros problemas."""
    resto = f"\n  ... e mais {len(problemas) - 10}" if len(problemas) > 10 else ""
    raise ErroDeDados(mensagem + "\n  " + "\n  ".join(problemas[:10]) + resto)


def converter_datas(coluna, arquivo):
    """Texto -> data. Para com coluna, linha e valor se alguma data não encaixar."""
    texto = coluna.astype("string").str.strip().replace("", pd.NA)
    validas = texto.where(texto.str.fullmatch(DATA_VALIDA, na=False))
    datas = pd.to_datetime(validas, format=FORMATOS_DATA[0], errors="coerce")
    for formato in FORMATOS_DATA[1:]:
        datas = datas.fillna(pd.to_datetime(validas, format=formato, errors="coerce"))
    ruins = texto.notna() & datas.isna()
    if ruins.any():
        # linha do arquivo = posição + 2 (a linha 1 é o cabeçalho)
        parar(f"{arquivo}: data que não consigo ler (use AAAA-MM-DD ou DD/MM/AAAA).",
              [f"coluna {coluna.name}, linha {i + 2}: '{v}'" for i, v in texto[ruins].items()])
    return datas.astype("datetime64[us]")   # mesmo tipo, seja qual for o formato do arquivo


def ler_data_argumento(texto):
    """Data digitada no comando (--foto, --programar), com a mesma regra dos arquivos.

    pd.Timestamp("07/12/2026") daria 12 de julho; aqui é sempre 7 de dezembro.
    """
    try:
        return converter_datas(pd.Series([texto], name="data"), "comando").iloc[0]
    except ErroDeDados:
        raise argparse.ArgumentTypeError(f"data '{texto}' inválida (use AAAA-MM-DD ou DD/MM/AAAA)")


def converter_numeros(coluna, arquivo):
    """Texto -> número: '8,5', '8.5' e '1.234,5'. Para com coluna, linha e valor se não der para ler.

    '1.234' também para: pode ser 1,234 ou mil duzentos e trinta e quatro.
    """
    if pd.api.types.is_numeric_dtype(coluna):
        return coluna
    texto = coluna.astype("string").str.strip().replace("", pd.NA)
    milhar = texto.str.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", na=False)
    ambiguo = texto.str.fullmatch(r"-?[1-9]\d{0,2}(\.\d{3})+", na=False)
    texto_limpo = texto.mask(milhar, texto.str.replace(".", "", regex=False)).str.replace(",", ".", regex=False)
    numeros = pd.to_numeric(texto_limpo.mask(ambiguo), errors="coerce").astype(float)
    ruins = texto.notna() & numeros.isna()
    if ruins.any():
        parar(f"{arquivo}: número que não consigo ler (use 8,5 ou 1234,5).",
              [f"coluna {coluna.name}, linha {i + 2}: '{v}'" for i, v in texto[ruins].items()])
    return numeros


def valores_da_empresa(coluna, aceitos=None):
    """Conversões de VALORES_DA_EMPRESA para uma coluna, com a grafia normalizada.

    Para se a configuração apontar para um valor que o projeto não usa.
    """
    conversao = {normalizar_texto(de): para for de, para in VALORES_DA_EMPRESA.get(coluna, {}).items()}
    errados = [f"{coluna}: '{para}'" for para in conversao.values() if aceitos and para not in aceitos]
    if errados:
        parar(f"configuracao.py: VALORES_DA_EMPRESA só pode converter para {', '.join(map(str, aceitos))}.", errados)
    return conversao


def padronizar_especialidade(coluna):
    """'Mecânica', 'MECANICA' -> 'mecânica'. Outras especialidades ficam só em minúsculas."""
    grafias = {**ESPECIALIDADES, **valores_da_empresa("especialidade")}
    return coluna.map(lambda v: v if pd.isna(v) else grafias.get(normalizar_texto(v), str(v).strip().lower()))


def ler_csv(caminho, colunas_data=None, obrigatorias=None, renomear=None, se_vazio=None):
    """Lê um CSV (UTF-8 ou ANSI), confere as colunas e converte as datas informadas.

    renomear: {nome da coluna no sistema da empresa: nome no projeto} (COLUNAS_DA_EMPRESA).
    se_vazio: o que fazer se o arquivo estiver vazio (padrão: exportar de novo do sistema).
    """
    arquivo = str(caminho).replace("\\", "/").split("/")[-1]
    renomear = renomear or {}
    # As datas são lidas como texto, com o nome do projeto ou o da empresa
    como_texto = {coluna: str for coluna in colunas_data or []}
    como_texto.update({da_empresa: str for da_empresa, nome in renomear.items() if nome in como_texto})
    for codificacao in CODIFICACOES:
        try:
            tabela = pd.read_csv(caminho, encoding=codificacao, dtype=como_texto, low_memory=False,
                                 **FORMATO_LEITURA)
            break
        except FileNotFoundError:
            parar(f"não achei o arquivo {caminho}.",
                  [f"exporte do sistema em CSV, salve nessa pasta com o nome exato {arquivo} e rode de novo"])
        except pd.errors.EmptyDataError:   # 0 bytes ou só linhas em branco
            parar(f"{arquivo}: o arquivo está vazio, sem nem o cabeçalho.",
                  [se_vazio or f"exporte de novo do sistema em CSV, salve em {caminho} e rode de novo"])
        except UnicodeDecodeError:
            if codificacao == CODIFICACOES[-1]:
                raise ErroDeDados(f"{caminho}: salve o arquivo como CSV em UTF-8 ou ANSI.")
    tabela = tabela.rename(columns=renomear)
    repetidas = list(tabela.columns[tabela.columns.duplicated()])
    if repetidas:
        parar(f"{arquivo}: colunas repetidas depois da conversão (veja COLUNAS_DA_EMPRESA).", repetidas)
    faltando = [c for c in obrigatorias or [] if c not in tabela.columns]
    if faltando:
        parar(f"{arquivo}: faltam colunas obrigatórias (o separador deve ser ';').", faltando)
    for coluna in colunas_data or []:
        tabela[coluna] = converter_datas(tabela[coluna], arquivo)
    return tabela


def padronizar_tag(coluna):
    """'b-101 ', 'B101', 'B 101' -> 'B-101'. Vale para as OS, o cadastro e os planos."""
    limpa = coluna.astype("string").str.strip().str.upper()
    return limpa.str.replace(PADRAO_TAG, r"\1-\2", regex=True).astype(object).where(coluna.notna(), None)


def chave_do_plano(codigo):
    """Código do plano sem o que muda de um arquivo para outro: 'pp 001' e 'PP-001' -> 'PP001'.

    Código só com números vira 13.0 quando a coluna tem vazios: aqui volta a ser '13'.
    """
    if isinstance(codigo, float) and codigo.is_integer():
        codigo = int(codigo)
    return re.sub(r"[\W_]", "", str(codigo).upper())


def validar_cadastro(equipamentos):
    """Padroniza a TAG e a criticidade ('a' -> 'A'). Para se houver valor desconhecido ou TAG vazia ou repetida."""
    if equipamentos.empty:
        parar("equipamentos.csv: o arquivo não tem nenhum equipamento.", ["confira a exportação"])
    equipamentos = equipamentos.copy()
    equipamentos["tag"] = padronizar_tag(equipamentos["tag"])
    equipamentos["criticidade"] = equipamentos["criticidade"].str.strip().str.upper()
    repetidas = equipamentos.loc[equipamentos["tag"].duplicated(), "tag"]
    vazias = equipamentos["tag"].isna() | (equipamentos["tag"] == "")
    problemas = [f"TAG repetida: {tag}" for tag in repetidas if tag]
    problemas += [f"linha {i + 2}: TAG vazia" for i in equipamentos.index[vazias]]
    ruins = equipamentos["criticidade"].notna() & ~equipamentos["criticidade"].isin(list(PESO_CRITICIDADE))
    problemas += [f"{linha.tag}: criticidade '{linha.criticidade}' (use A, B ou C)"
                  for linha in equipamentos[ruins].itertuples()]
    if problemas:
        parar("equipamentos.csv: corrija o cadastro.", problemas)
    return equipamentos


def validar_os_abertas(tratada):
    """OS que ainda vai ser feita precisa de data de abertura e prioridade de 1 a 4.

    Na concluída, a prioridade pode estar vazia (é marcada), mas não ser desconhecida:
    'Emergência' contaria no cumprimento como uma OS comum.
    """
    tratada = tratada.copy()
    prioridade = pd.to_numeric(tratada["prioridade"], errors="coerce")
    abertas = ~tratada["status"].isin(["Concluída", "Cancelada"])
    problemas = [f"OS {n}: sem data de abertura"
                 for n in tratada.loc[abertas & tratada["data_abertura"].isna(), "numero_os"]]
    fora_da_lista = ~prioridade.isin(list(PESO_PRIORIDADE))
    concluida_ruim = (tratada["status"] == "Concluída") & tratada["prioridade"].notna()
    ruins = tratada[(abertas | concluida_ruim) & fora_da_lista]
    problemas += [f"OS {linha.numero_os}: prioridade '{linha.prioridade}' (use 1 a 4)"
                  for linha in ruins.itertuples()]
    if problemas:
        parar("ordens_servico.csv: corrija estas OS no sistema de origem.", problemas)
    # sem vazios, a coluna fica inteira (senão o relatório mostraria 'P1.0')
    tratada["prioridade"] = prioridade if prioridade.isna().any() else prioridade.astype(int)
    return tratada


def padronizar_inspecao_legal(plano):
    """Coluna 'inspeção legal (NRs)' dos planos -> inspecao_legal com S, N ou vazio.

    Aceita o nome com ou sem '(NRs)', acento e maiúsculas. Sem a coluna, devolve o plano como veio: a
    rotina funciona e avisa. Valor que não é sim nem não para a rotina, para uma inspeção obrigatória
    não perder a prioridade em silêncio.
    """
    nomes = [c for c in plano.columns if normalizar_texto(c).replace("_", " ") in NOMES_INSPECAO_LEGAL]
    if len(nomes) > 1:
        parar("plano_preventiva.csv: mais de uma coluna de inspeção legal (NRs).", nomes)
    if not nomes:
        return plano
    plano = plano.rename(columns={nomes[0]: "inspecao_legal"})
    aceitos = {**PARADA, **valores_da_empresa("inspecao_legal", {"S", "N"})}
    antes = plano["inspecao_legal"].astype(object)
    antes = antes.where(antes.astype("string").str.strip().fillna("") != "", None)
    depois = antes.map(lambda v: aceitos.get(normalizar_texto(v)), na_action="ignore").astype(object)
    ruins = depois.isna() & antes.notna()
    if ruins.any():
        parar("plano_preventiva.csv: use S ou N na coluna 'inspeção legal (NRs)'.",
              [f"plano {codigo}: '{valor}'" for codigo, valor in zip(plano.loc[ruins, "id_plano"], antes[ruins])])
    plano["inspecao_legal"] = depois
    return plano


def ler_dados(pasta):
    """Os quatro arquivos de entrada: (equipamentos, técnicos, plano, OS)."""
    def ler(nome, colunas_data=None):
        return ler_csv(pasta / f"{nome}.csv", colunas_data, COLUNAS_OBRIGATORIAS[nome],
                       COLUNAS_DA_EMPRESA.get(nome))

    tecnicos, plano = ler("tecnicos"), ler("plano_preventiva")
    tecnicos["horas_semana"] = converter_numeros(tecnicos["horas_semana"], "tecnicos.csv")
    for coluna in ["periodicidade_dias", "horas_estimadas"]:
        plano[coluna] = converter_numeros(plano[coluna], "plano_preventiva.csv")
    for tabela in (tecnicos, plano):
        tabela["especialidade"] = padronizar_especialidade(tabela["especialidade"])
    plano["tag"] = padronizar_tag(plano["tag"])
    plano = padronizar_inspecao_legal(plano)
    return validar_cadastro(ler("equipamentos")), tecnicos, plano, ler("ordens_servico", COLUNAS_DATA)


def diagnosticar(tabela):
    """Retrato da tabela antes da limpeza: tipo e vazios de cada coluna."""
    diagnostico = pd.DataFrame({
        "coluna": tabela.columns,
        "tipo": [str(t) for t in tabela.dtypes],
        "vazios": tabela.isna().sum().to_numpy(),
    })
    diagnostico["pct_vazios"] = diagnostico["vazios"] / len(tabela)
    return diagnostico


# ---------------------------------------------------------------------------
# Apoio ao log
# ---------------------------------------------------------------------------

def registrar(log, regra, acao, linhas_afetadas, exemplos=""):
    """Acrescenta uma linha ao log de limpeza."""
    log.append({
        "regra": regra,
        "acao": acao,
        "linhas_afetadas": int(linhas_afetadas),
        "exemplos": exemplos,
    })


def listar_os(tabela, mascara, quantidade=5):
    """Texto com os primeiros números de OS afetados, para o log."""
    numeros = tabela.loc[mascara, "numero_os"].head(quantidade).astype(str)
    return ", ".join(numeros)


def normalizar_texto(texto):
    """Minúsculas, sem acento, sem pontuação e sem espaços repetidos."""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(letra for letra in texto if not unicodedata.combining(letra))
    texto = re.sub(r"[^\w\s]", "", texto.lower())
    return " ".join(texto.split())


# ---------------------------------------------------------------------------
# Regras de limpeza (cada uma recebe a tabela e o log, e devolve a tabela)
# ---------------------------------------------------------------------------

def padronizar_tags(tabela, tags_validas, log):
    """'b-101 ', 'B101', ' B-101' -> 'B-101'. Guarda a TAG original."""
    tabela = tabela.copy()
    tabela["tag_original"] = tabela["tag"]

    # tira espaços, passa para maiúsculas e garante o hífen entre letras e números
    limpa = padronizar_tag(tabela["tag"])

    tabela["tag_corrigida"] = (limpa != tabela["tag"]) & tabela["tag"].notna()
    exemplos = [
        f"'{antes}' -> '{depois}'"
        for antes, depois in zip(tabela.loc[tabela["tag_corrigida"], "tag"].head(4),
                                 limpa[tabela["tag_corrigida"]].head(4))
    ]
    tabela["tag"] = limpa
    registrar(log, "Padronizar TAG (maiúsculas, sem espaços, separador vira hífen)", "corrigida",
              tabela["tag_corrigida"].sum(), "; ".join(exemplos))

    tabela["tag_desconhecida"] = ~tabela["tag"].isin(tags_validas)
    registrar(log, "TAG que não existe no cadastro de equipamentos", "marcada",
              tabela["tag_desconhecida"].sum(), listar_os(tabela, tabela["tag_desconhecida"]))
    return tabela


def corrigir_numeros(tabela, log):
    """Números que vieram como texto: '8.5' (ponto), '8,5' ou '1.234,5' (milhar).

    Acontece quando alguém digita com ponto num arquivo com vírgula decimal: o pandas
    não reconhece e a coluna inteira vira texto.
    """
    tabela = tabela.copy()
    for coluna in COLUNAS_NUMERICAS:
        if coluna not in tabela.columns or pd.api.types.is_numeric_dtype(tabela[coluna]):
            continue
        texto = tabela[coluna].astype("string").str.strip()
        com_ponto = texto.str.contains(".", regex=False, na=False)
        tabela[coluna] = converter_numeros(tabela[coluna], "ordens_servico.csv")
        registrar(log, f"Número com ponto em '{coluna}'", "corrigida",
                  com_ponto.sum(), listar_os(tabela, com_ponto))
    return tabela


def padronizar_valores(tabela, log):
    """'CONCLUIDA' -> 'Concluída', 'Sim' -> 'S', 'Mecânica' -> 'mecânica'.

    Para se status, tipo ou parada tiver um valor desconhecido. Parada vazia vale como
    'não informada' (não conta como falha).
    """
    tabela = tabela.copy()
    problemas = []
    for coluna, aceitos in (("status", STATUS), ("tipo", TIPOS), ("parada_equipamento", PARADA)):
        if coluna not in tabela.columns:
            continue
        aceitos = {**aceitos, **valores_da_empresa(coluna, set(aceitos.values()))}
        antes = tabela[coluna]
        depois = antes.map(lambda v: aceitos.get(normalizar_texto(v)), na_action="ignore")
        ruins = depois.isna() & (antes.notna() | (coluna != "parada_equipamento"))
        problemas += [f"OS {n}: {coluna} '{'' if pd.isna(v) else v}' (use {', '.join(dict.fromkeys(aceitos.values()))})"
                      for n, v in zip(tabela.loc[ruins, "numero_os"], antes[ruins])]
        tabela[coluna] = depois
        registrar_grafia(tabela, coluna, antes, log)
    if problemas:
        parar("ordens_servico.csv: valores que não conheço.", problemas)

    # Prioridade escrita de outro jeito ("Alta" -> 2); o que não está na conversão segue como veio
    prioridades = valores_da_empresa("prioridade", set(PESO_PRIORIDADE))
    if prioridades and "prioridade" in tabela.columns:
        antes = tabela["prioridade"]
        tabela["prioridade"] = antes.map(lambda v: prioridades.get(normalizar_texto(v), v), na_action="ignore")
        registrar_grafia(tabela, "prioridade", antes, log)

    if "especialidade" in tabela.columns:
        antes = tabela["especialidade"]
        tabela["especialidade"] = padronizar_especialidade(antes)
        registrar_grafia(tabela, "especialidade", antes, log)
    return tabela


def registrar_grafia(tabela, coluna, antes, log):
    """Põe no log quantas linhas mudaram de grafia (nada, se nenhuma mudou)."""
    mudou = antes.notna() & (antes != tabela[coluna])
    if mudou.any():
        registrar(log, f"Padronizar a grafia de '{coluna}'", "corrigida", mudou.sum(), listar_os(tabela, mudou))


def padronizar_planos(tabela, planos, log):
    """'pp-001 ' na OS -> 'PP-001', como está no plano. Código que não existe fica como veio."""
    tabela = tabela.copy()
    do_plano = {chave_do_plano(codigo): codigo for codigo in planos}
    antes = tabela["id_plano"].astype(object)
    tabela["id_plano"] = antes.map(lambda v: do_plano.get(chave_do_plano(v), v), na_action="ignore")
    registrar_grafia(tabela, "id_plano", antes, log)
    return tabela


def remover_duplicadas(tabela, log):
    """Remove linhas idênticas (mantém a primeira). Devolve (tabela, removidas)."""
    duplicada = tabela.duplicated(keep="first")
    removidas = tabela[duplicada].copy()
    tabela = tabela[~duplicada].copy()
    registrar(log, "OS duplicada (linha idêntica a outra)", "removida",
              len(removidas), ", ".join(removidas["numero_os"].head(5).astype(str)))

    # Conferência: depois disso, cada número de OS deve aparecer uma vez só
    repetido = tabela["numero_os"].duplicated(keep=False)
    registrar(log, "Número de OS repetido com conteúdo diferente", "marcada",
              repetido.sum(), listar_os(tabela, repetido))
    tabela["numero_os_repetido"] = repetido
    return tabela, removidas


def corrigir_datas_invertidas(tabela, log):
    """data_fim antes de data_inicio: as duas foram digitadas trocadas.

    Fim sem hora (00:00) vale até o fim do dia: início 08/12 às 8h30 e fim '08/12' estão na ordem certa.
    """
    tabela = tabela.copy()
    invertida = ressalvas.fim_do_dia_sem_hora(tabela["data_fim"]) < tabela["data_inicio"]
    # copy=True: se TODAS as linhas estão invertidas, o pandas devolve a própria coluna, e a troca se perderia
    inicio_digitado = tabela.loc[invertida, "data_inicio"].to_numpy(copy=True)
    tabela.loc[invertida, "data_inicio"] = tabela.loc[invertida, "data_fim"].to_numpy()
    tabela.loc[invertida, "data_fim"] = inicio_digitado
    tabela["datas_invertidas"] = invertida
    registrar(log, "Data de fim antes da data de início", "corrigida (datas trocadas de volta)",
              invertida.sum(), listar_os(tabela, invertida))
    return tabela


def marcar_horas_absurdas(tabela, log):
    tabela = tabela.copy()
    # Sem estimativa (vazia ou zero) não há com o que comparar: ver ressalvas.py
    absurda = (tabela["horas_estimadas"] > 0) & (tabela["horas_reais"] > LIMITE_HORAS * tabela["horas_estimadas"])
    tabela["horas_absurdas"] = absurda
    exemplos = [
        f"OS {n}: {r:g} h reais x {e:g} h estimadas"
        for n, r, e in tabela.loc[absurda, ["numero_os", "horas_reais", "horas_estimadas"]].head(3).itertuples(index=False)
    ]
    registrar(log, f"Horas reais acima de {LIMITE_HORAS}x as estimadas", "marcada",
              absurda.sum(), "; ".join(exemplos))
    return tabela


def marcar_horas_vazias(tabela, log):
    tabela = tabela.copy()
    vazia = (tabela["status"] == "Concluída") & ~(tabela["horas_reais"] > 0)   # pega vazio e zero
    tabela["horas_vazias"] = vazia
    registrar(log, "OS concluída sem horas reais", "marcada", vazia.sum(), listar_os(tabela, vazia))
    return tabela


def marcar_sem_horas_estimadas(tabela, log):
    """OS que ainda vai ser feita, mas sem estimativa: não dá para programar."""
    tabela = tabela.copy()
    em_aberto = ~tabela["status"].isin(["Concluída", "Cancelada"])
    sem_horas = em_aberto & ~(tabela["horas_estimadas"] > 0)   # pega vazio e zero
    tabela["sem_horas_estimadas"] = sem_horas
    registrar(log, "OS em aberto sem horas estimadas", "marcada", sem_horas.sum(), listar_os(tabela, sem_horas))
    return tabela


def marcar_paradas_sem_duracao(tabela, log):
    """Falha já concluída sem tempo parado: não dá para saber quanto o equipamento parou.

    Zero vale como vazio: se o equipamento parou (S), o tempo não pode ser zero. É o
    valor que muitos sistemas gravam quando ninguém preenche o campo.
    """
    tabela = tabela.copy()
    sem_duracao = ((tabela["tipo"] == "Corretiva") & (tabela["parada_equipamento"] == "S")
                   & (tabela["status"] == "Concluída") & ~(tabela["tempo_parado_h"] > 0))   # pega vazio e zero
    tabela["parada_sem_duracao"] = sem_duracao
    registrar(log, "Falha concluída sem tempo parado", "marcada", sem_duracao.sum(),
              listar_os(tabela, sem_duracao))
    return tabela


def marcar_sem_data_fim(tabela, log):
    """OS concluída sem data de fim: sai do backlog, mas não se sabe quando foi feita."""
    tabela = tabela.copy()
    sem_fim = (tabela["status"] == "Concluída") & tabela["data_fim"].isna()
    tabela["sem_data_fim"] = sem_fim
    registrar(log, "OS concluída sem data de fim", "marcada", sem_fim.sum(), listar_os(tabela, sem_fim))
    return tabela


def marcar_ressalvas(tabela, log, planos=None, exportacao=None, periodicidade_maxima=None):
    """Campos vazios ou contraditórios que mudariam um indicador em silêncio (src/ressalvas.py)."""
    tabela = tabela.copy()
    for coluna, marcadas in ressalvas.condicoes(tabela, planos, exportacao, periodicidade_maxima).items():
        tabela[coluna] = marcadas
        registrar(log, ressalvas.RESSALVAS[coluna][0], "marcada", marcadas.sum(), listar_os(tabela, marcadas))
    return tabela


def marcar_descricoes_inuteis(tabela, log):
    tabela = tabela.copy()
    normalizada = tabela["descricao"].map(normalizar_texto)
    so_genericas = normalizada.map(lambda texto: set(texto.split()) <= PALAVRAS_GENERICAS)
    inutil = so_genericas | (normalizada.str.len() < 5)
    tabela["descricao_inutil"] = inutil
    exemplos = tabela.loc[inutil, "descricao"].drop_duplicates().head(5)
    registrar(log, "Descrição sem informação ('feito', 'ok'...)", "marcada",
              inutil.sum(), ", ".join(f"'{d}'" for d in exemplos))
    return tabela


# ---------------------------------------------------------------------------
# Fluxo completo
# ---------------------------------------------------------------------------

def limpar_os(tabela, tags_validas, planos=None, exportacao=None, periodicidade_maxima=None):
    """Aplica todas as regras, na ordem. Devolve (tratada, removidas, log).

    planos: códigos do plano de preventiva; sem eles, o código do plano não é conferido.
    exportacao: dia da exportação, para conferir as paradas ainda abertas e as datas impossíveis.
    periodicidade_maxima: maior periodicidade dos planos, em dias, para conferir a data programada.
    """
    log = []
    linhas_entrada = len(tabela)

    tabela = corrigir_numeros(tabela, log)
    tabela = padronizar_valores(tabela, log)
    tabela = padronizar_tags(tabela, tags_validas, log)
    if planos is not None:
        tabela = padronizar_planos(tabela, planos, log)
    tabela, removidas = remover_duplicadas(tabela, log)
    tabela = corrigir_datas_invertidas(tabela, log)
    tabela = marcar_horas_absurdas(tabela, log)
    tabela = marcar_horas_vazias(tabela, log)
    tabela = marcar_descricoes_inuteis(tabela, log)
    tabela = marcar_sem_horas_estimadas(tabela, log)
    tabela = marcar_paradas_sem_duracao(tabela, log)
    tabela = marcar_sem_data_fim(tabela, log)
    tabela = marcar_ressalvas(tabela, log, planos, exportacao, periodicidade_maxima)

    # Conferência de totais: entrada = saída + removidas
    linhas_saida = len(tabela)
    if linhas_entrada != linhas_saida + len(removidas):
        raise ValueError("Total não bate: entrada diferente de saída + removidas")
    registrar(log, "Conferência de totais", "conferida", linhas_saida,
              f"entrada {linhas_entrada} = saída {linhas_saida} + removidas {len(removidas)}")

    return tabela.reset_index(drop=True), removidas, pd.DataFrame(log)


def problemas_para_correcao(tratada, removidas):
    """Lista, OS a OS, o que precisa ser corrigido no sistema de origem."""
    partes = []
    for coluna, problema in MARCACOES:
        linhas = tratada[tratada[coluna]].copy()
        if linhas.empty:   # nada a detalhar (com zero linhas, juntar texto e número dava erro)
            continue
        linhas["problema"] = problema
        linhas["detalhe"] = detalhar(linhas, coluna)
        partes.append(linhas)

    duplicadas = removidas.copy()
    duplicadas["problema"] = "OS duplicada"
    duplicadas["detalhe"] = "linha repetida (removida na limpeza)"
    partes.append(duplicadas)

    colunas = ["numero_os", "tag", "tipo", "status", "data_abertura", "data_fim", "problema", "detalhe"]
    return pd.concat(partes)[colunas].sort_values(["problema", "numero_os"]).reset_index(drop=True)


def problemas_novos(problemas, inicio, fim):
    """Problemas de OS abertas ou concluídas na semana [inicio, fim).

    São os que o programador ainda não viu: os anteriores já apareceram em relatórios passados.
    OS concluída sem data de fim não diz em que semana terminou: aparece enquanto não for
    corrigida, se foi aberta nas últimas SEMANAS_SEM_DATA_FIM semanas.
    """
    abertas = (problemas["data_abertura"] >= inicio) & (problemas["data_abertura"] < fim)
    concluidas = (problemas["data_fim"] >= inicio) & (problemas["data_fim"] < fim)
    if "problema" not in problemas.columns:
        return problemas[abertas | concluidas].reset_index(drop=True)
    limite = fim - pd.Timedelta(weeks=SEMANAS_SEM_DATA_FIM)
    sem_fim = ((problemas["problema"] == dict(MARCACOES)["sem_data_fim"])
               & (problemas["data_abertura"] >= limite) & (problemas["data_abertura"] < fim))
    return problemas[abertas | concluidas | sem_fim].reset_index(drop=True)


def detalhar(linhas, coluna):
    """Texto curto explicando o problema de cada linha."""
    if coluna in ressalvas.RESSALVAS:
        return ressalvas.RESSALVAS[coluna][1]
    if coluna in ("tag_corrigida", "tag_desconhecida"):
        return "digitada como '" + linhas["tag_original"] + "'"
    if coluna == "datas_invertidas":
        return "início e fim estavam trocados (acertado só neste relatório; falta corrigir no sistema)"
    if coluna == "horas_absurdas":
        return (linhas["horas_reais"].map("{:g}".format) + " h reais x "
                + linhas["horas_estimadas"].map("{:g}".format) + " h estimadas")
    if coluna == "horas_vazias":
        return "preencher horas reais"
    if coluna == "sem_horas_estimadas":
        return "preencher horas estimadas"
    if coluna == "parada_sem_duracao":
        return "preencher tempo parado"
    if coluna == "sem_data_fim":
        return "preencher data de fim"
    if coluna == "numero_os_repetido":
        return "mesmo número em OS com conteúdo diferente"
    return "'" + linhas["descricao"] + "'"
