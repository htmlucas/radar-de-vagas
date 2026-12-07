"""Coletores da trilha de Engenharia de Dados (Adzuna, GitHub e Gmail).

Reaproveitam, sem modificá-los, a infraestrutura e os utilitários dos coletores Laravel
(sessão HTTP, bronze em arquivo, `_buscar_issues`, leitura e extração de e-mails), mas com
buscas, pastas de bronze e montagem de vaga PRÓPRIAS da trilha. As buscas Laravel não mudam.

Cada coletor devolve uma `Coleta`: as vagas já normalizadas (montar_vaga_dados) e dentro da trilha,
mais quantas itens a fonte entregou e quais falharam na normalização. Um item com problema não
derruba a fonte inteira. LinkedIn, Indeed e Glassdoor NÃO são raspados: chegam pelos alertas no Gmail.
"""

import logging
import os
from dataclasses import dataclass, field

from vagas.coleta import adzuna, github, gmail
from vagas.coleta.base import FonteIgnorada, salvar_bronze, sessao_http
from vagas.coleta.emails import extrair_vagas
from vagas.config import config
from vagas.trilhas.dados.normalizar import montar_vaga_dados

log = logging.getLogger("coleta_dados")

# --------------------------------------------------------------------------- configuração
PASTA_BRONZE = {"adzuna": "dados_adzuna", "github": "dados_github", "gmail": "dados_gmail"}

# Adzuna: termos de CARGO (nunca tecnologias soltas). Os níveis variam só os cargos principais.
TERMOS_ADZUNA = ["engenheiro de dados", "engenharia de dados", "data engineer", "analytics engineer",
                 "desenvolvedor etl", "etl developer"]
TERMOS_COM_NIVEL = ["engenheiro de dados", "data engineer", "analytics engineer"]
NIVEIS_ADZUNA = ["júnior", "estágio", "trainee"]
BUSCAS_ADZUNA = TERMOS_ADZUNA + [f"{t} {n}" for t in TERMOS_COM_NIVEL for n in NIVEIS_ADZUNA]
MAX_PAGINAS_ADZUNA = 2

# GitHub: primeira versão só com o repositório que já traz vagas de dados.
REPOSITORIOS_GITHUB = ["backend-br/vagas"]

# Gmail: consulta independente da Laravel (GMAIL_CONSULTA_DADOS no .env sobrescreve).
CONSULTA_GMAIL_PADRAO = (
    '(vaga OR vagas OR job OR jobs OR emprego OR oportunidade OR oportunidades) '
    '("engenheiro de dados" OR "engenharia de dados" OR "data engineer" OR "analytics engineer" '
    'OR "desenvolvedor etl" OR "etl developer")'
)
CONSULTA_GMAIL = os.getenv("GMAIL_CONSULTA_DADOS", CONSULTA_GMAIL_PADRAO)


@dataclass
class Coleta:
    fonte: str
    vagas: list[dict] = field(default_factory=list)      # normalizadas e dentro da trilha (sem repetir id)
    arquivos: list[str] = field(default_factory=list)    # bronze gravado
    brutas: int = 0                                      # itens que a fonte entregou (antes do filtro da trilha)
    falhas: list[str] = field(default_factory=list)      # itens que não puderam ser normalizados


def _montar_seguro(coleta: Coleta, ident: str, campos) -> dict | None:
    """Normaliza um item; `campos` é uma função que monta os argumentos (ela também pode falhar, por exemplo
    com um campo ausente). Se der erro, registra a falha e segue: um item malformado não derruba a fonte."""
    coleta.brutas += 1
    try:
        return montar_vaga_dados(**campos())
    except Exception as e:
        coleta.falhas.append(f"{ident}: {type(e).__name__}: {e}")
        log.warning("falha ao normalizar %s: %s", ident, e)
        return None


def _guardar(coleta: Coleta, vaga: dict | None) -> None:
    """Guarda a vaga sem repetir o id (a cópia com descrição maior vence)."""
    if vaga is None:
        return
    for i, atual in enumerate(coleta.vagas):
        if atual["id"] == vaga["id"]:
            if len(vaga.get("descricao") or "") > len(atual.get("descricao") or ""):
                coleta.vagas[i] = vaga
            return
    coleta.vagas.append(vaga)


# --------------------------------------------------------------------------- Adzuna
def coletar_adzuna() -> Coleta:
    if not (config.adzuna_app_id and config.adzuna_app_key):
        raise FonteIgnorada("ADZUNA_APP_ID/ADZUNA_APP_KEY não configurados no .env")
    sessao = sessao_http()
    coleta, brutos, vistos = Coleta("adzuna"), {}, set()
    for termo in BUSCAS_ADZUNA:
        resultados = []
        for pagina in range(1, MAX_PAGINAS_ADZUNA + 1):
            resp = sessao.get(
                adzuna.URL.format(pagina=pagina),
                params={"app_id": config.adzuna_app_id, "app_key": config.adzuna_app_key, "what": termo,
                        "results_per_page": adzuna.POR_PAGINA, "max_days_old": adzuna.DIAS, "sort_by": "date"},
                timeout=30,
            )
            resp.raise_for_status()
            lote = resp.json().get("results", [])
            resultados += lote
            if len(lote) < adzuna.POR_PAGINA:
                break
        brutos[termo] = resultados
        for r in resultados:
            if r.get("id") in vistos:      # o mesmo anúncio aparece em várias buscas
                continue
            vistos.add(r.get("id"))
            vaga = _montar_seguro(coleta, f"adzuna:{r.get('id')}", lambda r=r: dict(
                fonte="adzuna", id_externo=str(r["id"]), titulo=r.get("title", ""), url=r.get("redirect_url", ""),
                empresa=(r.get("company") or {}).get("display_name"), descricao=r.get("description"),
                localizacao=(r.get("location") or {}).get("display_name"), publicada_em=r.get("created")))
            _guardar(coleta, vaga)
    coleta.arquivos.append(str(salvar_bronze(PASTA_BRONZE["adzuna"], brutos)))
    return coleta


# --------------------------------------------------------------------------- GitHub
def coletar_github() -> Coleta:
    sessao = sessao_http()
    if config.github_token:
        sessao.headers["Authorization"] = f"Bearer {config.github_token}"
    sessao.headers["Accept"] = "application/vnd.github+json"
    coleta, brutos = Coleta("github"), {}
    for repo in REPOSITORIOS_GITHUB:
        issues = github._buscar_issues(sessao, repo)
        brutos[repo] = issues
        for i in issues:
            if github._e_aviso_do_repositorio(i.get("title", "")):
                continue
            ident = f"{repo}#{i.get('number')}"
            vaga = _montar_seguro(coleta, ident, lambda i=i, ident=ident: dict(
                fonte="github", id_externo=ident, titulo=i["title"], url=i.get("html_url", ""),
                empresa=github.extrair_empresa(i["title"]), descricao=i.get("body"),
                localizacao=github._localizacao(i["title"]), publicada_em=i.get("created_at"),
                rotulos=[r["name"] for r in i.get("labels", [])]))
            _guardar(coleta, vaga)
    coleta.arquivos.append(str(salvar_bronze(PASTA_BRONZE["github"], brutos)))
    return coleta


# --------------------------------------------------------------------------- Gmail
def coletar_gmail() -> Coleta:
    emails = gmail.ler_emails(gmail.DIAS, CONSULTA_GMAIL)     # levanta FonteIgnorada se o Gmail não está autorizado
    coleta = Coleta("gmail")
    coleta.arquivos.append(str(salvar_bronze(PASTA_BRONZE["gmail"], emails)))

    def montar(**campos):
        return _montar_seguro(coleta, f"{campos.get('fonte')}:{campos.get('id_externo')}", lambda: campos)

    encontradas: dict[str, dict] = {}
    for e in emails:
        for v in extrair_vagas(e["html"], remetente=e["remetente"], assunto=e["assunto"], data=e["data"], montar=montar):
            gmail.juntar(encontradas, v)        # a mesma vaga em vários alertas fica com a data mais antiga
    for v in encontradas.values():
        _guardar(coleta, v)
    return coleta


COLETORES = {"github": coletar_github, "adzuna": coletar_adzuna, "gmail": coletar_gmail}
