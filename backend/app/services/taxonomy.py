"""Canonical skill taxonomy, normalization, and semantic skill similarity graph."""

import re

SKILL_ALIASES: dict[str, str] = {
    "py": "python",
    "python3": "python",
    "js": "javascript",
    "ts": "typescript",
    "reactjs": "react",
    "react.js": "react",
    "nextjs": "next.js",
    "nodejs": "node.js",
    "postgres": "postgresql",
    "pg": "postgresql",
    "pgvector": "pgvector",
    "ml": "machine learning",
    "dl": "deep learning",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "llms": "llm",
    "large language models": "llm",
    "genai": "generative ai",
    "gen ai": "generative ai",
    "retrieval augmented generation": "rag",
    "retrieval-augmented generation": "rag",
    "langchain": "langchain",
    "langgraph": "langgraph",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "tf": "tensorflow",
    "k8s": "kubernetes",
    "aws": "aws",
    "gcp": "gcp",
    "fastapi": "fastapi",
    "django": "django",
    "flask": "flask",
    "docker": "docker",
    "sql": "sql",
    "nosql": "nosql",
    "mongodb": "mongodb",
    "redis": "redis",
    "git": "git",
    "ci/cd": "ci/cd",
    "rest": "rest api",
    "restful api": "rest api",
    "rest apis": "rest api",
    "pytorch": "pytorch",
    "huggingface": "hugging face",
    "transformers": "hugging face",
    "pandas": "pandas",
    "numpy": "numpy",
    "tailwind": "tailwind css",
    "tailwindcss": "tailwind css",
    "c++": "c++",
    "cpp": "c++",
    "golang": "go",
}

# Related skill clusters for semantic skill matching & job family expansion
RELATED_SKILLS: dict[str, set[str]] = {
    "rag": {"llm", "vector databases", "embeddings", "semantic search", "langchain", "pgvector", "nlp"},
    "llm": {"rag", "generative ai", "natural language processing", "prompt engineering", "langchain", "langgraph", "hugging face"},
    "generative ai": {"llm", "rag", "natural language processing", "pytorch", "hugging face"},
    "natural language processing": {"llm", "rag", "pytorch", "hugging face", "machine learning", "embeddings"},
    "vector databases": {"pgvector", "rag", "embeddings", "semantic search", "pinecone", "qdrant"},
    "embeddings": {"rag", "vector databases", "semantic search", "natural language processing", "sentence transformers"},
    "fastapi": {"python", "rest api", "pydantic", "sqlalchemy", "backend", "asyncio"},
    "django": {"python", "rest api", "postgresql", "backend"},
    "flask": {"python", "rest api", "backend"},
    "pytorch": {"deep learning", "machine learning", "natural language processing", "computer vision", "tensorflow"},
    "tensorflow": {"deep learning", "machine learning", "pytorch"},
    "machine learning": {"scikit-learn", "pandas", "numpy", "python", "deep learning", "statistics"},
    "scikit-learn": {"machine learning", "pandas", "numpy", "python"},
    "react": {"typescript", "javascript", "next.js", "tailwind css", "html", "css"},
    "typescript": {"javascript", "react", "node.js", "next.js"},
    "postgresql": {"sql", "pgvector", "database design", "sqlalchemy"},
    "sql": {"postgresql", "mysql", "database design", "data analysis"},
    "docker": {"kubernetes", "ci/cd", "linux", "devops"},
    "kubernetes": {"docker", "ci/cd", "cloud", "aws", "gcp"},
}

SKILL_CATEGORIES: dict[str, str] = {
    "python": "Programming",
    "javascript": "Programming",
    "typescript": "Programming",
    "java": "Programming",
    "c++": "Programming",
    "go": "Programming",
    "sql": "Database",
    "postgresql": "Database",
    "pgvector": "Database",
    "mongodb": "Database",
    "redis": "Database",
    "fastapi": "Framework",
    "django": "Framework",
    "flask": "Framework",
    "react": "Framework",
    "next.js": "Framework",
    "node.js": "Framework",
    "pytorch": "ML/AI",
    "tensorflow": "ML/AI",
    "scikit-learn": "ML/AI",
    "langchain": "ML/AI",
    "langgraph": "ML/AI",
    "llm": "ML/AI",
    "rag": "ML/AI",
    "generative ai": "ML/AI",
    "natural language processing": "ML/AI",
    "machine learning": "ML/AI",
    "deep learning": "ML/AI",
    "computer vision": "ML/AI",
    "hugging face": "ML/AI",
    "embeddings": "ML/AI",
    "vector databases": "ML/AI",
    "docker": "DevOps",
    "kubernetes": "DevOps",
    "aws": "Cloud",
    "gcp": "Cloud",
    "git": "Tooling",
    "pandas": "Data",
    "numpy": "Data",
}

ROLE_FAMILIES: dict[str, set[str]] = {
    "ai engineering": {"ai engineer", "llm engineer", "generative ai engineer", "nlp engineer", "applied ai engineer", "ml engineer", "machine learning engineer"},
    "data science": {"data scientist", "ml engineer", "data analyst", "research scientist", "applied scientist"},
    "backend engineering": {"backend engineer", "backend developer", "software engineer", "python developer", "api engineer", "platform engineer"},
    "frontend engineering": {"frontend engineer", "frontend developer", "ui engineer", "react developer", "full stack engineer"},
    "full stack engineering": {"full stack engineer", "full stack developer", "software engineer", "product engineer"},
    "devops & cloud": {"devops engineer", "site reliability engineer", "sre", "cloud engineer", "mlops engineer"},
}


def normalize_skill(skill: str) -> str:
    """Normalize a skill string to its canonical lowercase form."""
    cleaned = re.sub(r"\s+", " ", skill.strip().lower())
    return SKILL_ALIASES.get(cleaned, cleaned)


def categorize_skill(skill: str) -> str:
    norm = normalize_skill(skill)
    return SKILL_CATEGORIES.get(norm, "Technical")


def skills_are_related(skill_a: str, skill_b: str) -> bool:
    a = normalize_skill(skill_a)
    b = normalize_skill(skill_b)
    if a == b:
        return True
    return b in RELATED_SKILLS.get(a, set()) or a in RELATED_SKILLS.get(b, set())


def normalize_location(location: str) -> str:
    cleaned = re.sub(r"\s+", " ", location.strip().lower())
    aliases = {
        "bengaluru": "bangalore",
        "blr": "bangalore",
        "new delhi": "delhi",
        "ncr": "delhi",
        "gurugram": "gurgaon",
        "sf": "san francisco",
        "nyc": "new york",
    }
    for k, v in aliases.items():
        if k in cleaned:
            return v
    return cleaned.split(",")[0].strip()


def infer_job_family(title: str) -> str:
    t = title.lower()
    for family, keywords in ROLE_FAMILIES.items():
        if any(kw in t for kw in keywords):
            return family.title()
    if any(w in t for w in ["ai", "llm", "nlp", "ml", "machine learning", "deep learning"]):
        return "Ai Engineering"
    if any(w in t for w in ["data", "analytics"]):
        return "Data Science"
    if any(w in t for w in ["backend", "api", "distributed"]):
        return "Backend Engineering"
    if any(w in t for w in ["frontend", "react", "ui"]):
        return "Frontend Engineering"
    if any(w in t for w in ["full stack", "fullstack"]):
        return "Full Stack Engineering"
    if any(w in t for w in ["devops", "sre", "cloud", "mlops"]):
        return "Devops & Cloud"
    return "Software Engineering"
