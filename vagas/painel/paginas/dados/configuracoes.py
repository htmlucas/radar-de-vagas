"""Configurações da trilha de Engenharia de Dados: SOMENTE LEITURA.

Mostra termos de busca, fontes, execuções, perfil e agendamento. Não há botão que colete, crie schema ou mude
tarefas do Windows. Nunca mostra valores de chaves ou tokens: só se estão configurados.
"""

import pandas as pd
import streamlit as st

from vagas.coleta import gmail
from vagas.config import config
from vagas.painel import comum_dados as cd
from vagas.painel import ui
from vagas.trilhas.dados import config as regras
from vagas.trilhas.dados import nota as regra_nota

TITULO = "Configurações"


def _agendamento() -> None:
    ag = cd.agendamento()
    if ag is None:
        st.html('<div class="rv-metas">' + ui.badge("Coleta automática da trilha: não registrada", "atencao", "calendar-clock")
                + ui.meta("info", "Ainda não ativada. Para registrar (quando você decidir): "
                          f"<code>{ui.esc(cd.COMANDO_AGENDAR)}</code>") + "</div>")
        st.caption("Planejado: todo dia às 08:20 e 8 minutos depois do logon, com log e trava próprios "
                   "(dados\\logs\\dados-coleta-*.log), independente da coleta Laravel.")
        return
    ok = ag["resultado"] == 0
    ultima = (f"última {cd.ha_quanto(ag['ultima'])} ({'OK' if ok else 'com erro, veja dados/logs'})" if ag["ultima"] is not None else "ainda não rodou")
    proxima = f"próxima em {ag['proxima']:%d/%m às %H:%M}" if ag["proxima"] is not None else ""
    st.html('<div class="rv-metas">' + ui.badge(f"Automática: todo dia às {ag['horario']}", "sucesso" if ok else "erro", "calendar-clock")
            + ui.meta("clock", proxima) + ui.meta("activity", ultima) + ui.meta("file-text", "log em dados/logs/dados-coleta-*.log") + "</div>")


def _termos() -> None:
    t = cd.termos_de_busca()
    a, b = st.columns(2, gap="medium")
    with a, st.container(border=True):
        ui.secao("Adzuna", "globe", f"Buscas por cargo, até {t['paginas_adzuna']} páginas cada ({len(t['adzuna'])} buscas)")
        st.html(ui.chips(t["adzuna"], maximo=40))
    with b, st.container(border=True):
        ui.secao("GitHub", "github", "Repositórios de vagas lidos")
        st.html(ui.chips(t["github"]))
        ui.secao("Gmail", "mail", "Consulta dos alertas (variável GMAIL_CONSULTA_DADOS no .env sobrescreve)")
        st.code(t["gmail"], language=None, wrap_lines=True)


def _fontes() -> None:
    ult = cd.ultimas_execucoes() if cd.inicializada() else pd.DataFrame()
    por_fonte = {x["fonte"]: x for x in ult.to_dict("records")} if not ult.empty else {}
    cols = st.columns(len(cd.FONTES_COLETA), gap="medium")
    for col, fonte in zip(cols, cd.FONTES_COLETA):
        nome, ic, desc = cd.DESCRICAO_FONTE[fonte]
        execucao = por_fonte.get(fonte)
        rotulo, tom = ("Nunca executada", "neutro") if execucao is None else cd.situacao_execucao(execucao)
        with col, st.container(border=True):
            st.html(f'<div class="rv-kan-cab"><span class="rv-secao" style="margin:0"><h3><span class="rv-secao-ic">'
                    f'{ui.icone(ic, 18, ui.COR_PRIMARIA)}</span>{ui.esc(nome)}</h3></span>{ui.badge(rotulo, tom)}</div>'
                    f'<p class="rv-secao-desc">{ui.esc(desc)}</p>')
            if execucao is not None:
                inicio = pd.Timestamp(execucao["iniciada_em"]).tz_convert(cd.FUSO)
                st.html('<div class="rv-metas">' + ui.meta("clock", f"Última coleta {cd.ha_quanto(inicio)} ({inicio:%d/%m %H:%M})")
                        + (ui.meta("database", f"{int(execucao['qtd_coletada'])} na trilha · {int(execucao['qtd_nova'])} novas")
                           if pd.notna(execucao.get("qtd_coletada")) else "") + "</div>")
                if execucao.get("erro"):
                    (st.warning if tom == "atencao" else st.error)(execucao["erro"], icon=":material/warning:")


def _execucoes() -> None:
    execs = cd.execucoes() if cd.inicializada() else pd.DataFrame()
    if execs.empty:
        ui.vazio("Nenhuma execução registrada", "Aparece aqui depois da primeira coleta da trilha.", "activity")
        return
    execs = execs.copy()
    execs["situacao"] = [cd.situacao_execucao(e)[0] for e in execs.to_dict("records")]
    execs["iniciada_em"] = pd.to_datetime(execs["iniciada_em"], utc=True).dt.tz_convert(cd.FUSO)
    fim = pd.to_datetime(execs["finalizada_em"], utc=True).dt.tz_convert(cd.FUSO)
    execs["duracao"] = (fim - execs["iniciada_em"]).dt.total_seconds().round(1)
    execs["detalhe"] = execs["erro"].fillna("")
    problemas = execs[execs["situacao"].isin(["Erro", "Não concluída"])]
    if not problemas.empty:
        st.warning(f"{len(problemas)} execução(ões) com erro ou não concluída(s) no histórico recente.", icon=":material/warning:")
    st.dataframe(execs[["iniciada_em", "fonte", "situacao", "qtd_coletada", "qtd_nova", "duracao", "detalhe"]].head(60),
                 hide_index=True, width="stretch", column_config={
        "iniciada_em": st.column_config.DatetimeColumn("Quando", format="DD/MM/YYYY HH:mm"), "fonte": "Fonte", "situacao": "Situação",
        "qtd_coletada": st.column_config.NumberColumn("Na trilha", format="%d"), "qtd_nova": st.column_config.NumberColumn("Novas", format="%d"),
        "duracao": st.column_config.NumberColumn("Duração (s)", format="%.1f"), "detalhe": st.column_config.TextColumn("Detalhe", width="large")})


def _perfil() -> None:
    a, b = st.columns(2, gap="medium")
    with a, st.container(border=True):
        ui.secao("Preferências da trilha", "target", "Regras fixas desta versão")
        st.html(ui.lista_itens([
            "Modalidade: só remoto 100% é compatível (híbrido, presencial e 'não informada' não são)",
            "Níveis-alvo: estágio, trainee e júnior (e nível não informado, a confirmar)",
            "Cargos-alvo: " + ", ".join(cd.CATEGORIAS[c] for c in cd.CATEGORIAS_ALVO),
            "Relacionadas, pleno e sênior nunca são alvo",
            f"Faixas da nota: alta ≥ {regra_nota.NOTA_ALTA}, média ≥ {regra_nota.NOTA_MEDIA}",
            "Alertas (sem mudar a nota): graduação exigida, 3+ anos de experiência, local fora do Brasil, inglês avançado",
        ], "check", "sucesso"))
    with b, st.container(border=True):
        ui.secao("Evidências do seu perfil", "user", "curriculo_dados.yaml: o que vale em cada nível")
        comb = cd.curriculo_combinado()
        if comb is None:
            st.caption("Perfil da trilha não encontrado (curriculo/base/curriculo_dados.yaml).")
            return
        tec = comb["pontuacao_dados"].get("tecnologias", {})
        for nivel, rotulo, tom in (("profissional", "Experiência profissional", "sucesso"), ("projeto", "Projeto pessoal", "primario"),
                                   ("laboratorio", "Laboratório", "info"), ("estudo", "Em estudo", "atencao"),
                                   ("nenhuma", "Sem evidência / não confirmado", "erro")):
            itens = [n for n, d in tec.items() if d.get("nivel") == nivel]
            st.html(f'<div class="rv-secao-desc" style="margin-top:6px">{rotulo}</div><div class="rv-badges">'
                    + "".join(ui.badge(n, tom) for n in itens) + "</div>")


def _integracoes() -> None:
    itens = [("Adzuna", bool(config.adzuna_app_id and config.adzuna_app_key),
              "chave configurada no .env" if config.adzuna_app_id else "adicione ADZUNA_APP_ID e ADZUNA_APP_KEY no .env"),
             ("Gmail (somente leitura)", gmail.ARQ_TOKEN.exists(),
              "autorizado" if gmail.ARQ_TOKEN.exists() else "rode: python -m vagas.coleta.gmail --autorizar"),
             ("GitHub (token opcional)", bool(config.github_token),
              "token configurado" if config.github_token else "sem token: 60 requisições/hora (suficiente)")]
    with st.container(border=True):
        ui.secao("Integrações", "server", "Só mostra se está configurado; nenhum valor de chave aparece aqui.")
        for nome, ok, detalhe in itens:
            st.html(f'<div class="rv-kan-cab" style="padding:6px 0;border-bottom:1px solid #f1f2f6"><span><b style="font-size:.88rem">'
                    f'{ui.esc(nome)}</b><br><span class="rv-meta">{ui.esc(detalhe)}</span></span>'
                    f'{ui.badge("Ativo" if ok else "Pendente", "sucesso" if ok else "atencao", "circle-check" if ok else "circle-alert")}</div>')


def pagina() -> None:
    ui.cabecalho(TITULO, "Termos de busca, fontes, execuções, perfil e agendamento da trilha (somente leitura).", "settings")
    pronta = cd.inicializada()
    if not pronta:
        st.info("A trilha ainda não foi inicializada: as tabelas dados_* não existem. Este painel não cria o schema nem coleta. "
                f"Quando a trilha for liberada, rode `{cd.COMANDO_INICIALIZAR}` (cria o esquema e faz a primeira coleta).",
                icon=":material/info:")
    with st.container(border=True):
        ui.secao("Agendamento", "calendar-clock", "Coleta automática da trilha no Agendador de Tarefas do Windows")
        _agendamento()
    ui.secao("Termos de busca", "search", "O que a trilha procura em cada fonte")
    _termos()
    ui.secao("Fontes", "layers", "Estado da última coleta de cada fonte")
    _fontes()
    ui.secao("Quantidades e erros", "activity", "Histórico recente das execuções" if pronta else "Sem execuções: a trilha não foi inicializada")
    _execucoes()
    ui.secao("Modalidade e perfil", "user", "Como a trilha decide o que é oportunidade")
    _perfil()
    _integracoes()
