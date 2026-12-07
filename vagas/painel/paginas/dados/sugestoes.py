"""Sugestões de currículo para Engenharia de Dados: orientação por vaga, só com fatos confirmados no perfil.

(As regras ficam em vagas/trilhas/dados/sugestoes.py; aqui é só a apresentação. Sem IA e sem custo.)
Mostra sempre o nível de cada evidência: experiência profissional, projeto pessoal, laboratório ou em estudo.
"""

import pandas as pd
import streamlit as st

from vagas.painel import comum_dados as cd
from vagas.painel import logica, ui
from vagas.trilhas.dados import sugestoes

TITULO = "Sugestões de currículo"
PRIORIDADE = {"interessa": 0, "candidatei": 1, "entrevista": 1, "proposta": 1, "recusado": 1, "nova": 2}
TOM_EVIDENCIA = {"profissional": "sucesso", "aws_generica": "sucesso", "projeto": "primario", "laboratorio": "info",
                 "estudo": "atencao", "nenhuma": "erro"}


def opcoes(df: pd.DataFrame) -> pd.DataFrame:
    """Vagas que fazem sentido adaptar: vagas-alvo ou que você marcou (sem descartadas)."""
    f = df[(df["alvo"] | (df["status"] != "nova")) & (df["status"] != "descartada")].copy()
    f["prio"] = f["status"].map(PRIORIDADE).fillna(3)
    return f.sort_values(["prio", "compatibilidade"], ascending=[True, False])


def _copiavel(texto: str) -> None:
    st.code(texto, language=None, wrap_lines=True)


def _coluna_vaga(v: dict, analise: dict) -> None:
    rotulo, tom = logica.classificar_nota(v.get("compatibilidade"))
    modal, ic = ui.MODALIDADE_UI.get(v.get("modelo_trabalho"), ui.MODALIDADE_UI[None])
    with st.container(border=True):
        c1, c2 = st.columns([1, 3.2], vertical_alignment="center")
        c1.html(ui.nota_bloco(v.get("compatibilidade"), rotulo, tom))
        c2.html(f'<div class="rv-vaga-tit">{ui.esc(v["titulo"])}</div>'
                f'<div class="rv-vaga-emp">{ui.icone("building-2", 15, "#4b5563")}{ui.esc(v.get("empresa") or "Empresa não identificada")}</div>'
                f'<div class="rv-badges">{ui.badge_status(v["status"])}{ui.badge(modal, "neutro", ic)}</div>')
        st.link_button("Abrir vaga original", v["url"], icon=":material/open_in_new:", width="stretch")
        ui.secao("O que a vaga pede e o que você comprova", "list-checks")
        if not analise["requisitos"]:
            st.caption("Nenhuma tecnologia identificada. Cole a descrição completa abaixo.")
        for grupo, rotulo_grupo in sugestoes.GRUPOS:
            itens = [r for r in analise["requisitos"] if r["grupo"] == grupo]
            if itens:
                st.html(f'<div class="rv-secao-desc" style="margin-top:8px">{rotulo_grupo}</div><div class="rv-badges">'
                        + "".join(ui.badge(f'{r["nome"]} · {r["rotulo"].split(":")[0]}', TOM_EVIDENCIA[r["nivel"]],
                                           "check" if r["nivel"] in ("profissional", "aws_generica", "projeto", "laboratorio") else "circle-alert",
                                           "; ".join(r["origens"]) or None) for r in itens) + "</div>")
        if analise["alertas"]:
            st.html(ui.lista_itens(analise["alertas"], "triangle-alert", "atencao"))
    with st.container(border=True):
        ui.secao("Descrição completa", "file-text", "Opcional, mas deixa tudo mais preciso (Adzuna e e-mail vêm resumidos).")
        st.text_area("Descrição completa da vaga", key=f"dd-desc-{v['id']}", height=140, label_visibility="collapsed",
                     placeholder="Abra a vaga original, copie a descrição e cole aqui. Depois tecle Ctrl+Enter.")
        if not analise["usou_descricao_completa"]:
            st.caption("Sem a descrição completa, as sugestões usam só o que o radar coletou.")


def _coluna_sugestoes(v: dict, analise: dict) -> None:
    abas = st.tabs(["Resumo", "Experiência", "Projetos e laboratório", "Tecnologias", "Lacunas", "Texto completo"])
    with abas[0]:
        ui.secao("Título profissional", "award", "Do seu perfil: nunca apresenta você como Engenheiro de Dados profissional.")
        _copiavel(analise["titulo"])
        ui.secao("Resumo profissional sugerido", "file-text", "Só fatos do seu currículo e do perfil da trilha.")
        _copiavel(analise["resumo"])
        if analise["formacao"]:
            ui.secao("Formação e cursos", "graduation-cap")
            _copiavel("\n".join(analise["formacao"]))
    with abas[1]:
        st.caption("Experiência **profissional**: o que você fez em produção. É transferível, não é cargo de Engenheiro de Dados.")
        if not analise["experiencias"]:
            ui.vazio("Nada se destacou", "Nenhuma experiência profissional comprova o que esta vaga pede.", "briefcase-business")
        for e in analise["experiencias"]:
            ui.secao(f"{e['cargo']} — {e['empresa']}", "briefcase-business", e["periodo"])
            for texto, motivos in e["atividades"]:
                _copiavel(texto)
                st.caption("Por quê: " + ", ".join(motivos))
            if e["bases"]:
                _copiavel(e["bases"])
                st.caption("Volumes aproximados e por base: não escreva que todos os processos tiveram esse volume.")
    with abas[2]:
        st.caption("**Projetos pessoais** e **laboratório** mostram prática, mas não são experiência produtiva: escreva em seções separadas.")
        if not analise["outros"]:
            ui.vazio("Nenhum projeto relevante", "Nenhum projeto ou laboratório do perfil cita o que esta vaga pede.", "code-xml")
        for o in analise["outros"]:
            ui.secao(o["nome"], "code-xml", f"{o['tipo']} · {o['situacao']}")
            _copiavel(o["texto"])
            if o["motivos"]:
                st.caption("Relevante por: " + ", ".join(o["motivos"]))
        if analise["estudos"]:
            ui.secao("Em estudo", "book", "Sem experiência prática: cite como estudo.")
            _copiavel(", ".join(analise["estudos"]))
    with abas[3]:
        ui.secao("Use os mesmos termos da vaga", "zap", "Só tecnologias que você comprova, com o nível da evidência.")
        if not analise["comprovados"] and not analise["aws_generica"]:
            st.caption("Nenhuma tecnologia em comum com evidência no perfil.")
        for nivel, nomes in analise["comprovados"].items():
            st.html(f'<div class="rv-secao-desc" style="margin-top:6px">{sugestoes.ROTULO_EVIDENCIA[nivel].capitalize()}</div>'
                    '<div class="rv-badges">' + "".join(ui.badge(n, TOM_EVIDENCIA[nivel]) for n in nomes) + "</div>")
        if analise["aws_generica"]:
            st.caption(sugestoes.ROTULO_EVIDENCIA["aws_generica"])
        if analise["conceitos"]:
            ui.secao("Conceitos da vaga", "lightbulb")
            st.html('<div class="rv-badges">' + "".join(ui.badge(f'{c["nome"]} · {c["rotulo"]}', TOM_EVIDENCIA[c["nivel"]]) for c in analise["conceitos"]) + "</div>")
    with abas[4]:
        if analise["lacunas_obrigatorias"] or analise["lacunas_desejaveis"] or analise["em_estudo"]:
            if analise["lacunas_obrigatorias"]:
                st.markdown("**Obrigatórias sem evidência no perfil**")
                st.html(ui.lista_itens(analise["lacunas_obrigatorias"], "circle-alert", "erro"))
            if analise["lacunas_desejaveis"]:
                st.markdown("**Desejáveis ou citadas sem evidência no perfil**")
                st.html(ui.lista_itens(analise["lacunas_desejaveis"], "circle-alert", "atencao"))
            if analise["em_estudo"]:
                st.markdown("**Em estudo (sem experiência prática)**")
                st.html(ui.lista_itens(analise["em_estudo"], "book", "atencao"))
        else:
            ui.vazio("Nenhuma lacuna identificada", "Tudo o que a vaga pede tem evidência no seu perfil.", "circle-check")
        st.info("Se você tem experiência real com algum desses itens, atualize o perfil (curriculo_dados.yaml) antes de citar. "
                "Se não tem, não invente: prepare-se para falar do tema como estudo.", icon=":material/lightbulb:")
        st.markdown("**Cuidados**")
        st.html(ui.lista_itens(analise["avisos"], "triangle-alert", "atencao"))
    with abas[5]:
        texto = sugestoes.formatar(analise, v)
        _copiavel(texto)
        st.download_button("Baixar as sugestões (.txt)", texto, file_name=f"sugestoes-dados - {v.get('empresa') or 'vaga'}.txt",
                           mime="text/plain", icon=":material/download:", key=f"dd-sug-txt-{v['id']}")


def pagina() -> None:
    if not cd.trilha_pronta(TITULO, "Orientação para adaptar seu currículo a cada vaga, sem inventar nada.", "wand-sparkles"):
        return
    comb = cd.curriculo_combinado()
    if comb is None:
        ui.vazio("Perfil da trilha não encontrado",
                 "Precisa de <code>curriculo/base/curriculo.yaml</code> e <code>curriculo/base/curriculo_dados.yaml</code> "
                 "(sem erros nas referências entre eles).", "file-text")
        return
    df = cd.carregar_vagas()
    ops = opcoes(df) if not df.empty else pd.DataFrame()
    if ops.empty:
        ui.vazio("Nenhuma vaga para adaptar", "Quando houver vagas-alvo ou marcadas, escolha uma aqui.", "inbox")
        return
    ids = list(ops["id"])
    escolhida = st.session_state.get("vaga_sugestao_dados")
    rotulos = {x.id: f"{int(x.compatibilidade) if pd.notna(x.compatibilidade) else '—'} · {x.titulo} — {x.empresa or 'Empresa não identificada'}"
               for x in ops.itertuples()}
    vid = st.selectbox("Vaga", ids, index=ids.index(escolhida) if escolhida in ids else 0, format_func=rotulos.get,
                       help="Vagas com interesse e candidaturas aparecem primeiro.", key="dd-sug-vaga")
    st.session_state["vaga_sugestao_dados"] = vid
    v = ops[ops["id"] == vid].iloc[0].to_dict()
    descricao = st.session_state.get(f"dd-desc-{vid}", "")
    analise = sugestoes.analisar(v, comb, descricao)
    esquerda, direita = st.columns([1, 1.55], gap="medium")
    with esquerda:
        _coluna_vaga(v, analise)
    with direita, st.container(border=True):
        _coluna_sugestoes(v, analise)
