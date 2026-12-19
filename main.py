"""
Mini-PCM: a rotina semanal do programador de PCM em um comando.

Fluxo: ler -> limpar -> indicadores -> preventivas -> programação -> Excel.
Entrega ao programador:
  - saidas/programacao_AAAA-SS.xlsx: a semana montada e a aba "Para decidir";
  - saidas/relatorio_pcm_AAAA-SS.xlsx: indicadores, backlog, preventivas e qualidade dos dados;
  - saidas/preventivas_para_abrir_AAAA-SS.csv: OS de preventiva para abrir no sistema.

Como rodar, na pasta do projeto:
    python main.py
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from src import classificador, indicadores, limpeza, preventivas, programacao, relatorio

RAIZ = Path(__file__).resolve().parent
BRUTOS = RAIZ / "dados" / "brutos"
TRATADOS = RAIZ / "dados" / "tratados"
SAIDAS = RAIZ / "saidas"

# Formato de gravação igual ao dos dados brutos (abre direto no Excel em português)
FORMATO_CSV = {"sep": ";", "decimal": ",", "encoding": "utf-8-sig", "index": False,
               "date_format": "%Y-%m-%d %H:%M"}

# Versão da programação entregue ao programador (a outra aparece só na aba Comparação).
# Otimização: encaixa mais horas e devolve menos OS para ele decidir.
VERSAO_RECOMENDADA = "Otimização"


def salvar(gravar, caminho):
    """Grava o arquivo. Se ele estiver aberto no Excel, grava com outro nome e avisa.

    Sem isso, um relatório esquecido aberto derruba a execução semanal inteira.
    """
    try:
        gravar(caminho)
        return caminho
    except PermissionError:
        alternativo = caminho.with_name(f"{caminho.stem}_{datetime.now():%Hh%M}{caminho.suffix}")
        gravar(alternativo)
        print(f"AVISO: {caminho.name} está aberto (provavelmente no Excel). Salvo como {alternativo.name}.")
        return alternativo


def comparar_com_gabarito(por_tipo):
    """Põe lado a lado o MTBF/MTTR calculado e as duas referências do gabarito.

    São duas conferências diferentes, e só a segunda diz se o indicador está certo:
      - "realizado": o gerador calcula com a mesma fórmula, nos dados SEM defeitos. A diferença
        pequena mostra que a limpeza não distorceu os dados; não prova que a fórmula é boa.
      - "verdadeiro": o parâmetro que sorteou as falhas. A diferença mostra o erro de estimar o MTBF
        com poucas falhas (por isso o limite de MINIMO_FALHAS_MTBF).
    """
    with open(BRUTOS / "gabarito.json", encoding="utf-8") as arquivo:
        gabarito = json.load(arquivo)["por_tipo_de_equipamento"]
    comparacao = por_tipo[["tipo", "falhas", "mtbf_h", "mttr_h"]].copy()
    comparacao["mtbf_gabarito"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_realizado_h"])
    comparacao["mttr_gabarito"] = comparacao["tipo"].map(lambda t: gabarito[t]["mttr_realizado_h"])
    comparacao["mtbf_verdadeiro"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_verdadeiro_h"])
    comparacao["dif_mtbf_%"] = (comparacao["mtbf_h"] / comparacao["mtbf_gabarito"] - 1) * 100
    comparacao["dif_mttr_%"] = (comparacao["mttr_h"] / comparacao["mttr_gabarito"] - 1) * 100
    comparacao["dif_vs_verdadeiro_%"] = (comparacao["mtbf_h"] / comparacao["mtbf_verdadeiro"] - 1) * 100
    comparacao["base_mtbf"] = indicadores.base_do_mtbf(comparacao["falhas"])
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
    salvar(lambda c: tratada.to_csv(c, **FORMATO_CSV), TRATADOS / "ordens_servico_tratadas.csv")
    salvar(lambda c: log.to_csv(c, **FORMATO_CSV), TRATADOS / "log_limpeza.csv")
    totais = (f"Entrada: {len(os_bruta)} linhas. Saída: {len(tratada)} linhas. "
              f"Diferença: {len(removidas)} OS duplicadas removidas.")
    print("Limpeza -> " + totais)

    # 3. Indicadores da última semana completa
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
    por_tipo = indicadores.indicadores_por_tipo(ranking, indicadores.horas_operacao_entre(inicio_hist, fim_semana))

    backlog_lista = indicadores.lista_backlog(tratada, fim_semana)
    backlog_resumo = indicadores.backlog_por_especialidade(backlog_lista, capacidade_por_esp)
    problemas = limpeza.problemas_para_correcao(tratada, removidas)
    problemas_semana = limpeza.problemas_novos(problemas, inicio_semana, fim_semana)

    # O que mais quebra: descrições das corretivas -> componente, problema e ação (Fase 4)
    classificadas = classificador.classificar_os(tratada)
    mais_quebra, sem_componente = classificador.o_que_mais_quebra(classificadas, fim_semana)
    repetidas = (mais_quebra["repetida"] == "Sim").sum()

    # 4. Preventivas da próxima semana (a que começa no momento da 'foto')
    prev_lista = preventivas.lista_da_semana(plano, tratada, fim_semana)
    prev_horas = preventivas.horas_por_especialidade(prev_lista, capacidade_por_esp)
    prev_abrir = preventivas.os_para_abrir(prev_lista, fim_semana)
    rotulo_proxima = indicadores.rotulo_semana(fim_semana)
    caminho_prev = salvar(lambda c: prev_abrir.to_csv(c, **FORMATO_CSV),
                          SAIDAS / f"preventivas_para_abrir_{rotulo_proxima}.csv")

    # 5. Programação da próxima semana: as duas versões, conferidas
    candidatas = programacao.montar_candidatas(tratada, prev_abrir, equipamentos, fim_semana)
    capacidade_tec = programacao.capacidade_dos_tecnicos(tecnicos)
    resultados = {
        "Regra simples": programacao.programar_por_regra(candidatas, capacidade_tec),
        "Otimização": programacao.programar_otimizado(candidatas, capacidade_tec),
    }
    for nome, (alocadas, _) in resultados.items():
        violacoes = programacao.verificar_restricoes(alocadas, candidatas, capacidade_tec)
        if violacoes:
            raise ValueError(f"{nome} violou restrições: {violacoes}")

    resumos = {}
    for nome, (alocadas, _) in resultados.items():
        detalhe = programacao.detalhar(alocadas, candidatas, capacidade_tec)
        resumos[nome] = programacao.resumo_por_tecnico(detalhe, capacidade_tec)

    alocadas, nao_programadas = resultados[VERSAO_RECOMENDADA]
    detalhe = programacao.detalhar(alocadas, candidatas, capacidade_tec)
    por_dia = programacao.distribuir_por_dia(detalhe, capacidade_tec, fim_semana)
    avisos = programacao.avisos_de_data(por_dia, candidatas)
    decisoes = programacao.para_decidir(candidatas, nao_programadas, avisos)
    outros = pd.DataFrame([
        {"assunto": "Analisar falha repetida", "quantidade": repetidas,
         "onde_ver": f"relatorio_pcm_{rotulo}.xlsx, aba O que mais quebra"},
        {"assunto": "Corrigir dados no sistema de origem", "quantidade": len(problemas_semana),
         "onde_ver": f"relatorio_pcm_{rotulo}.xlsx, aba Qualidade dos dados"},
    ])
    comparacao_prog = programacao.comparar_versoes(candidatas, resultados)

    caminho_prog = salvar(
        lambda c: relatorio.gerar_programacao(c, rotulo_proxima, fim_semana, VERSAO_RECOMENDADA, decisoes,
                                              outros, resumos[VERSAO_RECOMENDADA], detalhe, por_dia,
                                              comparacao_prog, resumos),
        SAIDAS / f"programacao_{rotulo_proxima}.xlsx")

    # 6. Relatório da semana
    caminho_rel = salvar(
        lambda c: relatorio.gerar_relatorio(
            c,
            semana={"rotulo": rotulo, "inicio": inicio_semana, "fim": fim_semana},
            serie=serie,
            ranking=ranking,
            periodo=(inicio_hist, fim_semana),
            backlog_resumo=backlog_resumo,
            backlog_lista=backlog_lista,
            preventivas_horas=prev_horas,
            preventivas_lista=prev_lista,
            problemas=problemas,
            problemas_semana=problemas_semana,
            log=log,
            diagnostico=diagnostico,
            totais=totais,
            mais_quebra=(mais_quebra, sem_componente, classificador.JANELA_REPETICAO_DIAS,
                         classificador.MINIMO_REPETICOES),
        ),
        SAIDAS / f"relatorio_pcm_{rotulo}.xlsx")

    # 7. Resumo para o programador
    programadas = candidatas[candidatas["numero_os"].isin(alocadas["numero_os"])]
    print(f"\n=== Para o programador: semana {rotulo_proxima} ===")
    print(f"Programação pronta ({VERSAO_RECOMENDADA}): {len(programadas)} OS, "
          f"{programadas['horas_estimadas'].sum():.1f} h, sem violar restrições.")
    # O total soma os seis assuntos; os números vêm dos próprios dados, não são fixos no código
    total = len(decisoes) + int(repetidas) + len(problemas_semana)
    print(f"Itens para decidir: {total} ({len(decisoes)} na aba 'Para decidir' de {caminho_prog.name}, "
          f"{int(repetidas)} falhas repetidas e {len(problemas_semana)} problemas de dados).")
    for assunto, quantidade in decisoes["assunto"].value_counts(sort=False).items():
        print(f"  - {assunto}: {quantidade}")
    print(f"  - Analisar falha repetida: {repetidas} (aba 'O que mais quebra' do relatório)")
    print(f"  - Corrigir dados no sistema de origem: {len(problemas_semana)} (aba 'Qualidade dos dados')")
    print(f"Preventivas para abrir: {len(prev_abrir)} ({caminho_prev.name}).")
    print(f"Indicadores da semana {rotulo}: {caminho_rel.name}.")

    # 8. Conferência técnica (para quem desenvolve, não para o programador)
    comparacao = comparar_com_gabarito(por_tipo)
    salvar(lambda c: comparacao.to_csv(c, **FORMATO_CSV), SAIDAS / "comparacao_gabarito.csv")
    print("\n--- Conferência técnica ---")
    print(comparacao_prog.to_string(index=False))
    print("\nMTBF e MTTR calculados x gabarito (histórico completo):")
    print("  dif_mtbf_%: contra o que o gerador calculou nos dados limpos (prova que a limpeza não distorce).")
    print("  dif_vs_verdadeiro_%: contra o parâmetro do sorteio (mostra o erro de estimar com poucas falhas).")
    print(comparacao.to_string(index=False))

    gabarito_texto = pd.read_csv(BRUTOS / "gabarito_descricoes.csv", sep=";", encoding="utf-8-sig")
    acerto, _ = classificador.comparar_com_gabarito(classificadas, gabarito_texto)
    salvar(lambda c: acerto.to_csv(c, **FORMATO_CSV), SAIDAS / "classificacao_gabarito.csv")
    print("\nClassificador de texto x gabarito (corretivas com descrição útil):")
    print(acerto.to_string(index=False))


if __name__ == "__main__":
    main()
