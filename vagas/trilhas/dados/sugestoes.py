"""Sugestões para adaptar o currículo a uma vaga de Engenharia de Dados. Local, sem IA e sem custo.

Entrada: a vaga (linha de gold.dados_vagas) e o currículo COMBINADO (vagas.trilhas.dados.curriculo.combinar).

REGRAS (iguais às do perfil aprovado)
  - Só fatos confirmados no perfil: nada é inventado.
  - Cada item sai com o nível da evidência: experiência profissional, projeto pessoal, laboratório ou em estudo.
    Projeto pessoal e laboratório NUNCA são apresentados como experiência produtiva.
  - Você nunca é apresentado como Engenheiro de Dados profissional: o título e o resumo vêm do perfil
    ("Desenvolvedor Backend | Engenharia de Dados (pós-graduação em andamento)").
  - Itens "em estudo" (Airflow, dbt) e sem evidência (Glue, Athena, Redshift, Delta Lake...) viram LACUNAS.
  - Volumes das bases importadas são aproximados e ficam sempre ligados a cada base.
  - O projeto não publicado nunca recebe link; o laboratório Databricks não se mistura com os projetos pessoais.
"""

import re
from collections import defaultdict

from vagas.tratamento.normalizar import sem_acento
from vagas.trilhas.dados import config as cfg
from vagas.trilhas.dados.nota import SERVICOS_AWS
from vagas.trilhas.dados.normalizar import detectar_conceitos, detectar_tecnologias, separar_requisitos

ROTULO_EVIDENCIA = {"profissional": "experiência profissional", "projeto": "projeto pessoal", "laboratorio": "laboratório",
                    "estudo": "em estudo", "nenhuma": "sem evidência no perfil",
                    "aws_generica": "AWS: experiência profissional com S3, SQS e Lambda (não com todo o ecossistema)"}
ORDEM_EVIDENCIA = ("profissional", "projeto", "laboratorio", "estudo", "nenhuma")
GRUPOS = (("obrigatorio", "Obrigatório"), ("desejavel", "Desejável"), ("atividade", "Citado só em atividades"),
          ("mencao", "Mencionado"))
_DADOS = re.compile(r"dados|pipeline|importa|integra|fila|assincron|idempot|postgres|\bs3\b|\bsqs\b|lambda|matching|pontua")
MAX_ATIVIDADES = 4

AVISOS_FIXOS = [
    "Você não tem cargo formal de Engenheiro de Dados: apresente a experiência como transferível "
    "(importação, integração e processamento de dados em produção como desenvolvedor backend).",
    "Python: projetos pessoais e estudos, sem experiência profissional. Não escreva como se fosse trabalho produtivo.",
    "Projeto pessoal e laboratório mostram prática, mas não são experiência em ambiente produtivo: mantenha a separação.",
]


def _evidencia(comb: dict, nome: str, grupo: str = "tecnologias") -> tuple[str, list[str]]:
    item = (comb["pontuacao_dados"].get(grupo) or {}).get(nome) or {}
    return item.get("nivel", "nenhuma"), list(item.get("origem") or [])


def _nome_origens(comb: dict, ids: list[str]) -> list[str]:
    return [f"{comb['entidades'][i]['nome']} ({comb['entidades'][i]['tipo'].lower()})" for i in ids if i in comb["entidades"]]


def _itens_da_vaga(vaga: dict, descricao_completa: str | None) -> dict:
    """Tecnologias por grupo + conceitos. Com a descrição completa colada pelo usuário, ela refaz a leitura."""
    if descricao_completa and descricao_completa.strip():
        r = separar_requisitos(descricao_completa)
        texto = "\n".join(filter(None, [vaga.get("titulo"), r.texto_relevante]))
        obrig, desej, ativ = r.obrigatorios, r.desejaveis, r.citados_em_atividades
        tecnologias, conceitos = detectar_tecnologias(texto), detectar_conceitos(texto)
    else:
        obrig, desej, ativ = (vaga.get("req_obrigatorios") or []), (vaga.get("req_desejaveis") or []), (vaga.get("citados_em_atividades") or [])
        tecnologias, conceitos = list(vaga.get("tecnologias") or []), list(vaga.get("conceitos") or [])
    so_tec = lambda itens: [i for i in dict.fromkeys(itens) if i in cfg.TECNOLOGIAS]
    obrig, desej, ativ = so_tec(obrig), so_tec(desej), so_tec(ativ)
    mencoes = [t for t in tecnologias if t not in obrig + desej + ativ]
    todos = obrig + desej + ativ + mencoes
    if any(t in SERVICOS_AWS for t in todos):                      # serviço específico vence a "AWS" genérica
        obrig, desej, ativ, mencoes = ([t for t in lista if t != "AWS"] for lista in (obrig, desej, ativ, mencoes))
    return {"obrigatorio": obrig, "desejavel": desej, "atividade": ativ, "mencao": mencoes, "conceitos": conceitos}


def _relevante(texto: str, techs: set[str], conceitos: set[str]) -> tuple[int, list[str]]:
    t_achadas = [t for t in detectar_tecnologias(texto) if t in techs]
    c_achados = [c for c in detectar_conceitos(texto) if c in conceitos]
    pontos = 2 * len(t_achadas) + len(c_achados) + (1 if _DADOS.search(sem_acento(texto)) else 0)
    return pontos, t_achadas + c_achados


def _juntar(frases: list[str]) -> str:
    """Une frases soltas numa só, sem repetir o ponto final de cada uma."""
    limpas = [f.strip().rstrip(".;") for f in frases if f and f.strip()]
    return "; ".join(limpas) + ("." if limpas else "")


def _texto_bases(bases: list[dict]) -> str | None:
    partes = [f"{b['base']} ({b['volume']})" if b.get("volume") else b["base"] for b in bases]
    if not partes:
        return None
    return ("Importação e integração de dados públicos: " + ", ".join(partes)
            + ". Volumes aproximados de cada base, não de todos os processos.")


def analisar(vaga: dict, comb: dict, descricao_completa: str | None = None) -> dict:
    itens = _itens_da_vaga(vaga, descricao_completa)
    requisitos, por_origem = [], defaultdict(lambda: {"motivos": [], "pontos": 0})
    for grupo, rotulo_grupo in GRUPOS:
        for nome in itens[grupo]:
            if nome == "AWS":
                nivel, origens = "aws_generica", sorted({o for s in ("S3", "SQS", "Lambda") for o in _evidencia(comb, s)[1]})
            else:
                nivel, origens = _evidencia(comb, nome)
            requisitos.append({"nome": nome, "grupo": grupo, "rotulo_grupo": rotulo_grupo, "nivel": nivel,
                               "rotulo": ROTULO_EVIDENCIA[nivel], "origens": _nome_origens(comb, origens)})
            if nivel in ("profissional", "projeto", "laboratorio", "aws_generica"):
                for o in origens:
                    por_origem[o]["motivos"].append(nome)
                    por_origem[o]["pontos"] += 2
    conceitos = []
    for nome in itens["conceitos"]:
        nivel, origens = _evidencia(comb, nome, "conceitos")
        conceitos.append({"nome": nome, "nivel": nivel, "rotulo": ROTULO_EVIDENCIA[nivel], "origens": _nome_origens(comb, origens)})
        if nivel in ("profissional", "projeto", "laboratorio"):
            for o in origens:
                por_origem[o]["motivos"].append(nome)
                por_origem[o]["pontos"] += 1

    # Comprovado = tem evidência real. "Em estudo" e "sem evidência" são lacunas e nunca entram aqui.
    comprovados = {n: [r["nome"] for r in requisitos if r["nivel"] == n] for n in ORDEM_EVIDENCIA if n not in ("nenhuma", "estudo")}
    comprovados = {n: v for n, v in comprovados.items() if v}
    aws = [r["nome"] for r in requisitos if r["nivel"] == "aws_generica"]
    lacunas_obrig = [r["nome"] for r in requisitos if r["nivel"] == "nenhuma" and r["grupo"] == "obrigatorio"]
    lacunas_desej = [r["nome"] for r in requisitos if r["nivel"] == "nenhuma" and r["grupo"] != "obrigatorio"]
    em_estudo = [r["nome"] for r in requisitos if r["nivel"] == "estudo"]

    destaques = {tipo: [] for tipo in ("Experiência profissional", "Projeto pessoal", "Laboratório")}
    for origem, d in sorted(por_origem.items(), key=lambda kv: -kv[1]["pontos"]):
        e = comb["entidades"].get(origem)
        if e:
            destaques[e["tipo"]].append({"id": origem, "nome": e["nome"], "motivos": list(dict.fromkeys(d["motivos"]))})

    techs_vaga = {r["nome"] for r in requisitos}
    conceitos_vaga = {c["nome"] for c in conceitos}
    experiencias = []
    for exp in comb["profissional"]:
        if exp["id"] not in por_origem:
            continue
        candidatas = []
        for i, texto in enumerate(exp["atividades"] + exp["complementos"]):
            pontos, motivos = _relevante(texto, techs_vaga, conceitos_vaga)
            if pontos > 0:
                candidatas.append((-pontos, i, texto, motivos))
        escolhidas = [(t, m) for _, _, t, m in sorted(candidatas)[:MAX_ATIVIDADES]]
        experiencias.append({"id": exp["id"], "cargo": exp["cargo"], "empresa": exp["empresa"], "periodo": exp["periodo"],
                             "atividades": escolhidas, "bases": _texto_bases(exp["bases_importadas"])})

    outros = []
    for p in comb["projetos"]:
        if p["id"] in por_origem:
            publicado = p.get("visibilidade") == "publico"
            situacao = ("publicado no GitHub" + (f": {p['link']}" if p.get("link") else "")) if publicado else \
                       f"{p.get('situacao') or 'em desenvolvimento'} (não publicado)"
            corpo = _juntar(p["destaques"]) or (p.get("descricao") or "")
            outros.append({"tipo": "Projeto pessoal", "nome": p["nome"], "situacao": situacao,
                           "texto": f"{p['nome']} (projeto pessoal, {situacao}): {corpo}",
                           "motivos": list(dict.fromkeys(por_origem[p["id"]]["motivos"]))})
    for lab in comb["laboratorios"]:
        if lab["id"] in por_origem:
            outros.append({"tipo": "Laboratório", "nome": lab["nome"], "situacao": "ambiente de estudo, não produtivo",
                           "texto": f"{lab['nome']} (laboratório, ambiente de estudo): " + _juntar(lab["destaques"]),
                           "motivos": list(dict.fromkeys(por_origem[lab["id"]]["motivos"]))})

    estudos = [e for e in comb["estudos"]]
    formacao = []
    for f in comb["formacao"]:
        status = f.get("status") or ""
        inicio = f" desde {f['inicio'][5:7]}/{f['inicio'][:4]}" if f.get("inicio") else ""
        formacao.append(f"{f['curso']} — {f['instituicao']}" + (f" ({status}{inicio})" if status else ""))
    for c in comb["cursos"]:
        situacao = {"concluido": "concluído"}.get(c.get("situacao"), c.get("situacao") or "")
        formacao.append(f"{c['nome']} ({situacao}; {'curso, não é a certificação' if c.get('tipo') == 'curso' else c.get('tipo', '')})")

    return {
        "titulo": comb["titulo_sugerido"], "resumo": comb["resumo"],
        "requisitos": requisitos, "conceitos": conceitos, "comprovados": comprovados, "aws_generica": aws,
        "lacunas_obrigatorias": lacunas_obrig, "lacunas_desejaveis": lacunas_desej, "em_estudo": em_estudo,
        "destaques": destaques, "experiencias": experiencias, "outros": outros, "estudos": estudos, "formacao": formacao,
        "alertas": list(vaga.get("alertas") or []),
        "avisos": list(AVISOS_FIXOS) + ([f"Lacuna(s) obrigatória(s): {', '.join(lacunas_obrig)}. Não escreva como experiência."]
                                         if lacunas_obrig else []) +
                  ([f"Em estudo, sem experiência prática: {', '.join(em_estudo)}. Cite como estudo, não como experiência."]
                   if em_estudo else []),
        "usou_descricao_completa": bool((descricao_completa or "").strip()),
    }


def formatar(analise: dict, vaga: dict | None = None) -> str:
    """Texto final (Markdown) para copiar. Sempre com o nível da evidência de cada item."""
    L = []
    if vaga:
        L += [f"# Sugestões para: {vaga.get('titulo')} — {vaga.get('empresa') or 'empresa não identificada'}", ""]
    L += ["## Título sugerido", analise["titulo"], "", "## Resumo sugerido", analise["resumo"], ""]
    L.append("## O que a vaga pede e o que você comprova")
    for r in analise["requisitos"]:
        L.append(f"- {r['nome']} ({r['rotulo_grupo'].lower()}): {r['rotulo']}" + (f" — {'; '.join(r['origens'])}" if r["origens"] else ""))
    if not analise["requisitos"]:
        L.append("- Nenhuma tecnologia identificada na vaga.")
    L.append("")
    for tipo, itens in analise["destaques"].items():
        if itens:
            L.append(f"## {tipo} para destacar")
            L += [f"- {i['nome']} (por: {', '.join(i['motivos'])})" for i in itens] + [""]
    for e in analise["experiencias"]:
        L.append(f"## Atividades para o topo — {e['cargo']}, {e['empresa']} ({e['periodo']})")
        L += [f"- {t}" for t, _ in e["atividades"]]
        if e["bases"]:
            L.append(f"- {e['bases']}")
        L.append("")
    if analise["outros"]:
        L.append("## Projetos pessoais e laboratório (separados da experiência profissional)")
        L += [f"- {o['texto']}" for o in analise["outros"]] + [""]
    if analise["estudos"]:
        L += ["## Em estudo (sem experiência prática)", "- " + ", ".join(analise["estudos"]), ""]
    L += ["## Formação e cursos"] + [f"- {f}" for f in analise["formacao"]] + [""]
    L.append("## Lacunas e cuidados")
    L += [f"- {a}" for a in analise["avisos"]]
    L += [f"- Alerta da vaga: {a}" for a in analise["alertas"]]
    return "\n".join(L)
