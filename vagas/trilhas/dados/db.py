"""Persistência da trilha de Engenharia de Dados.

ISOLAMENTO: toda escrita (e toda leitura) deste módulo usa SOMENTE objetos `dados_*`
(silver.dados_* e gold.dados_*). Nenhuma tabela ou visão da trilha Laravel é citada aqui, e não há
relação entre as duas trilhas. A conexão vem de vagas.db.conectar (reaproveitado, sem modificação).

Todas as funções aceitam `conn` opcional: sem ela, abrem uma conexão própria (commit ao sair);
com ela, quem chamou controla a transação (é como os testes usam um banco descartável).
"""

from contextlib import contextmanager
from dataclasses import asdict

from psycopg.types.json import Jsonb

from vagas.config import RAIZ
from vagas.db import conectar

SCHEMA = RAIZ / "sql" / "schema_dados.sql"
STATUS_VALIDOS = ("interessa", "descartada", "candidatei", "entrevista", "proposta", "recusado")

_COLUNAS_LISTAS = ("tecnologias", "conceitos", "req_obrigatorios", "req_desejaveis", "citados_em_atividades")


@contextmanager
def _conexao(conn):
    if conn is not None:
        yield conn
    else:
        with conectar() as nova:
            yield nova


# --------------------------------------------------------------------------- esquema e execuções
def criar_esquema(conn=None) -> None:
    """Aplica sql/schema_dados.sql (idempotente; só objetos dados_*)."""
    with _conexao(conn) as c:
        c.execute(SCHEMA.read_text(encoding="utf-8"))


def registrar_inicio(conn, fonte: str) -> int:
    return conn.execute("insert into silver.dados_execucoes (fonte) values (%s) returning id", (fonte,)).fetchone()["id"]


def registrar_fim(conn, execucao_id: int, *, coletadas=None, novas=None, arquivo=None, erro=None) -> None:
    conn.execute(
        """
        update silver.dados_execucoes
           set finalizada_em = now(), qtd_coletada = %s, qtd_nova = %s, arquivo_bronze = %s, erro = %s
         where id = %s
        """,
        (coletadas, novas, arquivo, erro, execucao_id),
    )


def carregar_execucoes(conn=None) -> list[dict]:
    with _conexao(conn) as c:
        return c.execute(
            "select fonte, iniciada_em, finalizada_em, qtd_coletada, qtd_nova, erro "
            "from silver.dados_execucoes order by iniciada_em desc, id desc limit 200"
        ).fetchall()


# --------------------------------------------------------------------------- vagas
def salvar_vagas(conn, vagas: list[dict]) -> int:
    """Upsert idempotente em silver.dados_vagas (chave: id = "<fonte>:<id_externo>"). Devolve quantas eram novas.

    Aceita os dicts de normalizar.montar_vaga_dados (a chave `alvo` é ignorada: a visão gold a calcula).
    As colunas de status e de avaliação ficam em outras tabelas e nunca são tocadas pelo upsert.
    """
    novas = 0
    with conn.transaction():
        for v in vagas:
            params = {**{c: v.get(c) for c in (
                "id", "fonte", "id_externo", "titulo", "empresa", "descricao", "url", "localizacao",
                "modelo_trabalho", "nivel", "categoria_cargo", "chave_dedupe", "publicada_em")},
                **{c: list(v.get(c) or []) for c in _COLUNAS_LISTAS},
                "so_titulo": bool(v.get("so_titulo", False))}
            linha = conn.execute(
                """
                insert into silver.dados_vagas (
                    id, fonte, id_externo, titulo, empresa, descricao, url, localizacao, modelo_trabalho, nivel,
                    categoria_cargo, tecnologias, conceitos, req_obrigatorios, req_desejaveis, citados_em_atividades,
                    chave_dedupe, publicada_em, so_titulo
                ) values (
                    %(id)s, %(fonte)s, %(id_externo)s, %(titulo)s, %(empresa)s, %(descricao)s, %(url)s, %(localizacao)s,
                    %(modelo_trabalho)s, %(nivel)s, %(categoria_cargo)s, %(tecnologias)s, %(conceitos)s,
                    %(req_obrigatorios)s, %(req_desejaveis)s, %(citados_em_atividades)s, %(chave_dedupe)s,
                    %(publicada_em)s, %(so_titulo)s
                )
                on conflict (id) do update set
                    titulo = excluded.titulo, empresa = excluded.empresa, descricao = excluded.descricao,
                    url = excluded.url, localizacao = excluded.localizacao,
                    modelo_trabalho = excluded.modelo_trabalho, nivel = excluded.nivel,
                    categoria_cargo = excluded.categoria_cargo, tecnologias = excluded.tecnologias,
                    conceitos = excluded.conceitos, req_obrigatorios = excluded.req_obrigatorios,
                    req_desejaveis = excluded.req_desejaveis, citados_em_atividades = excluded.citados_em_atividades,
                    chave_dedupe = excluded.chave_dedupe,
                    -- Vaga de e-mail (sem data de publicação real): mantém a mais antiga já vista.
                    publicada_em = case when excluded.so_titulo
                                        then least(silver.dados_vagas.publicada_em, excluded.publicada_em)
                                        else excluded.publicada_em end,
                    so_titulo = excluded.so_titulo,
                    ultima_coleta = now()
                returning (xmax = 0) as inserida
                """,
                params,
            ).fetchone()
            novas += int(linha["inserida"])
    return novas


def salvar_avaliacoes(conn, avaliacoes: list[tuple[str, object]]) -> None:
    """Grava (ou atualiza) a avaliação de cada vaga: [(vaga_id, nota.Avaliacao), ...]. Idempotente."""
    with conn.transaction():
        for vaga_id, av in avaliacoes:
            conn.execute(
                """
                insert into silver.dados_vaga_pontuacao (
                    vaga_id, compatibilidade, faixa, parcelas, motivos, alertas,
                    confianca_pontos, confianca_nivel, confianca_motivos, elegibilidade, formacao_exigida
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (vaga_id) do update set
                    compatibilidade = excluded.compatibilidade, faixa = excluded.faixa, parcelas = excluded.parcelas,
                    motivos = excluded.motivos, alertas = excluded.alertas,
                    confianca_pontos = excluded.confianca_pontos, confianca_nivel = excluded.confianca_nivel,
                    confianca_motivos = excluded.confianca_motivos, elegibilidade = excluded.elegibilidade,
                    formacao_exigida = excluded.formacao_exigida, calculado_em = now()
                """,
                (vaga_id, av.nota, av.faixa, Jsonb([asdict(p) for p in av.parcelas]), list(av.motivos),
                 list(av.alertas), av.confianca.pontos, av.confianca.nivel, list(av.confianca.motivos),
                 av.elegibilidade, av.parcela("formacao").detalhe),
            )


# --------------------------------------------------------------------------- status e histórico
def definir_status(vaga_id: str, status: str | None, motivo: str | None = None, detalhe: str | None = None,
                   conn=None) -> None:
    """Muda o status (None = volta para 'nova') e registra a mudança no histórico, na mesma transação.
    A observação (nota) é mantida. Motivo e detalhe só valem para 'descartada'."""
    if status is not None and status not in STATUS_VALIDOS:
        raise ValueError(f"status inválido: {status!r}")
    if status != "descartada":
        motivo = detalhe = None
    detalhe = (detalhe or "").strip() or None
    with _conexao(conn) as c, c.transaction():
        if status is None:
            c.execute("delete from silver.dados_vaga_status where vaga_id = %s", (vaga_id,))
        else:
            c.execute(
                """
                insert into silver.dados_vaga_status (vaga_id, status, motivo_descarte, detalhe_descarte)
                values (%s, %s, %s, %s)
                on conflict (vaga_id) do update
                   set status = excluded.status, motivo_descarte = excluded.motivo_descarte,
                       detalhe_descarte = excluded.detalhe_descarte, atualizado_em = now()
                """,
                (vaga_id, status, motivo, detalhe),
            )
        c.execute(
            "insert into silver.dados_vaga_status_historico (vaga_id, status, motivo) values (%s, %s, %s)",
            (vaga_id, status or "nova", motivo),
        )


def definir_motivo(vaga_id: str, motivo: str | None, detalhe: str | None, conn=None) -> None:
    """Corrige o motivo/detalhe de uma vaga já descartada, sem mudar status nem data."""
    with _conexao(conn) as c:
        c.execute(
            "update silver.dados_vaga_status set motivo_descarte = %s, detalhe_descarte = %s "
            "where vaga_id = %s and status = 'descartada'",
            (motivo, (detalhe or "").strip() or None, vaga_id),
        )


def definir_nota(vaga_id: str, nota: str, conn=None) -> None:
    """Observação livre sobre a vaga (só existe para vagas que já têm status)."""
    with _conexao(conn) as c:
        c.execute("update silver.dados_vaga_status set nota = %s where vaga_id = %s", (nota.strip() or None, vaga_id))


def carregar_historico(conn=None) -> list[dict]:
    with _conexao(conn) as c:
        return c.execute(
            "select vaga_id, status, em from silver.dados_vaga_status_historico order by em, id").fetchall()


# --------------------------------------------------------------------------- leitura gold
def carregar_gold(conn=None, *, so_alvo: bool = False) -> list[dict]:
    """Vagas da visão gold.dados_vagas (ou gold.dados_vagas_alvo), da mais recente para a mais antiga."""
    visao = "gold.dados_vagas_alvo" if so_alvo else "gold.dados_vagas"
    with _conexao(conn) as c:
        return c.execute(f"select * from {visao} order by publicada_em desc nulls last, id").fetchall()
