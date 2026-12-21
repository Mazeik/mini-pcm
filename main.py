"""
Mini-PCM: a rotina semanal do programador de PCM em um comando.

Fluxo: ler -> limpar -> indicadores -> preventivas -> programação -> Excel.
Entrega ao programador:
  - saidas/programacao_AAAA-SS.xlsx: a semana montada e a aba "Para decidir";
  - saidas/relatorio_pcm_AAAA-SS.xlsx: indicadores, backlog, preventivas e qualidade dos dados;
  - saidas/preventivas_para_abrir_AAAA-SS.csv: OS de preventiva para abrir no sistema.

Como rodar, na pasta do projeto:
    python main.py                     # foto = segunda-feira desta semana (uso real, agendado)
    python main.py --foto 2026-12-14   # foto numa data escolhida (os dados sintéticos do repositório)
    python main.py --programar 2026-12-28   # escolhe a semana a programar

A "foto" é a segunda-feira 00:00 do dia da exportação dos dados (ou antes dele).
O relatório mostra a semana completa que termina na foto. A programação é a da
semana que começa nela se a exportação foi na segunda; de terça a domingo, é a
da semana seguinte (decisão D6).
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from src import classificador, indicadores, limpeza, preventivas, programacao, relatorio
from src.arquivos import salvar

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


def comparar_com_gabarito(por_tipo):
    """Duas conferências diferentes do MTBF por tipo de equipamento.

    - x realizado do gerador (mesma fórmula, dados sem defeitos): diferença perto de 0
      prova que a LIMPEZA não distorce os dados. Não prova que o método acerta.
    - x verdadeiro (parâmetro do sorteio): mostra o erro de estimar o MTBF com poucas
      falhas. Com menos de 10 falhas a diferença pode passar de 30%.
    """
    with open(BRUTOS / "gabarito.json", encoding="utf-8") as arquivo:
        gabarito = json.load(arquivo)["por_tipo_de_equipamento"]
    comparacao = por_tipo[["tipo", "falhas", "base_mtbf", "mtbf_h", "mttr_h"]].copy()
    comparacao["mtbf_realizado"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_realizado_h"])
    comparacao["mttr_realizado"] = comparacao["tipo"].map(lambda t: gabarito[t]["mttr_realizado_h"])
    comparacao["mtbf_verdadeiro"] = comparacao["tipo"].map(lambda t: gabarito[t]["mtbf_verdadeiro_h"])
    comparacao["dif_x_realizado_%"] = (comparacao["mtbf_h"] / comparacao["mtbf_realizado"] - 1) * 100
    comparacao["dif_mttr_%"] = (comparacao["mttr_h"] / comparacao["mttr_realizado"] - 1) * 100
    comparacao["dif_x_verdadeiro_%"] = (comparacao["mtbf_h"] / comparacao["mtbf_verdadeiro"] - 1) * 100
    return comparacao.round(2)


def ler_argumentos():
    leitor = argparse.ArgumentParser(description="Rotina semanal do programador de PCM.")
    leitor.add_argument("--foto", help="data da exportação dos dados (AAAA-MM-DD). Padrão: agora.")
    leitor.add_argument("--programar", help="qualquer dia da semana a programar (AAAA-MM-DD).")
    return leitor.parse_args()


def main():
    argumentos = ler_argumentos()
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
    exportacao = pd.Timestamp(argumentos.foto) if argumentos.foto else pd.Timestamp(datetime.now())
    fim_semana = indicadores.momento_da_foto(exportacao)
    if indicadores.dados_parecem_antigos(tratada, fim_semana):
        print(f"AVISO: nenhuma OS aberta nos 7 dias antes de {fim_semana:%d/%m/%Y}. "
              "A exportação está atualizada? Para os dados de exemplo, use --foto 2026-12-14.")
    inicio_semana = fim_semana - indicadores.UMA_SEMANA
    rotulo = indicadores.rotulo_semana(inicio_semana)
    escolhida = pd.Timestamp(argumentos.programar) if argumentos.programar else None
    inicio_programada = indicadores.semana_a_programar(exportacao, escolhida)

    serie = indicadores.serie_semanal(tratada, equipamentos, capacidade, fim_semana, semanas=12)
    periodo_12 = indicadores.indicadores_do_periodo(tratada, equipamentos, capacidade, fim_semana, semanas=12)

    # Falhas que os indicadores não contam por inteiro (sem duração ou com TAG fora do cadastro)
    ressalvas = {
        "semana": indicadores.falhas_com_ressalva(tratada, equipamentos, inicio_semana, fim_semana),
        "periodo": indicadores.falhas_com_ressalva(
            tratada, equipamentos, fim_semana - 12 * indicadores.UMA_SEMANA, fim_semana),
    }

    # Histórico completo: da segunda-feira da primeira OS até o fim da última semana
    primeira = tratada["data_abertura"].min().normalize()
    inicio_hist = primeira - pd.Timedelta(days=primeira.weekday())
    ranking = indicadores.indicadores_por_equipamento(tratada, equipamentos, inicio_hist, fim_semana)
    por_tipo = indicadores.indicadores_por_tipo(ranking, indicadores.horas_de_operacao(inicio_hist, fim_semana))

    backlog_lista = indicadores.lista_backlog(tratada, fim_semana)
    backlog_resumo = indicadores.backlog_por_especialidade(backlog_lista, capacidade_por_esp)
    problemas = limpeza.problemas_para_correcao(tratada, removidas)
    problemas_semana = limpeza.problemas_novos(problemas, inicio_semana, fim_semana)

    # O que mais quebra: descrições das corretivas -> componente, problema e ação (Fase 4)
    classificadas = classificador.classificar_os(tratada)
    mais_quebra, sem_componente = classificador.o_que_mais_quebra(classificadas, fim_semana)
    repetidas = (mais_quebra["repetida"] == "Sim").sum()

    # 4. Preventivas da semana programada
    no_prazo = tratada[programacao.ainda_no_prazo(tratada, exportacao, inicio_programada)]
    prev_lista = preventivas.lista_da_semana(plano, tratada, inicio_programada,
                                             planos_no_prazo=set(no_prazo["id_plano"].dropna()))
    prev_horas = preventivas.horas_por_especialidade(prev_lista, capacidade_por_esp)
    prev_abrir = preventivas.os_para_abrir(prev_lista, inicio_programada)
    rotulo_proxima = indicadores.rotulo_semana(inicio_programada)
    caminho_prev = salvar(lambda c: prev_abrir.to_csv(c, **FORMATO_CSV),
                          SAIDAS / f"preventivas_para_abrir_{rotulo_proxima}.csv")

    # 5. Programação da semana: as duas versões, conferidas
    candidatas = programacao.montar_candidatas(tratada, prev_abrir, equipamentos, inicio_programada,
                                               exportacao)
    capacidade_tec = programacao.capacidade_dos_tecnicos(tecnicos)
    resultados = {
        "Regra simples": programacao.programar_por_regra(candidatas, capacidade_tec),
        "Otimização": programacao.programar_otimizado(candidatas, capacidade_tec),
    }
    for nome, (alocadas, _) in resultados.items():
        violacoes = programacao.verificar_restricoes(alocadas, candidatas, capacidade_tec,
                                                     exigir_mesmo_turno=(nome == "Otimização"))
        if violacoes:
            raise ValueError(f"{nome} violou restrições: {violacoes}")

    resumos = {}
    for nome, (alocadas, _) in resultados.items():
        detalhe = programacao.detalhar(alocadas, candidatas, capacidade_tec)
        resumos[nome] = programacao.resumo_por_tecnico(detalhe, capacidade_tec)

    alocadas, nao_programadas = resultados[VERSAO_RECOMENDADA]
    detalhe = programacao.detalhar(alocadas, candidatas, capacidade_tec)
    por_dia = programacao.distribuir_por_dia(detalhe, capacidade_tec, inicio_programada)
    avisos = programacao.avisos_de_data(por_dia, candidatas, capacidade_tec)
    paradas = programacao.paradas_para_conferir(tratada, equipamentos, inicio_programada)
    decisoes = programacao.para_decidir(candidatas, nao_programadas, avisos, paradas)
    outros = pd.DataFrame([
        {"assunto": "Analisar falha repetida", "quantidade": repetidas,
         "onde_ver": f"relatorio_pcm_{rotulo}.xlsx, aba O que mais quebra"},
        {"assunto": "Corrigir dados no sistema de origem", "quantidade": len(problemas_semana),
         "onde_ver": f"relatorio_pcm_{rotulo}.xlsx, aba Qualidade dos dados"},
    ])
    comparacao_prog = programacao.comparar_versoes(candidatas, resultados)

    caminho_prog = salvar(
        lambda c: relatorio.gerar_programacao(c, rotulo_proxima, inicio_programada, VERSAO_RECOMENDADA, decisoes,
                                              outros, resumos[VERSAO_RECOMENDADA], detalhe, por_dia,
                                              comparacao_prog, resumos),
        SAIDAS / f"programacao_{rotulo_proxima}.xlsx")

    # 6. Relatório da semana
    caminho_rel = salvar(
        lambda c: relatorio.gerar_relatorio(
            c,
            semana={"rotulo": rotulo, "inicio": inicio_semana, "fim": fim_semana,
                    "programada": inicio_programada,
                    "ressalvas": ressalvas},
            serie=serie,
            periodo_12=periodo_12,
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
    total = len(decisoes) + repetidas + len(problemas_semana)
    print(f"Itens para decidir: {total} ({len(decisoes)} com lista na aba 'Para decidir' de {caminho_prog.name}, "
          f"{repetidas} falhas repetidas e {len(problemas_semana)} problemas de dados).")
    for assunto, quantidade in decisoes["assunto"].value_counts(sort=False).items():
        print(f"  - {assunto}: {quantidade}")
    print(f"  - Analisar falha repetida: {repetidas} (aba 'O que mais quebra' do relatório)")
    print(f"  - Corrigir dados no sistema de origem: {len(problemas_semana)} (aba 'Qualidade dos dados')")
    if len(no_prazo):
        print(f"Fora da programação: {len(no_prazo)} OS prometidas antes de {inicio_programada:%d/%m} "
              "que ainda estão no prazo.")
    print(f"Preventivas para abrir: {len(prev_abrir)} ({caminho_prev.name}).")
    print(f"Indicadores da semana {rotulo}: {caminho_rel.name}.")

    # 8. Conferência técnica (para quem desenvolve, não para o programador)
    comparacao = comparar_com_gabarito(por_tipo)
    salvar(lambda c: comparacao.to_csv(c, **FORMATO_CSV), SAIDAS / "comparacao_gabarito.csv")
    print("\n--- Conferência técnica ---")
    print(comparacao_prog.to_string(index=False))
    print("\nMTBF e MTTR calculados x gabarito (histórico completo):")
    print(comparacao.to_string(index=False))

    gabarito_texto = pd.read_csv(BRUTOS / "gabarito_descricoes.csv", sep=";", encoding="utf-8-sig")
    acerto, _ = classificador.comparar_com_gabarito(classificadas, gabarito_texto)
    salvar(lambda c: acerto.to_csv(c, **FORMATO_CSV), SAIDAS / "classificacao_gabarito.csv")
    print("\nClassificador de texto x gabarito (corretivas com descrição útil):")
    print(acerto.to_string(index=False))

    # Texto novo: 30 frases no estilo de técnicos, com palavras que o gerador não usa
    acerto_novas, frase_a_frase = classificador.conferir_frases_novas(RAIZ / classificador.FRASES_NOVAS)
    salvar(lambda c: frase_a_frase.to_csv(c, **FORMATO_CSV), SAIDAS / "classificacao_frases_novas.csv")
    print("\nClassificador x 30 frases novas (escritas fora do gerador):")
    print(acerto_novas.to_string(index=False))


if __name__ == "__main__":
    main()
