"""Classificação e normalização de vagas da trilha de Engenharia de Dados.

Funções puras (sem banco, sem rede, sem ler currículo). Reaproveita, sem alterar, os utilitários
da trilha Laravel: sem_acento, chave_dedupe e detectar_modelo.

O que este módulo decide:
  - a CATEGORIA do cargo (engenharia_dados, analytics_engineer, dev_etl, relacionada ou fora da trilha);
  - o NÍVEL (estágio, trainee, júnior, pleno, sênior ou não informado);
  - as tecnologias e os conceitos MENCIONADOS;
  - quais deles são requisitos OBRIGATÓRIOS, DESEJÁVEIS ou só citados em ATIVIDADES (pelos cabeçalhos);
  - se a vaga é ALVO da trilha.

O que NÃO decide (etapas seguintes): nota, confiança, elegibilidade e evidências do perfil.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from bs4 import BeautifulSoup

from vagas.tratamento.normalizar import chave_dedupe, detectar_modelo, sem_acento
from vagas.trilhas.dados import config as cfg


# --------------------------------------------------------------------------- categoria do cargo
@dataclass(frozen=True)
class Classificacao:
    """`categoria` é None quando a vaga não entra na trilha. `motivo` explica a decisão."""
    categoria: str | None
    motivo: str
    sinais: tuple[str, ...] = ()


def _titulo_para_negativos(titulo: str) -> str:
    return re.sub(cfg.IGNORAR_NO_TITULO_NEGATIVO, " ", sem_acento(titulo))


def contar_sinais_fortes(*textos: str | None) -> list[str]:
    """Sinais fortes de Engenharia de Dados (termos próprios da área) citados nos textos, sem repetir."""
    t = sem_acento(" ".join(x for x in textos if x))
    return [nome for nome, padrao in cfg.SINAIS_FORTES.items() if re.search(padrao, t)]


def classificar_cargo(titulo: str, descricao: str | None = None) -> Classificacao:
    """Decide a categoria do cargo. Ordem das regras:

    1. Título negativo (cientista/analista de dados, BI, ML engineer, DBA): fora da trilha,
       mesmo com título positivo junto e mesmo que a descrição fale de pipelines.
    2. Título positivo: engenharia_dados, analytics_engineer ou dev_etl.
    3. Título genérico com 3 ou mais sinais fortes na descrição: `relacionada` (nunca é alvo).
    4. Qualquer outro caso: fora da trilha. Python e SQL, sozinhos, não contam como sinal.
    """
    t = sem_acento(titulo)
    t_neg = _titulo_para_negativos(titulo)
    for nome, padrao in cfg.TITULOS_NEGATIVOS.items():
        if re.search(padrao, t_neg):
            return Classificacao(None, f"titulo_negativo:{nome}")
    for categoria, padrao in cfg.TITULOS_POSITIVOS.items():
        if re.search(padrao, t):
            return Classificacao(categoria, "titulo_positivo")
    sinais = contar_sinais_fortes(titulo, descricao)
    if len(sinais) >= cfg.MIN_SINAIS_FORTES:
        return Classificacao(cfg.CATEGORIA_RELACIONADA, f"sinais_fortes:{len(sinais)}", tuple(sinais))
    return Classificacao(None, f"sinais_insuficientes:{len(sinais)}", tuple(sinais))


# --------------------------------------------------------------------------- nível
def detectar_nivel(titulo: str, rotulos: list[str] | None = None) -> str | None:
    """Nível da vaga: 'estagio', 'trainee', 'junior', 'pleno', 'senior' ou None (não informado).

    Procura primeiro no título e só depois nos rótulos (labels) da fonte. A descrição não é usada:
    ela cita outros níveis ("trabalhe com devs sêniores"). Com dois níveis no mesmo texto,
    vale o MENOR ("Júnior/Pleno" -> junior). Lead, staff e principal só indicam sênior junto de um cargo.
    """
    for texto in (sem_acento(titulo), sem_acento(" ".join(rotulos or []))):
        for nivel, padrao in cfg.NIVEIS_PADROES.items():  # do menor para o maior
            if re.search(padrao, texto):
                return nivel
    return None


def e_alvo(categoria: str | None, nivel: str | None) -> bool:
    """Alvo da trilha: categoria-alvo (nunca 'relacionada') e nível estágio, trainee, júnior ou não informado."""
    return categoria in cfg.CATEGORIAS_ALVO and nivel in cfg.NIVEIS_ALVO


# --------------------------------------------------------------------------- tecnologias e conceitos
def _detectar(vocabulario: dict[str, str], *textos: str | None) -> list[str]:
    t = sem_acento(" ".join(x for x in textos if x))
    return [nome for nome, padrao in vocabulario.items() if re.search(padrao, t)]


def detectar_tecnologias(*textos: str | None) -> list[str]:
    """Tecnologias do vocabulário citadas. Citar não é dominar: a evidência vem do perfil (etapa 3)."""
    return _detectar(cfg.TECNOLOGIAS, *textos)


def detectar_conceitos(*textos: str | None) -> list[str]:
    return _detectar(cfg.CONCEITOS, *textos)


# --------------------------------------------------------------------------- texto e cabeçalhos
_BLOCOS_HTML = ("li", "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "div", "tr")
_TEM_HTML = re.compile(r"<\s*(br|li|p|h[1-6]|ul|ol|div|tr)\b", re.IGNORECASE)


def html_para_linhas(texto: str | None) -> list[str]:
    """Quebra a descrição em linhas. Se ela tiver HTML de bloco (<br>, <li>, <p>, <h1>-<h6>...),
    cada bloco vira uma linha, na ordem original; texto sem essas tags não muda."""
    if not texto:
        return []
    if _TEM_HTML.search(texto):
        sopa = BeautifulSoup(texto, "html.parser")
        for br in sopa.find_all("br"):
            br.replace_with("\n")
        for tag in sopa.find_all(_BLOCOS_HTML):
            tag.insert_before("\n")
            tag.insert_after("\n")
        texto = sopa.get_text("")
    return texto.replace("\r", "").split("\n")


def _termo_regex(termo: str) -> str:
    # Espaço e hífen dentro do termo valem um pelo outro.
    return re.sub(r"\\[ \-]", lambda _: r"[\s\-]+", re.escape(termo))


# (regex do termo, grupo), com os termos MAIS LONGOS primeiro: se dois casarem, vence o mais longo.
_TERMOS = sorted(((t, g) for g, ts in cfg.CABECALHOS.items() for t in ts), key=lambda x: -len(x[0]))
_PADROES_CABECALHO = []
for _termo, _grupo in _TERMOS:
    _corpo = _termo_regex(_termo)
    if _termo in cfg.CABECALHOS_PREFIXO_LIVRE:
        _regex = rf"^{_corpo}\b(?P<resto>.*)$"
    elif _termo in cfg.CABECALHOS_SOZINHOS:
        _regex = rf"^{_corpo}$"
    else:
        _regex = rf"^{_corpo}(?:\s*[:—–\-/(|]\s*(?P<resto>.*))?$"
    _PADROES_CABECALHO.append((re.compile(_regex), _grupo))

_ENFEITE_INICIAL = re.compile(r"^[^\w]+")      # '#', marcadores de lista, emojis, símbolos, '('
_NUMERACAO = re.compile(r"^\d+[.)]\s*")        # "1. ", "2) "
_FIM_SEM_PALAVRA = re.compile(r"[^\w)]+$")     # emojis e pontuação final (mantém ')' de "(obrigatórios)")


def _cabecalho(linha: str) -> tuple[str, str] | None:
    """(grupo, texto na mesma linha depois do cabeçalho) se a linha for um cabeçalho; senão None.

    Cabeçalho = linha de até 60 caracteres que COMEÇA com um termo do vocabulário (sem acento,
    minúsculas, sem negrito/itálico, sem enfeites no começo e no fim). Depois do termo, a linha termina
    ou traz um separador (':' '—' '–' '-' '/' '(' '|') seguido de qualquer texto. Palavras soltas
    depois do termo ("Requisitos para a vaga") não valem.
    """
    t = sem_acento(linha).replace("’", "'").replace("‘", "'")
    t = re.sub(r"[*_`]", "", t).strip()
    if not t or len(t) > cfg.MAX_CARACTERES_CABECALHO:
        return None
    t = _ENFEITE_INICIAL.sub("", t)
    t = _ENFEITE_INICIAL.sub("", _NUMERACAO.sub("", t))
    t = _FIM_SEM_PALAVRA.sub("", t)
    for padrao, grupo in _PADROES_CABECALHO:
        m = padrao.match(t)
        if m:
            return grupo, (m.groupdict().get("resto") or "").strip()
    return None


# --------------------------------------------------------------------------- requisitos
@dataclass
class Requisitos:
    """Itens (tecnologias e conceitos) separados por grupo, e o texto que vale para a vaga.

    Os contadores de cabeçalhos ficam para a etapa 3 (confiança); aqui não se calcula nenhum ponto.
    `cabecalhos_obrigatorios` inclui os de stack (que valem como obrigatórios).
    """
    obrigatorios: list[str] = field(default_factory=list)
    desejaveis: list[str] = field(default_factory=list)
    citados_em_atividades: list[str] = field(default_factory=list)
    cabecalhos_obrigatorios: int = 0
    cabecalhos_desejaveis: int = 0
    cabecalhos_atividades: int = 0
    cabecalhos_neutros: int = 0
    texto_relevante: str = ""    # tudo, menos as seções neutras (já com o HTML convertido)

    @property
    def tem_grupo_explicito(self) -> bool:
        return (self.cabecalhos_obrigatorios + self.cabecalhos_desejaveis) > 0


def separar_requisitos(descricao: str | None) -> Requisitos:
    """Separa os itens citados na descrição por seção.

    Cada linha herda o estado do último cabeçalho acima dela:
      geral (início, ou depois de "Descrição da vaga"), obrigatório, stack (= obrigatório), desejável,
      atividades ou neutro (benefícios, labels, como se candidatar...: ignorado).

    COM grupo explícito (algum cabeçalho obrigatório, desejável ou stack):
      obrigatórios = obrigatório + stack; desejáveis = desejável (menos os já obrigatórios);
      citados_em_atividades = só atividades (menos os já obrigatórios/desejáveis).
      Itens de "geral" e de atividades são apenas menções: nunca viram requisito.
    SEM grupo explícito (fallback da v3): obrigatórios = geral + atividades.
    """
    r = Requisitos()
    por_estado: dict[str, list[str]] = {}
    estado = "geral"
    contagem: Counter = Counter()
    for linha in html_para_linhas(descricao):
        achado = _cabecalho(linha)
        if achado:
            grupo, resto = achado
            contagem[grupo] += 1
            estado = "geral" if grupo == cfg.GRUPO_CONTEINER else grupo
            texto = resto
        else:
            texto = linha
        por_estado.setdefault(estado, []).append(texto)

    r.cabecalhos_obrigatorios = contagem[cfg.GRUPO_OBRIGATORIO] + contagem[cfg.GRUPO_STACK]
    r.cabecalhos_desejaveis = contagem[cfg.GRUPO_DESEJAVEL]
    r.cabecalhos_atividades = contagem[cfg.GRUPO_ATIVIDADES]
    r.cabecalhos_neutros = contagem[cfg.GRUPO_NEUTRO]
    r.texto_relevante = "\n".join(t for e, ts in por_estado.items() if e != cfg.GRUPO_NEUTRO for t in ts)

    def itens(*estados: str) -> list[str]:
        texto = "\n".join(t for e in estados for t in por_estado.get(e, []))
        return detectar_tecnologias(texto) + detectar_conceitos(texto)

    if r.tem_grupo_explicito:
        r.obrigatorios = itens(cfg.GRUPO_OBRIGATORIO, cfg.GRUPO_STACK)
        r.desejaveis = [i for i in itens(cfg.GRUPO_DESEJAVEL) if i not in r.obrigatorios]
        r.citados_em_atividades = [i for i in itens(cfg.GRUPO_ATIVIDADES)
                                   if i not in r.obrigatorios and i not in r.desejaveis]
    else:
        r.obrigatorios = itens("geral", cfg.GRUPO_ATIVIDADES)
    return r


# --------------------------------------------------------------------------- montagem da vaga
def montar_vaga_dados(
    *,
    fonte: str,
    id_externo: str,
    titulo: str,
    url: str,
    empresa: str | None = None,
    descricao: str | None = None,
    localizacao: str | None = None,
    publicada_em: datetime | str | None = None,
    rotulos: list[str] | None = None,
    so_titulo: bool = False,
) -> dict | None:
    """Monta a vaga no formato da trilha de dados, ou devolve None se ela não entra na trilha.

    - Classificação, tecnologias e conceitos usam o título e o TEXTO RELEVANTE (sem seções neutras,
      como "Labels" e "Benefícios"). Os rótulos do GitHub NÃO entram nas tecnologias (são tags
      genéricas do repositório), mas continuam valendo para o nível.
    - A modalidade lê a descrição inteira: seções neutras são neutras só para os requisitos.
    - Não grava nada e não calcula nota. As vagas `relacionada` voltam com `alvo=False`.
    """
    titulo = (titulo or "").strip()
    empresa = (empresa or "").strip() or None
    requisitos = separar_requisitos(descricao)
    classificacao = classificar_cargo(titulo, requisitos.texto_relevante)
    if classificacao.categoria is None:
        return None
    nivel = detectar_nivel(titulo, rotulos)
    return {
        "id": f"{fonte}:{id_externo}",
        "fonte": fonte,
        "id_externo": str(id_externo),
        "titulo": titulo,
        "empresa": empresa,
        "descricao": descricao,
        "url": url,
        "localizacao": localizacao,
        "modelo_trabalho": detectar_modelo(titulo, rotulos, descricao),
        "nivel": nivel,
        "categoria_cargo": classificacao.categoria,
        "tecnologias": detectar_tecnologias(titulo, requisitos.texto_relevante),
        "conceitos": detectar_conceitos(titulo, requisitos.texto_relevante),
        "req_obrigatorios": requisitos.obrigatorios,
        "req_desejaveis": requisitos.desejaveis,
        "citados_em_atividades": requisitos.citados_em_atividades,
        "chave_dedupe": chave_dedupe(titulo, empresa),
        "publicada_em": publicada_em,
        "so_titulo": so_titulo,
        "alvo": e_alvo(classificacao.categoria, nivel),
    }
