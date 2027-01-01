"""O visual das três planilhas: poucas colunas à vista, semana como data, aviso no topo e uma cor para cada planilha.

Os números vêm dos outros testes; aqui é só o que aparece, onde e como.
"""

import re

import openpyxl
import pandas as pd
import pytest

from src import relatorio
from src import visual as v
from tests.test_dados_ruins import rodar  # noqa: F401 (rodar é fixture)

NOTEBOOK = 1366                # largura da tela, em pixels
# Abas do dia a dia, na ordem em que aparecem. As de consulta ficam com a orelha cinza, no fim; as de apoio, ocultas
DA_FRENTE = {"programacao": ["Decidir", "Quem faz o quê", "Horas da equipe", "Uma a uma"],
             "relatorio": ["Resumo", "Onde agir primeiro", "Preventivas", "Inspeções legais (NRs)", "Corrigir dados"],
             "historico": ["Equipamentos", "Causas e custo"]}
OCULTAS = {"programacao": ["Comparação", "dados_tecnicos"], "relatorio": [], "historico": []}
TEMAS = {"programacao": v.PROGRAMACAO, "relatorio": v.RELATORIO, "historico": v.HISTORICO}


def livros(pasta):
    return {nome: openpyxl.load_workbook(next(pasta.glob(f"saidas/{nome}*.xlsx")), data_only=True) for nome in DA_FRENTE}


def colunas_recolhidas(ws):
    """Posições recolhidas. O Excel guarda colunas iguais em blocos (de min a max)."""
    return {c for dimensao in ws.column_dimensions.values() if dimensao.hidden
            for c in range(dimensao.min, dimensao.max + 1)}


def largura_a_vista(ws, ultima=None):
    """Em pixels, até a coluna 'ultima' (ou a última com algo escrito), mais a numeração das linhas à esquerda."""
    recolhidas = colunas_recolhidas(ws)
    larguras = {c: d.width for d in ws.column_dimensions.values() for c in range(d.min, d.max + 1)}
    return 40 + sum(larguras.get(c, 8.43) * 7 + 5 for c in range(1, (ultima or ws.max_column) + 1) if c not in recolhidas)


def faixas(ws, cor):
    """Textos das faixas de aviso da aba."""
    return [linha[1].value for linha in ws.iter_rows(max_row=12) if linha[1].fill.fgColor.rgb == f"00{cor}" and linha[1].value]


def na_tela(ws):
    """Os textos à vista (as datas de verdade ficam de fora: o Excel mostra no formato dia/mês)."""
    recolhidas = colunas_recolhidas(ws)
    return "\n".join(celula.value for linha in ws.iter_rows() for celula in linha
                     if isinstance(celula.value, str) and celula.column not in recolhidas)


# --- Textos -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("texto, esperado", [
    ("TROCADO MOTOR B-101", "Trocado motor B-101"),
    ("Trocado motor B-101", "Trocado motor B-101"),            # só mexe no que está todo em maiúsculas
    ("INSPEÇÃO ELÉTRICA", "Inspeção elétrica"),
    ("", ""), (None, None), ("123", "123"),
])
def test_descricao_em_letra_normal(texto, esperado):
    assert v.texto_normal(texto) == esperado


@pytest.mark.parametrize("valor, esperado", [
    ("15410", 15410), ("00123", "00123"), ("15410/1", "15410/1"), ("NOVA-1", "NOVA-1"), ("", ""), ("²", "²"),
    ("1234567890123456", "1234567890123456"),                  # o Excel só guarda 15 algarismos
])
def test_numero_da_os_so_vira_numero_quando_nao_muda(valor, esperado):
    assert v.numero_ou_texto(valor) == esperado


@pytest.mark.parametrize("inicio, fim, esperado", [
    ("2026-12-14", "2026-12-20", "14 a 20/12/2026"),
    ("2026-11-30", "2026-12-06", "30/11 a 06/12/2026"),
    ("2026-12-28", "2027-01-03", "28/12/2026 a 03/01/2027"),
])
def test_semana_escrita_como_data(inicio, fim, esperado):
    assert v.periodo(pd.Timestamp(inicio), pd.Timestamp(fim)) == esperado


# --- Tabela -----------------------------------------------------------------------------------------------------------

def test_mudar_uma_celula_nao_muda_as_outras():
    """O estilo é reaproveitado; sem a cópia, uma célula vermelha pintava a coluna inteira."""
    ws = v.nova_aba(v.novo_livro(), "Teste", "Teste")
    v.escrever_tabela(ws, 4, [v.Coluna("Horas", "horas", 10, v.HORAS)], pd.DataFrame({"horas": [1.0, 2.0, 3.0]}))
    v.escrever(ws, 6, 2, 2.0, color=v.VERMELHO)
    ws["B6"].number_format = v.PCT
    assert [ws[f"B{r}"].font.color.rgb for r in (5, 6, 7)] == [f"00{v.PRETO}", f"00{v.VERMELHO}", f"00{v.PRETO}"]
    assert [ws[f"B{r}"].number_format for r in (5, 6, 7)] == [v.HORAS, v.PCT, v.HORAS]


def test_texto_longo_aumenta_a_linha_e_o_curto_nao():
    assert v.altura_do_texto("Inspeção de selo e acoplamento", 52) == v.ALTURA_LINHA
    assert v.altura_do_texto("palavra " * 30, 52) >= 5 * v.ALTURA_LINHA


# --- As três planilhas da base fictícia -------------------------------------------------------------------------------

def test_planilhas_da_base_ficticia(rodar, tmp_path):  # noqa: F811
    rodar()
    abertos = livros(tmp_path)
    for nome, livro in abertos.items():
        frente = [ws.title for ws in livro if ws.sheet_state == "visible"
                  and ws.sheet_properties.tabColor.rgb.endswith(TEMAS[nome].forte)]
        assert frente == livro.sheetnames[:len(frente)] == DA_FRENTE[nome]
        assert [ws.title for ws in livro if ws.sheet_state != "visible"] == OCULTAS[nome]
        assert "Log" not in livro.sheetnames
        for ws in livro:
            if ws.sheet_state != "visible":
                continue
            assert ws["B1"].fill.fgColor.rgb.endswith(TEMAS[nome].forte)          # a cor diz em que planilha se está
            if ws.title in frente:
                # Na Uma a uma, só a OS e a TAG passam da tela: o que se lê e a escolha (coluna G) cabem
                assert largura_a_vista(ws, ultima=7 if ws.title == "Uma a uma" else None) <= NOTEBOOK, ws.title
            # "2026-39" não serve para quem lê; a única exceção é o nome do arquivo de preventivas
            assert not re.search(r"\b20\d\d-\d\d\b", na_tela(ws).replace("preventivas_para_abrir_2026-51.csv", "")), ws.title
            assert ws._charts == [], ws.title       # o John achou os gráficos confusos: nenhum nas três planilhas

    assert texto_do_alerta(abertos) == "Atenção: a inspeção legal (NRs) da empilhadeira elétrica está vencida desde 12/12. " \
                                       "Resolva isso primeiro."
    # A descrição como veio do sistema continua lá, na coluna recolhida
    tratada = pd.read_csv(next(tmp_path.glob("tratados/*tratad*.csv")), sep=";", encoding="utf-8-sig")
    aberto = abertos["relatorio"]["Serviço em aberto"]
    cabecalho = next(linha for linha in aberto.iter_rows() if linha[1].value == "OS" and linha[2].value == "Equipamento")
    titulos = {c.value: c.column for c in cabecalho if c.value}
    assert titulos["Descrição original"] in colunas_recolhidas(aberto)
    originais = {aberto.cell(r, titulos["Descrição original"]).value for r in range(cabecalho[0].row + 1, aberto.max_row + 1)}
    assert len(originais) > 50 and originais <= set(tratada["descricao"])


def texto_do_alerta(abertos):
    """A frase vermelha do alto do Resumo, ou None."""
    celula = abertos["relatorio"]["Resumo"]["B2"]
    return celula.value if celula.font.color.rgb.endswith(v.VERMELHO) else None


def cores_da_decidir(abertos):
    """{texto: cor do fundo} das decisões."""
    return {linha[2].value: linha[2].fill.fgColor.rgb for linha in abertos["programacao"]["Decidir"].iter_rows(min_row=5)
            if linha[2].value}


def test_urgente_e_dado_ruim_aparecem_com_cor(rodar, tmp_path):  # noqa: F811
    """A P2 que não cabe (500 h) fica em vermelho, no alto; a data de 2062, em amarelo."""
    def estragar(os_):
        programadas = os_[os_["status"] == "Programada"].index
        os_.loc[programadas[0], ["prioridade", "horas_estimadas", "data_programada"]] = [2, 500, None]
        os_.loc[programadas[1], "data_programada"] = "2062-06-01 07:00"
        return os_
    rodar(estragar)
    cores = cores_da_decidir(livros(tmp_path))
    urgente = next(texto for texto in cores if "urgente (prioridade 1 ou 2) não coube" in texto)
    data = next(texto for texto in cores if "data programada que não parece certa" in texto)
    assert cores[urgente] == "00FBE9E7" and cores[data] == "00FFF6DD"
    assert list(cores).index(urgente) == 2          # só as duas inspeções legais (NRs) vêm antes


def test_sem_nada_em_aberto_e_sem_inspecao_marcada(rodar, tmp_path):  # noqa: F811
    """Sem backlog, sem inspeção legal (NRs) e sem aviso nenhum: as planilhas saem, e sem alerta vermelho."""
    def desmarcar(plano):
        plano["inspeção legal (NRs)"] = "N"
        return plano
    rodar(lambda os_: os_[os_["status"] == "Concluída"].copy(), mudar_plano=desmarcar)
    abertos = livros(tmp_path)
    assert "00FBE9E7" not in cores_da_decidir(abertos).values()
    assert texto_do_alerta(abertos) is None


def test_tabelas_vazias_nao_dao_erro(rodar, tmp_path, monkeypatch):  # noqa: F811
    """Chama as três planilhas com as tabelas da rotina sem nenhuma linha."""
    chamadas = {}
    for nome in ["gerar_programacao", "gerar_relatorio", "gerar_historico"]:
        original = getattr(relatorio, nome)

        def anotar(*argumentos, _nome=nome, _original=original, **nomeados):
            chamadas[_nome] = (_original, argumentos, nomeados)
            return _original(*argumentos, **nomeados)
        monkeypatch.setattr(relatorio, nome, anotar)
    rodar()

    # Estas têm sempre linhas: os indicadores, a linha de total e o cadastro
    sempre = ["serie", "custo_status", "comparacao", "ficha"]

    def esvaziar(valor, nome=""):
        if isinstance(valor, pd.DataFrame) and nome not in sempre and "Indicador" not in valor.columns \
                and "quantidade" not in valor.columns:
            return valor.iloc[:0]
        if isinstance(valor, tuple):
            return tuple(esvaziar(x) for x in valor)
        if isinstance(valor, dict):
            return {chave: esvaziar(x, chave) for chave, x in valor.items()}
        return valor
    for nome, (original, argumentos, nomeados) in chamadas.items():
        caminho = tmp_path / f"vazio_{nome}.xlsx"
        original(caminho, *esvaziar(tuple(argumentos[1:])), **esvaziar({k: x for k, x in nomeados.items() if k != "caminho"}))
        assert openpyxl.load_workbook(caminho).sheetnames


# --- Verificação do PR 10 (01/01/2027): os 5 erros comuns e a família de cada um ----------------------------------------

def test_erro_2_data_de_outro_ano_aparece_com_o_ano(rodar, tmp_path):  # noqa: F811
    """PP-001 sem execução desde 2025, e uma OS prometida para 17/10/2025 que nunca foi feita."""
    def envelhecer(os_):
        do_plano = (os_["id_plano"] == "PP-001") & (os_["data_abertura"] >= "2025-10-01")
        os_ = os_[~do_plano].copy()
        programada = os_[(os_["status"] == "Programada") & (os_["prioridade"] == 3)].index[0]
        os_.loc[programada, ["data_abertura", "data_programada"]] = ["2025-10-01 08:00", "2025-10-17 07:00"]
        return os_
    rodar(envelhecer)
    uma_a_uma = na_tela(livros(tmp_path)["programacao"]["Uma a uma"])
    assert "17/10/2025" in uma_a_uma and re.search(r"Venceu em \d\d/\d\d/2025 e ainda não tem OS", uma_a_uma)


def test_erro_3_preventiva_sem_historico_nao_manda_abrir(rodar, tmp_path):  # noqa: F811
    """Com exportação curta, a preventiva sem data pode já ter sido feita: as duas planilhas mandam conferir."""
    rodar(lambda os_: os_[os_["data_abertura"] >= "2026-09-14"].copy())
    abertos = livros(tmp_path)
    assert re.search(r"\d+ para conferir antes de abrir", na_tela(abertos["relatorio"]["Preventivas"]))
    decisao = next(linha for linha in abertos["programacao"]["Decidir"].iter_rows(values_only=True)
                   if "As sem data podem já ter sido feitas" in str(linha[2]))
    assert re.fullmatch(r"Abrir \d+ OS e conferir \d+", decisao[3])
    sem_data = [linha for linha in abertos["programacao"]["Uma a uma"].iter_rows(values_only=True)
                if "Sem data da última execução" in str(linha[3])]
    assert sem_data and {linha[4] for linha in sem_data} == {"Conferir antes se já foi feita"}


@pytest.mark.parametrize("texto, esperado", [
    ("FALHA NO CLP DA ENVASADORA", "Falha no CLP da envasadora"),
    ("INSPEÇÃO NR 13 DA CALDEIRA", "Inspeção NR 13 da caldeira"),
    ("BOMBA B 101 VAZANDO NO SELO", "Bomba B 101 vazando no selo"),
    ("EMPILHADEIRA EM 501 SEM FREIO", "Empilhadeira EM 501 sem freio"),
    ("TROCADO CABO DO IHM/CLP, SPDA OK", "Trocado cabo do IHM/CLP, SPDA ok"),
    ("TROCA DE 2 ROLAMENTOS C/ FOLGA", "Troca de 2 rolamentos c/ folga"),
    ("BBA B-102 VAZANDO NO SELO MEC., TROC. SELO MEC.", "Bba B-102 vazando no selo mec., troc. selo mec."),
    ("CLP QUEIMADO", "CLP queimado"),
])
def test_erro_4_sigla_e_tag_com_espaco_continuam_em_maiusculas(texto, esperado):
    assert v.texto_normal(texto) == esperado
