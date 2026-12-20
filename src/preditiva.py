"""
Fase 5 (opcional) do Mini-PCM: preditiva com a base pública AI4I 2020 (UCI).

ATENÇÃO: a base é SINTÉTICA, muito usada em cursos, e NÃO é da nossa planta.
Serve como estudo: mostrar que regras de alerta lidas de sensores podem ser
aprendidas por uma árvore de decisão e entregues ao programador em português.

Por que árvore de decisão: o resultado é uma lista de regras ("se desgaste x torque
passar de 11.000, alertar"), que o programador entende e pode usar para antecipar
uma OS. Um modelo "caixa-preta" daria só uma nota de risco, sem explicação.

Fonte: AI4I 2020 Predictive Maintenance Dataset, UCI Machine Learning Repository,
DOI 10.24432/C5HS5C, licença CC BY 4.0. Arquivo em dados/externos/ai4i2020.csv.

Como rodar, na pasta do projeto:
    python -m src.preditiva
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier, export_text

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO = RAIZ / "dados" / "externos" / "ai4i2020.csv"
SAIDA = RAIZ / "saidas" / "preditiva_ai4i.xlsx"

SEMENTE = 42          # mesma semente do projeto: resultado reproduzível
FRACAO_TESTE = 0.3    # 30% das linhas ficam guardadas para testar o modelo
PROFUNDIDADE = 5      # até 5 perguntas por regra: ainda dá para ler

# Nomes em português para as colunas da base
NOMES_COLUNAS = {
    "UDI": "id", "Product ID": "id_produto", "Type": "tipo",
    "Air temperature [K]": "temp_ar_k", "Process temperature [K]": "temp_processo_k",
    "Rotational speed [rpm]": "rotacao_rpm", "Torque [Nm]": "torque_nm",
    "Tool wear [min]": "desgaste_min", "Machine failure": "falha",
}
MODOS = {
    "TWF": "Desgaste da ferramenta", "HDF": "Dissipação de calor", "PWF": "Potência",
    "OSF": "Sobrecarga", "RNF": "Aleatória",
}
TIPO_NUMERO = {"L": 0, "M": 1, "H": 2}   # qualidade do produto: baixa, média, alta

VARIAVEIS_ORIGINAIS = ["temp_ar_k", "temp_processo_k", "rotacao_rpm", "torque_nm", "desgaste_min", "tipo_num"]
# Variáveis que um engenheiro calcularia a partir das leituras
VARIAVEIS_ENGENHARIA = ["dif_temperatura_k", "potencia_w", "esforco_min_nm"]

# Regras verdadeiras publicadas na página da base (servem de gabarito)
REGRAS_REAIS = [
    ("Dissipação de calor", "dif_temperatura_k", "abaixo de 8,6 K (e rotação abaixo de 1.380 rpm)"),
    ("Dissipação de calor", "rotacao_rpm", "abaixo de 1.380 rpm (e diferença abaixo de 8,6 K)"),
    ("Potência", "potencia_w", "abaixo de 3.500 W ou acima de 9.000 W"),
    ("Sobrecarga", "esforco_min_nm", "acima de 11.000 (tipo L), 12.000 (M) ou 13.000 (H)"),
    ("Desgaste da ferramenta", "desgaste_min", "troca ou falha sorteada entre 200 e 240 min"),
    ("Aleatória", "-", "0,1% de chance em qualquer processo"),
]


# ---------------------------------------------------------------------------
# Leitura e preparação
# ---------------------------------------------------------------------------

def ler_ai4i(caminho=ARQUIVO):
    """Lê a base e traduz os nomes das colunas."""
    dados = pd.read_csv(caminho).rename(columns=NOMES_COLUNAS)
    dados["tipo_num"] = dados["tipo"].map(TIPO_NUMERO)
    return dados


def marcar_inconsistencias(dados):
    """Marca (não exclui) linhas em que 'falha' e os modos de falha não combinam.

    - falha = 1 sem nenhum modo marcado;
    - algum modo marcado com falha = 0.
    """
    dados = dados.copy()
    modos = dados[list(MODOS)].sum(axis=1)
    dados["falha_sem_modo"] = (dados["falha"] == 1) & (modos == 0)
    dados["modo_sem_falha"] = (dados["falha"] == 0) & (modos > 0)
    return dados


def criar_variaveis(dados):
    """Três variáveis de engenharia:

    - diferença de temperatura = processo - ar (K): mede a troca de calor;
    - potência = torque x velocidade angular (W), com rpm convertido para rad/s;
    - esforço = desgaste da ferramenta x torque (min.Nm).
    """
    dados = dados.copy()
    dados["dif_temperatura_k"] = dados["temp_processo_k"] - dados["temp_ar_k"]
    dados["potencia_w"] = dados["torque_nm"] * dados["rotacao_rpm"] * 2 * np.pi / 60
    dados["esforco_min_nm"] = dados["desgaste_min"] * dados["torque_nm"]
    return dados


def separar(dados):
    """Treino (70%) e teste (30%), com a mesma proporção de falhas nos dois."""
    return train_test_split(dados, test_size=FRACAO_TESTE, stratify=dados["falha"], random_state=SEMENTE)


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------

def treinar(treino, variaveis, profundidade=PROFUNDIDADE, peso_extra=False):
    """Árvore de decisão. A versão entregue é sem peso extra para as falhas.

    peso_extra=True (class_weight="balanced"): as falhas, que são 3,4% da base, passam
    a pesar tanto quanto os processos sem falha. A árvore pega um pouco mais de falhas,
    mas dá muitos alarmes falsos: cada um seria uma inspeção que o programador programa
    à toa. É calculada só para comparar (main mostra os números).
    """
    modelo = DecisionTreeClassifier(max_depth=profundidade, random_state=SEMENTE,
                                    class_weight="balanced" if peso_extra else None)
    return modelo.fit(treino[variaveis], treino["falha"])


def avaliar(modelo, teste, variaveis):
    """Números que importam para o programador: falhas pegas e alarmes falsos."""
    previsto = modelo.predict(teste[variaveis])
    tn, fp, fn, tp = confusion_matrix(teste["falha"], previsto, labels=[0, 1]).ravel()
    return {
        "falhas_no_teste": int(tp + fn),
        "falhas_pegas": int(tp),
        "falhas_perdidas": int(fn),
        "alarmes": int(tp + fp),
        "alarmes_falsos": int(fp),
        "pct_falhas_pegas": tp / (tp + fn) if tp + fn else 0.0,
        "pct_alarmes_certos": tp / (tp + fp) if tp + fp else 0.0,
    }


def acerto_por_modo(modelo, teste, variaveis):
    """Quantas falhas de cada modo o modelo alertou no teste."""
    previsto = modelo.predict(teste[variaveis])
    linhas = []
    for sigla, nome in MODOS.items():
        do_modo = (teste[sigla] == 1).to_numpy()
        linhas.append({"modo": nome, "falhas_no_teste": int(do_modo.sum()),
                       "falhas_pegas": int(previsto[do_modo].sum())})
    tabela = pd.DataFrame(linhas)
    tabela["pct_falhas_pegas"] = tabela["falhas_pegas"] / tabela["falhas_no_teste"].replace(0, np.nan)
    return tabela


def numero_br(valor, casas=1):
    """12345.6 -> '12.345,6' (formato brasileiro)."""
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def texto_da_condicao(nome, sinal, limite):
    """Uma condição em português. O tipo de produto vira letra (L, M, H)."""
    if nome == "tipo_num":
        letras = [letra for letra, numero in TIPO_NUMERO.items()
                  if (numero <= limite if sinal == "<=" else numero > limite)]
        return "produto tipo " + " ou ".join(letras)
    return f"{nome} {sinal} {numero_br(limite)}"


def simplificar(condicoes):
    """Junta condições repetidas da mesma variável, ficando com o limite mais apertado.

    [('potencia_w', '<=', 9004.5), ('potencia_w', '<=', 3496.1)] -> 'potencia_w <= 3.496,1'
    """
    apertado = {}
    for nome, sinal, limite in condicoes:
        chave = (nome, sinal)
        if chave not in apertado:
            apertado[chave] = limite
        elif sinal == "<=":
            apertado[chave] = min(apertado[chave], limite)
        else:
            apertado[chave] = max(apertado[chave], limite)
    return " e ".join(texto_da_condicao(nome, sinal, limite) for (nome, sinal), limite in apertado.items())


def regras_de_alerta(modelo, variaveis):
    """Caminhos da árvore que terminam em 'falha', escritos como condições em português.

    Cada linha é uma regra: condição, casos de treino que caem nela e quantos falharam.
    """
    arvore = modelo.tree_
    linhas = []

    def percorrer(no, condicoes):
        if arvore.children_left[no] == -1:   # folha: fim de uma regra
            contagem = arvore.value[no][0]
            # Em versões novas do scikit-learn, 'value' vem em proporção: volta para casos
            casos = int(arvore.n_node_samples[no])
            falhas = int(round(contagem[1] / contagem.sum() * casos))
            if modelo.classes_[np.argmax(contagem)] == 1:
                linhas.append({"regra": simplificar(condicoes), "casos_treino": casos,
                               "falhas_treino": falhas, "pct_falha": falhas / casos})
            return
        nome = variaveis[arvore.feature[no]]
        limite = float(arvore.threshold[no])
        percorrer(arvore.children_left[no], condicoes + [(nome, "<=", limite)])
        percorrer(arvore.children_right[no], condicoes + [(nome, ">", limite)])

    percorrer(0, [])
    return pd.DataFrame(linhas, columns=["regra", "casos_treino", "falhas_treino", "pct_falha"])


def limites_encontrados(modelo, variaveis):
    """Limites que a árvore usou para cada variável (ex.: potencia_w: 3.496 e 9.005)."""
    arvore = modelo.tree_
    limites = {}
    for no in range(arvore.node_count):
        if arvore.children_left[no] != -1:
            limites.setdefault(variaveis[arvore.feature[no]], set()).add(round(float(arvore.threshold[no]), 1))
    return {nome: sorted(valores) for nome, valores in limites.items()}


def comparar_com_regras_reais(modelo, variaveis):
    """Regras publicadas na página da base x limites que a árvore encontrou sozinha."""
    limites = limites_encontrados(modelo, variaveis)
    linhas = []
    for modo, variavel, regra in REGRAS_REAIS:
        achados = limites.get(variavel, [])
        linhas.append({"modo": modo, "variavel": variavel, "regra_real": regra,
                       "limites_da_arvore": "; ".join(numero_br(v) for v in achados) or "-"})
    return pd.DataFrame(linhas)


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------

def main():
    dados = criar_variaveis(marcar_inconsistencias(ler_ai4i()))
    print(f"AI4I 2020: {len(dados)} processos, {int(dados['falha'].sum())} falhas "
          f"({dados['falha'].mean():.1%}). Base sintética, não é da planta.")
    print(f"Marcadas (não excluídas): {int(dados['falha_sem_modo'].sum())} falhas sem modo e "
          f"{int(dados['modo_sem_falha'].sum())} modos sem falha.")

    treino, teste = separar(dados)
    print(f"Treino: {len(treino)} linhas. Teste: {len(teste)} linhas (o modelo não vê o teste).")

    # (variáveis, peso extra para falhas). A terceira só serve de comparação.
    versoes = {
        "Leituras dos sensores": (VARIAVEIS_ORIGINAIS, False),
        "Leituras + variáveis de engenharia": (VARIAVEIS_ORIGINAIS + VARIAVEIS_ENGENHARIA, False),
        "Engenharia + peso extra para falhas (não entregue)": (VARIAVEIS_ORIGINAIS + VARIAVEIS_ENGENHARIA, True),
    }
    resultados, modelos = [], {}
    for nome, (variaveis, peso_extra) in versoes.items():
        modelo = treinar(treino, variaveis, peso_extra=peso_extra)
        modelos[nome] = (modelo, variaveis)
        resultados.append({"versao": nome, **avaliar(modelo, teste, variaveis)})
    resultados = pd.DataFrame(resultados)

    # A versão entregue é a com variáveis de engenharia
    modelo, variaveis = modelos["Leituras + variáveis de engenharia"]
    regras = regras_de_alerta(modelo, variaveis)
    por_modo = acerto_por_modo(modelo, teste, variaveis)
    comparacao = comparar_com_regras_reais(modelo, variaveis)
    texto_arvore = export_text(modelo, feature_names=variaveis, decimals=1)

    from src import relatorio  # importado aqui: o relatório só é preciso ao gravar
    from src.arquivos import salvar
    caminho = salvar(lambda c: relatorio.gerar_preditiva(c, resultados, regras, por_modo, comparacao,
                                                         texto_arvore, len(dados)), SAIDA)

    print("\n" + resultados.to_string(index=False))
    print("\nRegras de alerta (versão com variáveis de engenharia):")
    print(regras.to_string(index=False))
    print("\n" + por_modo.to_string(index=False))
    print(f"\nExcel salvo em: {caminho}")


if __name__ == "__main__":
    main()
