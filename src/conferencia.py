"""
Conferência com o gabarito do gerador (para quem desenvolve, não para o programador).

Só faz sentido com os dados sintéticos. Como rodar, na pasta do projeto:
    python -m src.conferencia
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from src import classificador, indicadores, limpeza
from src.arquivos import salvar

RAIZ = Path(__file__).resolve().parents[1]
BRUTOS = RAIZ / "dados" / "brutos"
SAIDAS = RAIZ / "saidas"


def comparar_mtbf(por_tipo, gabarito):
    """Duas conferências diferentes do MTBF por tipo de equipamento.

    - x realizado do gerador (mesma fórmula, dados sem defeitos): diferença perto de 0
      prova que a LIMPEZA não distorce os dados. Não prova que o método acerta.
    - x verdadeiro (parâmetro do sorteio): mostra o erro de estimar o MTBF com poucas
      falhas. Com menos de 10 falhas a diferença pode passar de 30%.
    """
    comparacao = por_tipo[["tipo", "falhas", "base_mtbf", "mtbf_h", "mttr_h"]].copy()
    comparacao["mtbf_realizado"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_realizado_h"])
    comparacao["mttr_realizado"] = comparacao["tipo"].map(lambda t: gabarito[t]["mttr_realizado_h"])
    comparacao["mtbf_verdadeiro"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_verdadeiro_h"])
    comparacao["dif_x_realizado_%"] = (comparacao["mtbf_h"] / comparacao["mtbf_realizado"] - 1) * 100
    comparacao["dif_mttr_%"] = (comparacao["mttr_h"] / comparacao["mttr_realizado"] - 1) * 100
    comparacao["dif_x_verdadeiro_%"] = (comparacao["mtbf_h"] / comparacao["mtbf_verdadeiro"] - 1) * 100
    return comparacao.round(2)


def main():
    leitor = argparse.ArgumentParser(description="Conferência com o gabarito do gerador.")
    leitor.add_argument("--foto", type=limpeza.ler_data_argumento, help="data da exportação (AAAA-MM-DD). Padrão: a data de corte do gabarito.")
    argumentos = leitor.parse_args()

    if not (BRUTOS / "gabarito.json").exists():
        print("Sem dados/brutos/gabarito.json: não há o que conferir (dados que não vieram do gerador).")
        return
    with open(BRUTOS / "gabarito.json", encoding="utf-8") as arquivo:
        gabarito = json.load(arquivo)

    equipamentos, _, _, os_bruta = limpeza.ler_dados(BRUTOS)
    tratada, _, _ = limpeza.limpar_os(os_bruta, equipamentos["tag"])
    SAIDAS.mkdir(parents=True, exist_ok=True)

    # MTBF e MTTR no histórico completo, como na aba Equipamentos do histórico
    foto = indicadores.momento_da_foto(argumentos.foto or gabarito["periodo"]["data_corte"])
    primeira = tratada["data_abertura"].min().normalize()
    inicio = primeira - pd.Timedelta(days=primeira.weekday())
    ranking = indicadores.indicadores_por_equipamento(tratada, equipamentos, inicio, foto)
    por_tipo = indicadores.indicadores_por_tipo(ranking, indicadores.horas_de_operacao(inicio, foto))
    comparacao = comparar_mtbf(por_tipo, gabarito["por_tipo_de_equipamento"])
    salvar(lambda c: comparacao.to_csv(c, **limpeza.FORMATO_CSV), SAIDAS / "comparacao_gabarito.csv")
    print("MTBF e MTTR calculados x gabarito (histórico completo):")
    print(comparacao.to_string(index=False))

    classificadas = classificador.classificar_os(tratada)
    texto = pd.read_csv(BRUTOS / "gabarito_descricoes.csv", sep=";", encoding="utf-8-sig")
    acerto, _ = classificador.comparar_com_gabarito(classificadas, texto)
    salvar(lambda c: acerto.to_csv(c, **limpeza.FORMATO_CSV), SAIDAS / "classificacao_gabarito.csv")
    print("\nClassificador de texto x gabarito (corretivas com descrição útil):")
    print(acerto.to_string(index=False))

    # Texto novo: 30 frases no estilo de técnicos, com palavras que o gerador não usa
    acerto_novas, frase_a_frase = classificador.conferir_frases_novas(RAIZ / classificador.FRASES_NOVAS)
    salvar(lambda c: frase_a_frase.to_csv(c, **limpeza.FORMATO_CSV), SAIDAS / "classificacao_frases_novas.csv")
    print("\nClassificador x 30 frases novas (escritas fora do gerador):")
    print(acerto_novas.to_string(index=False))


if __name__ == "__main__":
    main()
