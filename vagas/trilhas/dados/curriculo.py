"""Combina o currículo original (curriculo.yaml) com o complemento da trilha de dados (curriculo_dados.yaml).

REGRAS
  - O curriculo.yaml continua sendo a fonte original de experiências, projetos, formação e cursos.
  - O curriculo_dados.yaml guarda só as evidências e os dados específicos da trilha e aponta para a origem
    (`origem_id` / `origem_curso`); cargo, período e atividades vêm da origem e nunca são repetidos.
  - Os dois arquivos NUNCA são alterados: `combinar` trabalha sobre cópias profundas, porque o carregador
    compartilhado (vagas.curriculo.base.carregar) devolve sempre o MESMO objeto em cache, que a trilha Laravel usa.
  - Uma origem que não existe é um erro explícito (OrigemNaoEncontrada), nunca um item omitido em silêncio.
"""

import copy
from pathlib import Path

from vagas.config import RAIZ
from vagas.curriculo import base as carregador

CAMINHO_DADOS = RAIZ / "curriculo" / "base" / "curriculo_dados.yaml"

TIPO_PROFISSIONAL, TIPO_PROJETO, TIPO_LABORATORIO = "Experiência profissional", "Projeto pessoal", "Laboratório"


class OrigemNaoEncontrada(ValueError):
    """Um item do curriculo_dados.yaml aponta para algo que não existe no curriculo.yaml (ou nele mesmo)."""


class CurriculoDadosNaoEncontrado(FileNotFoundError):
    pass


def carregar_combinado(caminho_dados: Path | None = None) -> dict:
    """Lê os dois arquivos com o carregador existente (sem modificá-lo) e devolve a combinação."""
    caminho = caminho_dados or CAMINHO_DADOS
    if not caminho.exists():
        raise CurriculoDadosNaoEncontrado(f"Perfil da trilha de dados não encontrado em {caminho}.")
    return combinar(carregador.carregar(), carregador.carregar(caminho))


def _achar(indice: dict, chave, o_que: str):
    if chave not in indice:
        raise OrigemNaoEncontrada(f"{o_que} '{chave}' não existe no curriculo.yaml (origem do curriculo_dados.yaml)")
    return indice[chave]


def combinar(base: dict, dados: dict) -> dict:
    """Devolve a visão combinada. Não altera `base` nem `dados` (nem compartilha listas ou dicionários com eles)."""
    base, dados = copy.deepcopy(base), copy.deepcopy(dados)
    experiencias = {e["id"]: e for e in base.get("experiencias", [])}
    projetos_base = {p["id"]: p for p in base.get("projetos", [])}
    formacao_base = {f["curso"]: f for f in base.get("formacao", [])}
    certificacoes_base = list(base.get("certificacoes") or [])

    entidades: dict[str, dict] = {}
    profissional = []
    for item in dados.get("experiencia_profissional", []):
        exp = _achar(experiencias, item["origem_id"], "Experiência")
        profissional.append({
            "id": exp["id"], "empresa": exp["empresa"], "cargo": exp["cargo"], "periodo": exp.get("periodo"),
            "atividades": list(exp.get("atividades") or []), "complementos": list(item.get("complementos") or []),
            "bases_importadas": list(item.get("bases_importadas") or []),
        })
        entidades[exp["id"]] = {"tipo": TIPO_PROFISSIONAL, "nome": f"{exp['empresa']} ({exp['cargo']})"}

    projetos = []
    for item in dados.get("projetos_pessoais", []):
        if "origem_id" in item:
            origem = _achar(projetos_base, item["origem_id"], "Projeto")
            projeto = {"id": origem["id"], "nome": origem["nome"], "link": origem.get("link") or "",
                       "visibilidade": item.get("visibilidade"), "situacao": item.get("situacao"),
                       "descricao": None,       # a descrição do original mistura laboratório: só os complementos valem
                       "destaques": list(item.get("complementos") or []),
                       "nao_usar_da_origem": list(item.get("nao_usar_da_origem") or [])}
        else:
            projeto = {"id": item["id"], "nome": item["nome"], "link": "", "visibilidade": item.get("visibilidade"),
                       "situacao": item.get("situacao"), "descricao": " ".join(str(item.get("descricao", "")).split()) or None,
                       "destaques": list(item.get("destaques") or []), "nao_usar_da_origem": []}
        projetos.append(projeto)
        entidades[projeto["id"]] = {"tipo": TIPO_PROJETO, "nome": projeto["nome"]}

    laboratorios = []
    for lab in dados.get("laboratorios", []):
        laboratorios.append({"id": lab["id"], "nome": lab["nome"], "contexto": lab.get("contexto"),
                             "destaques": list(lab.get("destaques") or [])})
        entidades[lab["id"]] = {"tipo": TIPO_LABORATORIO, "nome": lab["nome"]}

    formacao = []
    for item in dados.get("formacao", []):
        curso = _achar(formacao_base, item["origem_curso"], "Curso de formação")
        formacao.append({**curso, **{k: v for k, v in item.items() if k != "origem_curso"}})
    cursos = []
    for item in dados.get("cursos", []):
        if item["origem_curso"] not in certificacoes_base:
            raise OrigemNaoEncontrada(f"Curso '{item['origem_curso']}' não existe em certificacoes do curriculo.yaml")
        cursos.append({"nome": item["origem_curso"], **{k: v for k, v in item.items() if k != "origem_curso"}})

    pontuacao = dados.get("pontuacao_dados") or {}
    for grupo in ("tecnologias", "conceitos"):
        for nome, evidencia in (pontuacao.get(grupo) or {}).items():
            for origem in evidencia.get("origem") or []:
                if origem not in entidades:
                    raise OrigemNaoEncontrada(f"{grupo} '{nome}' cita a origem '{origem}', que não existe")

    return {"titulo_sugerido": dados.get("titulo_sugerido"), "resumo": " ".join(str(dados.get("resumo", "")).split()),
            "profissional": profissional, "projetos": projetos, "laboratorios": laboratorios,
            "estudos": list((dados.get("estudos") or {}).get("em_andamento") or []),
            "formacao": formacao, "cursos": cursos, "pontuacao_dados": pontuacao, "entidades": entidades}
