"""Pipeline da trilha de Engenharia de Dados: fontes -> bronze -> normalização -> avaliação -> silver (dados_*).

    python -m vagas.trilhas.dados.pipeline             # coleta, normaliza, avalia e GRAVA (silver.dados_*)
    python -m vagas.trilhas.dados.pipeline --testar    # coleta e avalia em memória; NÃO abre o banco

Cada fonte roda isolada: se uma falhar (ou não estiver configurada), as outras continuam, e o resultado
de cada uma fica em silver.dados_execucoes. A gravação é idempotente (upsert). Só toca em objetos dados_*.
"""

import argparse
import logging
import sys
from collections import Counter
from dataclasses import dataclass, field

from vagas.coleta.base import FonteIgnorada
from vagas.trilhas.dados import coleta as coleta_mod
from vagas.trilhas.dados import db as dados_db
from vagas.trilhas.dados.nota import Avaliacao, calcular, carregar_perfil

log = logging.getLogger("pipeline_dados")


# --------------------------------------------------------------------------- etapas sem banco
@dataclass
class Processada:
    """Resultado de uma fonte depois de deduplicar e avaliar (ainda em memória)."""
    fonte: str
    brutas: int
    vagas: list[dict] = field(default_factory=list)                          # prontas para gravar
    avaliacoes: list[tuple[str, Avaliacao]] = field(default_factory=list)
    falhas: list[str] = field(default_factory=list)
    arquivos: list[str] = field(default_factory=list)
    repetidas_logicas: int = 0       # vagas diferentes com a mesma chave_dedupe (o gold mostra uma só)


def deduplicar(vagas: list[dict]) -> tuple[list[dict], int]:
    """Uma linha por id (vence a de descrição mais longa) e a contagem de repetições lógicas (mesma chave_dedupe)."""
    por_id: dict[str, dict] = {}
    for v in vagas:
        atual = por_id.get(v["id"])
        if atual is None or len(v.get("descricao") or "") > len(atual.get("descricao") or ""):
            por_id[v["id"]] = v
    unicas = list(por_id.values())
    chaves = Counter(v["chave_dedupe"] for v in unicas)
    return unicas, sum(n - 1 for n in chaves.values() if n > 1)


def avaliar(vagas: list[dict], perfil: dict, formacao: list[dict] | None) -> tuple[list[tuple[str, Avaliacao]], list[str]]:
    """Calcula a avaliação de cada vaga. Uma vaga que falhar fica de fora (e é registrada), as outras seguem."""
    avaliacoes, falhas = [], []
    for v in vagas:
        try:
            avaliacoes.append((v["id"], calcular(v, perfil, formacao)))
        except Exception as e:
            falhas.append(f"{v.get('id')}: avaliação falhou: {type(e).__name__}: {e}")
            log.warning("falha ao avaliar %s: %s", v.get("id"), e)
    return avaliacoes, falhas


def processar(coleta: coleta_mod.Coleta, perfil: dict, formacao: list[dict] | None) -> Processada:
    unicas, repetidas = deduplicar(coleta.vagas)
    avaliacoes, falhas_avaliacao = avaliar(unicas, perfil, formacao)
    avaliadas = {vaga_id for vaga_id, _ in avaliacoes}
    return Processada(coleta.fonte, coleta.brutas, [v for v in unicas if v["id"] in avaliadas], avaliacoes,
                      list(coleta.falhas) + falhas_avaliacao, list(coleta.arquivos), repetidas)


def _erro_parcial(p: Processada) -> str | None:
    if not p.falhas:
        return None
    return f"parcial: {len(p.falhas)} item(ns) não processado(s); ex.: {p.falhas[0][:200]}"


# --------------------------------------------------------------------------- execução com gravação
def rodar(coletores: dict | None = None, conn=None, perfil: dict | None = None, formacao: list[dict] | None = None) -> dict:
    """Roda todas as fontes e grava em silver.dados_*. Devolve um resumo por fonte.

    `conn`: conexão já aberta (os testes passam a de um banco descartável e controlam a transação);
    sem ela, abre uma pelo vagas.db.conectar e confirma ao sair.
    """
    coletores = coleta_mod.COLETORES if coletores is None else coletores
    if perfil is None:
        perfil, formacao = carregar_perfil()
    if conn is None:
        with dados_db.conectar() as nova:
            return rodar(coletores, nova, perfil, formacao)
    with conn.transaction():
        dados_db.criar_esquema(conn)
    resumo = {fonte: _rodar_fonte(conn, fonte, coletar, perfil, formacao) for fonte, coletar in coletores.items()}
    with conn.transaction():
        resumo["vagas_alvo"] = conn.execute("select count(*) as n from gold.dados_vagas_alvo").fetchone()["n"]
    return resumo


def _rodar_fonte(conn, fonte: str, coletar, perfil: dict, formacao) -> dict:
    with conn.transaction():
        execucao = dados_db.registrar_inicio(conn, fonte)
    try:
        coleta = coletar()                                   # rede e bronze: fora de qualquer transação do banco
        p = processar(coleta, perfil, formacao)
        with conn.transaction():                             # vagas, avaliações e execução: tudo ou nada
            novas = dados_db.salvar_vagas(conn, p.vagas)
            dados_db.salvar_avaliacoes(conn, p.avaliacoes)
            dados_db.registrar_fim(conn, execucao, coletadas=len(p.vagas), novas=novas,
                                   arquivo=";".join(p.arquivos), erro=_erro_parcial(p))
        return {"status": "ok" if not p.falhas else "parcial", "brutas": p.brutas, "na_trilha": len(p.vagas),
                "novas": novas, "repetidas_logicas": p.repetidas_logicas, "falhas": len(p.falhas), "erro": _erro_parcial(p)}
    except FonteIgnorada as e:
        erro = f"ignorada: {e}"
        status = "ignorada"
    except Exception as e:  # uma fonte com problema não derruba as outras
        log.exception("falha na fonte %s", fonte)
        erro = f"{type(e).__name__}: {e}"
        status = "erro"
    with conn.transaction():
        dados_db.registrar_fim(conn, execucao, erro=erro)
    return {"status": status, "brutas": 0, "na_trilha": 0, "novas": 0, "repetidas_logicas": 0, "falhas": 0, "erro": erro}


# --------------------------------------------------------------------------- modo de teste (sem banco)
def testar(coletores: dict | None = None, perfil: dict | None = None, formacao: list[dict] | None = None) -> dict:
    """Coleta, normaliza, classifica e avalia EM MEMÓRIA. Não cria schema e não abre o banco.
    Pode gravar as respostas brutas no bronze (para auditoria e reprocessamento)."""
    coletores = coleta_mod.COLETORES if coletores is None else coletores
    if perfil is None:
        perfil, formacao = carregar_perfil()
    fontes, vagas = {}, []
    for fonte, coletar in coletores.items():
        info = {"status": "ok", "erro": None, "brutas": 0, "na_trilha": 0, "falhas": [], "repetidas_logicas": 0,
                "categorias": Counter(), "niveis": Counter(), "alvos": 0, "faixas": Counter(), "arquivos": []}
        try:
            p = processar(coletar(), perfil, formacao)
        except FonteIgnorada as e:
            info.update(status="ignorada", erro=f"ignorada: {e}")
        except Exception as e:
            log.exception("falha na fonte %s", fonte)
            info.update(status="erro", erro=f"{type(e).__name__}: {e}")
        else:
            av = dict(p.avaliacoes)
            info.update(brutas=p.brutas, na_trilha=len(p.vagas), falhas=p.falhas, repetidas_logicas=p.repetidas_logicas,
                        arquivos=p.arquivos, status="ok" if not p.falhas else "parcial")
            for v in p.vagas:
                a = av[v["id"]]
                info["categorias"][v["categoria_cargo"]] += 1
                info["niveis"][v["nivel"] or "nao_informado"] += 1
                info["faixas"][a.faixa] += 1
                info["alvos"] += int(v["alvo"])
                vagas.append({"fonte": fonte, "id": v["id"], "titulo": v["titulo"], "empresa": v["empresa"],
                              "categoria": v["categoria_cargo"], "nivel": v["nivel"], "modalidade": v["modelo_trabalho"],
                              "alvo": v["alvo"], "nota": a.nota, "faixa": a.faixa, "confianca": a.confianca.nivel,
                              "elegibilidade": a.elegibilidade, "alertas": a.alertas, "so_titulo": v["so_titulo"]})
        fontes[fonte] = info
    total = {k: Counter() for k in ("categorias", "niveis", "faixas")}
    for info in fontes.values():
        for k in total:
            total[k].update(info[k])
    total["alvos"] = sum(i["alvos"] for i in fontes.values())
    total["na_trilha"] = sum(i["na_trilha"] for i in fontes.values())
    return {"fontes": fontes, "total": total, "vagas": sorted(vagas, key=lambda v: (not v["alvo"], -v["nota"], v["id"]))}


def relatorio_texto(rel: dict, limite: int = 40) -> str:
    def cont(c: Counter) -> str:
        return ", ".join(f"{k}={n}" for k, n in sorted(c.items())) or "-"

    linhas = ["== MODO DE TESTE (nada foi gravado no banco) ==", ""]
    for fonte, i in rel["fontes"].items():
        linhas.append(f"[{fonte}] {i['status']}" + (f" - {i['erro']}" if i["erro"] else ""))
        if i["status"] in ("ok", "parcial"):
            linhas += [f"   itens da fonte: {i['brutas']} | dentro da trilha: {i['na_trilha']} | alvo: {i['alvos']} "
                       f"| repetições lógicas: {i['repetidas_logicas']} | falhas: {len(i['falhas'])}",
                       f"   categorias: {cont(i['categorias'])}", f"   níveis: {cont(i['niveis'])}",
                       f"   faixas de nota: {cont(i['faixas'])}"]
            linhas += [f"   ! {f}" for f in i["falhas"][:5]]
    t = rel["total"]
    linhas += ["", f"TOTAL: {t['na_trilha']} na trilha, {t['alvos']} alvo", f"   categorias: {cont(t['categorias'])}",
               f"   níveis: {cont(t['niveis'])}", f"   faixas de nota: {cont(t['faixas'])}", "",
               f"Vagas (alvo primeiro, depois por nota; até {limite}). Confira as 'relacionada' e as sem descrição:"]
    for v in rel["vagas"][:limite]:
        marcas = ("ALVO " if v["alvo"] else "     ") + ("[só título] " if v["so_titulo"] else "")
        linhas.append(f" {marcas}{v['nota']:>3} {v['faixa']:<5} conf={v['confianca']:<5} {v['categoria']:<18} "
                      f"{v['nivel'] or 'nivel?':<8} {v['modalidade'] or 'modal.?':<10} {v['fonte']}: {v['titulo'][:70]}"
                      + (f"  ⚠ {len(v['alertas'])} alerta(s)" if v["alertas"] else ""))
    if len(rel["vagas"]) > limite:
        linhas.append(f" ... e mais {len(rel['vagas']) - limite} (use --limite)")
    return "\n".join(linhas)


# --------------------------------------------------------------------------- linha de comando
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--testar", action="store_true", help="coleta e avalia em memória; não cria schema nem grava no banco")
    p.add_argument("--limite", type=int, default=40, help="quantas vagas listar no modo --testar")
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.testar:
        print(relatorio_texto(testar(), args.limite))
        return 0
    for fonte, r in rodar().items():
        print(f"{fonte:>12}: {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
