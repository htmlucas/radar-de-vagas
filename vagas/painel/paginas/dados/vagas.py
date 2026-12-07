"""Vagas da trilha de Engenharia de Dados: busca, filtros e lista (remoto por padrão)."""

from datetime import date

import pandas as pd
import streamlit as st

from vagas.painel import acoes_dados as ad
from vagas.painel import comum_dados as cd
from vagas.painel import logica, ui
from vagas.painel.horario import adicionada_ao_radar
from vagas.painel.logica import FUSO, ORDENACOES, SEM_MODALIDADE, Filtros
from vagas.painel.seletor_dia import seletor_de_dia

TITULO = "Vagas"
POR_BLOCO = 25
ROTULO_MODALIDADE = {**cd.MODALIDADES, SEM_MODALIDADE: "Não informada"}
ROTULO_NIVEL = {**cd.NIVEIS, SEM_MODALIDADE: "Não informado"}
FAIXAS = ["Alta", "Média", "Baixa", "Sem nota"]
PERIODOS = {7: "Últimos 7 dias", 30: "Últimos 30 dias", 90: "Últimos 90 dias", 365: "Último ano", None: "Qualquer data"}

# O padrão é o que você pediu para o dia a dia: só remoto, só vagas-alvo e sem as descartadas.
MODOS = {"dia": "Por dia", "periodo": "Por período"}      # igual à página Vagas da trilha Laravel
PADRAO = {"dv_modo": "dia", "dv_dia": None, "dv_busca": "", "dv_todas": False, "dv_modal": ["remoto"], "dv_cat": [], "dv_nivel": [], "dv_nota": [],
          "dv_conf": [], "dv_eleg": [], "dv_status": [s for s in cd.STATUS if s != "descartada"], "dv_fontes": [],
          "dv_dias": None, "dv_ordem": "compatibilidade"}


def restaurar_padrao(dia: date | None = None) -> None:
    for chave, valor in PADRAO.items():
        st.session_state[chave] = list(valor) if isinstance(valor, list) else valor
    st.session_state["dv_dia"] = dia


def filtros_de(estado: dict) -> dict:
    return {k: estado[k] for k in PADRAO}


def filtrar(df: pd.DataFrame, f: dict, agora: pd.Timestamp | None = None) -> pd.DataFrame:
    """Aplica os filtros da página. Reaproveita logica.filtrar_vagas e acrescenta categoria, nota, confiança e elegibilidade."""
    if df.empty:
        return df
    por_dia = f.get("dv_modo") == "dia"                      # "Por dia": dia em que entrou no radar; "Por período": data de publicação
    base = Filtros(busca=f["dv_busca"], so_perfil=not f["dv_todas"], dias=None if por_dia else f["dv_dias"],
                   dia=f.get("dv_dia") if por_dia else None, modalidades=list(f["dv_modal"]),
                   niveis=list(f["dv_nivel"]), fontes=list(f["dv_fontes"]), status=list(f["dv_status"]))
    r = logica.filtrar_vagas(df, base, agora)
    if f["dv_cat"]:
        r = r[r["categoria_cargo"].isin(f["dv_cat"])]
    if f["dv_nota"]:
        r = r[r["compatibilidade"].map(lambda n: logica.classificar_nota(n)[0]).isin(f["dv_nota"])]
    if f["dv_conf"]:
        r = r[r["confianca_nivel"].isin(f["dv_conf"])]
    if f["dv_eleg"]:
        r = r[r["elegibilidade"].isin(f["dv_eleg"])]
    return r


def _seletor_de_data(df: pd.DataFrame, dia_padrao: date) -> None:
    """Mesma linha da página Laravel: ver por dia de entrada no radar (padrão) ou por período de publicação."""
    m, resto = st.columns([3.6, 6.3], vertical_alignment="bottom")
    m.segmented_control("Ver vagas", list(MODOS), key="dv_modo", format_func=MODOS.get, required=True,
                        help="Por dia: as vagas que o radar encontrou em um dia. Por período: pela data de publicação da vaga.")
    if st.session_state["dv_modo"] != "dia":
        resto.selectbox("Publicadas", list(PERIODOS), key="dv_dias", format_func=PERIODOS.get)
        return
    if st.session_state.get("dv_dia") is None:
        st.session_state["dv_dia"] = dia_padrao
    escopo = df if st.session_state["dv_todas"] else df[df["alvo"]]
    seletor_de_dia(escopo, "dv_dia", "dv_dia_cal")


def _barra(df: pd.DataFrame, dia_padrao: date) -> dict:
    with st.container(border=True):
        c1, c2, c3 = st.columns([6, 2.4, 1.5], vertical_alignment="bottom")
        c1.text_input("Buscar", key="dv_busca", icon=":material/search:", label_visibility="collapsed",
                      placeholder="Buscar por cargo, empresa ou tecnologia (ex.: Spark, Airflow, Acme)")
        c2.selectbox("Ordenar por", list(ORDENACOES), key="dv_ordem", label_visibility="collapsed",
                     format_func=lambda k: ORDENACOES[k][0])
        c3.button("Limpar", icon=":material/filter_alt_off:", on_click=restaurar_padrao, args=(dia_padrao,), width="stretch",
                  help="Volta para o padrão: só remoto, só vagas-alvo, sem descartadas")
        _seletor_de_data(df, dia_padrao)
        r1, r2 = st.columns([3.3, 5], vertical_alignment="bottom")
        r1.pills("Modalidade", list(ROTULO_MODALIDADE), selection_mode="multi", key="dv_modal",
                 format_func=ROTULO_MODALIDADE.get, wrap=True,
                 help="Padrão: só remoto confirmado. Híbrido, presencial e 'não informada' ficam à parte.")
        r2.pills("Status", cd.STATUS, selection_mode="multi", key="dv_status", format_func=ad.ROTULO_STATUS.get, wrap=True)
        s1, s2 = st.columns([3.3, 5], vertical_alignment="bottom")
        s1.pills("Nota", FAIXAS, selection_mode="multi", key="dv_nota", wrap=True)
        s2.toggle("Mostrar todas (inclui relacionadas, pleno e sênior)", key="dv_todas",
                  help="Desligado: só as vagas-alvo (estágio, trainee, júnior ou nível não informado).")
        with st.expander("Mais filtros", icon=":material/tune:"):
            m1, m2, m3 = st.columns(3)
            m1.multiselect("Categoria", list(cd.CATEGORIAS), key="dv_cat", format_func=cd.CATEGORIAS.get, placeholder="Todas")
            m2.multiselect("Senioridade", list(ROTULO_NIVEL), key="dv_nivel", format_func=ROTULO_NIVEL.get, placeholder="Todas")
            fontes = sorted({f for fs in df["fontes"] for f in fs})
            m3.multiselect("Fonte", fontes, key="dv_fontes", placeholder="Todas", format_func=lambda f: ui.FONTE_UI.get(f, (f,))[0])
            n1, n2 = st.columns(2)
            n1.multiselect("Confiança", list(cd.CONFIANCA), key="dv_conf", format_func=cd.CONFIANCA.get, placeholder="Todas")
            n2.multiselect("Elegibilidade", list(cd.ELEGIBILIDADE), key="dv_eleg", format_func=cd.ELEGIBILIDADE.get, placeholder="Todas")
    return filtros_de(st.session_state)


def _info_vaga(v: dict) -> str:
    modal, ic_modal = ui.MODALIDADE_UI.get(v.get("modelo_trabalho"), ui.MODALIDADE_UI[None])
    local = f'<span>·</span><span>{ui.esc(v["localizacao"])}</span>' if v.get("localizacao") else ""
    fontes = v.get("fontes") or [v["fonte"]]
    nomes = ", ".join(ui.FONTE_UI.get(f, (f,))[0] for f in fontes)
    rotulo_data = "Recebida por e-mail" if v.get("so_titulo") else "Publicada"
    partes = [
        f'<div class="rv-vaga-tit"><a href="{ui.url_segura(v["url"])}" target="_blank" rel="noopener noreferrer">{ui.esc(v["titulo"])}</a></div>',
        f'<div class="rv-vaga-emp">{ui.icone("building-2", 15, "#4b5563")}<span>{ui.esc(v.get("empresa") or "Empresa não identificada")}</span>{local}</div>',
        f'<div class="rv-badges">{ui.badge_status(v["status"])}{ui.badge(modal, "neutro", ic_modal)}'
        f'{ui.badge(ad.rotulo_nivel(v.get("nivel")), "neutro", "award")}{ad.badge_categoria(v.get("categoria_cargo"))}'
        f'{ad.badge_confianca(v.get("confianca_nivel")) if v.get("confianca_nivel") else ""}{ad.badge_elegibilidade(v.get("elegibilidade"))}</div>',
        ui.chips(v.get("tecnologias"), maximo=8),
        '<div class="rv-metas">' + ui.meta("calendar", f"{rotulo_data} {cd.quando(v.get('publicada_em'))}")
        + ui.meta("radar", adicionada_ao_radar(v.get("primeira_coleta")))
        + ui.meta("layers", ui.esc(nomes))
        + (ui.meta("clock", f"{ui.STATUS_UI[v['status']][0]} {cd.quando(v.get('status_em'))}") if v["status"] != "nova" else "") + "</div>",
    ]
    if v.get("alertas"):
        partes.append(f'<div class="rv-aviso">{ui.icone("triangle-alert", 14, "#b45309")}<span>{ui.esc(" · ".join(v["alertas"][:2]))}</span></div>')
    if v.get("so_titulo"):
        partes.append(f'<div class="rv-aviso">{ui.icone("mail", 14, "#b45309")}<span>Veio de um alerta por e-mail, só com o título: '
                      "confirme os requisitos na vaga.</span></div>")
    if v["status"] == "descartada":
        partes.append(f'<div class="rv-aviso" style="color:#4b5563">{ui.icone("trash-2", 14, "#4b5563")}'
                      f'<span>Descartada: {ui.esc(v.get("motivo_descarte") or "sem motivo registrado")}</span></div>')
    return "".join(partes)


def card_vaga(v: dict, indice: int) -> None:
    rotulo, tom = logica.classificar_nota(v.get("compatibilidade"))
    with st.container(border=True, key=f"vaga-dd-{indice}"):
        c_nota, c_info, c_acoes = st.columns([1.05, 6.2, 1.9], gap="medium")
        c_nota.html(ui.nota_bloco(v.get("compatibilidade"), rotulo, tom))
        c_info.html(_info_vaga(v))
        with c_acoes:
            ad.acoes_rapidas(v, "dv")


def pagina() -> None:
    if not cd.trilha_pronta(TITULO, "Oportunidades de Engenharia de Dados encontradas pelo radar.", "briefcase-business"):
        return
    df = cd.carregar_vagas()
    if df.empty:
        cd.sem_vagas()
        return
    dia_padrao = logica.dia_padrao(df)
    if "dv_ordem" not in st.session_state:
        restaurar_padrao(dia_padrao)
    filtros = _barra(df, dia_padrao)
    resultado = logica.ordenar(filtrar(df, filtros), filtros["dv_ordem"])
    ativas = cd.alvo_ativas(df)
    st.caption(f"{len(df)} vagas no radar · **{len(ativas)}** vagas-alvo · **{int((ativas['modelo_trabalho'] == 'remoto').sum())}** remotas compatíveis")

    if filtros["dv_modo"] == "dia" and filtros["dv_dia"]:
        hoje = pd.Timestamp.now(tz=FUSO).date()
        dia = filtros["dv_dia"]
        ui.secao(f"Vagas encontradas em {dia:%d/%m/%Y}" + (" (hoje)" if dia == hoje else ""), "calendar")
        if dia == dia_padrao and dia_padrao != hoje:
            st.caption("O radar ainda não encontrou vagas hoje: mostrando o último dia com vagas.")

    assinatura = repr(sorted(filtros.items(), key=str))
    if st.session_state.get("dv_assinatura") != assinatura:
        st.session_state["dv_assinatura"], st.session_state["dv_limite"] = assinatura, POR_BLOCO
    limite = st.session_state["dv_limite"]

    if resultado.empty:
        ui.vazio("Nenhuma vaga com esses filtros",
                 "Por padrão só aparecem as vagas-alvo <b>remotas</b> do dia. Escolha outro dia, troque para <b>Por período</b>, "
                 "inclua outras modalidades, ligue <b>Mostrar todas</b> ou clique em <b>Limpar</b>.", "search")
        return
    st.caption(f"**{len(resultado)}** vaga(s) · ordenadas por {ORDENACOES[filtros['dv_ordem']][0].lower()}")
    for i, (_, v) in enumerate(resultado.head(limite).iterrows()):
        card_vaga(v.to_dict(), i)
    if len(resultado) > limite:
        st.caption(f"Mostrando {limite} de {len(resultado)} vagas.")
        st.button(f"Mostrar mais {min(POR_BLOCO, len(resultado) - limite)}", icon=":material/expand_more:", width="stretch",
                  on_click=lambda: st.session_state.update(dv_limite=st.session_state["dv_limite"] + POR_BLOCO))
