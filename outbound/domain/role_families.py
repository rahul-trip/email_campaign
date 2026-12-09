"""Role families: which line of engineering work a job title belongs to (no I/O, no model).

A small hand-written table, the shape commercial title normalisers share: a deterministic
``normalise`` (seniority and levels, gender markers and noise stripped; developer, programmer
and their German and French words are one noun "engineer"; abbreviations such as SWE, SDE, MTS,
FDE, MLE, SRE spelled out), then each family's phrases and modifiers decide the families
("Software Engineer, Applied AI" is AI application engineering whatever the head noun).
False friends ("Sales Engineer", "Security Guard", "Data Entry") never count. ``RELATED`` links
two families with a reason a person can read; it is never chained. ``CLOSE`` pairs count as the
same family (FDE and AI application engineering; full-stack with backend and with frontend).

A job seeker on the corporate track (``Track.CORPORATE``) has families of their own
(``CORPORATE_FAMILIES``: total rewards, HR operations, process excellence, learning), read with
their own levels, work words and false friends, and who hires for each (``HIRERS``). Every
function takes ``track``; the default is engineering.

The API other code uses: ``families_of(title)``, ``families_in_text(text)`` (a résumé line or
skills), ``related(family)``, ``titles_in(family)``, ``label(family)`` and ``unplaced()``, the
titles that named engineering work but no family (for extending the table; titles only, never
a person's data). Built from the research note of 2026-12-04 (role families for job seekers).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from functools import cache

from outbound.domain.enums import Track


@dataclass(frozen=True)
class Family:
    code: str
    label: str  # as a person reads it: "AI application engineering"
    titles: tuple[str, ...]  # canonical roles, for suggestions
    phrases: tuple[str, ...]  # phrases in a normalised title that place it here
    skills: tuple[str, ...] = ()  # signature skills (never generic ones such as Python or SQL)


FAMILIES: tuple[Family, ...] = (
    Family(
        "ai_apps", "AI application engineering",
        ("AI Engineer", "LLM Engineer", "Agentic AI Engineer", "Applied AI Engineer",
         "Generative AI Engineer", "Conversational AI Engineer", "Prompt Engineer"),
        ("ai engineer", "ai software", "ai product engineer", "ai full stack", "ai automation",
         "ai integration", "ai application", "llm", "agentic", "agent", "applied ai",
         "generative ai", "prompt engineer", "context engineer", "conversational ai", "chatbot",
         "rag", "nlp", "machine learning engineer", "ai architect", "ai", "ai machine learning"),
        ("langchain", "langgraph", "llamaindex", "crewai", "autogen", "rag", "llm", "llms",
         "generative ai", "agentic", "multi agent", "embeddings", "vector database", "pgvector",
         "pinecone", "weaviate", "qdrant", "prompt engineering", "openai", "anthropic", "mcp",
         "evals", "guardrails"),
    ),
    Family(
        "fde", "forward deployed AI engineering",
        ("Forward Deployed Engineer", "Forward Deployed AI Engineer", "AI Solutions Architect"),
        ("forward deployed", "deployment engineer", "deployed engineer",
         "ai solutions architect", "ai solutions engineer", "applied ai architect",
         "generative ai solutions"),
    ),
    Family(
        "ml_eng", "machine learning engineering",
        ("Machine Learning Engineer", "ML Platform Engineer", "MLOps Engineer",
         "Computer Vision Engineer", "Research Engineer", "Inference Engineer"),
        ("machine learning", "mlops", "llmops", "ai platform", "llm platform", "inference engineer",
         "model serving", "research engineer", "computer vision", "perception engineer",
         "deep learning", "speech engineer", "recommendation engineer", "relevance engineer",
         "ranking engineer", "nlp"),
        ("pytorch", "tensorflow", "jax", "cuda", "triton", "vllm", "tensorrt", "onnx", "mlflow",
         "kubeflow", "sagemaker", "vertex ai", "feature store", "distributed training"),
    ),
    Family(
        "data_sci", "data science",
        ("Data Scientist", "Applied Scientist", "Research Scientist", "Decision Scientist"),
        ("data scientist", "applied scientist", "research scientist", "ml scientist",
         "ai scientist", "decision scientist"),
        ("scikit learn", "xgboost", "causal inference", "a b testing", "statistics"),
    ),
    Family(
        "data_eng", "data engineering",
        ("Data Engineer", "Analytics Engineer", "Big Data Engineer", "Data Platform Engineer",
         "ETL Engineer", "Data Architect"),
        ("data engineer", "big data", "data platform", "data infrastructure",
         "analytics engineer", "etl", "elt", "data pipeline", "data warehouse", "dwh",
         "databricks", "snowflake engineer", "spark engineer", "hadoop", "data architect",
         "data integration engineer"),
        ("spark", "airflow", "dbt", "kafka", "flink", "snowflake", "databricks", "bigquery",
         "redshift", "delta lake", "iceberg", "etl", "data engineering", "data pipelines"),
    ),
    Family(
        "analytics", "analytics and BI",
        ("Data Analyst", "BI Engineer", "Product Analyst"),
        ("data analyst", "bi engineer", "business intelligence", "power bi", "tableau",
         "reporting analyst", "product analyst", "looker"),
        ("power bi", "tableau", "looker"),
    ),
    Family(
        "backend", "backend engineering",
        ("Backend Engineer", "API Engineer", "Distributed Systems Engineer"),
        ("backend", "server side", "api engineer", "distributed systems", "microservices",
         "payments engineer", "java engineer", "python engineer", "go engineer",
         "golang engineer", "node js engineer", "net engineer", "c# engineer", "php engineer",
         "ruby engineer", "rails engineer", "scala engineer", "rust engineer", "c++ engineer",
         "systems software"),
        ("spring", "django", "fastapi", "microservices", "grpc", "golang", "node js"),
    ),
    Family(
        "software", "software engineering (general)",
        ("Software Engineer",),
        ("software engineer", "application engineer", "member of technical staff"),
    ),
    Family(
        "fullstack", "full-stack engineering",
        ("Full-Stack Engineer", "Web Engineer", "Product Engineer"),
        ("fullstack", "mern", "mean stack", "web engineer", "web application engineer",
         "product engineer", "founding engineer", "generalist engineer"),
    ),
    Family(
        "frontend", "frontend engineering",
        ("Frontend Engineer", "UI Engineer", "React Engineer"),
        ("frontend", "ui engineer", "javascript engineer", "react engineer", "react js engineer",
         "angular engineer", "vue engineer", "design engineer", "design technologist"),
        ("react", "angular", "vue", "next js", "css"),
    ),
    Family(
        "mobile", "mobile engineering",
        ("iOS Engineer", "Android Engineer", "Mobile Engineer"),
        ("ios", "android", "mobile engineer", "mobile app", "react native", "flutter",
         "swift engineer", "kotlin engineer"),
        ("swiftui", "jetpack compose", "react native", "flutter"),
    ),
    Family(
        "platform", "platform, DevOps and SRE",
        ("DevOps Engineer", "Site Reliability Engineer", "Platform Engineer", "Cloud Engineer"),
        ("devops", "devsecops", "site reliability", "reliability engineer", "production engineer",
         "platform engineer", "infrastructure", "cloud engineer", "cloud architect",
         "kubernetes", "build engineer", "release engineer", "observability"),
        ("kubernetes", "terraform", "helm", "ansible", "prometheus", "grafana"),
    ),
    Family(
        "security", "security engineering",
        ("Security Engineer", "Application Security Engineer", "Cloud Security Engineer"),
        ("security engineer", "appsec", "application security", "product security",
         "cloud security", "devsecops", "infosec", "cyber security", "cybersecurity",
         "penetration tester", "pentester", "red team", "offensive security",
         "security architect", "detection engineer", "iam engineer"),
        ("owasp", "threat modelling", "siem", "burp"),
    ),
    Family(
        "qa", "QA and test engineering",
        ("QA Engineer", "SDET", "Test Automation Engineer"),
        ("qa engineer", "quality engineer", "sdet", "test automation", "automation tester",
         "test engineer", "software tester", "performance test"),
        ("selenium", "cypress", "playwright", "appium"),
    ),
    Family(
        "embedded", "embedded and systems engineering",
        ("Embedded Software Engineer", "Firmware Engineer"),
        ("embedded", "firmware", "rtos", "device driver", "bsp engineer"),
        ("rtos",),
    ),
    Family(
        "eng_lead", "engineering leadership",
        ("Engineering Manager", "Head of Engineering", "Director of Engineering", "CTO"),
        ("engineering manager", "software engineering manager", "software development manager",
         "head of engineering", "director of engineering", "vp engineering",
         "vp of engineering", "vice president engineering", "vice president of engineering",
         "chief technology officer", "head of ai", "head of machine learning", "head of data",
         "head of platform"),
    ),
)  # fmt: skip
CORPORATE_FAMILIES: tuple[Family, ...] = (
    Family(
        "hr_total_rewards", "total rewards and equity",
        ("Total Rewards Manager", "Compensation and Benefits Manager", "Global Equity Manager",
         "Compensation Analyst", "Total Rewards Specialist"),
        ("total rewards", "compensation", "global equity", "equity compensation",
         "equity administration", "equity plan", "stock plan", "share plan", "rewards manager",
         "rewards lead", "rewards specialist", "rewards analyst", "benefits manager",
         "benefits lead", "benefits specialist", "benefits analyst"),
        ("total rewards", "compensation benchmarking", "salary benchmarking",
         "equity administration", "job evaluation"),
    ),
    Family(
        "hr_ops_hris", "HR operations and HR systems",
        ("HR Operations Manager", "HRIS Manager", "HRIS Analyst", "People Operations Manager",
         "HR Shared Services Manager"),
        ("hr operations", "human resources operations", "people operations", "hris", "hrms",
         "hr systems", "hr technology", "hr shared services", "hr services", "people services",
         "hr transformation", "hr analytics", "people analytics", "employee services",
         "payroll operations", "successfactors", "workday hcm"),
        ("workday", "successfactors", "oracle hcm", "darwinbox", "hris"),
    ),
    Family(
        "ops_process_gbs", "operations, process excellence and shared services",
        ("Process Excellence Manager", "Operational Excellence Manager",
         "Global Business Services Manager", "Shared Services Manager",
         "Business Transformation Manager"),
        ("process excellence", "operational excellence", "operations excellence",
         "business excellence", "process improvement", "continuous improvement",
         "process transformation", "business transformation", "business process",
         "six sigma", "global business services", "shared services", "process manager",
         "process lead", "transition manager"),
        ("lean six sigma", "six sigma", "kaizen", "process mapping"),
    ),
    Family(
        "learning_dev", "learning and development",
        ("Learning and Development Manager", "Training Manager", "Instructional Designer",
         "Talent Development Manager", "Capability Development Lead"),
        ("learning and development", "training and development", "learning manager",
         "learning lead", "learning specialist", "head of learning", "learning experience",
         "training manager", "training lead", "training specialist", "process trainer",
         "soft skills trainer", "instructional design", "instructional designer",
         "talent development", "capability development", "capability building",
         "organisational development", "organization development", "organizational development",
         "leadership development"),
        ("instructional design", "training needs analysis", "learning management system",
         "facilitation"),
    ),
)  # fmt: skip
BY_CODE = {f.code: f for f in (*FAMILIES, *CORPORATE_FAMILIES)}


def families_for(track: Track) -> tuple[Family, ...]:
    return CORPORATE_FAMILIES if track is Track.CORPORATE else FAMILIES


@dataclass(frozen=True)
class Hirers:
    """Who hires for a corporate family, best first. ``never_target`` is words of titles that
    never hire for it (``domain.ranking.never_target`` applies them)."""

    functional_head: tuple[str, ...]
    india_head: tuple[str, ...]
    talent: tuple[str, ...]
    never_target: tuple[str, ...]


_HR_INDIA = ("Head of HR India", "Chief Human Resources Officer")
_TALENT = ("Talent Acquisition Manager", "Head of Talent Acquisition")
NEVER_TARGET = (
    "chief executive officer", "chief technology officer", "chief financial officer",
    "chief marketing officer", "chief information officer", "chief revenue officer",
    "sales", "marketing", "software", "engineering", "engineer", "developer", "legal", "counsel",
    "intern", "trainee", "student",
)  # fmt: skip
# The hiring side, as the person picks them: recruiters and talent teams, then HR and people.
# Best first: the titles that most often decide a first conversation come first.
RECRUITING_TITLES = (
    "Recruiter", "Technical Recruiter", "Senior Recruiter", "Talent Acquisition Partner",
    "Talent Acquisition Manager", "Recruiting Manager", "Sourcer", "Head of Talent Acquisition",
    "Head of Talent", "TA Lead",
)  # fmt: skip
HR_TITLES = (
    "HR Business Partner", "People Partner", "HR Manager", "People Operations", "Head of HR",
    "Head of People", "HR Head India",
)  # fmt: skip
HIRING_MANAGER = "Hiring Manager"
HIRERS: dict[str, Hirers] = {
    "hr_total_rewards": Hirers(
        ("Head of Total Rewards", "Director Total Rewards", "Head of Compensation and Benefits",
         "Total Rewards Manager"),
        _HR_INDIA, _TALENT, NEVER_TARGET,
    ),
    "hr_ops_hris": Hirers(
        ("Head of HR Operations", "Director HR Operations", "Head of HRIS",
         "Head of HR Shared Services"),
        _HR_INDIA, _TALENT, NEVER_TARGET,
    ),
    "ops_process_gbs": Hirers(
        ("Head of Global Business Services", "Head of Process Excellence",
         "Director Operational Excellence", "Head of Operations"),
        ("India Site Head", "Managing Director India"), _TALENT, NEVER_TARGET,
    ),
    "learning_dev": Hirers(
        ("Head of Learning and Development", "Director Learning and Development",
         "Head of Talent Development", "Learning and Development Manager"),
        _HR_INDIA, _TALENT, NEVER_TARGET,
    ),
}  # fmt: skip
# Counted as the same family.
CLOSE = frozenset(
    {frozenset({"ai_apps", "fde"}), frozenset({"backend", "fullstack"}),
     frozenset({"frontend", "fullstack"})}
)  # fmt: skip
# Related families, each with the reason a person reads. Never chained.
RELATED: dict[frozenset[str], str] = {
    frozenset({"ai_apps", "ml_eng"}): "both build with models",
    frozenset({"ai_apps", "backend"}): "AI applications are backend work with LLMs and agents",
    frozenset({"ai_apps", "fullstack"}): "many AI products are full-stack work",
    frozenset({"ai_apps", "software"}): "AI applications are software engineering with LLMs",
    frozenset({"fde", "ml_eng"}): "both build with models",
    frozenset({"ml_eng", "data_sci"}): "shared modelling and experiments",
    frozenset({"ml_eng", "data_eng"}): "both build data and training pipelines",
    frozenset({"ml_eng", "platform"}): "MLOps and inference are platform work",
    frozenset({"data_eng", "backend"}): "pipelines and services in the same languages",
    frozenset({"data_eng", "analytics"}): "the same warehouse and SQL",
    frozenset({"data_sci", "analytics"}): "analysis and metrics",
    frozenset({"backend", "platform"}): "services and the infrastructure they run on",
    frozenset({"backend", "software"}): "general software work is mostly backend",
    frozenset({"fullstack", "software"}): "general software work",
    frozenset({"frontend", "mobile"}): "UI engineering on another screen",
    frozenset({"platform", "security"}): "cloud and DevSecOps",
    frozenset({"qa", "backend"}): "test engineers write code against the same stack",
    frozenset({"qa", "frontend"}): "test engineers write code against the same stack",
    frozenset({"hr_total_rewards", "hr_ops_hris"}): "HR work run on the same systems and data",
    frozenset({"hr_ops_hris", "ops_process_gbs"}): "shared services and process work",
    frozenset({"hr_ops_hris", "learning_dev"}): "both run people programmes",
    frozenset({"ops_process_gbs", "learning_dev"}): "process change includes training teams",
}

_GENDER = re.compile(
    r"\((?:[mwfdhx]\s*/\s*)+[mwfdhx]\)|\(all genders?\)|(?<=entwickler)(?::|\*)?in\b"
    r"|(?<=ingenieur)(?::|\*)?in\b",
    re.IGNORECASE,
)
_NOUNS = re.compile(
    r"\b(?:developers?|devs?|programmers?|engineers|entwickler(?:in)?|ingenieur(?:in)?"
    r"|ingénieur|ingeniero|ontwikkelaar|desarrollador)\b"
)
# Abbreviations, spelled out (on whole words of the lower-cased title).
_SPELLED = (
    (r"\bswe\b|\bsde\b|\bsoftware development engineer\b|\bmts\b|\bsmts\b|\bpmts\b|\blmts\b",
     "software engineer"),
    (r"\bsoftware ?entwickler(?:in)?\b|\bsoftware-ingenieur\b", "software engineer"),
    (r"\bfde\b|\bforward-deployed\b", "forward deployed engineer"),
    (r"\bmle\b", "machine learning engineer"),
    (r"\bml\b|\ba\.?i\.?/ml\b|\baiml\b", "machine learning"),
    (r"\bsre\b", "site reliability engineer"),
    (r"\bgen[- ]?ai\b", "generative ai"),
    (r"\ba\.i\.", "ai"),
    (r"\bllms\b", "llm"),
    (r"\bagents\b|\bai agent\b", "agent"),
    (r"\bfront[- ]end\b", "frontend"),
    (r"\bback[- ]end\b", "backend"),
    (r"\bfull[- ]stack\b", "fullstack"),
    (r"\bdev[- ]ops\b", "devops"),
    (r"\bk8s\b", "kubernetes"),
    (r"\bcto\b", "chief technology officer"),
    (r"\bem\b", "engineering manager"),
    (r"\bvp\b", "vice president"),
    (r"\bnode\.js\b|\bnodejs\b", "node js"),
    (r"\breact\.js\b", "react js"),
    (r"\b\.net\b", " net"),
)  # fmt: skip
# Seniority and levels: never part of the work.
_LEVELS = re.compile(
    r"\b(?:senior|sr|staff|principal|distinguished|junior|jr|associate|entry|mid|lead|level"
    r"|intern|trainee|graduate|fresher|i|ii|iii|iv|v|[1-4]|l[1-9]|e[3-9]|ic[1-9]|sde[- ]?[1-4]"
    r"|se[1-4]|grade|band)\b"
)
# Titles that are not engineering work in any family.
_FALSE_FRIENDS = re.compile(
    r"\b(?:sales|pre ?sales|support|customer success|field service|account|business development"
    r"|recruit\w*|talent|marketing|civil|mechanical|electrical|chemical|structural|hvac"
    r"|data entry|security (?:guard|officer)|machine operator|learning (?:and|&) development"
    r"|ai (?:trainer|tutor|annotator|content|writer)|annotat\w*|prompt writer|content writer)\b"
)
# The nouns that name engineering work (after ``normalise``).
_WORK = re.compile(
    r"\b(?:engineer|engineering|architect|scientist|tester|sdet|pentester|hacker|analyst"
    r"|chief technology officer|head of|director|vice president|manager|devops|devsecops"
    r"|red team|researcher)\b"
)
# The corporate track's own rules. "Lead", "associate", "partner" and "executive" are part of
# the job there, not only a level.
_CORPORATE_SPELLED = (
    (r"\bl ?& ?d\b", "learning and development"),
    (r"\bc ?& ?b\b|\bcomp ?& ?ben\b", "compensation and benefits"),
    (r"\bhrbp\b", "hr business partner"),
    (r"\bhr ops\b", "hr operations"),
    (r"\bgbs\b", "global business services"),
    (r"\bchro\b", "chief human resources officer"),
    (r"\bcpo\b", "chief people officer"),
    (r"\bvp\b", "vice president"),
    (r"&", " and "),
)  # fmt: skip
_CORPORATE_LEVELS = re.compile(
    r"\b(?:senior|sr|junior|jr|entry|mid|level|intern|trainee|graduate|fresher|principal"
    r"|i|ii|iii|iv|v|[1-4]|l[1-9]|grade|band)\b"
)
_CORPORATE_FALSE_FRIENDS = re.compile(
    r"\b(?:sales|pre ?sales|marketing|customer success|field service|account manager"
    r"|account executive|business development|recruit\w*|talent acquisition|sourcer"
    r"|data entry|security (?:guard|officer)|machine operator|personal trainer|fitness"
    r"|ai (?:trainer|tutor|annotator|content|writer)|annotat\w*|content writer"
    # Engineering work belongs to the other track.
    r"|engineer|engineering|developer|programmer|architect|scientist|devops|sdet|tester)\b"
)
_CORPORATE_WORK = re.compile(
    r"\b(?:manager|lead|leader|specialist|partner|executive|analyst|head|director|vice president"
    r"|president|consultant|officer|coordinator|administrator|advisor|adviser|generalist"
    r"|associate|assistant|trainer|facilitator|designer|professional|chief|expert|controller"
    r"|supervisor|owner|management)\b"
)
_UNPLACED: Counter[str] = Counter()
_MAX_UNPLACED = 500


def normalise(title: str, track: Track = Track.ENGINEERING) -> str:
    """A title as the table reads it: lower case, gender markers and seniority gone,
    abbreviations spelled out, developer and its kin one noun "engineer"."""
    corporate = track is Track.CORPORATE
    text = _GENDER.sub(" ", title)
    text = text.lower()
    for pattern, spelled in _CORPORATE_SPELLED if corporate else _SPELLED:
        text = re.sub(pattern, f" {spelled} ", text)
    text = _NOUNS.sub("engineer", text)
    text = re.sub(r"[^\w+#&]+", " ", text)
    text = (_CORPORATE_LEVELS if corporate else _LEVELS).sub(" ", text)
    return " ".join(text.split())


@cache  # the table has more phrases than ``re`` keeps compiled: without this each is rebuilt
def _phrase(phrase: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w+#]){re.escape(phrase)}(?![\w+#])")


def _has(text: str, phrase: str) -> bool:
    return _phrase(phrase).search(text) is not None


def is_false_friend(title: str, track: Track = Track.ENGINEERING) -> bool:
    """A title that is never this track's work, whatever other words it shares."""
    pattern = _CORPORATE_FALSE_FRIENDS if track is Track.CORPORATE else _FALSE_FRIENDS
    return bool(pattern.search(normalise(title, track)))


def is_work_title(title: str, track: Track = Track.ENGINEERING) -> bool:
    """Whether a title has a noun that names a job of this track."""
    pattern = _CORPORATE_WORK if track is Track.CORPORATE else _WORK
    return bool(pattern.search(normalise(title, track)))


def families_of(title: str, track: Track = Track.ENGINEERING) -> tuple[str, ...]:
    """The families of the track a job title belongs to, in the table's order; empty for a title
    that is not its work or is a false friend. An engineering title that names engineering work
    but no family is counted in ``unplaced``."""
    corporate = track is Track.CORPORATE
    text = normalise(title, track)
    if not text or is_false_friend(title, track) or not is_work_title(title, track):
        return ()
    found = tuple(f.code for f in families_for(track) if any(_has(text, p) for p in f.phrases))
    if "ai_apps" in found and "software" in found:  # "Software Engineer, Applied AI"
        found = tuple(f for f in found if f != "software")
    if not found and not corporate and len(_UNPLACED) < _MAX_UNPLACED:
        _UNPLACED[text] += 1
    return found


def families_in_text(text: str, track: Track = Track.ENGINEERING) -> set[str]:
    """Families of the track a free text names (a résumé line, a headline, a list of skills): its
    titles' families and each family's signature skills. Generic skills place nothing."""
    plain = " " + " ".join(re.sub(r"[^\w+#&]+", " ", normalise(text, track)).split()) + " "
    found = set(families_of(text, track))
    for family in families_for(track):
        if any(_has(plain, s) for s in family.skills):
            found.add(family.code)
    return found


def close(a: str, b: str) -> bool:
    return a == b or frozenset({a, b}) in CLOSE


def related(family: str) -> dict[str, str]:
    """The families related to this one, each with its reason (close ones are not listed)."""
    return {next(iter(pair - {family})): why for pair, why in RELATED.items() if family in pair}


def titles_in(family: str) -> tuple[str, ...]:
    found = BY_CODE.get(family)
    return found.titles if found else ()


def label(family: str) -> str:
    found = BY_CODE.get(family)
    return found.label if found else family


def unplaced(most: int = 50) -> list[tuple[str, int]]:
    """Normalised titles that named engineering work but no family, most seen first."""
    return _UNPLACED.most_common(most)
