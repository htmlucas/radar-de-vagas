"""Visão geral da trilha de Engenharia de Dados: o resumo para abrir o dia.

Vagas relacionadas, pleno e sênior NÃO entram nos números da trilha (ficam num cartão à parte).
Só remoto confirmado conta como compatível com a preferência: modalidade não informada, híbrido e presencial, não.
"""

import pandas as pd
import streamlit as st

from vagas import relatorios as r
from vagas.painel import comum_dados as cd
from vagas.painel import graficos, logica, ui
from vagas.painel.navegacao import ir_para

TITULO, DESCRICAO = "Visão geral", "Resumo da sua busca por vagas de Engenharia de Dados"


def distribuicao_notas(alvo: pd.DataFrame) -> pd.DataFrame:
    """Alta, média e baixa (e sem nota) entre as vagas-alvo."""
    rotulos = alvo["compatibilidade"].map(lambda n: logica.classificar_nota(n)[0]) if not alvo.empty else pd.Series(dtype=str)
    contagem = rotulos.value_counts()
    ordem = [x for x in ("Alta", "Média", "Baixa", "Sem nota") if x in contagem.index] or ["Alta", "Média", "Baixa"]
    return pd.DataFrame({"categoria": ordem, "vagas": [int(contagem.get(x, 0)) for x in ordem]})


def distribuicao_fontes(alvo: pd.DataFrame) -> pd.DataFrame:
    if alvo.empty:
        return pd.DataFrame({"categoria": [], "vagas": []})
    nomes = alvo["fonte"].map(lambda f: ui.FONTE_UI.get(f, (f,))[0])
    c = nomes.value_counts()
    return pd.DataFrame({"categoria": list(c.index), "vagas": [int(v) for v in c.values]})


def indicadores(df: pd.DataFrame) -> dict:
    """Todos os números da página, num só lugar (testável sem Streamlit)."""
    alvo, remotas = cd.alvo_ativas(df), cd.remotas_compativeis(df)
    fora = df[~df["alvo"]]
    return {
        "coletadas": len(df), "alvo": len(alvo), "remotas": len(remotas),
        "novas": int((alvo["status"] == "nova").sum()),
        "em_andamento": int(df["status"].isin(cd.EM_ANDAMENTO).sum()),
        "entrevistas": int((df["status"] == "entrevista").sum()),
        "relacionadas": int((df["categoria_cargo"] == "relacionada").sum()),
        "pleno_senior": int(fora["nivel"].isin(["pleno", "senior"]).sum()),
        "descartadas": int((df["status"] == "descartada").sum()),
        "fontes": sorted(set(df["fonte"])),
    }


def _grafico(titulo: str, icone: str, descricao: str, dados: pd.DataFrame, chave: str) -> None:
    with st.container(border=True):
        ui.secao(titulo, icone, descricao)
        if dados.empty or int(dados["vagas"].sum()) == 0:
            ui.vazio("Sem dados", "Ainda não há vagas-alvo para mostrar.", "chart-column")
        else:
            graficos.mostrar(graficos.barras(dados, "categoria", "vagas", "Vagas"), dados, chave)


def pagina() -> None:
    if not cd.trilha_pronta(TITULO, DESCRICAO, "layout-dashboard"):
        return
    df = cd.carregar_vagas()
    if df.empty:
        cd.sem_vagas()
        return
    n = indicadores(df)
    alvo = cd.alvo_ativas(df)

    ui.kpis([
        {"rotulo": "Vagas coletadas", "valor": n["coletadas"], "icone": "radar", "tom": "primario",
         "detalhe": f"em {len(n['fontes'])} fonte(s)"},
        {"rotulo": "Vagas-alvo", "valor": n["alvo"], "icone": "target", "tom": "primario",
         "detalhe": "estágio, trainee ou júnior",
         "ajuda": "Engenharia de Dados, Analytics Engineer e Dev ETL em estágio, trainee, júnior ou nível não informado, "
                  "sem as descartadas. Vagas relacionadas, pleno e sênior ficam de fora."},
        {"rotulo": "Remotas compatíveis", "valor": n["remotas"], "icone": "house", "tom": "sucesso",
         "detalhe": f"{n['remotas'] / max(n['alvo'], 1):.0%} das vagas-alvo",
         "ajuda": "Só remoto confirmado conta. Modalidade não informada, híbrida e presencial não são compatíveis."},
        {"rotulo": "Vagas novas", "valor": n["novas"], "icone": "sparkles", "tom": "info", "detalhe": "alvo, ainda sem avaliação"},
        {"rotulo": "Candidaturas em andamento", "valor": n["em_andamento"], "icone": "send", "tom": "info",
         "detalhe": f"{n['entrevistas']} em entrevista" if n["entrevistas"] else "nenhuma entrevista ainda"},
    ])

    e, d = st.columns(2, gap="medium")
    with e:
        _grafico("Distribuição por nota", "star", "Vagas-alvo por faixa: alta ≥ 75, média 60–74, baixa < 60",
                 distribuicao_notas(alvo), "dd-notas")
    with d:
        _grafico("Distribuição por fonte", "layers", "Vagas-alvo por fonte (a cópia mostrada de cada vaga)",
                 distribuicao_fontes(alvo), "dd-fontes")
    e, d = st.columns(2, gap="medium")
    with e:
        _grafico("Distribuição por categoria", "database", "Só cargos-alvo: relacionadas não entram",
                 r.distribuicao(alvo, "categoria_cargo", {k: cd.CATEGORIAS[k] for k in cd.CATEGORIAS_ALVO}), "dd-categorias")
    with d:
        _grafico("Distribuição por senioridade", "award", "Vagas-alvo por nível",
                 r.distribuicao(alvo, "nivel", {k: cd.NIVEIS[k] for k in ("estagio", "trainee", "junior")}), "dd-niveis")

    e, d = st.columns([1, 1.7], gap="medium")
    with e, st.container(border=True):
        ui.secao("Fora do alvo", "circle-alert", "Coletadas, mas não são oportunidades-alvo")
        st.html(ui.lista_itens([f"{n['relacionadas']} relacionada(s): cargo de dados só pela descrição",
                                f"{n['pleno_senior']} de nível pleno ou sênior",
                                f"{n['descartadas']} descartada(s) por você"], "circle-dot", "neutro"))
        if st.button("Ver vagas", icon=":material/arrow_forward:", type="tertiary", key="dd-vg-ver"):
            ir_para("dados_vagas")
    with d, st.container(border=True):
        ui.secao("Últimas execuções da coleta", "activity", "Quantas vagas entraram na trilha e se houve erro")
        ex = cd.execucoes()
        if ex.empty:
            ui.vazio("Nenhuma execução registrada", "Aparece aqui depois da primeira coleta da trilha.", "activity")
        else:
            ex = ex.head(8).copy()
            ex["situacao"] = [cd.situacao_execucao(e_)[0] for e_ in ex.to_dict("records")]
            ex["iniciada_em"] = pd.to_datetime(ex["iniciada_em"], utc=True).dt.tz_convert(cd.FUSO)
            st.dataframe(ex[["iniciada_em", "fonte", "situacao", "qtd_coletada", "qtd_nova", "erro"]], hide_index=True,
                         width="stretch", column_config={
                "iniciada_em": st.column_config.DatetimeColumn("Quando", format="DD/MM/YYYY HH:mm"), "fonte": "Fonte",
                "situacao": "Situação", "qtd_coletada": st.column_config.NumberColumn("Na trilha", format="%d"),
                "qtd_nova": st.column_config.NumberColumn("Novas", format="%d"), "erro": "Detalhe"})
