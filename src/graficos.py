"""Gráficos do README (pasta docs/img), refeitos a partir do relatório semanal já gerado.

Por que existe: antes, as figuras do README eram prints do Excel tirados à mão e ficavam velhas
quando os números mudavam. Agora um comando refaz as três.

Uso:  python -m src.graficos        (rode depois de python main.py)
Lê o relatório mais recente em saidas/ (abas Resumo e Equipamentos).
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # desenha direto em arquivo, sem abrir janela
import matplotlib.pyplot as plt
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
SAIDAS = RAIZ / "saidas"
IMAGENS = RAIZ / "docs" / "img"

AZUL = "#1F4E79"      # a única cor de destaque do projeto
CINZA = "#808080"
CINZA_CLARO = "#BFBFBF"


def relatorio_mais_recente():
    """Último relatorio_pcm_AAAA-SS*.xlsx da pasta saidas (ordem alfabética = ordem de semana)."""
    arquivos = sorted(SAIDAS.glob("relatorio_pcm_*.xlsx"))
    if not arquivos:
        raise SystemExit("Nenhum relatório em saidas/. Rode python main.py primeiro.")
    return arquivos[-1]


def ler_tabela(caminho, aba, primeira_coluna):
    """Acha a linha de cabeçalho (a que começa com 'primeira_coluna') e devolve a tabela abaixo dela."""
    bruta = pd.read_excel(caminho, sheet_name=aba, header=None)
    linha = bruta.index[bruta[0] == primeira_coluna][0]
    tabela = bruta.iloc[linha + 1:].copy()
    tabela.columns = bruta.iloc[linha]
    return tabela.dropna(subset=[primeira_coluna]).reset_index(drop=True)


def estilo(eixo):
    """Visual sóbrio: sem moldura em cima e à direita, grade leve."""
    for lado in ("top", "right"):
        eixo.spines[lado].set_visible(False)
    eixo.spines["left"].set_color(CINZA_CLARO)
    eixo.spines["bottom"].set_color(CINZA_CLARO)
    eixo.grid(axis="y", color="#E5E5E5", linewidth=0.8)
    eixo.set_axisbelow(True)
    eixo.tick_params(colors=CINZA)


def grafico_aderencia(semanas, caminho):
    """Linhas: aderência à preventiva, cumprimento da programação e % preventiva (12 semanas)."""
    figura, eixo = plt.subplots(figsize=(8, 3.8))
    series = [("Aderência à preventiva", AZUL, "-"),
              ("Cumprimento da programação", CINZA, "-"),
              ("% preventiva", CINZA, "--")]
    for coluna, cor, traco in series:
        eixo.plot(semanas["Semana"], semanas[coluna].astype(float) * 100, color=cor, linestyle=traco,
                  linewidth=2, label=coluna)
    eixo.set_ylim(0, 100)
    eixo.set_ylabel("%", color=CINZA)
    eixo.set_title("Últimas 12 semanas", loc="left", fontsize=11)
    eixo.legend(frameon=False, fontsize=9, loc="lower left", ncol=3)
    plt.setp(eixo.get_xticklabels(), rotation=45, ha="right")
    estilo(eixo)
    figura.tight_layout()
    figura.savefig(caminho, dpi=130)
    plt.close(figura)


def grafico_disponibilidade(semanas, caminho):
    """Linha da disponibilidade da planta por semana. Eixo curto de propósito: ela varia pouco."""
    figura, eixo = plt.subplots(figsize=(8, 3.4))
    eixo.plot(semanas["Semana"], semanas["Disponibilidade"].astype(float) * 100, color=AZUL, linewidth=2,
              marker="o", markersize=4)
    eixo.set_ylabel("%", color=CINZA)
    eixo.set_title("Disponibilidade da planta (horas de operação). Atenção: o eixo não começa em zero.",
                   loc="left", fontsize=10)
    plt.setp(eixo.get_xticklabels(), rotation=45, ha="right")
    estilo(eixo)
    figura.tight_layout()
    figura.savefig(caminho, dpi=130)
    plt.close(figura)


def grafico_ranking(equipamentos, caminho):
    """Barras horizontais: os 10 equipamentos com mais horas paradas no histórico."""
    dez = equipamentos.sort_values("Tempo parado (h)", ascending=False).head(10).iloc[::-1]
    figura, eixo = plt.subplots(figsize=(8, 3.8))
    eixo.barh(dez["TAG"], dez["Tempo parado (h)"].astype(float), color=AZUL, height=0.6)
    eixo.set_xlabel("horas de operação paradas (histórico de 104 semanas)", color=CINZA)
    eixo.set_title("10 equipamentos com mais horas paradas", loc="left", fontsize=11)
    estilo(eixo)
    eixo.grid(axis="x", color="#E5E5E5", linewidth=0.8)
    eixo.grid(axis="y", visible=False)
    figura.tight_layout()
    figura.savefig(caminho, dpi=130)
    plt.close(figura)


def main():
    caminho = relatorio_mais_recente()
    semanas = ler_tabela(caminho, "Resumo", "Semana")
    semanas = semanas[semanas["Semana"].astype(str).str.match(r"^\d{4}-\d{2}$")]
    equipamentos = ler_tabela(caminho, "Equipamentos", "Posição")

    IMAGENS.mkdir(parents=True, exist_ok=True)
    grafico_aderencia(semanas, IMAGENS / "aderencia_cumprimento.png")
    grafico_disponibilidade(semanas, IMAGENS / "disponibilidade.png")
    grafico_ranking(equipamentos, IMAGENS / "ranking_horas_paradas.png")
    print(f"Gráficos refeitos a partir de {caminho.name} em {IMAGENS}")


if __name__ == "__main__":
    main()
