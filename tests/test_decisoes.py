"""As planilhas por decisão (01/01/2027): o que aparece, o que se recomenda e a escolha do técnico.

O John quer que o programador escolha "isso ou aquilo", sem analisar dados. Os números vêm dos outros testes.
"""

import re
import sys

import openpyxl
import pandas as pd
import pytest

import main as rotina
from src import configuracao as cfg
from src import decisoes as d
from src import frases as f
from src import inspecoes, relatorio
from src import programacao as prog
from src import visual as v
from tests.test_dados_ruins import rodar, texto_da_aba  # noqa: F401 (rodar é fixture)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """Roda a base fictícia uma vez só. Devolve (agenda, decisões, pasta das saídas)."""
    pasta, guardado = tmp_path_factory.mktemp("base"), {}
    original = relatorio.gerar_programacao

    def anotar(caminho, agenda, decididas, *argumentos, **nomeados):
        guardado.update(agenda=agenda, decididas=decididas)
        return original(caminho, agenda, decididas, *argumentos, **nomeados)
    with pytest.MonkeyPatch.context() as troca:
        troca.setattr(relatorio, "gerar_programacao", anotar)
        troca.setattr(rotina, "TRATADOS", pasta / "tratados")
        troca.setattr(rotina, "SAIDAS", pasta / "saidas")
        troca.setattr(sys, "argv", ["main.py", "--foto", "2026-12-14"])
        rotina.main()
    return guardado["agenda"], guardado["decididas"], pasta


def item(assunto, detalhe, **outros):
    """Uma linha da tabela de para_decidir."""
    return {"assunto": assunto, "detalhe": detalhe, "numero_os": "15001", "tag": "CA-301", "especialidade": "mecânica",
            "horas_estimadas": 2.0, "executantes": 1, "idade_dias": 5, "id_plano": "PP-055", "descricao": "", **outros}


# --- Frases -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("nome, esperado", [
    ("caldeira", "da caldeira"), ("Envasadora 3", "da Envasadora 3"), ("Tanque de aditivos 1", "do Tanque de aditivos 1"),
    ("torre de resfriamento", "da torre de resfriamento"), ("EV-403", "do equipamento EV-403"), ("(sem TAG)", "do equipamento (sem TAG)"),
])
def test_artigo_segue_o_nome(nome, esperado):
    assert f.com_artigo(nome, "d") == esperado


def test_maquina_sem_nome_ou_com_nome_repetido():
    cadastro = pd.DataFrame({"tag": ["A-1", "A-2", "A-3", "A-4"], "descricao": ["Bomba", "BOMBA", None, "  "]})
    assert f.nomes_dos_equipamentos(cadastro) == {"A-1": "Bomba (A-1)", "A-2": "Bomba (A-2)", "A-3": "A-3", "A-4": "A-4"}
    assert f.nome_da_maquina("XX-9", {}) == "XX-9" and f.nome_da_maquina(None, {}) == "(sem TAG)"


def test_tecnico_com_nome_repetido_vazio_ou_igual_a_todos():
    tecnicos = pd.DataFrame({"id_tecnico": ["T1", "T2", "T3", "T4", "T5"], "nome": ["ANA  LIMA", "ana lima", "Todos", None, "Rui"]})
    assert f.nomes_dos_tecnicos(tecnicos) == {"T1": "ANA LIMA (T1)", "T2": "ana lima (T2)", "T3": "Todos (T3)", "T4": "T4",
                                              "T5": "Rui"}


def test_primeiro_nome_repetido_fica_com_o_nome_inteiro():
    assert f.primeiros_nomes({"T01": "Ana Lima", "T02": "Ana Souza", "T03": "Rui Dias"}) == \
           {"T01": "Ana Lima", "T02": "Ana Souza", "T03": "Rui"}


# --- Regras aceitas pelo John em 01/01/2027 ----------------------------------------------------------------------------

@pytest.mark.parametrize("valores, maior_e_melhor, esperado", [
    ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], True, relatorio.MELHOR),
    ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 11], True, relatorio.MELHOR),        # a 2ª melhor também
    ([1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 10], True, relatorio.NORMAL),        # a 3ª já é normal
    ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], False, relatorio.PIOR),         # mais paradas é pior
    ([12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1], False, relatorio.MELHOR),
    ([1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 12, 12], True, relatorio.NORMAL),        # empate entre 3: não passa de 2
    ([5] * 12, True, relatorio.NORMAL),
    ([1, 2, 3, 4], True, relatorio.SEM_COMPARACAO),
    ([float("nan")] * 12, True, relatorio.NORMAL),                            # nenhuma semana com parada
])
def test_melhor_ou_pior_que_o_normal(valores, maior_e_melhor, esperado):
    assert relatorio.situacao_do_indicador(pd.Series(valores, dtype=float), maior_e_melhor) == esperado


def test_ordem_dos_defeitos_repetidos():
    """Primeiro o que parou a máquina; depois, mais corretivas; depois, mais horas paradas."""
    colunas = ["tag", "componente", "acao", "corretivas", "falhas", "tempo_parado_h", "repetida"]
    tabela = pd.DataFrame([["A", "motor", "troca", 9, 0, 0.0, "Sim"], ["B", "selo", "ajuste", 3, 1, 1.0, "Sim"],
                           ["C", "freio", "troca", 3, 1, 8.0, "Sim"], ["D", "bico", "troca", 5, 2, 0.5, "Sim"],
                           ["E", "sensor", "troca", 20, 5, 50.0, "Não"]], columns=colunas)
    assert list(d.defeitos_repetidos(tabela)["tag"]) == ["D", "C", "B", "A"]


@pytest.mark.parametrize("acao, recomendado", [
    ("troca", "Descobrir por que a peça não dura"), ("ajuste", "Trocar a peça em vez de ajustar"),
    ("lubrificação", "Trocar a peça em vez de lubrificar"), ("reparo de conexão", "Revisar a parte elétrica"),
])
def test_recomendado_por_defeito(acao, recomendado):
    assert d.JA_FEITO[acao][1] == recomendado


@pytest.mark.parametrize("causa, base_mtbf, recomendado", [
    ("desgaste", "ok", "Ver se a peça precisa ser trocada mais cedo"), ("elétrica", "ok", "Inspecionar a parte elétrica"),
    ("lubrificação", "ok", "Rever o plano de lubrificação"), ("operação", "ok", "Orientar os operadores"),
    ("desconhecida", "ok", "Registrar a causa nas OS"), ("desgaste", "poucas falhas", "Acompanhar"),
])
def test_recomendado_por_causa(causa, base_mtbf, recomendado):
    linha = {"falhas": 12, "descricao": "Bomba", "base_mtbf": base_mtbf, "principal_causa": causa}
    assert relatorio.recomendado_do_equipamento(linha) == recomendado


def test_quadro_mostra_so_quem_tem_5_horas_livres(base):
    agenda, _, pasta = base
    ws = livro(pasta, "programacao")["Horas da equipe"]
    linhas = list(ws.iter_rows(min_row=6, values_only=True))
    no_quadro = {linha[2] for linha in linhas[:linhas.index(next(x for x in linhas if x[1] == "Como está a semana de cada um"))]
                 if linha[2] and "ninguém" not in linha[2]}
    livres = {agenda.nomes[t]: sum(h for (tecnico, _), h in agenda.livres.items() if tecnico == t) for t in agenda.nomes}
    # livre de verdade nos dias: abaixo de 1 h o dia é "cheio", mas as horas continuam no total da semana
    assert no_quadro == {nome for nome, horas in livres.items() if round(horas, 6) >= cfg.HORAS_PARA_PEGAR_SERVICO}
    grade = {linha[2]: linha[4:11] for linha in linhas if linha[4] in ("folga", "cheio") or str(linha[4]).startswith("livre ")}
    for codigo, nome in agenda.nomes.items():
        for dia, quadro in zip(agenda.dias, grade[nome]):
            livre = agenda.livres.get((codigo, dia), 0)
            assert quadro.startswith("livre") == (round(livre, 6) >= cfg.HORAS_LIVRES_DO_DIA), (nome, dia, quadro)


# --- O recomendado segue a situação -------------------------------------------------------------------------------------

@pytest.mark.parametrize("assunto, detalhe, recomendado", [
    (inspecoes.ABRIR_OS, "plano PP-055: vence em 02/01/2027, em 19 dias, sem OS aberta: abrir OS", "Abrir a OS no sistema"),
    (inspecoes.ABRIR_OS, "plano PP-055: vence em 02/01/2027, em 19 dias, sem OS aberta: conferir antes a OS 15001, "
     "concluída sem data de fim", "Conferir antes a OS concluída sem data de fim"),
    (inspecoes.JA_VENCIDA, "plano PP-055: venceu em 12/12/2026, há 2 dias; OS 15001 concluída sem data de fim: pode já ter "
     "sido feita, informar a data", "Não usar até inspecionar e conferir a OS concluída"),
    (inspecoes.JA_VENCIDA, "plano PP-055: venceu em 12/12/2026, há 2 dias; OS 15001 aguardando peça, fora da programação",
     "Não usar até inspecionar e cobrar a compra da peça"),
    (inspecoes.FORA_DO_PRAZO, "plano PP-055: vence em 15/12/2026; OS 15001 aguardando peça, fora da programação",
     "Cobrar a compra da peça"),
    (inspecoes.FORA_DO_PRAZO, "plano PP-055: vence em 15/12/2026; OS 15001 concluída sem data de fim: pode já ter sido feita, "
     "informar a data", "Conferir antes a OS concluída sem data de fim"),
    (d.URGENTE, prog.SEM_HORAS, "Arrumar vaga nesta semana"),
    (d.URGENTE, prog.DIVIDIR, "Dividir em etapas"),
    (d.URGENTE, prog.SEM_ESTIMATIVA, "Estimar as horas da OS"),
    (d.URGENTE, "precisa de 3 técnicos e a especialidade só tem 2", "Buscar reforço ou outra data"),
    (d.PROXIMA_SEMANA, prog.SEM_HORAS, "Deixar para a próxima semana"),
])
def test_recomendado_segue_a_situacao(base, assunto, detalhe, recomendado):
    assert d.textos_do_item(base[0], item(assunto, detalhe))[2] == recomendado


@pytest.mark.parametrize("motivo", ["aguardando peça, fora da programação", "concluída sem data de fim: pode já ter sido feita"])
def test_sem_peca_ou_ja_feita_nao_fala_de_vaga(base, motivo):
    frase, situacao, _, _ = d.textos_do_item(
        base[0], item(inspecoes.FORA_DO_PRAZO, f"plano PP-055: vence em 15/12/2026; OS 15001 {motivo}"))
    assert "vaga" not in frase + situacao and "livres" not in frase + situacao


def test_situacoes_diferentes_na_mesma_decisao():
    assert d.resumir_acoes(["Dividir em etapas", "Arrumar vaga", "Dividir em etapas"]) == "Dividir em etapas (2) / Arrumar vaga (1)"


def test_numero_da_os_com_ano_aparece_inteiro(base):
    detalhe = "plano PP-055: venceu em 12/12/2026, há 2 dias; OS 15376/2026 aguardando peça, fora da programação"
    assert "A OS 15376/2026 está esperando peça" in d.textos_do_item(
        base[0], item(inspecoes.JA_VENCIDA, detalhe, numero_os="15376/2026"))[1]


def test_texto_que_ninguem_previu_aparece_como_veio(base):
    assert d.textos_do_item(base[0], item(d.DATA_AJUSTADA, "um texto novo, que ninguém previu"))[1] == \
           "Um texto novo, que ninguém previu"


def test_assunto_sem_decisao_para_a_rotina(base):
    """Melhor parar do que sumir com um item que o programador precisa ver."""
    agenda = base[0]
    guardada = agenda.outros
    agenda.outros = pd.concat([guardada, pd.DataFrame([{"assunto": "Assunto novo", "quantidade": 1, "onde_ver": ""}])])
    try:
        with pytest.raises(ValueError, match="Assunto novo"):
            d.montar(agenda)
    finally:
        agenda.outros = guardada


def test_a_mesma_vaga_nao_e_oferecida_duas_vezes(base):
    agenda = base[0]
    guardadas, agenda.vagas = (agenda.vagas, agenda.livres), {}
    # Horas livres fixas: as da base dependem de qual programação de mesmo valor o otimizador entrega
    agenda.livres = {chave: 5.6 if chave == ("T03", agenda.dias[0]) else 0.0 for chave in agenda.livres}
    try:
        detalhe = "plano PP-055: vence em 15/12/2026; não coube na semana: " + prog.SEM_HORAS
        oferecidas = [d.textos_do_item(agenda, item(inspecoes.FORA_DO_PRAZO, detalhe, horas_estimadas=3.0))[2] for _ in range(3)]
        # Conta à mão: na mecânica, só um técnico tem horas até terça, 5,6 h na segunda: cabe uma de 3 h, e não duas
        assert oferecidas[0] == "Antecipar para segunda 14/12"
        assert all("Antecipar" not in oferecida for oferecida in oferecidas[1:])
    finally:
        agenda.vagas, agenda.livres = guardadas


# --- A planilha -----------------------------------------------------------------------------------------------------------

def livro(pasta, nome, valores=True):
    return openpyxl.load_workbook(next(pasta.glob(f"saidas/{nome}*.xlsx")), data_only=valores)


def test_decidir_da_base_ficticia(base):
    """71 itens em 9 linhas: 46 na Uma a uma, 15 defeitos repetidos e 10 dados a corrigir."""
    _, decididas, pasta = base
    ws = livro(pasta, "programacao")["Decidir"]
    linhas = [linha for linha in ws.iter_rows(min_row=5, values_only=True) if isinstance(linha[1], int)]
    assert [linha[1] for linha in linhas] == list(range(1, 10))
    assert ws["F2"].value == "Decididas: 0 de 9"
    assert all(linha[3] and linha[4] and linha[5] == "Escolher" for linha in linhas)      # recomendado, ou então e a escolha
    assert sum(len(itens) for itens in decididas["itens"].values()) == 46
    assert linhas[0][2].startswith("Inspeção legal (NRs) da empilhadeira venceu em 12/12. Paulo Teixeira faz na segunda.")
    assert linhas[0][3] == "Não usar até inspecionar e fazer na segunda"


def test_uma_a_uma_diz_quais_passam_do_vencimento(base):
    """A decisão diz quantas passam do vencimento e quantas já estavam vencidas; na Uma a uma, cada uma está marcada."""
    pasta = base[2]
    frase = next(str(linha[2]) for linha in livro(pasta, "programacao")["Decidir"].iter_rows(min_row=5, values_only=True)
                 if "mudaram de data" in str(linha[2]))
    linhas = [str(linha[3]) for linha in livro(pasta, "programacao")["Uma a uma"].iter_rows(min_row=5, values_only=True)]
    assert "3 preventivas passam 1 dia do vencimento, e 1 já estava vencida" in frase
    assert sum(texto.endswith(". Passa 1 dia do vencimento") for texto in linhas) == 3
    assert sum(texto.endswith(". Já estava vencida") for texto in linhas) == 1


def test_preventivas_dizem_onde_se_decide(base):
    """São 9 depois do vencimento no Relatório e 3 na decisão das datas: sem explicar, parecia erro."""
    texto = "\n".join(str(linha[1]) for linha in livro(base[2], "relatorio")["Preventivas"].iter_rows(values_only=True))
    assert ("Destas 9, 3 mudaram de data e estão na decisão 6 da aba Decidir. A caldeira é inspeção legal (NRs): decisão 2 da aba "
            "Decidir.") in texto


def test_causas_e_custo_dizem_o_periodo(base):
    ws = livro(base[2], "historico")["Causas e custo"]
    assert ws["B2"].value.startswith("Em 2 anos, desgaste causou 40% das horas paradas.")
    assert any(str(linha[1]).endswith("em 2 anos)") for linha in ws.iter_rows(values_only=True))


def test_decisao_dos_defeitos_conta_pecas(base):
    ws = livro(base[2], "programacao")["Decidir"]
    linha = next(linha for linha in ws.iter_rows(min_row=5, values_only=True) if "deram defeito" in str(linha[2]))
    assert linha[2:5] == ("15 peças deram defeito 3 vezes ou mais em 90 dias. A pior é a válvula dosadora da Envasadora 1: 10 defeitos.",
                          "Atacar as 5 piores primeiro", "Atacar só a pior")


def test_cada_item_tem_a_sua_linha_na_uma_a_uma(base):
    agenda, _, pasta = base
    ws = livro(pasta, "programacao")["Uma a uma"]
    itens = [linha for linha in ws.iter_rows(min_row=5, values_only=True) if linha[6] == "Igual à aba Decidir"
             or str(linha[6]).startswith("Aba Decidir")]
    assert len(itens) == len(agenda.decisoes) == 46


def test_escolha_do_tecnico(base):
    """Sem macro: a lista tem 'Todos' e os 10 nomes, e cada linha aponta para a aba de apoio."""
    agenda, _, pasta = base
    com_formula, lido = livro(pasta, "programacao", valores=False), livro(pasta, "programacao")
    ws, dados = lido["Quem faz o quê"], lido["dados_tecnicos"]
    # O total sai da programação desta rodada: com o mesmo valor, o otimizador pode entregar 262,5 h ou 270,5 h
    total = agenda.por_dia["horas"].sum()
    assert ws["D4"].value == "Todos" and ws["E4"].value == f"{len(agenda.quem)} serviços  |  {f.numero(total)} h"
    lista = [celula.value for celula in dados["L"][1:] if celula.value]
    assert lista == ["Todos", *agenda.nomes.values()]
    regra = com_formula["Quem faz o quê"].data_validations.dataValidation[0]
    assert "D4" in str(regra.sqref) and "dados_tecnicos" in regra.formula1
    # O que se lê sem recalcular é igual ao que está na aba de apoio
    na_tela = [linha[1:10] for linha in ws.iter_rows(min_row=7, values_only=True) if linha[1]]
    assert [linha[0] for linha in na_tela] == [linha[1] for linha in dados.iter_rows(min_row=2, values_only=True) if linha[1]]
    assert sum(linha[4] for linha in na_tela) == pytest.approx(total)
    assert not list(pasta.glob("saidas/*.xlsm"))


def test_formula_sem_resultado_guardado_nao_existe(base):
    """Quem abre no celular ou no navegador não recalcula: toda fórmula leva o resultado junto."""
    for nome in ["programacao", "relatorio", "historico"]:
        formulas, valores = livro(base[2], nome, valores=False), livro(base[2], nome)
        for ws in formulas:
            for linha in ws.iter_rows():
                for celula in linha:
                    if celula.data_type == "f":
                        assert ws.title in (relatorio.DADOS, "Decidir", "Quem faz o quê", "Uma a uma", "Onde agir primeiro", "Equipamentos"), ws.title
                        guardado = valores[ws.title][celula.coordinate].value
                        assert guardado is None or not str(guardado).startswith("#"), (ws.title, celula.coordinate)
        assert formulas.calculation.fullCalcOnLoad


def test_lista_longa_demais_para_o_excel():
    ws = v.nova_aba(v.novo_livro(), "Teste", "Teste")
    v.escolha(ws, 5, 2, ["a" * 200, "b" * 100])
    v.escolha(ws, 6, 2, ["Sim, hoje", "Não"])
    listas = [regra.formula1 for regra in ws.data_validations.dataValidation]
    assert listas == ['"Recomendado,Ou então,Escolher"', '"Sim; hoje,Não,Escolher"']


def test_contagem_de_vazios_vai_para_csv(base):
    """Saiu da aba Log, mas não se perde."""
    tabela = pd.read_csv(base[2] / "tratados" / "diagnostico_entrada.csv", sep=";", encoding="utf-8-sig")
    assert len(tabela) >= 15 and "horas_reais" in tabela.to_string()


# --- Casos difíceis (critério 4) ------------------------------------------------------------------------------------------

def test_nenhum_servico_e_nenhuma_decisao(rodar):  # noqa: F811
    """Só OS concluídas e certas, e só planos em dia: as planilhas saem e dizem que não há nada a fazer."""
    guardados = {}

    def so_as_boas(os_):
        os_ = os_[(os_["status"] == "Concluída") & (os_["data_fim"] < "2026-12-07")].drop_duplicates("numero_os")
        corretiva = os_[os_["tipo"] == "Corretiva"].head(1)      # base sem nenhuma corretiva ainda derruba a rotina (à parte)
        os_ = os_[os_["tipo"] == "Preventiva"]
        em_dia = os_[os_["data_fim"] >= "2026-12-01"]
        guardados["planos"] = set(em_dia["id_plano"])
        return pd.concat([corretiva, os_[os_["id_plano"].isin(guardados["planos"])]])

    def so_os_em_dia(plano):
        plano = plano[plano["id_plano"].isin(guardados["planos"]) & (plano["periodicidade_dias"] >= 30)].copy()
        plano["inspeção legal (NRs)"] = "N"
        return plano
    abas, saida = rodar(so_as_boas, "--mesmo-assim", mudar_plano=so_os_em_dia)
    assert "0 OS, 0.0 h" in saida
    assert "Nenhum serviço para programar nesta semana." in texto_da_aba(abas, "Decidir")
    assert "Nenhum serviço programado nesta semana." in texto_da_aba(abas, "Quem faz o quê")
    assert "Nenhum item para decidir." in texto_da_aba(abas, "Uma a uma")


def test_varias_inspecoes_vencidas(rodar):  # noqa: F811
    def marcar(plano):
        plano["inspeção legal (NRs)"] = "S"
        return plano
    abas, _ = rodar(mudar_plano=marcar)
    assert "3 inspeções legais (NRs) já venceram" in texto_da_aba(abas, "Decidir")
    resumo = texto_da_aba(abas, "Resumo")
    assert "Atenção: 3 inspeções legais (NRs) estão vencidas" in resumo and "emana boa" not in resumo


def test_menos_de_12_semanas_nao_compara(rodar):  # noqa: F811
    abas, _ = rodar(lambda os_: os_[os_["data_abertura"] >= "2026-10-20"].copy())
    resumo = texto_da_aba(abas, "Resumo")
    assert "Sem comparação ainda" in resumo and not re.search("Melhor que o normal|Pior que o normal", resumo)
    assert "sem histórico" in texto_da_aba(abas, "12 semanas")


def test_equipe_de_20_em_12x36(base, monkeypatch, tmp_path):
    """Cada nome da lista encontra os seus serviços, e as horas somam o total."""
    agenda = executar_com(monkeypatch, tmp_path, dobrar_a_equipe)
    livro_ = livro(tmp_path, "programacao")
    dados = [linha for linha in livro_["dados_tecnicos"].iter_rows(min_row=2, values_only=True) if linha[1]]
    assert len(agenda.nomes) == 20 and {linha[1] for linha in dados} <= set(agenda.nomes.values())
    for codigo, nome in agenda.nomes.items():
        minhas = {numero for numero, equipe in agenda.quem.items() if codigo in equipe}
        assert len({linha[8] for linha in dados if linha[1] == nome and linha[10] == 1}) == len(minhas)


def test_equipe_de_um_e_nomes_estranhos(monkeypatch, tmp_path):
    def um_so(tecnicos, escala):
        tecnicos = tecnicos.head(1).assign(nome='=1+1 "Zé", 007 *?')
        return tecnicos, escala[escala["id_tecnico"].isin(tecnicos["id_tecnico"])]
    agenda = executar_com(monkeypatch, tmp_path, um_so)
    ws = livro(tmp_path, "programacao", valores=False)["dados_tecnicos"]
    assert ws["L3"].value == agenda.nomes["T01"] and ws["L3"].data_type == "s"       # texto, e não fórmula


def dobrar_a_equipe(tecnicos, escala):
    """A segunda metade trabalha nos dias de folga da primeira."""
    outros = tecnicos.assign(id_tecnico=[f"T{i}" for i in range(11, 21)], nome=tecnicos["nome"] + " Filho")
    troca = dict(zip(tecnicos["id_tecnico"], outros["id_tecnico"]))
    avessa = escala.assign(id_tecnico=escala["id_tecnico"].map(troca), horas=12 - escala["horas"])
    semana = pd.to_datetime(avessa["data"]).between("2026-12-14", "2026-12-20")
    return pd.concat([tecnicos, outros]), pd.concat([escala, avessa[semana]])


def executar_com(monkeypatch, tmp_path, mudar_equipe):
    """Roda a rotina com outra equipe, e devolve a agenda."""
    formato, guardado = {"sep": ";", "decimal": ",", "encoding": "utf-8-sig"}, {}
    (tmp_path / "brutos").mkdir()
    for arquivo in rotina.BRUTOS.glob("*.csv"):
        (tmp_path / "brutos" / arquivo.name).write_bytes(arquivo.read_bytes())
    tecnicos, escala = mudar_equipe(*(pd.read_csv(tmp_path / "brutos" / f"{nome}.csv", **formato) for nome in ["tecnicos", "escala"]))
    tecnicos.to_csv(tmp_path / "brutos" / "tecnicos.csv", index=False, **formato)
    escala.to_csv(tmp_path / "brutos" / "escala.csv", index=False, **formato)
    original = relatorio.gerar_programacao

    def anotar(caminho, agenda, *argumentos, **nomeados):
        guardado["agenda"] = agenda
        return original(caminho, agenda, *argumentos, **nomeados)
    monkeypatch.setattr(relatorio, "gerar_programacao", anotar)
    for pasta in ["BRUTOS", "TRATADOS", "SAIDAS"]:
        monkeypatch.setattr(rotina, pasta, tmp_path / pasta.lower())
    monkeypatch.setattr(sys, "argv", ["main.py", "--foto", "2026-12-14"])
    rotina.main()
    return guardado["agenda"]
