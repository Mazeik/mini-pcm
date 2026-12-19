"""Estudo: a otimização programa melhor que a regra simples, ou foi sorte de um sorteio?

Os dados da planta são sintéticos e saem de UM sorteio (semente 42). Numa semana qualquer, a regra
simples e a otimização podem empatar ou não. Este script gera os dados com várias sementes e, para
cada uma, programa a semana seguinte das duas formas, para ver o que acontece na média.

Roda à parte (não faz parte da rotina semanal):  python -m src.comparacao_sorteios
Saída: saidas/comparacao_sorteios.csv e um resumo no terminal. Demora cerca de 1 minuto.
"""

import contextlib
import io
import tempfile
from pathlib import Path

import pandas as pd

from src import gerar_dados, indicadores, limpeza, preventivas, programacao

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "saidas" / "comparacao_sorteios.csv"
SEMENTES = [42, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]   # a do projeto (42) e mais 11


def programar_uma_semana(pasta):
    """Lê os dados brutos de 'pasta', limpa e programa a semana seguinte das duas formas."""
    equipamentos = limpeza.ler_csv(pasta / "equipamentos.csv")
    tecnicos = limpeza.ler_csv(pasta / "tecnicos.csv")
    plano = limpeza.ler_csv(pasta / "plano_preventiva.csv")
    bruta = limpeza.ler_csv(pasta / "ordens_servico.csv", limpeza.COLUNAS_DATA)
    tratada, _, _ = limpeza.limpar_os(bruta, equipamentos["tag"])

    fim_semana = indicadores.fim_da_ultima_semana(tratada)
    lista = preventivas.lista_da_semana(plano, tratada, fim_semana)
    candidatas = programacao.montar_candidatas(
        tratada, preventivas.os_para_abrir(lista, fim_semana), equipamentos, fim_semana)
    capacidade = programacao.capacidade_dos_tecnicos(tecnicos)
    resultados = {
        "Regra simples": programacao.programar_por_regra(candidatas, capacidade),
        "Otimização": programacao.programar_otimizado(candidatas, capacidade),
    }
    return programacao.comparar_versoes(candidatas, resultados).set_index("Indicador")


def main():
    linhas = []
    for semente in SEMENTES:
        with tempfile.TemporaryDirectory() as temporaria:
            pasta = Path(temporaria)
            # Gera os dados brutos desta semente numa pasta temporária (os do projeto não são tocados)
            gerar_dados.PASTA_BRUTOS = pasta
            gerar_dados.SEMENTE = semente
            with contextlib.redirect_stdout(io.StringIO()):
                gerar_dados.main()
            tabela = programar_uma_semana(pasta)
        regra, otimizacao = "Regra simples", "Otimização"
        linhas.append({
            "semente": semente,
            "os_candidatas": int(tabela.loc["OS candidatas", regra]),
            "horas_regra": tabela.loc["Horas programadas", regra],
            "horas_otimizacao": tabela.loc["Horas programadas", otimizacao],
            "valor_regra": tabela.loc["Valor programado", regra],
            "valor_otimizacao": tabela.loc["Valor programado", otimizacao],
            "voltam_regra": tabela.loc["OS que voltam para o programador", regra],
            "voltam_otimizacao": tabela.loc["OS que voltam para o programador", otimizacao],
        })
        print(f"semente {semente:>2} pronta")

    resultado = pd.DataFrame(linhas)
    SAIDA.parent.mkdir(exist_ok=True)
    resultado.to_csv(SAIDA, sep=";", decimal=",", index=False, encoding="utf-8-sig")

    melhor = int((resultado["valor_otimizacao"] > resultado["valor_regra"]).sum())
    igual = int((resultado["valor_otimizacao"] == resultado["valor_regra"]).sum())
    pior = int((resultado["valor_otimizacao"] < resultado["valor_regra"]).sum())
    print("\n" + resultado.to_string(index=False))
    print(f"\nValor programado: otimização melhor em {melhor} de {len(resultado)} sorteios, "
          f"igual em {igual}, pior em {pior}.")
    print(f"Média: +{(resultado['horas_otimizacao'] - resultado['horas_regra']).mean():.1f} h programadas, "
          f"{(resultado['voltam_regra'] - resultado['voltam_otimizacao']).mean():.1f} OS a menos "
          f"devolvidas ao programador.")
    print(f"Salvo em: {SAIDA}")


if __name__ == "__main__":
    main()
