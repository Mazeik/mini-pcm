"""
Mini-PCM: a rotina semanal do programador de PCM em um comando.

Fluxo: ler -> limpar -> indicadores -> preventivas -> programação -> Excel.
Entrega ao programador:
  - saidas/programacao_AAAA-SS.xlsx: a semana montada e a aba "Decidir";
  - saidas/relatorio_pcm_AAAA-SS.xlsx: como foi a semana, onde agir primeiro, preventivas e dados a corrigir;
  - saidas/historico_AAAA-SS.xlsx: o que mais parou, por que e quanto custou, para planejar o mês;
  - saidas/preventivas_para_abrir_AAAA-SS.csv: OS de preventiva para abrir no sistema.

Como rodar, na pasta do projeto:
    python main.py                     # foto = segunda-feira desta semana (uso real, agendado)
    python main.py --foto 2026-12-14   # foto numa data escolhida (os dados sintéticos do repositório)
    python main.py --foto 2026-12-14 --programar 2026-12-28   # escolhe a semana a programar
    python main.py --programar atual        # a semana de hoje, em qualquer dia (tarefa agendada)
    python main.py --mesmo-assim            # segue com dados suspeitos, depois de você conferir

A planta, o calendário e os pesos ficam em src/configuracao.py.

A "foto" é a segunda-feira 00:00 do dia da exportação dos dados (ou antes dele).
O relatório mostra a semana completa que termina na foto. A programação é a da
semana que começa nela se a exportação foi na segunda; de terça a domingo, é a
da semana seguinte (decisão D6).
"""

import argparse
import sys
import traceback
from datetime import datetime
from pathlib import Path

import pandas as pd

from src import calendario, classificador, decisoes as decisoes_da_semana, escala, historico, indicadores, inspecoes, limpeza, pecas, preventivas, programacao, relatorio, ressalvas, travas
from src.arquivos import entregar, proteger_formulas, registrar_execucao, registrar_inicio
from src.configuracao import JORNADA_DIA, MOSTRAR_NOMES, SEMANAS_COMPARADAS
from src.frases import quantas

RAIZ = Path(__file__).resolve().parent
BRUTOS = RAIZ / "dados" / "brutos"
TRATADOS = RAIZ / "dados" / "tratados"
SAIDAS = RAIZ / "saidas"

# Versão da programação entregue ao programador (a outra aparece só na aba Comparação).
# Otimização: encaixa mais horas e devolve menos OS para ele decidir.
VERSAO_RECOMENDADA = "Otimização"


def ler_semana(texto):
    """Argumento --programar: 'atual' ou uma data."""
    return texto if texto == "atual" else limpeza.ler_data_argumento(texto)


def ler_argumentos():
    leitor = argparse.ArgumentParser(description="Rotina semanal do programador de PCM.")
    leitor.add_argument("--foto", type=limpeza.ler_data_argumento,
                        help="data da exportação dos dados (AAAA-MM-DD ou DD/MM/AAAA). Padrão: agora.")
    leitor.add_argument("--programar", type=ler_semana,
                        help="qualquer dia da semana a programar, ou 'atual' para a semana da foto.")
    leitor.add_argument("--mesmo-assim", action="store_true",
                        help="segue mesmo com dados suspeitos (exportação velha, OS que sumiram, "
                             "TAG fora do cadastro, muitas OS com dados contraditórios)")
    return leitor.parse_args()


def main(argumentos=None):
    argumentos = argumentos or ler_argumentos()
    TRATADOS.mkdir(parents=True, exist_ok=True)
    SAIDAS.mkdir(parents=True, exist_ok=True)

    exportacao = argumentos.foto if argumentos.foto is not None else pd.Timestamp(datetime.now())

    # 1. Ler
    equipamentos, tecnicos, plano, os_bruta = limpeza.ler_dados(BRUTOS)
    diagnostico = limpeza.diagnosticar(os_bruta)
    print(f"Lidas {len(os_bruta)} linhas de OS, {len(equipamentos)} equipamentos, {len(tecnicos)} técnicos.")
    travas.conferir_tecnicos(tecnicos)
    travas.conferir_plano(plano)
    inicio_programada = indicadores.semana_a_programar(exportacao, argumentos.programar)
    escala_lida = escala.ler(BRUTOS)
    escala_semana, faltas_na_escala = (None, {}) if escala_lida is None else escala.da_semana(
        escala_lida, tecnicos, inicio_programada)
    travas.conferir_os_bruta(os_bruta)
    historico.conferir_colunas(os_bruta)
    if not MOSTRAR_NOMES:
        tecnicos["nome"] = tecnicos["id_tecnico"]

    # 2. Limpar
    tratada, removidas, log = limpeza.limpar_os(os_bruta, equipamentos["tag"], list(plano["id_plano"]), exportacao,
                                                plano["periodicidade_dias"].max())
    tratada = limpeza.validar_os_abertas(tratada)

    # Travas: param aqui, antes de gravar qualquer arquivo
    travas.conferir_valores_os(tratada, exportacao)
    anteriores = travas.ler_numeros_anteriores(TRATADOS / "ordens_servico_tratadas.csv")
    travas.conferir_suspeitas(tratada, exportacao, anteriores, liberar=argumentos.mesmo_assim)

    totais = (f"Entrada: {len(os_bruta)} linhas. Saída: {len(tratada)} linhas. "
              f"Diferença: {len(removidas)} OS duplicadas removidas.")
    print("Limpeza -> " + totais)

    # 3. Indicadores da última semana completa
    capacidade = tecnicos["horas_semana"].sum()
    capacidade_por_esp = tecnicos.groupby("especialidade")["horas_semana"].sum()
    fim_semana = indicadores.momento_da_foto(exportacao)
    inicio_semana = fim_semana - indicadores.UMA_SEMANA
    rotulo = indicadores.rotulo_semana(inicio_semana)

    tem_corretivas = indicadores.tem_corretivas(tratada)
    serie = indicadores.serie_semanal(tratada, equipamentos, capacidade, fim_semana, semanas=SEMANAS_COMPARADAS)
    periodo_12 = indicadores.indicadores_do_periodo(tratada, equipamentos, capacidade, fim_semana, semanas=SEMANAS_COMPARADAS)

    if not tem_corretivas:
        serie, periodo_12 = indicadores.sem_os_indicadores(indicadores.DEPENDEM_DAS_CORRETIVAS, serie, periodo_12)
    tem_preventivas = indicadores.tem_preventivas_feitas(tratada)
    if not tem_preventivas:
        serie, periodo_12 = indicadores.sem_os_indicadores(indicadores.DEPENDEM_DAS_PREVENTIVAS, serie, periodo_12)

    # Falhas que os indicadores não contam por inteiro (sem duração ou com TAG fora do cadastro)
    falhas_ressalva = {
        "semana": indicadores.falhas_com_ressalva(tratada, equipamentos, inicio_semana, fim_semana),
        "periodo": indicadores.falhas_com_ressalva(
            tratada, equipamentos, fim_semana - 12 * indicadores.UMA_SEMANA, fim_semana),
    }

    # Campos vazios ou contraditórios que mexem nos indicadores: vão para o Resumo e o terminal
    # Uma preventiva antiga ainda pesa enquanto couber na maior periodicidade dos planos
    pesa_desde = min(pd.Timestamp(exportacao).normalize() - pd.Timedelta(days=plano["periodicidade_dias"].max()),
                     fim_semana - 12 * indicadores.UMA_SEMANA)
    avisos_dados = ressalvas.textos(tratada, inicio_semana, fim_semana, fim_semana - 12 * indicadores.UMA_SEMANA,
                                    pesa_desde)
    observacoes = ressalvas.observacoes(tratada, fim_semana, exportacao=exportacao)
    if "backlog_semanas" in observacoes:
        avisos_dados.append(f"Backlog. {observacoes['backlog_semanas']}.")
    if not tem_corretivas:
        avisos_dados.insert(0, ressalvas.SEM_CORRETIVAS)
        observacoes = ressalvas.observacoes_sem_corretivas(observacoes)
    if not tem_preventivas:
        avisos_dados.insert(0, ressalvas.SEM_PREVENTIVAS)
        observacoes = ressalvas.observacoes_sem_preventivas(observacoes, tratada)
    exportacao_curta = preventivas.conferir_cobertura(plano, tratada, exportacao)
    if exportacao_curta:
        avisos_dados.append(exportacao_curta["texto"])

    # Inspeções legais (NRs): vencidas, vencendo em 30, 60 e 90 dias e sem vencimento conhecido
    sem_cobertura = exportacao_curta["planos"] if exportacao_curta else ()
    aviso_legais = inspecoes.aviso_da_marcacao(plano)
    if aviso_legais:
        avisos_dados.append(f"Inspeções legais (NRs): {aviso_legais}.")
    legais = inspecoes.tabela_de_vencimentos(plano, tratada, exportacao, sem_cobertura)
    legais_resumo = inspecoes.resumo_dos_vencimentos(legais)

    # Histórico completo: da segunda-feira da primeira OS até o fim da última semana
    primeira = tratada["data_abertura"].min().normalize()
    inicio_hist = primeira - pd.Timedelta(days=primeira.weekday())
    ranking = indicadores.indicadores_por_equipamento(tratada, equipamentos, inicio_hist, fim_semana)

    # Histórico de manutenções: usa o mesmo ranking e o mesmo período do relatório
    dados_historico = historico.montar(tratada, equipamentos, ranking, inicio_hist, fim_semana)

    backlog_lista = indicadores.lista_backlog(tratada, fim_semana)
    backlog_resumo = indicadores.backlog_por_especialidade(backlog_lista, capacidade_por_esp)
    problemas = limpeza.problemas_para_correcao(tratada, removidas)
    problemas_semana = limpeza.problemas_novos(problemas, inicio_semana, fim_semana)

    # O que mais quebra: descrições das corretivas -> componente, problema e ação (Fase 4)
    classificadas = classificador.classificar_os(tratada)
    mais_quebra, sem_componente = classificador.o_que_mais_quebra(classificadas, fim_semana)
    repetidas = (mais_quebra["repetida"] == "Sim").sum()

    # 4. Equipe e preventivas da semana programada
    if escala_semana is None:   # sem escala.csv: a mesma jornada para todos
        jornada = programacao.jornada_da_semana(inicio_programada)
        capacidade_tec = programacao.capacidade_dos_tecnicos(tecnicos, jornada=jornada)
        com_domingo = programacao.trabalha_no_domingo(JORNADA_DIA)
    else:
        jornada = None           # cada técnico tem a sua, em capacidade_tec
        capacidade_tec = programacao.capacidade_pela_escala(tecnicos, escala_semana)
        com_domingo = True       # quem folga no domingo é tratado técnico a técnico
    dias_de_trabalho = programacao.dias_com_equipe(capacidade_tec, inicio_programada, jornada) if com_domingo else None
    no_prazo = tratada[programacao.ainda_no_prazo(tratada, exportacao, inicio_programada)]
    depois = tratada[programacao.prometida_para_depois(tratada, inicio_programada)]
    prev_lista = preventivas.lista_da_semana(plano, tratada, inicio_programada,
                                             planos_no_prazo=set(no_prazo["id_plano"].dropna()),
                                             planos_depois=set(depois["id_plano"].dropna()),
                                             planos_sem_cobertura=sem_cobertura, planos_legais=set(legais["id_plano"]))
    prev_horas = preventivas.horas_por_especialidade(prev_lista, capacidade_por_esp)
    prev_abrir = preventivas.os_para_abrir(prev_lista, inicio_programada, dias_de_trabalho)
    rotulo_proxima = indicadores.rotulo_semana(inicio_programada)

    # 5. Programação da semana: as duas versões, conferidas
    candidatas = programacao.montar_candidatas(tratada, prev_abrir, equipamentos, inicio_programada,
                                               exportacao, com_domingo,
                                               vencimentos_legais=dict(zip(legais["id_plano"], legais["vencimento"])))
    resultados = {
        "Regra simples": programacao.programar_por_regra(candidatas, capacidade_tec, jornada),
        "Otimização": programacao.programar_otimizado(candidatas, capacidade_tec, jornada),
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
    por_dia = programacao.distribuir_por_dia(detalhe, capacidade_tec, inicio_programada, jornada)
    if escala_semana is not None:
        violacoes = programacao.verificar_escala(por_dia, detalhe, capacidade_tec, inicio_programada)
        if violacoes:
            raise ValueError(f"A programação por dia não respeita a escala: {violacoes}")
    avisos = programacao.avisos_de_data(por_dia, candidatas, capacidade_tec, jornada)
    prev_abrir = programacao.datas_das_preventivas(prev_abrir, por_dia, avisos)
    # As que a planilha manda conferir ficam nela e na programação, mas não no arquivo de OS a abrir
    a_conferir = preventivas.a_conferir(prev_lista)
    prev_arquivo = prev_abrir[prev_abrir["id_plano"].isin(preventivas.prontas_para_abrir(prev_lista))]
    paradas = programacao.paradas_para_conferir(tratada, equipamentos, inicio_programada)
    conferir = programacao.dados_para_conferir(tratada, equipamentos, inicio_programada, exportacao, pesa_desde)
    legais_fora = inspecoes.itens_para_decidir(plano, tratada, candidatas, por_dia, nao_programadas, capacidade_tec,
                                               jornada, inicio_programada, exportacao, equipamentos, sem_cobertura)
    # O que está fora da programação e precisa ser cobrado: inspeção sem OS e OS sem peça
    planos_novos = candidatas.loc[candidatas["status"] == "Nova", "id_plano"]
    abrir_legais = inspecoes.os_para_abrir(plano, tratada, exportacao, equipamentos,
                                           ja_tratados={*planos_novos, *legais_fora["id_plano"]})
    sem_peca = pecas.lista_para_cobrar(tratada, plano, equipamentos, inicio_programada, exportacao,
                                       ja_listadas=legais_fora["linha_da_peca"].dropna())
    resumo_pecas = pecas.resumo(tratada, exportacao)
    decisoes = programacao.para_decidir(candidatas, nao_programadas, avisos, paradas, conferir, legais_fora,
                                        ordenadas=[abrir_legais, sem_peca])
    sem_executantes = int(candidatas["sem_executantes"].sum())
    outros = pd.DataFrame([
        {"assunto": decisoes_da_semana.FALHA_REPETIDA, "quantidade": repetidas,
         "onde_ver": "relatório da semana, aba Onde agir primeiro"},
        {"assunto": decisoes_da_semana.CORRIGIR_DADOS, "quantidade": len(problemas_semana),
         "onde_ver": "relatório da semana, aba Corrigir dados"},
    ])
    if sem_executantes:
        aviso = {"assunto": "Informar executantes da OS", "quantidade": sem_executantes,
                 "onde_ver": "coluna 'executantes' vazia ou ausente: contadas como 1 técnico, nenhuma dupla"}
        outros = pd.concat([outros, pd.DataFrame([aviso])], ignore_index=True)
    # Problemas da exportação inteira, e não de uma OS
    da_exportacao = []
    if not tem_preventivas:
        da_exportacao.append({"assunto": decisoes_da_semana.SEM_PREVENTIVAS, "quantidade": 1,
                              "onde_ver": "a exportação não tem nenhuma preventiva concluída: sem a data da última execução, não "
                                          "dá para saber o que venceu. Nenhuma vai para o arquivo de OS a abrir sem essa data"})
    if not tem_corretivas:
        da_exportacao.append({"assunto": decisoes_da_semana.SEM_CORRETIVAS, "quantidade": 1,
                              "onde_ver": "a exportação não tem nenhuma OS corretiva: paradas, defeitos repetidos e causas "
                                          "ficam sem dados no Relatório e no Histórico"})
    if aviso_legais:
        sem_marcacao = int(plano[inspecoes.COLUNA].isna().sum()) if inspecoes.COLUNA in plano.columns else len(plano)
        da_exportacao.append({"assunto": "Marcar inspeções legais (NRs) nos planos", "quantidade": sem_marcacao,
                              "onde_ver": aviso_legais})
    if exportacao_curta:
        da_exportacao.append({"assunto": decisoes_da_semana.SEM_HISTORICO, "quantidade": exportacao_curta["sem_execucao"],
                              "onde_ver": "relatório da semana, aba Preventivas: a exportação tem só "
                                          f"{exportacao_curta['dias']} dias"})
    sem_hora = int(tratada["falha_sem_hora"].sum())
    if sem_hora:
        da_exportacao.append({"assunto": "Exportar as datas com hora", "quantidade": sem_hora,
                              "onde_ver": "relatório da semana, aba Dados (histórico): falhas sem hora, "
                                          + ("MTBF e MTTR maiores que os reais" if calendario.sempre_em_operacao()
                                             else "MTTR menor que o real")})
    if ressalvas.fila_perto_do_corte(tratada, exportacao):
        da_exportacao.append({"assunto": "Exportar todas as OS em aberto", "quantidade": len(backlog_lista),
                              "onde_ver": "relatório da semana, aba Resumo: a fila parece cortada, e o backlog "
                                          "pode ser menor que o real"})
    aviso_tempo = ""
    if alocadas.attrs["sem_prova"]:
        aviso_tempo = (f"O tempo da otimização acabou ({', '.join(alocadas.attrs['sem_prova'])}). A programação respeita "
                       "todas as restrições e as datas prometidas, mas pode existir outra um pouco melhor. Para "
                       "procurar por mais tempo, aumente SEGUNDOS_DA_OTIMIZACAO em src/configuracao.py")
        da_exportacao.append({"assunto": "Programação sem prova de ser a melhor",
                              "quantidade": len(alocadas.attrs["sem_prova"]), "onde_ver": aviso_tempo})
    aviso_escala = ""
    if escala_semana is None:
        aviso_escala = (f"Sem {escala.ARQUIVO}: todos os técnicos foram programados com a mesma jornada, de "
                        f"{' / '.join(f'{h:g}' for h in JORNADA_DIA)} h por dia a partir de segunda. Folga e turno de "
                        "12 h não foram considerados.")
        da_exportacao.append({"assunto": "Informar a escala dos técnicos", "quantidade": len(tecnicos),
                              "onde_ver": aviso_escala})
    elif faltas_na_escala:
        aviso_escala = escala.texto_das_faltas(faltas_na_escala)
        da_exportacao.append({"assunto": "Completar a escala dos técnicos", "quantidade": len(faltas_na_escala),
                              "onde_ver": aviso_escala})
    if da_exportacao:
        outros = pd.concat([pd.DataFrame(da_exportacao), outros], ignore_index=True)
    comparacao_prog = programacao.comparar_versoes(candidatas, resultados)

    # As decisões da semana, com o recomendado e a outra saída. A Programação e o Relatório usam as mesmas
    agenda = decisoes_da_semana.Semana(
        decisoes, outros, candidatas, por_dia, capacidade_tec, programacao.grades_da_semana(capacidade_tec, jornada), tratada,
        plano, equipamentos, prev_lista, legais, mais_quebra, inicio_programada, exportacao)
    decididas = decisoes_da_semana.montar(agenda)

    def gravar_programacao(caminho):
        relatorio.gerar_programacao(caminho, agenda, decididas, comparacao_prog, resumos, VERSAO_RECOMENDADA,
                                    ultimo_dia=6 if com_domingo else 5, com_escala=escala_semana is not None)

    # 6. Relatório da semana
    def gravar_relatorio(caminho):
        relatorio.gerar_relatorio(
            caminho,
            semana={"inicio": inicio_semana, "fim": fim_semana, "ressalvas": falhas_ressalva, "avisos_dados": avisos_dados,
                    "observacoes": observacoes, "historico_desde": preventivas.inicio_da_exportacao(tratada),
                    "aviso_preventivas": exportacao_curta["texto"] if exportacao_curta else "",
                    "aviso_legais": aviso_legais, "arquivo_para_abrir": f"preventivas_para_abrir_{rotulo_proxima}.csv"},
            agenda=agenda,
            decididas=decididas,
            serie=serie,
            periodo_12=periodo_12,
            backlog_resumo=backlog_resumo,
            backlog_lista=backlog_lista,
            problemas=problemas,
            problemas_semana=problemas_semana,
            sem_componente=sem_componente,
        )

    def gravar_historico(caminho):
        relatorio.gerar_historico(caminho, dados_historico, tem_corretivas)

    # 7. Gravar tudo de uma vez: se um arquivo falhar, nenhum é trocado
    def gravar_csv(tabela):
        return lambda caminho: proteger_formulas(tabela).to_csv(caminho, **limpeza.FORMATO_CSV)

    da_semana = [SAIDAS / f"preventivas_para_abrir_{rotulo_proxima}.csv",
                 SAIDAS / f"programacao_{rotulo_proxima}.xlsx",
                 SAIDAS / f"relatorio_pcm_{rotulo}.xlsx",
                 SAIDAS / f"historico_{rotulo}.xlsx"]
    caminho_prev, caminho_prog, caminho_rel, caminho_hist, *_ = entregar([
        (gravar_csv(prev_arquivo), da_semana[0]),
        (gravar_programacao, da_semana[1]),
        (gravar_relatorio, da_semana[2]),
        (gravar_historico, da_semana[3]),
        (gravar_csv(tratada), TRATADOS / "ordens_servico_tratadas.csv"),
        (gravar_csv(log), TRATADOS / "log_limpeza.csv"),
        (gravar_csv(diagnostico), TRATADOS / "diagnostico_entrada.csv"),     # vazios de cada coluna da exportação
    ], guardar=da_semana)

    # 8. Resumo para o programador
    programadas = candidatas[candidatas["numero_os"].isin(alocadas["numero_os"])]
    print(f"\n=== Para o programador: semana {rotulo_proxima} ===")
    print(f"Programação pronta ({VERSAO_RECOMENDADA}): {len(programadas)} OS, "
          f"{programadas['horas_estimadas'].sum():.1f} h, sem violar restrições.")
    total = len(decisoes) + repetidas + len(problemas_semana)
    print(f"Itens para decidir: {total} ({len(decisoes)} na aba 'Uma a uma' de {caminho_prog.name}, "
          f"{quantas(repetidas, 'falha repetida', 'falhas repetidas')} e "
          f"{quantas(len(problemas_semana), 'problema', 'problemas')} de dados).")
    for assunto, quantidade in decisoes["assunto"].value_counts(sort=False).items():
        print(f"  - {assunto}: {quantidade}")
    print(f"  - Analisar falha repetida: {repetidas} (aba 'Onde agir primeiro' do relatório)")
    print(f"  - Corrigir dados no sistema de origem: {len(problemas_semana)} (aba 'Corrigir dados' do relatório)")
    n_decisoes = len(decididas["decisoes"])
    print("Comece pela aba 'Decidir': " + ("1 decisão, com um recomendado." if n_decisoes == 1 else
                                           f"{n_decisoes} decisões, cada uma com um recomendado." if n_decisoes else
                                           "nada para decidir nesta semana."))
    if sem_executantes:
        print(f"AVISO: {sem_executantes} OS sem o número de executantes: "
              f"{'contada' if sem_executantes == 1 else 'contadas'} como de 1 técnico.")
    if a_conferir:
        uma = len(a_conferir) == 1
        print(f"AVISO: {quantas(len(a_conferir), 'preventiva ficou', 'preventivas ficaram')} fora do CSV de OS a abrir: "
              f"{'pode já ter sido feita' if uma else 'podem já ter sido feitas'}. "
              f"{'Confira' if uma else 'Confira cada uma'} antes de abrir (aba Preventivas do relatório).")
    if aviso_tempo:
        print(f"AVISO, programação: {aviso_tempo}.")
    if aviso_escala:
        print(f"AVISO, escala: {aviso_escala}")
    for texto in avisos_dados:
        print(f"AVISO, dados a conferir: {texto}")
    if len(no_prazo):
        uma = len(no_prazo) == 1
        print(f"Fora da programação: {len(no_prazo)} OS {'prometida' if uma else 'prometidas'} antes de {inicio_programada:%d/%m} "
              f"que ainda {'está' if uma else 'estão'} no prazo.")
    if len(depois):
        print(f"Fora da programação: {len(depois)} OS {'prometida' if len(depois) == 1 else 'prometidas'} para depois desta "
              "semana (data mantida).")
    if len(legais):
        contagem = legais_resumo[legais_resumo["quantidade"] > 0]
        print("Inspeções legais (NRs): " + "; ".join(f"{linha.situacao.lower()}: {linha.quantidade}"
                                                     for linha in contagem.itertuples())
              + " (aba 'Inspeções legais (NRs)' do relatório).")
    if resumo_pecas:
        print(f"Falta de peça: {resumo_pecas} (aba 'Decidir').")
    print(f"Preventivas para abrir: {len(prev_arquivo)} ({caminho_prev.name}).")
    print("Horas de preventiva na semana: " + "; ".join(
        f"{linha.especialidade} {linha.horas_necessarias:.1f} h ({linha.ocupacao:.0%} da equipe)" for linha in prev_horas.itertuples()) + ".")
    print(f"Indicadores da semana {rotulo}: {caminho_rel.name}.")
    custo_total = dados_historico["custo_status"].iloc[-1]
    print(f"Histórico de manutenções: {caminho_hist.name} ({custo_total['total_os']} OS, custo de material de "
          f"R$ {relatorio.numero_br(custo_total['custo_material'], 2)}; {custo_total['custo_zero']} com custo zero e "
          f"{custo_total['custo_vazio']} com custo vazio).")

    # 9. Comparação das duas versões (a conferência com o gabarito é "python -m src.conferencia")
    print("\n--- Regra simples x otimização ---")
    print(comparacao_prog.to_string(index=False))
    return (f"{totais} {len(programadas)} OS {'programada' if len(programadas) == 1 else 'programadas'} na semana {rotulo_proxima}, "
            f"{quantas(total, 'item', 'itens')} para decidir.")


def executar():
    """Roda a rotina e registra o começo e o resultado em saidas/execucoes.log."""
    try:
        argumentos = ler_argumentos()   # antes do registro: comando errado ou --help não é uma execução
    except SystemExit as saida:
        if saida.code and sys.stderr is None:   # pythonw.exe: sem janela, ninguém veria a mensagem
            registrar_execucao(SAIDAS, "PAROU", f"opção inválida no comando: {' '.join(sys.argv[1:])}")
        raise
    registrar_inicio(SAIDAS)
    try:
        resumo = main(argumentos)
    except limpeza.ErroDeDados as erro:   # o programador resolve: dado a corrigir ou conferir
        registrar_execucao(SAIDAS, "PAROU", str(erro))
        raise SystemExit(f"ERRO nos dados: {erro}")
    except Exception as erro:             # falha do programa: guarda o detalhe técnico
        registrar_execucao(SAIDAS, "FALHOU", traceback.format_exc())
        raise SystemExit(f"FALHA no programa: {type(erro).__name__}: {erro}\n"
                         f"Nenhum relatório foi trocado. O detalhe está em {SAIDAS / 'execucoes.log'}.")
    registrar_execucao(SAIDAS, "OK", resumo)


if __name__ == "__main__":
    executar()
