"""Candidaturas da trilha de Engenharia de Dados: acompanhar, mudar status, observar, descartar e ver o histórico.

Grava só pelas funções de vagas/trilhas/dados/db.py (tabelas dados_*).
"""

import pandas as pd
import streamlit as st

from vagas import relatorios as r
from vagas.painel import acoes_dados as ad
from vagas.painel import comum_dados as cd
from vagas.painel import logica, ui
from vagas.painel.paginas.candidaturas import preparar          # função pura da página Laravel (só lê DataFrame)
from vagas.trilhas.dados import db as dados_db

TITULO = "Candidaturas"
PRIORIDADE = {"interessa": 0, "candidatei": 1, "entrevista": 1, "proposta": 1, "recusado": 1, "nova": 2}


def _versao(nome: str) -> int:
    return st.session_state.setdefault(f"versao-dd-{nome}", 0)


def _salvou(nome: str, mensagem: str) -> None:
    st.session_state[f"versao-dd-{nome}"] += 1
    cd.limpar_cache()
    st.toast(mensagem, icon="💾")
    st.rerun()


def tabela_editavel(cands: pd.DataFrame) -> None:
    """Andamento e Observação salvam na hora (pela trilha de dados)."""
    rotulo = {s: ad.ROTULO_STATUS[s] for s in cd.CANDIDATURA}
    status_de = {v: k for k, v in rotulo.items()}
    c = preparar(cands)
    tabela = pd.DataFrame({
        "id": c["id"], "empresa": c["empresa"].fillna("—"), "titulo": c["titulo"], "andamento": c["status"].map(rotulo),
        "proxima_acao": c["proxima_acao"], "candidatou_em": c["candidatou_em"], "ultima_mov": c["status_em"],
        "dias_sem_retorno": c["dias_sem_retorno"], "nota": c["nota"].fillna(""), "url": c["url"]}).reset_index(drop=True)
    editado = st.data_editor(
        tabela, key=f"dd-cand-{_versao('cand')}", hide_index=True, width="stretch",
        column_order=["empresa", "titulo", "andamento", "proxima_acao", "candidatou_em", "ultima_mov", "dias_sem_retorno", "nota", "url"],
        disabled=["empresa", "titulo", "proxima_acao", "candidatou_em", "ultima_mov", "dias_sem_retorno", "url"],
        column_config={
            "empresa": st.column_config.TextColumn("Empresa", width=150), "titulo": st.column_config.TextColumn("Cargo", width=260),
            "andamento": st.column_config.SelectboxColumn("Status", options=list(rotulo.values()), required=True, width=120),
            "proxima_acao": st.column_config.TextColumn("Próxima ação", width=240),
            "candidatou_em": st.column_config.DatetimeColumn("Candidatura", format="DD/MM/YYYY"),
            "ultima_mov": st.column_config.DatetimeColumn("Última movimentação", format="DD/MM/YYYY"),
            "dias_sem_retorno": st.column_config.NumberColumn("Dias sem retorno", format="%d"),
            "nota": st.column_config.TextColumn("Observação", width="large"),
            "url": st.column_config.LinkColumn("Vaga", display_text="abrir ↗", width="small")})
    mudou = False
    for antes, depois in zip(tabela.itertuples(), editado.itertuples()):
        if depois.andamento != antes.andamento:
            dados_db.definir_status(antes.id, status_de[depois.andamento])
            mudou = True
        if (depois.nota or "") != antes.nota:
            dados_db.definir_nota(antes.id, depois.nota or "")
            mudou = True
    if mudou:
        _salvou("cand", "Candidaturas atualizadas")


def _gerenciar(df: pd.DataFrame) -> None:
    """Qualquer vaga marcada (ou vaga-alvo): status, motivo de descarte, observação e histórico."""
    with st.container(border=True):
        ui.secao("Gerenciar uma vaga", "clipboard-list", "Mude o status (incluindo descartar com motivo), anote e veja o histórico.")
        opcoes = df[(df["status"] != "nova") | (df["alvo"])].copy()
        if opcoes.empty:
            ui.vazio("Nenhuma vaga para gerenciar", "Quando houver vagas-alvo ou marcadas, escolha uma aqui.", "inbox")
            return
        opcoes["prio"] = opcoes["status"].map(PRIORIDADE).fillna(3)
        opcoes = opcoes.sort_values(["prio", "compatibilidade"], ascending=[True, False])
        ids = list(opcoes["id"])
        rotulos = {x.id: f"{ad.ROTULO_STATUS[x.status]} · {x.titulo} — {x.empresa or 'Empresa não identificada'}" for x in opcoes.itertuples()}
        vid = st.selectbox("Vaga", ids, format_func=rotulos.get, key="dd-gerenciar")
        ad.status_e_historico(opcoes[opcoes["id"] == vid].iloc[0].to_dict(), prefixo="dg")


def pagina() -> None:
    if not cd.trilha_pronta(TITULO, "Acompanhe cada processo e saiba qual é o próximo passo.", "send"):
        return
    df = cd.carregar_vagas()
    if df.empty:
        cd.sem_vagas()
        return
    hist = cd.historico()
    cands = r.minhas_candidaturas(df, hist)

    if cands.empty:
        ui.vazio("Nenhuma candidatura registrada",
                 "Na página <b>Vagas</b>, use o botão de enviar (✈) para registrar uma candidatura. Ela aparece aqui com o próximo passo.", "send")
    else:
        s = r.resumo_candidaturas(df, hist)
        c = preparar(cands)
        sem_retorno = int((c["dias_sem_retorno"].fillna(0) >= r.DIAS_PARA_COBRAR).sum())
        ui.kpis([
            {"rotulo": "Candidaturas", "valor": s["candidaturas"], "icone": "send", "tom": "primario"},
            {"rotulo": "Taxa de resposta", "valor": "—" if s["taxa_resposta"] is None else f"{s['taxa_resposta']:.0%}",
             "icone": "message-square", "tom": "info", "ajuda": "Candidaturas com retorno (entrevista, proposta ou recusa)."},
            {"rotulo": "Entrevistas", "valor": s["entrevistas"], "icone": "message-square", "tom": "info"},
            {"rotulo": "Propostas", "valor": s["propostas"], "icone": "award", "tom": "sucesso"},
            {"rotulo": "Sem retorno há 7+ dias", "valor": sem_retorno, "icone": "hourglass",
             "tom": "atencao" if sem_retorno else "sucesso", "detalhe": "hora de cobrar" if sem_retorno else "nenhuma atrasada"},
        ])
        with st.container(border=True):
            ui.secao("Minhas candidaturas", "clipboard-list", "Edite <b>Status</b> e <b>Observação</b> direto na tabela. Salva na hora.")
            tabela_editavel(cands)

    inter = r.interessadas_pendentes(df, hist)
    with st.container(border=True):
        ui.secao("Interessei, mas ainda não me candidatei", "star", "Vagas marcadas com interesse esperando sua candidatura.")
        if inter.empty:
            ui.vazio("Nenhuma vaga parada", "Marque vagas com a estrela na página Vagas para separá-las aqui.", "star")
        for _, v in inter.iterrows():
            rotulo, tom = logica.classificar_nota(v["compatibilidade"])
            c1, c2, c3 = st.columns([1, 6, 2.4], vertical_alignment="center")
            c1.html(ui.nota_bloco(v["compatibilidade"], rotulo, tom, compacto=True))
            c2.html(f'<div class="rv-linha-tit"><a href="{ui.url_segura(v["url"])}" target="_blank" rel="noopener noreferrer">'
                    f'{ui.esc(v["titulo"])}</a></div><div class="rv-linha-sub">{ui.esc(v.get("empresa") or "Empresa não identificada")}'
                    f' · marcada {cd.quando(v["marcada_em"])}</div>')
            with c3, st.container(horizontal=True, gap="small"):
                st.button("Candidatei", key=f"dd-int-c-{v['id']}", icon=":material/send:", type="primary",
                          on_click=ad.mudar_status, args=(v["id"], "candidatei"))
                if st.button("", key=f"dd-int-d-{v['id']}", icon=":material/visibility:", help="Detalhes"):
                    ad.dialogo_detalhes(v.to_dict())
    _gerenciar(df)
