"""Nota de compatibilidade (0 a 100), confiança e elegibilidade das vagas de Engenharia de Dados.

Funções puras: recebem a vaga (dict de normalizar.montar_vaga_dados) e o perfil (seção `pontuacao_dados`
de curriculo/base/curriculo_dados.yaml) e devolvem uma Avaliacao explicável. Nada é gravado e o YAML
não é lido aqui (use carregar_perfil() para isso).

Nota (soma das parcelas, round, limitada a 0-100):
    Área do cargo ........ 10   Eng. de Dados 10 · Analytics Engineer e Dev ETL 8 · relacionada 5
    Senioridade .......... 20   Júnior 20 · Trainee 18 · Estágio 15 · não informado 12 · Pleno 4 · Sênior 0
    Fundamentos .......... 10   Python e SQL: 5 × evidência de cada (não citado: 2,5)
    Ecossistema .......... 30   30 × (0,3 + 0,7 × C), C = Σ(peso do requisito × evidência) / Σ(peso do requisito)
    Conceitos ............ 10   10 × média das evidências dos conceitos citados (nenhum citado: 3)
    Formação ............. 5    atende 5 · não exige 4 · não confirmado 2 (+ alerta)
    Modalidade ........... 15   Remoto 15 · não informado 6 · híbrido 2 · presencial 0

Evidência: profissional 1,0 · projeto 0,8 · laboratório 0,6 · estudo 0,3 · nenhuma 0 (vem do perfil).
Alertas (formação, anos de experiência, local fora do Brasil, inglês avançado) NÃO mudam a nota.
"""

import re
from dataclasses import dataclass, field

from vagas.tratamento.normalizar import sem_acento
from vagas.trilhas.dados import config as cfg
from vagas.trilhas.dados.normalizar import _cabecalho, html_para_linhas, separar_requisitos

NOTA_ALTA, NOTA_MEDIA = 75, 60

FUNDAMENTOS = ("Python", "SQL")
SERVICOS_AWS = ("S3", "SQS", "Lambda", "Glue", "Athena", "Redshift", "EMR", "Kinesis")
PISO_ECOSSISTEMA = 0.3
PESO_OBRIGATORIO, PESO_DESEJAVEL = 1.0, 0.5

PONTOS_AREA = {cfg.CATEGORIA_ENGENHARIA_DADOS: 10, cfg.CATEGORIA_ANALYTICS_ENGINEER: 8,
               cfg.CATEGORIA_DEV_ETL: 8, cfg.CATEGORIA_RELACIONADA: 5}   # 'relacionada': valor adotado (não estava definido)
PONTOS_NIVEL = {cfg.NIVEL_JUNIOR: 20, cfg.NIVEL_TRAINEE: 18, cfg.NIVEL_ESTAGIO: 15, None: 12,
                cfg.NIVEL_PLENO: 4, cfg.NIVEL_SENIOR: 0}
PONTOS_MODALIDADE = {"remoto": 15, None: 6, "hibrido": 2, "presencial": 0}
NOMES_NIVEL = {cfg.NIVEL_JUNIOR: "júnior", cfg.NIVEL_TRAINEE: "trainee", cfg.NIVEL_ESTAGIO: "estágio",
               cfg.NIVEL_PLENO: "pleno", cfg.NIVEL_SENIOR: "sênior"}
ROTULO_EVIDENCIA = {"profissional": "experiência profissional", "projeto": "projeto pessoal",
                    "laboratorio": "laboratório", "estudo": "em estudo", "nenhuma": "sem evidência"}

MSG_ESTAGIO_GRADUACAO = ("Exige graduação em curso. Sua formação atual (pós em andamento) pode não atender; "
                         "confirme com a empresa.")
MSG_FORA_DO_BRASIL = "Localização fora do Brasil; trabalho remoto para o Brasil não confirmado."

# --------------------------------------------------------------------------- padrões (texto sem acento, minúsculo)
_FORMACAO = re.compile(
    r"\bgraduacao\b|ensino superior|curso superior|nivel superior|superior completo|superior em|faculdade|"
    r"universidade|bacharel\w*|bachelor|\bdegree\b|undergraduate|tecnologo|\bcollege\b")
_EM_CURSO = re.compile(
    r"cursando|graduando|estudante|matriculad\w+|em andamento|enrolled|pursuing|currently studying|studying|\bcursar\b|\bcursa\b")
_NAO_EXIGENCIA = re.compile(r"desejav|diferencial|preferred|nice to have|\bplus\b|bonus|\bou equivalente\b|or equivalent")
_ANOS = [
    re.compile(r"(\d+)\s*\+?\s*(?:anos|years?|yrs?)\s*(?:(?:de|of)\s+)?(?:experiencia|experience|exp\w*)"),
    re.compile(r"(?:minimo|minimum|at least|pelo menos|mais de|over)\s+(?:de\s+)?(\d+)\s*\+?\s*(?:anos|years?)"),
    re.compile(r"experiencia\s+(?:minima\s+)?de\s+(\d+)\s*\+?\s*anos"),
]
_PAISES_FORA = re.compile(
    r"mexico|argentina|chile|colombia|peru\b|uruguai|uruguay|paraguai|bolivia|equador|venezuela|portugal|espanha|spain|"
    r"estados unidos|united states|\busa\b|canada|reino unido|united kingdom|\buk\b|irlanda|ireland|alemanha|germany|"
    r"franca|france|italia|italy|holanda|netherlands|paises baixos|india\b|china|japao|japan|singapur|singapore|"
    r"australia|suica|switzerland|polonia|poland|romenia|israel|emirados|dubai")
_BRASIL = re.compile(r"brasil|brazil|\bbr\b")
_REMOTO_PARA_BRASIL = re.compile(
    r"(?:remot\w*|remote|home.?office|anywhere).{0,40}(?:brasil|brazil|latam|latin america|worldwide|global)|"
    r"(?:brasil|brazil|latam|latin america|worldwide).{0,40}(?:remot\w*|remote)")
_INGLES_AVANCADO = re.compile(
    r"ingles\s+(?:avancado|fluente|c[12]\b)|fluencia\s+em\s+ingles|fluent\s+english|english\s+fluency|advanced\s+english|"
    r"proficient\s+in\s+english|business[\s-]level\s+english|c[12]\s+english|fluent\s+in\s+english")


# --------------------------------------------------------------------------- resultado
@dataclass
class Parcela:
    nome: str
    pontos: float
    maximo: int
    detalhe: str = ""


@dataclass
class Confianca:
    pontos: int
    nivel: str                      # 'alta' | 'media' | 'baixa'
    motivos: list[str] = field(default_factory=list)


@dataclass
class Avaliacao:
    nota: int
    faixa: str                      # 'alta' | 'media' | 'baixa'
    parcelas: list[Parcela]
    motivos: list[str]              # inclui os alertas (⚠️)
    alertas: list[str]
    confianca: Confianca
    elegibilidade: str              # 'ok' | 'alerta' | 'nao_se_aplica'

    def parcela(self, nome: str) -> Parcela:
        return next(p for p in self.parcelas if p.nome == nome)


def faixa_da_nota(n: int) -> str:
    return "alta" if n >= NOTA_ALTA else "media" if n >= NOTA_MEDIA else "baixa"


def carregar_perfil(caminho=None) -> tuple[dict, list[dict]]:
    """(pontuacao_dados, formacao) de curriculo/base/curriculo_dados.yaml, com o carregador existente."""
    from vagas.config import RAIZ
    from vagas.curriculo.base import carregar
    base = carregar(caminho or RAIZ / "curriculo" / "base" / "curriculo_dados.yaml")
    return base["pontuacao_dados"], base.get("formacao") or []


# --------------------------------------------------------------------------- evidências
def _evidencia(perfil: dict, grupo: str, nome: str) -> tuple[str, float]:
    nivel = ((perfil.get(grupo) or {}).get(nome) or {}).get("nivel", "nenhuma")
    return nivel, float((perfil.get("pesos_evidencia") or {}).get(nivel, 0.0))


def _lista(itens: list[str]) -> str:
    return ", ".join(itens)


# --------------------------------------------------------------------------- formação e elegibilidade
def _linhas_com_exigencia(descricao: str | None) -> list[str]:
    """Linhas (sem acento) que falam de formação e valem como exigência (fora de desejáveis e seções neutras)."""
    achadas, estado = [], "geral"
    for linha in html_para_linhas(descricao):
        cab = _cabecalho(linha)
        if cab:
            estado = "geral" if cab[0] == cfg.GRUPO_CONTEINER else cab[0]
            linha = cab[1]
        if estado in (cfg.GRUPO_DESEJAVEL, cfg.GRUPO_NEUTRO):
            continue
        t = re.sub(r"pos[\s\-]*graduacao", "posgraduacao", sem_acento(linha))   # pós-graduação não é graduação
        if _FORMACAO.search(t) and not _NAO_EXIGENCIA.search(t):
            achadas.append(t)
    return achadas


def _formacao_confirmada(formacao: list[dict] | None) -> bool:
    """Só vale como confirmada a formação com conclusão informada no perfil (a pós em andamento não conta)."""
    return any(f.get("conclusao") for f in (formacao or []))


def avaliar_formacao(vaga: dict, formacao: list[dict] | None) -> tuple[float, str, str, list[str]]:
    """(pontos, elegibilidade, detalhe, alertas)."""
    linhas = _linhas_com_exigencia(vaga.get("descricao"))
    if not linhas:
        return 4.0, "nao_se_aplica", "a vaga não exige formação", []
    em_curso = any(_EM_CURSO.search(l) for l in linhas)
    if em_curso or vaga.get("nivel") in (cfg.NIVEL_ESTAGIO, cfg.NIVEL_TRAINEE):
        return 2.0, "alerta", "exige graduação em curso; não confirmado", [MSG_ESTAGIO_GRADUACAO]
    if _formacao_confirmada(formacao):
        return 5.0, "ok", "exige graduação e o perfil tem formação concluída", []
    return (2.0, "alerta", "exige graduação; conclusão não confirmada no perfil",
            ["Exige graduação; a conclusão da sua formação não está confirmada no perfil."])


# --------------------------------------------------------------------------- alertas independentes da nota
def anos_de_experiencia_exigidos(texto: str | None) -> int | None:
    """Maior número de anos de experiência exigido, se for 3 ou mais."""
    t = sem_acento(texto or "")
    anos = [int(m.group(1)) for p in _ANOS for m in p.finditer(t)]
    maior = max(anos, default=0)
    return maior if maior >= 3 else None


def fora_do_brasil(vaga: dict) -> bool:
    """Local em outro país e sem confirmação de trabalho remoto elegível para o Brasil."""
    local = sem_acento(vaga.get("localizacao") or "")
    if not local or _BRASIL.search(local) or not _PAISES_FORA.search(local):
        return False
    texto = sem_acento(" ".join(filter(None, [vaga.get("titulo"), vaga.get("localizacao"), vaga.get("descricao")])))
    return not _REMOTO_PARA_BRASIL.search(texto)


def exige_ingles_avancado(texto: str | None) -> bool:
    return bool(_INGLES_AVANCADO.search(sem_acento(texto or "")))


# --------------------------------------------------------------------------- confiança
def _tem_descricao(vaga: dict) -> bool:
    d = (vaga.get("descricao") or "").strip()
    return bool(d) and not vaga.get("so_titulo") and sem_acento(d) != sem_acento(vaga.get("titulo") or "").strip()


def avaliar_confianca(vaga: dict) -> Confianca:
    pontos, motivos = 0, []
    if _tem_descricao(vaga):
        pontos += 2
    else:
        motivos.append("❔ Só o título (sem descrição da vaga)")
    r = separar_requisitos(vaga.get("descricao"))
    if r.cabecalhos_obrigatorios and r.cabecalhos_desejaveis and r.obrigatorios and r.desejaveis:
        pontos += 1
    else:
        motivos.append("❔ A descrição não separa requisitos obrigatórios e desejáveis")
    itens = len(set(vaga.get("tecnologias") or []) | set(vaga.get("conceitos") or []))
    if itens >= 5:
        pontos += 2
    elif itens >= 3:
        pontos += 1
        motivos.append(f"❔ Poucas tecnologias e conceitos identificados ({itens})")
    else:
        motivos.append(f"❔ Quase nenhuma tecnologia ou conceito identificado ({itens})")
    if vaga.get("nivel"):
        pontos += 1
    else:
        motivos.append("❔ Nível não informado")
    if vaga.get("modelo_trabalho"):
        pontos += 1
    else:
        motivos.append("❔ Modalidade não informada")
    return Confianca(pontos, "alta" if pontos >= 5 else "media" if pontos >= 3 else "baixa", motivos)


# --------------------------------------------------------------------------- nota
def calcular(vaga: dict, perfil: dict, formacao: list[dict] | None = None) -> Avaliacao:
    """Avalia uma vaga já montada (normalizar.montar_vaga_dados). `perfil` = pontuacao_dados do YAML;
    `formacao` = lista `formacao` do mesmo YAML (opcional: sem ela nenhuma formação conta como confirmada)."""
    if not vaga or not vaga.get("categoria_cargo"):
        raise ValueError("vaga fora da trilha de Engenharia de Dados: não há nota")
    motivos: list[str] = []
    parcelas: list[Parcela] = []

    # --- Área do cargo
    categoria = vaga["categoria_cargo"]
    pts_area = PONTOS_AREA[categoria]
    parcelas.append(Parcela("area", pts_area, 10, categoria))
    if categoria == cfg.CATEGORIA_RELACIONADA:
        motivos.append("⚠️ Cargo apenas relacionado a Engenharia de Dados (não é cargo-alvo)")

    # --- Senioridade
    nivel = vaga.get("nivel")
    pts_nivel = PONTOS_NIVEL[nivel]
    parcelas.append(Parcela("senioridade", pts_nivel, 20, NOMES_NIVEL.get(nivel, "não informado")))
    if nivel in (cfg.NIVEL_PLENO, cfg.NIVEL_SENIOR):
        motivos.append(f"⚠️ Vaga {NOMES_NIVEL[nivel]}: fora do nível-alvo")
    elif nivel is None:
        motivos.append("❔ Nível não informado")
    else:
        motivos.append(f"✅ Nível {NOMES_NIVEL[nivel]}")

    # --- Fundamentos (Python e SQL), contados só aqui
    tecnologias = vaga.get("tecnologias") or []
    pts_fund, citados_fund = 0.0, []
    for nome in FUNDAMENTOS:
        if nome in tecnologias:
            nivel_ev, peso = _evidencia(perfil, "tecnologias", nome)
            pts_fund += 5 * peso
            citados_fund.append(f"{nome} ({ROTULO_EVIDENCIA[nivel_ev]})")
        else:
            pts_fund += 2.5
    parcelas.append(Parcela("fundamentos", pts_fund, 10, _lista(citados_fund) or "Python e SQL não citados"))
    if citados_fund:
        motivos.append("➕ Fundamentos: " + _lista(citados_fund))
    for nome in FUNDAMENTOS:
        if nome not in tecnologias:
            motivos.append(f"❔ {nome} não citado")

    # --- Ecossistema (sem Python e SQL; só requisitos, nunca itens citados apenas em atividades)
    obrig = [i for i in vaga.get("req_obrigatorios") or [] if i in cfg.TECNOLOGIAS and i not in FUNDAMENTOS]
    desej = [i for i in vaga.get("req_desejaveis") or [] if i in cfg.TECNOLOGIAS and i not in FUNDAMENTOS]
    if any(i in SERVICOS_AWS for i in obrig + desej):
        obrig, desej = [i for i in obrig if i != "AWS"], [i for i in desej if i != "AWS"]   # serviço específico vence a "AWS" genérica
    soma = total = 0.0
    por_evidencia: dict[str, list[str]] = {}
    lacunas_obrig, lacunas_desej = [], []
    for itens, peso_req, lacunas in ((obrig, PESO_OBRIGATORIO, lacunas_obrig), (desej, PESO_DESEJAVEL, lacunas_desej)):
        for nome in itens:
            if nome == "AWS":
                nivel_ev, peso_ev = "aws_generica", float(perfil.get("aws_generica", 0.8))
                por_evidencia.setdefault("aws_generica", []).append(nome)
            else:
                nivel_ev, peso_ev = _evidencia(perfil, "tecnologias", nome)
                por_evidencia.setdefault(nivel_ev, []).append(nome)
            soma += peso_req * peso_ev
            total += peso_req
            if peso_ev == 0:
                lacunas.append(nome)
    c = soma / total if total else 0.0
    pts_eco = 30 * (PISO_ECOSSISTEMA + 0.7 * c)
    parcelas.append(Parcela("ecossistema", pts_eco, 30, f"C={c:.4f}" if total else "sem requisitos de ecossistema"))
    if not total:
        motivos.append("❔ Sem requisitos de ecossistema identificados (piso de 9 pontos)")
    for nivel_ev, prefixo in (("profissional", "✅ Experiência profissional: "), ("projeto", "➕ Projeto pessoal: "),
                              ("laboratorio", "➕ Laboratório: "), ("estudo", "➕ Em estudo: ")):
        if por_evidencia.get(nivel_ev):
            motivos.append(prefixo + _lista(por_evidencia[nivel_ev]))
    if por_evidencia.get("aws_generica"):
        motivos.append("➕ AWS (genérica): experiência prática com S3, SQS e Lambda, não com todo o ecossistema")
    if lacunas_obrig:
        motivos.append("⚠️ Lacuna obrigatória: " + _lista(lacunas_obrig))
    if lacunas_desej:
        motivos.append("⚠️ Lacuna desejável: " + _lista(lacunas_desej))

    # --- Conceitos transferíveis
    conceitos = vaga.get("conceitos") or []
    if conceitos:
        pesos = [_evidencia(perfil, "conceitos", n) for n in conceitos]
        pts_con = 10 * sum(p for _, p in pesos) / len(pesos)
        detalhe = "; ".join(f"{n} ({ROTULO_EVIDENCIA[e]})" for n, (e, _) in zip(conceitos, pesos))
        motivos.append("➕ Conceitos: " + detalhe)
    else:
        pts_con, detalhe = 3.0, "nenhum conceito identificável"
        motivos.append("❔ A vaga não cita conceitos identificáveis (3 pontos)")
    parcelas.append(Parcela("conceitos", pts_con, 10, detalhe))

    # --- Formação e elegibilidade
    pts_form, elegibilidade, detalhe_form, alertas = avaliar_formacao(vaga, formacao)
    parcelas.append(Parcela("formacao", pts_form, 5, detalhe_form))

    # --- Modalidade (preferência: 100% remoto; a cidade não conta)
    modelo = vaga.get("modelo_trabalho")
    pts_mod = PONTOS_MODALIDADE[modelo]
    parcelas.append(Parcela("modalidade", pts_mod, 15, modelo or "não informada"))
    motivos.append({"remoto": "🏠 Remoto", None: "❔ Modalidade não informada",
                    "hibrido": "🚗 Híbrido: fora da preferência por 100% remoto",
                    "presencial": "🚗 Presencial: fora da preferência por 100% remoto"}[modelo])

    # --- Alertas independentes da nota
    texto = separar_requisitos(vaga.get("descricao")).texto_relevante
    anos = anos_de_experiencia_exigidos(texto)
    if anos:
        alertas.append(f"Exige {anos} anos de experiência ou mais; senioridade provável acima do nível da vaga.")
    if fora_do_brasil(vaga):
        alertas.append(MSG_FORA_DO_BRASIL)
    if exige_ingles_avancado(" ".join(filter(None, [vaga.get("titulo"), texto]))):
        alertas.append("Exige inglês avançado ou fluente (sem desconto na nota).")
    motivos += [f"⚠️ {a}" for a in alertas]

    nota = max(0, min(100, round(sum(p.pontos for p in parcelas))))
    return Avaliacao(nota, faixa_da_nota(nota), parcelas, motivos, alertas, avaliar_confianca(vaga), elegibilidade)
