"""
Gráficos do README (docs/img/), no mesmo estilo sóbrio do relatório.

Não faz parte da rotina semanal: rode quando os números do README mudarem.
    python -m src.graficos_readme --foto 2026-12-14
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")   # gera os arquivos sem abrir janela
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, PercentFormatter

from src import indicadores, limpeza

RAIZ = Path(__file__).resolve().parent.parent
BRUTOS = RAIZ / "dados" / "brutos"
PASTA = RAIZ / "docs" / "img"

AZUL = "#1F4E79"    # a única cor de destaque, igual ao Excel
CINZA = "#A6A6A6"
GRADE = "#D9D9D9"


def estilo(eixo, titulo):
    """Fundo limpo, grade cinza clara e título em negrito."""
    eixo.set_title(titulo, fontsize=11, fontweight="bold")
    for lado in ("top", "right", "left"):
        eixo.spines[lado].set_visible(False)
    eixo.spines["bottom"].set_color(CINZA)
    eixo.tick_params(colors="#404040", labelsize=9)


def numero_br(valor, _posicao=None):
    return f"{valor:,.0f}".replace(",", ".")


def main():
    leitor = argparse.ArgumentParser()
    leitor.add_argument("--foto", required=True, type=limpeza.ler_data_argumento, help="mesma data usada no main.py (AAAA-MM-DD)")
    foto = indicadores.momento_da_foto(leitor.parse_args().foto)

    equipamentos = limpeza.ler_csv(BRUTOS / "equipamentos.csv")
    tecnicos = limpeza.ler_csv(BRUTOS / "tecnicos.csv")
    bruta = limpeza.ler_csv(BRUTOS / "ordens_servico.csv", limpeza.COLUNAS_DATA)
    os_, _, _ = limpeza.limpar_os(bruta, equipamentos["tag"])
    serie = indicadores.serie_semanal(os_, equipamentos, tecnicos["horas_semana"].sum(), foto, semanas=12)
    PASTA.mkdir(parents=True, exist_ok=True)

    # 1. Tendência: linhas (aderência em destaque; as outras em cinza)
    figura, eixo = plt.subplots(figsize=(9, 3.2))
    eixo.plot(serie["semana"], serie["aderencia_preventiva"], color=AZUL, lw=2, label="Aderência à preventiva")
    eixo.plot(serie["semana"], serie["cumprimento_programacao"], color=CINZA, lw=2,
              label="Cumprimento da programação")
    eixo.plot(serie["semana"], serie["perc_preventiva"], color=CINZA, lw=2, ls="--", label="% preventiva")
    estilo(eixo, "Aderência, cumprimento e % preventiva (últimas 12 semanas)")
    eixo.set_ylim(0, 1)
    eixo.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    eixo.grid(axis="y", color=GRADE)
    eixo.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=False, fontsize=9)
    figura.tight_layout()
    figura.savefig(PASTA / "aderencia_cumprimento.png", dpi=110)
    plt.close(figura)

    # 2. Ranking: barras horizontais, o pior em cima (histórico completo, horas de operação)
    primeira = os_["data_abertura"].min().normalize()
    inicio = primeira - pd.Timedelta(days=primeira.weekday())
    ranking = indicadores.indicadores_por_equipamento(os_, equipamentos, inicio, foto)
    piores = ranking.nlargest(10, "tempo_parado_h").iloc[::-1]
    figura, eixo = plt.subplots(figsize=(7, 3.6))
    eixo.barh(piores["tag"], piores["tempo_parado_h"], color=AZUL, height=0.6)
    estilo(eixo, "10 equipamentos com mais horas paradas (em horário de operação)")
    eixo.xaxis.set_major_formatter(FuncFormatter(numero_br))
    eixo.grid(axis="x", color=GRADE)
    eixo.set_axisbelow(True)
    figura.tight_layout()
    figura.savefig(PASTA / "ranking_horas_paradas.png", dpi=110)
    plt.close(figura)

    # 3. Disponibilidade da planta por semana
    figura, eixo = plt.subplots(figsize=(9, 2.8))
    eixo.plot(serie["semana"], serie["disponibilidade"], color=AZUL, lw=2)
    estilo(eixo, "Disponibilidade da planta (horas de operação)")
    eixo.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=1))
    eixo.grid(axis="y", color=GRADE)
    figura.tight_layout()
    figura.savefig(PASTA / "disponibilidade.png", dpi=110)
    plt.close(figura)
    print(f"Gráficos salvos em {PASTA}")


if __name__ == "__main__":
    main()
