"""Variantes de erro que o gerador NÃO produz.

Os testes de tests/test_limpeza.py usam os mesmos defeitos que o gerador insere,
então passar neles é um teste de regressão, não de generalização. Estes casos
vêm de erros comuns em exportações reais de sistemas de manutenção.

Primeira execução, ANTES de ajustar a limpeza (2026-12-20): 1 de 9 casos passou
(só 'N/A', pelo limite de 5 letras). Depois do ajuste, todos passam. O README
mostra os dois números.
"""

import pandas as pd
import pytest

from src import limpeza

CADASTRO = ["B-101", "TQ-103"]


@pytest.mark.parametrize("digitada, esperada", [
    ("B 101", "B-101"),      # espaço no lugar do hífen
    ("B_101", "B-101"),      # sublinhado
    ("b.101", "B-101"),      # ponto
    ("B–101", "B-101"),      # travessão (o Excel troca o hífen sozinho)
    ("TQ - 103", "TQ-103"),  # espaços em volta do hífen
])
def test_tag_com_separador_diferente(digitada, esperada):
    tabela = pd.DataFrame({"numero_os": [1], "tag": [digitada]})
    resultado = limpeza.padronizar_tags(tabela, CADASTRO, [])
    assert resultado.loc[0, "tag"] == esperada
    assert not resultado.loc[0, "tag_desconhecida"]


def test_horas_com_ponto_decimal(tmp_path):
    # Arquivo no padrão brasileiro (vírgula decimal), mas uma linha veio com ponto: "8.5"
    arquivo = tmp_path / "os.csv"
    arquivo.write_text("numero_os;horas_reais\n1;2,5\n2;8.5\n", encoding="utf-8-sig")
    tabela = limpeza.ler_csv(arquivo)
    log = []
    resultado = limpeza.corrigir_numeros(tabela, log)
    assert list(resultado["horas_reais"]) == [2.5, 8.5]
    assert log[0]["linhas_afetadas"] == 1


@pytest.mark.parametrize("descricao", ["executado ok", "serviço realizado", "N/A"])
def test_descricao_generica_com_outras_palavras(descricao):
    tabela = pd.DataFrame({"numero_os": [1], "descricao": [descricao]})
    resultado = limpeza.marcar_descricoes_inuteis(tabela, [])
    assert resultado.loc[0, "descricao_inutil"]
