"""
Mini-PCM, Fase 1: robô do relatório semanal.

Fluxo: ler -> limpar -> calcular -> gerar Excel.

Como rodar, na pasta do projeto:
    python main.py
"""

import json
from pathlib import Path

import pandas as pd

from src import indicadores, limpeza, preventivas, programacao, relatorio

RAIZ = Path(__file__).resolve().parent
BRUTOS = RAIZ / "dados" / "brutos"
TRATADOS = RAIZ / "dados" / "tratados"
SAIDAS = RAIZ / "saidas"

# Formato de gravação igual ao dos dados brutos (abre direto no Excel em português)
FORMATO_CSV = {"sep": ";", "decimal": ",", "encoding": "utf-8-sig", "index": False,
               "date_format": "%Y-%m-%d %H:%M"}


def comparar_com_gabarito(por_tipo):
    """Põe lado a lado o MTBF/MTTR calculado e o realizado do gabarito."""
    with open(BRUTOS / "gabarito.json", encoding="utf-8") as arquivo:
        gabarito = json.load(arquivo)["por_tipo_de_equipamento"]
    comparacao = por_tipo[["tipo", "falhas", "mtbf_h", "mttr_h"]].copy()
    comparacao["mtbf_gabarito"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_realizado_h"])
    comparacao["mttr_gabarito"] = comparacao["tipo"].map(lambda t: gabarito[t]["mttr_realizado_h"])
    comparacao["mtbf_verdadeiro"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_verdadeiro_h"])
    comparacao["dif_mtbf_%"] = (comparacao["mtbf_h"] / comparacao["mtbf_gabarito"] - 1) * 100
    comparacao["dif_mttr_%"] = (comparacao["mttr_h"] / comparacao["mttr_gabarito"] - 1) * 100
    return comparacao.round(2)


def main():
    TRATADOS.mkdir(parents=True, exist_ok=True)
    SAIDAS.mkdir(parents=True, exist_ok=True)

    # 1. Ler
    equipamentos = limpeza.ler_csv(BRUTOS / "equipamentos.csv")
    tecnicos = limpeza.ler_csv(BRUTOS / "tecnicos.csv")
    plano = limpeza.ler_csv(BRUTOS / "plano_preventiva.csv")
    os_bruta = limpeza.ler_csv(BRUTOS / "ordens_servico.csv", limpeza.COLUNAS_DATA)
    diagnostico = limpeza.diagnosticar(os_bruta)
    print(f"Lidas {len(os_bruta)} linhas de OS, {len(equipamentos)} equipamentos, {len(tecnicos)} técnicos.")

    # 2. Limpar
    tratada, removidas, log = limpeza.limpar_os(os_bruta, equipamentos["tag"])
    tratada.to_csv(TRATADOS / "ordens_servico_tratadas.csv", **FORMATO_CSV)
    log.to_csv(TRATADOS / "log_limpeza.csv", **FORMATO_CSV)
    totais = (f"Entrada: {len(os_bruta)} linhas. Saída: {len(tratada)} linhas. "
              f"Diferença: {len(removidas)} OS duplicadas removidas.")
    print("Limpeza -> " + totais)

    # 3. Calcular
    capacidade = tecnicos["horas_semana"].sum()
    capacidade_por_esp = tecnicos.groupby("especialidade")["horas_semana"].sum()
    fim_semana = indicadores.fim_da_ultima_semana(tratada)
    inicio_semana = fim_semana - indicadores.UMA_SEMANA
    rotulo = indicadores.rotulo_semana(inicio_semana)

    serie = indicadores.serie_semanal(tratada, equipamentos, capacidade, fim_semana, semanas=12)

    # Histórico completo: da segunda-feira da primeira OS até o fim da última semana
    primeira = tratada["data_abertura"].min().normalize()
    inicio_hist = primeira - pd.Timedelta(days=primeira.weekday())
    ranking = indicadores.indicadores_por_equipamento(tratada, equipamentos, inicio_hist, fim_semana)
    por_tipo = indicadores.indicadores_por_tipo(ranking, indicadores.horas_entre(inicio_hist, fim_semana))

    backlog_lista = indicadores.lista_backlog(tratada, fim_semana)
    backlog_resumo = indicadores.backlog_por_especialidade(backlog_lista, capacidade_por_esp)
    problemas = limpeza.problemas_para_correcao(tratada, removidas)

    # Fase 2: preventivas da próxima semana (a que começa no momento da 'foto')
    prev_lista = preventivas.lista_da_semana(plano, tratada, fim_semana)
    prev_horas = preventivas.horas_por_especialidade(prev_lista, capacidade_por_esp)
    prev_abrir = preventivas.os_para_abrir(prev_lista, fim_semana)
    rotulo_proxima = indicadores.rotulo_semana(fim_semana)
    prev_abrir.to_csv(SAIDAS / f"preventivas_para_abrir_{rotulo_proxima}.csv", **FORMATO_CSV)
    print(f"Preventivas da semana {rotulo_proxima}: "
          f"{(prev_lista['situacao'] == 'Atrasada').sum()} atrasadas, "
          f"{(prev_lista['situacao'] == 'Vencendo').sum()} vencendo, "
          f"{len(prev_abrir)} OS novas para abrir.")

    # Fase 3: programação da próxima semana, nas duas versões
    candidatas = programacao.montar_candidatas(tratada, prev_abrir, equipamentos, fim_semana)
    capacidade_tec = programacao.capacidade_dos_tecnicos(tecnicos)
    resultados = {
        "Regra simples": programacao.programar_por_regra(candidatas, capacidade_tec),
        "Otimização": programacao.programar_otimizado(candidatas, capacidade_tec),
    }
    versoes, nao_programadas = {}, []
    for (nome, (alocadas, nao)), sigla in zip(resultados.items(), ["V1", "V2"]):
        problemas_prog = programacao.verificar_restricoes(alocadas, candidatas, capacidade_tec)
        if problemas_prog:
            raise ValueError(f"{nome} violou restrições: {problemas_prog}")
        detalhe = programacao.detalhar(alocadas, candidatas, capacidade_tec)
        versoes[sigla] = (programacao.resumo_por_tecnico(detalhe, capacidade_tec), detalhe,
                          programacao.distribuir_por_dia(detalhe, capacidade_tec, fim_semana))
        nao_programadas.append(nao.merge(candidatas, on="numero_os").assign(versao=nome))
    colunas_nao = ["versao", "numero_os", "tag", "tipo", "prioridade", "criticidade", "especialidade",
                   "horas_estimadas", "valor", "motivo"]
    comparacao_prog = programacao.comparar_versoes(candidatas, resultados)
    caminho_prog = SAIDAS / f"programacao_{rotulo_proxima}.xlsx"
    relatorio.gerar_programacao(caminho_prog, rotulo_proxima, fim_semana, comparacao_prog, versoes,
                                pd.concat(nao_programadas)[colunas_nao])
    print(f"\nProgramação salva em: {caminho_prog} (restrições conferidas: nenhuma violação)")
    print(comparacao_prog.to_string(index=False))

    # 4. Gerar o Excel
    caminho = SAIDAS / f"relatorio_pcm_{rotulo}.xlsx"
    relatorio.gerar_relatorio(
        caminho,
        semana={"rotulo": rotulo, "inicio": inicio_semana, "fim": fim_semana},
        serie=serie,
        ranking=ranking,
        periodo=(inicio_hist, fim_semana),
        backlog_resumo=backlog_resumo,
        backlog_lista=backlog_lista,
        preventivas_horas=prev_horas,
        preventivas_lista=prev_lista,
        problemas=problemas,
        log=log,
        diagnostico=diagnostico,
        totais=totais,
    )
    print(f"Relatório salvo em: {caminho}")

    # 5. Conferir com o gabarito
    comparacao = comparar_com_gabarito(por_tipo)
    comparacao.to_csv(SAIDAS / "comparacao_gabarito.csv", **FORMATO_CSV)
    print("\nMTBF e MTTR calculados x gabarito (histórico completo):")
    print(comparacao.to_string(index=False))


if __name__ == "__main__":
    main()
