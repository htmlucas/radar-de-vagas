"""Escolha do dia em que as vagas entraram no radar, igual nas duas trilhas.

Em vez de uma fileira de botões (que cortava quando havia muitos dias), uma linha compacta:
◀ dia anterior com vagas · lista com TODOS os dias e quantas vagas · próximo dia ▶ · calendário para qualquer data.
"""

from datetime import date

import pandas as pd
import streamlit as st

from vagas.painel import logica
from vagas.painel.logica import FUSO

DIAS_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
AJUDA = "Dias em que o radar encontrou vagas (no seu escopo), do mais recente ao mais antigo, com a quantidade."


def rotulo_dia(d: date, contagem: dict, hoje: date | None = None) -> str:
    """'Hoje · 9 vagas', 'Ontem · 1 vaga', 'sex, 05/12 · 23 vagas' (com o ano só se não for o atual)."""
    hoje = hoje or pd.Timestamp.now(tz=FUSO).date()
    if d == hoje:
        nome = "Hoje"
    elif (hoje - d).days == 1:
        nome = "Ontem"
    else:
        nome = f"{DIAS_SEMANA[d.weekday()]}, {d:%d/%m}" + (f"/{d:%Y}" if d.year != hoje.year else "")
    n = contagem.get(d, 0)
    return f"{nome} · {n} vaga{'s' if n != 1 else ''}"


def vizinhos(dias: list[date], atual: date) -> tuple[date | None, date | None]:
    """(dia anterior com vagas, próximo dia com vagas) em relação ao dia escolhido."""
    antes = [d for d in dias if d < atual]
    depois = [d for d in dias if d > atual]
    return (max(antes) if antes else None, min(depois) if depois else None)


def _ir_para(chave: str, dia: date) -> None:
    st.session_state[chave] = dia


def _do_calendario(chave: str, chave_cal: str) -> None:
    if st.session_state.get(chave_cal):
        st.session_state[chave] = st.session_state[chave_cal]


def seletor_de_dia(escopo: pd.DataFrame, chave: str, chave_cal: str) -> None:
    """Desenha a navegação por dia; o dia escolhido fica em st.session_state[chave]."""
    hoje = pd.Timestamp.now(tz=FUSO).date()
    contagem = dict(logica.dias_com_vagas(escopo, limite=100_000))
    dias = sorted(contagem, reverse=True)
    atual = st.session_state[chave]
    opcoes = dias if atual in contagem else sorted([*dias, atual], reverse=True)
    anterior, proximo = vizinhos(dias, atual)

    c_ant, c_sel, c_prox, c_cal = st.columns([0.8, 6, 0.8, 1.1], gap="small", vertical_alignment="bottom")
    c_ant.button(":material/chevron_left:", key=f"{chave}_anterior", disabled=anterior is None, width="stretch",
                 on_click=_ir_para, args=(chave, anterior), help="Dia anterior com vagas")
    c_sel.selectbox("Encontradas no dia", opcoes, key=chave, format_func=lambda d: rotulo_dia(d, contagem, hoje), help=AJUDA)
    c_prox.button(":material/chevron_right:", key=f"{chave}_proximo", disabled=proximo is None, width="stretch",
                  on_click=_ir_para, args=(chave, proximo), help="Próximo dia com vagas")
    with c_cal.popover(":material/calendar_month:", width="stretch", help="Escolher qualquer data no calendário"):
        st.date_input("Escolha o dia", value=atual, key=chave_cal, format="DD/MM/YYYY", max_value=hoje,
                      on_change=_do_calendario, args=(chave, chave_cal))
