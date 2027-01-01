"""O visual das três planilhas (01/01/2027): poucas colunas à vista, semana como data e aviso no topo.

Os números vêm dos outros testes; aqui é só o que aparece, onde e como.
"""

import re

import openpyxl
import pandas as pd
import pytest

from src import relatorio
from src import programacao as prog
from src import visual as v
from tests.test_dados_ruins import rodar  # noqa: F401 (rodar é fixture)

NOTEBOOK = 1366                # largura da tela, em pixels
# Abas do dia a dia, na ordem em que aparecem. As de consulta ficam com a orelha cinza, no fim
DA_FRENTE = {"programacao": ["Para decidir", "Quem faz o quê", "Horas da equipe"],
             "relatorio": ["Resumo", "O que mais quebra", "Backlog", "Preventivas", "Inspeções legais (NRs)", "Corrigir dados"],
             "historico": ["Equipamentos", "Causas e custo"]}


def livros(pasta):
    return {nome: openpyxl.load_workbook(next(pasta.glob(f"saidas/{nome}*.xlsx"))) for nome in DA_FRENTE}


def colunas_recolhidas(ws):
    """Posições recolhidas. O Excel guarda colunas iguais em blocos (de min a max)."""
    return {c for dimensao in ws.column_dimensions.values() if dimensao.hidden
            for c in range(dimensao.min, dimensao.max + 1)}


def largura_a_vista(ws):
    """Em pixels, até a última coluna com algo escrito, mais a numeração das linhas à esquerda."""
    recolhidas = colunas_recolhidas(ws)
    larguras = {c: d.width for d in ws.column_dimensions.values() for c in range(d.min, d.max + 1)}
    return 40 + sum(larguras.get(c, 8.43) * 7 + 5 for c in range(1, ws.max_column + 1) if c not in recolhidas)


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


@pytest.mark.parametrize("assunto, detalhe, esperado", [
    ("Data prometida ajustada", "começa em 16/12, depois do dia prometido (15/12): dia já cheio",
     "Adiada de 15/12 para 16/12: dia já cheio"),
    ("Dupla em turnos diferentes", "T07 no 1º turno e T08 no 2º turno: combinar o horário", "Ana no 1º turno e Rui no 2º turno"),
    (prog.AGUARDANDO_PECA, "aberta em 16/06/2026: fora da programação até a peça chegar, cobrar a compra",
     "Aberta em 16/06, há 181 dias"),
    ("Data prometida ajustada", "um texto novo, que ninguém previu", "Um texto novo, que ninguém previu"),
])
def test_situacao_curta(assunto, detalhe, esperado):
    linha = {"assunto": assunto, "detalhe": detalhe, "idade_dias": 181}
    assert relatorio.situacao_curta(linha, {"T07": "Ana", "T08": "Rui"}, 2026) == esperado


def test_primeiro_nome_repetido_fica_com_o_nome_inteiro():
    carga = pd.DataFrame({"id_tecnico": ["T01", "T02", "T03"], "nome": ["Ana Lima", "Ana Souza", "Rui Dias"]})
    assert relatorio.nomes_curtos(carga) == {"T01": "Ana Lima", "T02": "Ana Souza", "T03": "Rui"}


# --- Tabela -----------------------------------------------------------------------------------------------------------

def test_mudar_uma_celula_nao_muda_as_outras():
    """O estilo é reaproveitado; sem a cópia, uma célula vermelha pintava a coluna inteira."""
    ws = v.nova_aba(relatorio.novo_livro(), "Teste", "Teste")
    v.escrever_tabela(ws, 4, [v.Coluna("Horas", "horas", 10, v.HORAS)], pd.DataFrame({"horas": [1.0, 2.0, 3.0]}))
    v.em_vermelho(ws["B6"])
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
        frente = [ws.title for ws in livro if ws.sheet_properties.tabColor.rgb.endswith(v.AZUL)]
        assert frente == livro.sheetnames[:len(frente)] == DA_FRENTE[nome]
        for ws in livro:
            if ws.title in frente:
                assert largura_a_vista(ws) <= NOTEBOOK, ws.title
            # "2026-39" só na coluna recolhida; o número da semana não serve para quem lê
            assert not re.search(r"\b20\d\d-\d\d\b", na_tela(ws)), ws.title
            assert ws._charts == [] or all(g.series for g in ws._charts)
            for grafico in ws._charts:        # o eixo usa a primeira coluna, que é data ou nome
                assert "$B$" in grafico.series[0].cat.numRef.f

    decidir, resumo = abertos["programacao"]["Para decidir"], abertos["relatorio"]["Resumo"]
    assert faixas(decidir, "FBE9E7") == ["ATENÇÃO. Inspeção legal (NRs) vencida: 1; Inspeção legal (NRs) fora do prazo: 1."]
    assert faixas(resumo, "FBE9E7") == ["ATENÇÃO. Inspeção legal (NRs) vencida: 1. Ver a aba Inspeções legais (NRs)."]
    # A descrição como veio do sistema continua lá, na coluna recolhida
    tratada = pd.read_csv(next(tmp_path.glob("tratados/*tratad*.csv")), sep=";", encoding="utf-8-sig")
    backlog = abertos["relatorio"]["Backlog"]
    cabecalho = next(linha for linha in backlog.iter_rows() if linha[1].value == "OS" and linha[2].value == "TAG")
    titulos = {c.value: c.column for c in cabecalho if c.value}
    assert titulos["Descrição original"] in colunas_recolhidas(backlog)
    originais = {backlog.cell(r, titulos["Descrição original"]).value for r in range(cabecalho[0].row + 1, backlog.max_row + 1)}
    assert len(originais) > 50 and originais <= set(tratada["descricao"])


def test_urgente_e_dado_ruim_vao_para_o_topo(rodar, tmp_path):  # noqa: F811
    """A P2 que não cabe (500 h) vai para a faixa vermelha; a data de 2062, para a amarela."""
    def estragar(os_):
        programadas = os_[os_["status"] == "Programada"].index
        os_.loc[programadas[0], ["prioridade", "horas_estimadas", "data_programada"]] = [2, 500, None]
        os_.loc[programadas[1], "data_programada"] = "2062-06-01 07:00"
        return os_
    rodar(estragar)
    decidir = livros(tmp_path)["programacao"]["Para decidir"]
    assert "Urgente fora da semana: 1" in faixas(decidir, "FBE9E7")[0]
    assert "Conferir data programada: 1" in faixas(decidir, "FFF6DD")[0]


def test_sem_nada_em_aberto_e_sem_inspecao_marcada(rodar, tmp_path):  # noqa: F811
    """Sem backlog, sem inspeção legal (NRs) e sem aviso nenhum: as planilhas saem, e sem faixa vermelha."""
    def desmarcar(plano):
        plano["inspeção legal (NRs)"] = "N"
        return plano
    rodar(lambda os_: os_[os_["status"] == "Concluída"].copy(), mudar_plano=desmarcar)
    abertos = livros(tmp_path)
    assert faixas(abertos["programacao"]["Para decidir"], "FBE9E7") == []
    assert faixas(abertos["relatorio"]["Resumo"], "FBE9E7") == []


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
