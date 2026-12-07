"""Relatórios da trilha de Engenharia de Dados. Os cálculos são os de vagas/relatorios.py (funções puras);
os dados vêm só de gold.dados_vagas e das tabelas dados_*."""

import altair as alt
import pandas as pd
import streamlit as st

from vagas import relatorios as r
from vagas.painel import acoes_dados as ad
from vagas.painel import comum_dados as cd
from vagas.painel import graficos as g
from vagas.painel import ui
from vagas.trilhas.dados import db as dados_db

TITULO = "Relatórios"
PERIODOS = {7: "7 dias", 30: "30 dias", 90: "90 dias", 365: "1 ano", None: "Tudo"}


# --------------------------------------------------------------------------- cálculos puros (testáveis)
def funil_com_conversao(df: pd.DataFrame, hist: pd.DataFrame) -> pd.DataFrame:
    """Funil de candidaturas com a conversão de cada etapa para a anterior."""
    f = r.funil(df, hist).copy()
    anterior = f["vagas"].shift(1)
    f["conversao"] = (f["vagas"] / anterior).where(anterior > 0)
    return f


def compatibilidade_remota(alvo: pd.DataFrame) -> pd.DataFrame:
    """Vagas-alvo por modalidade. Só 'Remoto' é compatível com a preferência."""
    d = r.distribuicao(alvo, "modelo_trabalho", cd.MODALIDADES)
    d["compativel"] = d["categoria"] == "Remoto"
    return d


def categoria_por_senioridade(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame({"categoria": [], "nivel": [], "vagas": []})
    t = df.assign(categoria=df["categoria_cargo"].map(cd.CATEGORIAS),
                  nivel=df["nivel"].map(cd.NIVEIS).fillna("Não informado"))
    return t.groupby(["categoria", "nivel"]).size().reset_index(name="vagas")


def _cartao(titulo: str, icone: str, descricao: str | None = None):
    c = st.container(border=True)
    with c:
        ui.secao(titulo, icone, descricao)
    return c


def _tabela_vagas(df: pd.DataFrame, colunas: dict) -> None:
    config = {"url": st.column_config.LinkColumn("Vaga", display_text="abrir ↗", width="small")}
    for col, rotulo in colunas.items():
        if col == "compatibilidade":
            config[col] = st.column_config.ProgressColumn(rotulo, min_value=0, max_value=100, format="%d")
        elif col.endswith("_em"):
            config[col] = st.column_config.DatetimeColumn(rotulo, format="DD/MM/YYYY")
        else:
            config[col] = st.column_config.Column(rotulo)
    st.dataframe(df[list(colunas) + ["url"]], hide_index=True, width="stretch", column_config=config)


# --------------------------------------------------------------------------- abas
def aba_candidaturas(df: pd.DataFrame, df_cand: pd.DataFrame, hist: pd.DataFrame) -> None:
    s = r.resumo_candidaturas(df_cand, hist)
    if not s["candidaturas"] and not s["interessa"]:
        ui.vazio("Nenhuma candidatura ainda", "Marque interesse e registre candidaturas na página Vagas.", "send")
        return
    pct = lambda x: "—" if x is None else f"{x:.0%}"
    ui.kpis([
        {"rotulo": "Candidaturas", "valor": s["candidaturas"], "icone": "send", "tom": "primario"},
        {"rotulo": "Taxa de resposta", "valor": pct(s["taxa_resposta"]), "icone": "message-square", "tom": "info"},
        {"rotulo": "Candidatura → entrevista", "valor": pct(s["taxa_entrevista"]), "icone": "trending-up", "tom": "info",
         "ajuda": "Das candidaturas, quantas chegaram a entrevista ou proposta."},
        {"rotulo": "Entrevistas", "valor": s["entrevistas"], "icone": "message-square", "tom": "info"},
        {"rotulo": "Propostas", "valor": s["propostas"], "icone": "award", "tom": "sucesso"},
    ])
    f = funil_com_conversao(df_cand, hist)
    with _cartao("Funil de candidaturas", "trending-up", "Quantas vagas chegaram a cada etapa e a conversão da etapa anterior"):
        grafico = alt.Chart(f).mark_bar(cornerRadiusEnd=4, height={"band": 0.6}).encode(
            y=alt.Y("etapa:N", sort=list(f["etapa"]), title=None), x=alt.X("vagas:Q", title="Vagas", axis=alt.Axis(tickMinStep=1)),
            color=alt.value(g.paleta()["series"][0]),
            tooltip=[alt.Tooltip("etapa:N", title="Etapa"), alt.Tooltip("vagas:Q", title="Vagas"),
                     alt.Tooltip("conversao:Q", title="Conversão", format=".0%")]).properties(height=170)
        g.mostrar(grafico, f.assign(conversao=f["conversao"].map(lambda x: "—" if pd.isna(x) else f"{x:.0%}")), "dd-rel-funil")
    por_semana = r.candidaturas_por_semana(df_cand, hist)
    if not por_semana.empty:
        with _cartao("Candidaturas por semana", "calendar"):
            g.mostrar(g.colunas_semanais(por_semana, "candidaturas", "Candidaturas"), por_semana, "dd-rel-cand-sem")


def aba_descartadas(df_cand: pd.DataFrame) -> None:
    desc = r.descartadas(df_cand)
    if desc.empty:
        ui.vazio("Nenhuma vaga descartada", "Quando você descartar vagas, os motivos aparecem aqui.", "trash-2")
        return
    motivos = r.motivos_descarte(desc)
    with _cartao("Motivos de descarte", "trash-2", f"{len(desc)} vaga(s) descartada(s)"):
        g.mostrar(g.barras(motivos, "motivo", "vagas", "Vagas", largura_rotulo=280), motivos, "dd-rel-motivos")
    with _cartao("Descartadas", "clipboard-list", "Restaure uma vaga ou corrija o motivo. Salva na hora."):
        opcoes = cd.MOTIVOS_DESCARTE + [cd.SEM_MOTIVO]
        tabela = pd.DataFrame({
            "id": desc["id"], "restaurar": False, "descartada_em": desc["status_em"], "empresa": desc["empresa"].fillna("—"),
            "titulo": desc["titulo"], "motivo": desc["motivo_descarte"].where(desc["motivo_descarte"].isin(opcoes), cd.SEM_MOTIVO),
            "detalhe": desc["detalhe_descarte"].fillna(""), "compatibilidade": desc["compatibilidade"], "url": desc["url"]}).reset_index(drop=True)
        versao = st.session_state.setdefault("versao-dd-desc", 0)
        editado = st.data_editor(
            tabela, key=f"dd-desc-{versao}", hide_index=True, width="stretch",
            column_order=["restaurar", "descartada_em", "empresa", "titulo", "motivo", "detalhe", "compatibilidade", "url"],
            disabled=["descartada_em", "empresa", "titulo", "compatibilidade", "url"],
            column_config={"restaurar": st.column_config.CheckboxColumn("Restaurar", width="small"),
                           "descartada_em": st.column_config.DatetimeColumn("Descartada em", format="DD/MM/YYYY"),
                           "empresa": "Empresa", "titulo": "Cargo",
                           "motivo": st.column_config.SelectboxColumn("Motivo", options=opcoes, required=True, width="medium"),
                           "detalhe": st.column_config.TextColumn("Detalhe", width="medium"),
                           "compatibilidade": st.column_config.ProgressColumn("Nota", min_value=0, max_value=100, format="%d"),
                           "url": st.column_config.LinkColumn("Vaga", display_text="abrir ↗", width="small")})
        mudou = False
        for antes, depois in zip(tabela.itertuples(), editado.itertuples()):
            if depois.restaurar:
                dados_db.definir_status(antes.id, None)
                mudou = True
            elif depois.motivo != antes.motivo or (depois.detalhe or "") != antes.detalhe:
                dados_db.definir_motivo(antes.id, None if depois.motivo == cd.SEM_MOTIVO else depois.motivo, depois.detalhe)
                mudou = True
        if mudou:
            st.session_state["versao-dd-desc"] += 1
            cd.limpar_cache()
            st.toast("Descartadas atualizadas", icon="💾")
            st.rerun()


def aba_mercado(df: pd.DataFrame, fontes_disp: list[str]) -> None:
    if df.empty:
        ui.vazio("Sem vagas no recorte", "Ajuste o período, o escopo ou as fontes.", "chart-column")
        return
    por_semana = r.vagas_por_semana(df)
    with _cartao("Evolução das vagas coletadas", "trending-up", "Vagas por semana de publicação, por fonte"):
        if por_semana.empty:
            st.caption("Sem datas de publicação no recorte.")
        else:
            g.mostrar(g.colunas_semanais(por_semana, "vagas", "Vagas", cor_por="fonte", dominio=fontes_disp), por_semana, "dd-rel-evolucao")
    e, d = st.columns(2, gap="medium")
    with e, _cartao("Distribuição das notas", "star", "Quantas vagas em cada faixa de 10 pontos"):
        faixas = r.faixas_de_nota(df)
        g.mostrar(g.barras(faixas, "faixa", "vagas", "Vagas", ordenar=False), faixas, "dd-rel-faixas")
    with d, _cartao("Compatibilidade remota", "house", "Só remoto confirmado é compatível com a sua preferência"):
        remota = compatibilidade_remota(df)
        g.mostrar(g.barras(remota, "categoria", "vagas", "Vagas", ordenar=False), remota, "dd-rel-remota")
        total = len(df)
        st.caption(f"**{(df['modelo_trabalho'] == 'remoto').sum()}** de {total} vagas são remotas confirmadas "
                   f"({(df['modelo_trabalho'] == 'remoto').mean():.0%}).")
    e, d = st.columns(2, gap="medium")
    with e, _cartao("Vagas por fonte", "layers", "Quantas vagas, quantas no alvo e a nota média no alvo"):
        pf = r.por_fonte(df)
        if not pf.empty:
            pf["nota_media_alvo"] = pf["nota_media_alvo"].astype("Int64")
            g.mostrar(g.barras(pf, "fonte", "vagas", "Vagas", cor_por="fonte", dominio=fontes_disp), pf, "dd-rel-fontes")
    with d, _cartao("Categoria e senioridade", "database", "Vagas por categoria de cargo e nível"):
        cs = categoria_por_senioridade(df)
        if cs.empty:
            st.caption("Sem dados.")
        else:
            niveis = [cd.NIVEIS[k] for k in ("estagio", "trainee", "junior", "pleno", "senior")] + ["Não informado"]
            grafico = alt.Chart(cs).mark_bar(cornerRadiusEnd=3).encode(
                y=alt.Y("categoria:N", title=None, axis=alt.Axis(labelLimit=200)), x=alt.X("vagas:Q", title="Vagas", axis=alt.Axis(tickMinStep=1)),
                color=alt.Color("nivel:N", scale=g.cores(niveis), legend=alt.Legend(title=None)),
                tooltip=["categoria:N", "nivel:N", "vagas:Q"]).properties(height=170)
            g.mostrar(grafico, cs, "dd-rel-cat-nivel")


def aba_empresas(df: pd.DataFrame) -> None:
    emp = r.empresas(df)
    if emp.empty:
        ui.vazio("Sem empresas no recorte", "Ajuste os filtros.", "building-2")
        return
    with _cartao("Empresas com mais oportunidades", "building-2", "Quantidade de vagas e sua situação em cada empresa"):
        emp = emp.assign(sua_situacao=emp["sua_situacao"].map(lambda s: ad.ROTULO_STATUS.get(s, s)))
        st.dataframe(emp, hide_index=True, width="stretch", column_config={
            "empresa": "Empresa", "vagas": st.column_config.NumberColumn("Vagas", format="%d"),
            "nota_media": st.column_config.NumberColumn("Nota média", format="%d"),
            "ultima_vaga": st.column_config.DatetimeColumn("Última vaga", format="DD/MM/YYYY"), "sua_situacao": "Sua situação"})


# =========================================================================== página
def pagina() -> None:
    if not cd.trilha_pronta(TITULO, "Entenda sua busca, o mercado e onde estão as melhores oportunidades.", "chart-column"):
        return
    vagas, hist = cd.carregar_vagas(), cd.historico()
    if vagas.empty:
        cd.sem_vagas()
        return
    fontes_disp = sorted(set(vagas["fonte"]))
    with st.container(border=True):
        f1, f2, f3, f4 = st.columns([1.1, 1.4, 1.8, 1.8], vertical_alignment="bottom")
        dias = f1.selectbox("Período", list(PERIODOS), index=2, format_func=PERIODOS.get, key="dr-dias")
        escopo = f2.segmented_control("Vagas", ["Vagas-alvo", "Todas"], default="Vagas-alvo", key="dr-escopo",
                                      help="Vagas-alvo = estágio, trainee ou júnior nos cargos de dados. 'Todas' inclui relacionadas, pleno e sênior.")
        fontes = f3.multiselect("Fontes", fontes_disp, placeholder="Todas", key="dr-fontes", format_func=lambda f: ui.FONTE_UI.get(f, (f,))[0])
        modelos = f4.multiselect("Modalidade", list(cd.MODALIDADES), format_func=cd.MODALIDADES.get, placeholder="Todas", key="dr-modelos")
    df = r.filtrar(vagas, dias=dias, so_alvo=escopo != "Todas", fontes=fontes, modelos=modelos)
    df_cand = r.filtrar(vagas, dias=dias, so_alvo=False, fontes=fontes, modelos=modelos)    # candidaturas e descartes valem fora do alvo
    st.caption(f"**{len(df)}** vagas no recorte · o período considera a data de publicação "
               "(vagas que você marcou no período também entram).")
    abas = st.tabs([":material/send: Candidaturas", ":material/delete: Descartadas", ":material/trending_up: Mercado",
                    ":material/apartment: Empresas"])
    with abas[0]:
        aba_candidaturas(df, df_cand, hist)
    with abas[1]:
        aba_descartadas(df_cand)
    with abas[2]:
        aba_mercado(df, fontes_disp)
    with abas[3]:
        aba_empresas(df)
