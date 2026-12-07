"""Regras e vocabulário da trilha de Engenharia de Dados.

Todos os padrões são aplicados a textos JÁ normalizados (minúsculos e sem acento,
via vagas.tratamento.normalizar.sem_acento). Aqui só há dados; a lógica está em normalizar.py.

Os nomes de tecnologias e de conceitos seguem os de curriculo/base/curriculo_dados.yaml
(seção pontuacao_dados), para a etapa 3 poder cruzar a vaga com as evidências do perfil.
Este módulo NÃO lê o YAML e NÃO atribui nível de evidência: isso é da pontuação.
"""

# --------------------------------------------------------------------------- categorias
CATEGORIA_ENGENHARIA_DADOS = "engenharia_dados"
CATEGORIA_ANALYTICS_ENGINEER = "analytics_engineer"
CATEGORIA_DEV_ETL = "dev_etl"
CATEGORIA_RELACIONADA = "relacionada"   # visível em "Todas", nunca é alvo

CATEGORIAS_ALVO = (CATEGORIA_ENGENHARIA_DADOS, CATEGORIA_ANALYTICS_ENGINEER, CATEGORIA_DEV_ETL)

# Títulos positivos, em ordem de prioridade (o primeiro que casar define a categoria).
# "Analista ETL" NÃO está aqui de propósito: continua fora dos cargos-alvo.
_ENG = r"engenheir[oa](\(a\))?"
_DESENV = r"(desenvolvedor[a]?(\(a\))?|dev\.?)"
TITULOS_POSITIVOS = {
    CATEGORIA_ENGENHARIA_DADOS: (
        rf"{_ENG}\s+de\s+dados|engenharia\s+de\s+dados|data\s+engineer(ing)?|big\s+data\s+engineer|"
        rf"data\s+platform\s+engineer(ing)?|{_ENG}\s+de\s+(plataforma\s+de\s+dados|big\s+data)"
    ),
    CATEGORIA_ANALYTICS_ENGINEER: r"analytics\s+engineer(ing)?",
    CATEGORIA_DEV_ETL: rf"\b{_DESENV}\s+(de\s+)?etl\b|\bdesenvolvedor[a]?(\(a\))?\s+de\s+dados|\betl\s+developer",
}

# Títulos negativos: excluem a vaga, mesmo que a descrição fale de pipelines e Spark.
# Têm prioridade sobre qualquer outro sinal (inclusive título positivo no mesmo título).
TITULOS_NEGATIVOS = {
    "Cientista de Dados": r"cientista[a]?(\(a\))?\s+de\s+dados|data\s+scien(tist|ce)",
    "Analista de Dados": r"analista[a]?(\(a\))?\s+de\s+dados|data\s+analyst",
    "BI": r"\bbi\b|business\s+intelligence",
    "ML Engineer": rf"\bml\s+engineer|machine\s+learning\s+engineer|{_ENG}\s+de\s+(machine\s+learning|ml)\b|\bmlops\b",
    "DBA": r"\bdba\b|administrador[a]?(\(a\))?\s+de\s+banco",
}
# "Power BI" é ferramenta, não cargo de BI: sai do título antes de procurar "BI".
IGNORAR_NO_TITULO_NEGATIVO = r"power\s*bi"

# Título genérico (nenhum padrão acima): precisa de pelo menos este número de sinais fortes distintos.
MIN_SINAIS_FORTES = 3
# Python e SQL NÃO são sinais fortes: backend também usa. Só termos próprios de dados.
SINAIS_FORTES = {
    "ETL": r"\betl\b",
    "ELT": r"\belt\b",
    "Pipeline de dados": r"pipelines?\s+de\s+dados|data\s+pipelines?",
    "Data Lake": r"data\s*lake|datalake",
    "Data Warehouse": r"data\s*warehouse|\bdwh?\b",
    "Lakehouse": r"lakehouse",
    "Spark": r"\bspark\b|pyspark",
    "Airflow": r"airflow",
    "dbt": r"\bdbt\b",
    "Databricks": r"databricks",
    "Glue": r"\baws\s+glue\b|\bglue\b",
    "Redshift": r"redshift",
    "Snowflake": r"snowflake",
    "BigQuery": r"bigquery|big\s+query",
    "Hadoop": r"hadoop",
    "Big Data": r"big\s+data",
    "Medallion": r"medallion",
    "Qualidade de dados": r"qualidade\s+de\s+dados|data\s+quality",
    "Delta Lake": r"delta\s*lake",
}

# --------------------------------------------------------------------------- níveis
NIVEL_ESTAGIO, NIVEL_TRAINEE, NIVEL_JUNIOR, NIVEL_PLENO, NIVEL_SENIOR = (
    "estagio", "trainee", "junior", "pleno", "senior")
# Do menor para o maior: com dois níveis no título, vale o primeiro da lista que casar (o menor).
NIVEIS_PADROES = {
    NIVEL_ESTAGIO: r"estagi|\bintern(ship)?\b",
    NIVEL_TRAINEE: r"\btrainee\b",
    NIVEL_JUNIOR: r"\bjunior\b|\bjr\b|entry.?level|early\s+career",
    NIVEL_PLENO: r"\bpleno\b|\bpl\b(?!\s*/)|\bmid(dle|[\s\-]level)?\b|intermediario",  # "PL/SQL" não é pleno
    # lead/staff/principal só valem junto de um termo de cargo (não "projeto principal" nem "stack principal").
    NIVEL_SENIOR: (
        r"\bsenior\b|\bsr\b|especialista|arquitet|tech\s+lead|"
        r"\b(lead|staff|principal)\s+(data(base)?|analytics|etl|big|software|engenheir\w*|engineer|desenvolvedor\w*|developer|dev)\b|"
        r"(engenheir\w*|engineer|desenvolvedor\w*|developer)(\s+de\s+\w+)*\s+(lead|staff|principal)\b"
    ),
}
# Nível não informado = None. Pleno e sênior nunca são alvo.
NIVEIS_ALVO = (NIVEL_ESTAGIO, NIVEL_TRAINEE, NIVEL_JUNIOR, None)

# --------------------------------------------------------------------------- cabeçalhos de requisitos
MAX_CARACTERES_CABECALHO = 60
# Grupos de cabeçalho (termos sem acento e em minúsculas; espaço e hífen valem um pelo outro:
# "nice to have" = "nice-to-have"). Um termo só vale se estiver nesta lista.
GRUPO_OBRIGATORIO, GRUPO_DESEJAVEL, GRUPO_STACK = "obrigatorio", "desejavel", "stack"
GRUPO_ATIVIDADES, GRUPO_CONTEINER, GRUPO_NEUTRO = "atividades", "conteiner", "neutro"
CABECALHOS = {
    GRUPO_OBRIGATORIO: (
        "requisitos obrigatorios", "pre-requisitos", "o que esperamos", "qualificacoes",
        "requisitos", "obrigatorios", "obrigatorio", "requirements", "must have", "required",
        "requisitos e qualificacoes", "requisitos minimos", "requisitos principais", "requisitos tecnicos",
        "qualifications", "minimum qualifications", "basic qualifications",
        "perfil desejado", "perfil que buscamos", "perfil buscado", "habilidades",   # "perfil desejado" = perfil EXIGIDO
    ),
    GRUPO_DESEJAVEL: (
        "sera um diferencial", "nice to have", "diferenciais", "desejaveis", "desejavel",
        "preferred", "bonus", "plus",
        "requisitos desejaveis", "diferencial", "preferred experience", "preferred qualifications",
    ),
    GRUPO_STACK: ("stack", "stack principal", "tecnologias", "tecnologias e ambiente de desenvolvimento"),  # = obrigatório
    GRUPO_ATIVIDADES: (
        "responsabilidades", "principais responsabilidades", "atribuicoes", "o que voce vai fazer", "o que voce fara",
        "as principais atividades incluem", "responsibilities", "what you'll do", "what you will do", "what you'd own",
    ),
    # Contêiner: o cabeçalho só abre o bloco; o conteúdo continua valendo e os cabeçalhos internos funcionam.
    # "about the job" não estava na lista aprovada; entrou na calibração (template do Google na 12461).
    GRUPO_CONTEINER: ("descricao da vaga", "job description", "about the job"),
    # Neutros: interrompem a herança; o conteúdo é ignorado para requisitos, tecnologias e sinais
    # (modalidade, local e nível ainda são lidos pelos seus próprios extratores).
    GRUPO_NEUTRO: (
        "beneficios", "sobre a empresa", "nossa empresa", "como se candidatar", "labels", "categoria", "faixa salarial",
        "contratacao", "regime", "modalidade", "nivel", "confirmacoes", "company", "about the company", "benefits",
        "perks", "salary range", "contract type", "work model", "how to apply",
        "local", "local de trabalho", "localizacao", "location", "alocacao", "modelo de trabalho", "modality",
        "site da empresa", "company website", "nossa missao", "level", "type of contract", "confirmations",
        "regime de contratacao", "modalidade de contratacao",
    ),
}
# Termos curtos e ambíguos: só valem sozinhos na linha ("Bônus:"), nunca com texto depois ("Bônus: até 2 salários").
CABECALHOS_SOZINHOS = ("plus", "bonus")
# Termos que aceitam continuação livre ("What you'd own in the first 90 days").
CABECALHOS_PREFIXO_LIVRE = ("what you'd own",)

# --------------------------------------------------------------------------- vocabulário
# Tecnologias que a vaga pode citar (descoberta e classificação). Conhecer um nome aqui NÃO
# significa que você domina a tecnologia: o nível de evidência vem do perfil, na etapa 3.
TECNOLOGIAS = {
    "Python": r"\bpython\b",
    "Pandas": r"\bpandas\b",
    "SQL": r"\bsql\b|\bt-?sql\b|\bpl/?sql\b",
    "PostgreSQL": r"postgres",
    "MySQL": r"mysql",
    "NoSQL": r"nosql",
    "MongoDB": r"mongo\s*db|mongodb",
    "Spark": r"\bspark\b|pyspark",
    "Databricks": r"databricks",
    "Airflow": r"airflow",
    "dbt": r"\bdbt\b",
    "Delta Lake": r"delta\s*lake",
    "Parquet": r"parquet",
    "Snappy": r"snappy",
    "Kafka": r"kafka",
    "Hadoop": r"hadoop",
    "Scala": r"\bscala\b",
    "Snowflake": r"snowflake",
    "BigQuery": r"bigquery|big\s+query",
    "AWS": r"\baws\b|amazon\s+web\s+services",
    "S3": r"\bs3\b|amazon\s+s3",
    "SQS": r"\bsqs\b",
    "Lambda": r"\blambda\b",
    "Glue": r"\baws\s+glue\b|\bglue\b",
    "Athena": r"\bathena\b",
    "Redshift": r"redshift",
    "EMR": r"\bemr\b",
    "Kinesis": r"kinesis",
    "Azure": r"\bazure\b",
    "GCP": r"\bgcp\b|google\s+cloud",
    "Docker": r"docker",
    "Docker Compose": r"docker.?compose",
    "Terraform": r"terraform",
    "GitHub Actions": r"github\s+actions",
    "CI/CD": r"ci\s*/\s*cd|\bcicd\b|integracao\s+continua",
    "Testes": r"testes?\s+(automatizados?|unitarios?)|unit\s+tests?|\btdd\b|\bpytest\b",
    "Power BI": r"power\s*bi",
    "Tableau": r"tableau",
}

# Peças da regra de IA: termo de IA, termo de dados e "perto" (até 4 palavras, sem cruzar ponto nem linha).
_IA = r"(?:\bia\b|\bai\b|inteligencia\s+artificial|artificial\s+intelligence|\bllms?\b|\bgpt\b|openai|deepseek)"   # "machine learning" fica de fora: "data mining ou machine learning" não é enriquecimento
_DADOS = r"(?:\bdados\b|\bdata\b|enriquec\w*|enrich\w*|classific\w*)"
_PERTO = r"(?:[ \t,;:()/\-]+\w+){0,4}[ \t,;:()/\-]+"

# Conceitos aplicados na prática (nomes iguais aos de pontuacao_dados.conceitos do perfil).
CONCEITOS = {
    "integração de fontes externas":
        r"integracao\s+(de|com|entre)\s+(dados|fontes|apis?|sistemas)|fontes\s+(de\s+dados\s+)?externas|"
        r"apis?\s+externas|consumo\s+de\s+apis?|ingestao\s+(de|via)\s+apis?",
    "ETL / importação de dados":
        r"\betl\b|\belt\b|pipelines?\s+de\s+dados|data\s+pipelines?|ingestao|importacao\s+de\s+dados|carga\s+de\s+dados",
    "importação idempotente": r"idempoten",
    "processamento assíncrono e filas":
        r"assincron|\bfilas?\b|\bqueues?\b|\bsqs\b|mensageria|\bkafka\b|rabbitmq",
    "modelagem e consultas relacionais":
        r"modelagem\s+(de\s+dados|dimensional|relacional)|data\s+model(l)?ing|star\s+schema|"
        r"bancos?\s+de\s+dados\s+relaciona\w+",
    # Só "enriquecimento de dados" ou IA/LLM a até 4 palavras de dados/enriquecer/classificar (na mesma frase).
    # LLM, OpenAI e DeepSeek soltos, ou "integrar ferramentas de IA", não bastam.
    "enriquecimento de dados com IA": (
        rf"enriquecimento\s+de\s+dados|data\s+enrichment|"
        rf"{_IA}{_PERTO}{_DADOS}|{_DADOS}{_PERTO}{_IA}"
    ),
    "organização de dados em camadas":
        r"\bbronze\b|\bsilver\b|em\s+camadas|camadas\s+de\s+dados|data\s+layers",
    "armazenamento colunar": r"parquet|\borc\b|\bavro\b|colunar|columnar",
    "infraestrutura como código":
        r"terraform|infrastructure\s+as\s+code|infraestrutura\s+como\s+codigo|\biac\b|cloudformation|pulumi",
    "metadados e auditoria de execução":
        r"metadados|data\s+lineage|linhagem\s+de\s+dados|auditoria\s+de\s+execuc",
    "testes e CI em pipeline de dados": r"ci\s*/\s*cd|\bcicd\b|testes\s+automatizados|github\s+actions|integracao\s+continua",
    "arquitetura Medallion": r"medallion",
    "validação e qualidade de dados": r"qualidade\s+de\s+dados|data\s+quality|validacao\s+de\s+dados|data\s+validation",
}
