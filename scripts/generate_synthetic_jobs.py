"""Generate a 5,200-record clearly labeled synthetic job dataset for development and benchmarking.

All company names are clearly synthetic placeholders (suffixed with '(Synthetic)') and no
real live vacancies or fabricated external application URLs are generated.
"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random

SYNTHETIC_COMPANIES = [
    ("Apex Neural Labs (Synthetic)", "Applied AI research lab building retrieval and reasoning systems."),
    ("Kestrel Cloud Systems (Synthetic)", "Cloud-native infrastructure and developer tooling provider."),
    ("Vanguard FinTech Works (Synthetic)", "Digital banking and fraud-analytics platform."),
    ("Solstice HealthTech (Synthetic)", "Clinical workflow and medical imaging analytics software."),
    ("Meridian Commerce AI (Synthetic)", "Search, pricing, and personalization platform for retail."),
    ("Orbit Autonomous Systems (Synthetic)", "Robotics simulation and perception software company."),
    ("Trellis Data Foundry (Synthetic)", "Enterprise data pipelines and vector analytics tooling."),
    ("Loomis EdTech Labs (Synthetic)", "Adaptive learning platform for STEM undergraduates."),
    ("Banyan Logistics Tech (Synthetic)", "Supply chain optimization and route intelligence platform."),
    ("Cobalt Security Labs (Synthetic)", "Cloud posture management and threat detection tools."),
    ("Strata Quantum Analytics (Synthetic)", "Quantitative modeling and financial risk engineering."),
    ("Horizon Climate Insights (Synthetic)", "Geospatial ML for climate and renewable grid forecasting."),
]

ROLE_TEMPLATES = [
    {
        "title_variants": ["AI Engineering Intern", "LLM Engineering Intern", "Generative AI Intern", "NLP Engineering Intern"],
        "job_type": "Internship",
        "exp_level": "Internship",
        "min_exp": 0.0,
        "max_exp": 1.0,
        "core_skills": ["Python", "LLM", "RAG", "Embeddings", "Vector Databases", "FastAPI"],
        "extra_skills": ["LangChain", "LangGraph", "PyTorch", "Hugging Face", "pgvector", "Docker", "SQL"],
        "responsibilities": [
            "Build and evaluate retrieval-augmented generation (RAG) pipelines over domain documents",
            "Implement hybrid semantic + keyword search with vector databases and rerankers",
            "Develop structured extraction workflows with Pydantic validation and automated tests",
            "Benchmark retrieval latency, Precision@K, and groundedness across test sets",
        ],
        "industry": "Artificial Intelligence",
        "desc_template": (
            "Join {company} as a {title} working on production LLM workflows, semantic search, "
            "embedding pipelines, and agentic tool execution. You will collaborate with applied ML engineers "
            "to ship reliable AI features with deterministic evaluation benchmarks."
        ),
    },
    {
        "title_variants": ["Machine Learning Engineer", "Applied AI Engineer", "NLP Engineer", "ML Research Engineer"],
        "job_type": "Full-time",
        "exp_level": "Entry Level",
        "min_exp": 0.5,
        "max_exp": 2.5,
        "core_skills": ["Python", "PyTorch", "Machine Learning", "NLP", "Scikit-Learn", "SQL"],
        "extra_skills": ["Hugging Face", "Docker", "FastAPI", "RAG", "Embeddings", "MLOps", "AWS"],
        "responsibilities": [
            "Train, fine-tune, and evaluate NLP and ranking models on large text datasets",
            "Design reproducible feature pipelines and offline evaluation suites",
            "Deploy low-latency inference services behind FastAPI and Docker containers",
        ],
        "industry": "Artificial Intelligence",
        "desc_template": (
            "{company} is hiring a {title} to build ranking, classification, and language understanding models. "
            "Strong foundations in Python, linear algebra, evaluation metrics, and clean API engineering are valued."
        ),
    },
    {
        "title_variants": ["Backend Engineering Intern", "Python Backend Intern", "API Platform Intern", "Software Engineering Intern"],
        "job_type": "Internship",
        "exp_level": "Internship",
        "min_exp": 0.0,
        "max_exp": 1.0,
        "core_skills": ["Python", "FastAPI", "SQL", "PostgreSQL", "REST API", "Git"],
        "extra_skills": ["Redis", "Docker", "SQLAlchemy", "Asyncio", "Django", "Pytest", "Linux"],
        "responsibilities": [
            "Design and implement asynchronous REST APIs using FastAPI and Pydantic",
            "Write optimized PostgreSQL queries, database migrations, and unit/integration tests",
            "Integrate Redis caching and structured observability logs across microservices",
        ],
        "industry": "Cloud & SaaS",
        "desc_template": (
            "As a {title} at {company}, you will build scalable backend services, relational data models, "
            "and caching layers powering core customer workflows."
        ),
    },
    {
        "title_variants": ["Backend Engineer", "Python Software Engineer", "Distributed Systems Engineer", "Platform Backend Developer"],
        "job_type": "Full-time",
        "exp_level": "Junior / Mid",
        "min_exp": 1.5,
        "max_exp": 4.0,
        "core_skills": ["Python", "PostgreSQL", "FastAPI", "Docker", "Redis", "SQL"],
        "extra_skills": ["Kubernetes", "AWS", "CI/CD", "Microservices", "Go", "GraphQL"],
        "responsibilities": [
            "Architect fault-tolerant backend services and high-throughput ingestion pipelines",
            "Lead schema evolution, indexing strategies, and API performance tuning",
            "Maintain CI/CD pipelines, monitoring alerts, and security best practices",
        ],
        "industry": "Enterprise Software",
        "desc_template": (
            "{company} seeks a {title} to scale multi-tenant APIs, relational databases, and event-driven workers."
        ),
    },
    {
        "title_variants": ["Data Science Intern", "ML & Analytics Intern", "Quantitative Data Intern"],
        "job_type": "Internship",
        "exp_level": "Internship",
        "min_exp": 0.0,
        "max_exp": 1.0,
        "core_skills": ["Python", "SQL", "Pandas", "NumPy", "Scikit-Learn"],
        "extra_skills": ["Statistics", "Tableau", "Power BI", "PyTorch", "Airflow", "Data Analysis"],
        "responsibilities": [
            "Perform exploratory data analysis and build predictive models on user behavioral data",
            "Design A/B experiment evaluations and clear executive metric dashboards",
            "Automate ETL validation checks using Python and SQL",
        ],
        "industry": "FinTech",
        "desc_template": (
            "Work with the data team at {company} as a {title} to turn raw product telemetry into actionable "
            "statistical insights and supervised ML models."
        ),
    },
    {
        "title_variants": ["Full Stack Engineering Intern", "Frontend React Intern", "Product Engineering Intern"],
        "job_type": "Internship",
        "exp_level": "Internship",
        "min_exp": 0.0,
        "max_exp": 1.0,
        "core_skills": ["React", "TypeScript", "JavaScript", "Tailwind CSS", "REST API"],
        "extra_skills": ["Next.js", "Node.js", "Python", "FastAPI", "PostgreSQL", "Git"],
        "responsibilities": [
            "Build accessible, responsive UI components in React, TypeScript, and Tailwind CSS",
            "Integrate frontend views with typed REST endpoints using TanStack Query",
            "Write automated component tests with Vitest and collaborate on design reviews",
        ],
        "industry": "Developer Tools",
        "desc_template": (
            "Join {company} as a {title} to craft high-craft SaaS interfaces with clean typography, "
            "fast client state management, and tight backend integration."
        ),
    },
    {
        "title_variants": ["Full Stack Software Engineer", "Frontend Engineer (React/TS)", "Product Software Engineer"],
        "job_type": "Full-time",
        "exp_level": "Entry Level",
        "min_exp": 1.0,
        "max_exp": 3.0,
        "core_skills": ["TypeScript", "React", "Node.js", "PostgreSQL", "Tailwind CSS"],
        "extra_skills": ["Next.js", "Python", "Docker", "GraphQL", "CI/CD", "AWS"],
        "responsibilities": [
            "Own end-to-end feature delivery across React/TypeScript frontend and API services",
            "Improve frontend bundle performance, accessibility, and end-to-end reliability",
        ],
        "industry": "SaaS",
        "desc_template": (
            "{company} is looking for a {title} passionate about developer experience, clean UI architecture, "
            "and resilient full-stack engineering."
        ),
    },
    {
        "title_variants": ["DevOps & MLOps Intern", "Cloud Infrastructure Engineer", "Site Reliability Engineer"],
        "job_type": "Full-time",
        "exp_level": "Junior / Mid",
        "min_exp": 1.0,
        "max_exp": 4.0,
        "core_skills": ["Docker", "Kubernetes", "Linux", "AWS", "CI/CD"],
        "extra_skills": ["Python", "PostgreSQL", "Redis", "GCP", "Microservices"],
        "responsibilities": [
            "Automate container builds, deployments, and infrastructure-as-code workflows",
            "Monitor service latency, database health, and automated failover readiness",
        ],
        "industry": "Cloud Infrastructure",
        "desc_template": (
            "Build reliable deployment pipelines and observability stacks at {company} as a {title}."
        ),
    },
]

LOCATIONS = [
    ("Bangalore, India", "INR"),
    ("Hyderabad, India", "INR"),
    ("Pune, India", "INR"),
    ("Mumbai, India", "INR"),
    ("Delhi NCR, India", "INR"),
    ("Chennai, India", "INR"),
    ("Remote (India)", "INR"),
    ("Remote (Global)", "USD"),
    ("San Francisco, USA", "USD"),
    ("London, UK", "EUR"),
]

WORK_MODES = ["Remote", "Hybrid", "Onsite"]


def generate_jobs(count: int = 5200, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    now = datetime.now(timezone.utc)
    jobs: list[dict] = []

    for i in range(count):
        company, comp_desc = SYNTHETIC_COMPANIES[i % len(SYNTHETIC_COMPANIES)]
        tmpl = ROLE_TEMPLATES[i % len(ROLE_TEMPLATES)]
        title = rng.choice(tmpl["title_variants"])
        location, currency = LOCATIONS[(i * 7 + rng.randint(0, 3)) % len(LOCATIONS)]
        work_mode = "Remote" if "Remote" in location else rng.choice(WORK_MODES)

        # Ensure some unpaid listings exist so "exclude unpaid" filtering is genuinely testable
        if tmpl["job_type"] == "Internship":
            if i % 29 == 0:
                comp_min, comp_max, is_unpaid = 0.0, 0.0, True
            elif i % 17 == 0:
                comp_min, comp_max, is_unpaid = None, None, False  # Undisclosed
            elif currency == "INR":
                base = rng.choice([20000, 25000, 35000, 45000, 50000, 60000, 75000])
                comp_min, comp_max, is_unpaid = float(base), float(base + 10000), False
            else:
                base = rng.choice([2500, 3500, 4500, 6000])
                comp_min, comp_max, is_unpaid = float(base), float(base + 1000), False
            period = "month"
        else:
            if i % 19 == 0:
                comp_min, comp_max, is_unpaid = None, None, False
            elif currency == "INR":
                base = rng.choice([900000, 1200000, 1600000, 2200000, 2800000])
                comp_min, comp_max, is_unpaid = float(base), float(base + 400000), False
            else:
                base = rng.choice([95000, 115000, 135000, 155000])
                comp_min, comp_max, is_unpaid = float(base), float(base + 25000), False
            period = "year"

        req_sample = list(tmpl["core_skills"])
        extra_pick = rng.sample(tmpl["extra_skills"], k=min(3, len(tmpl["extra_skills"])))
        req_skills = req_sample[:4] + extra_pick[:1]
        pref_skills = extra_pick[1:] + req_sample[4:]

        posted_days_ago = rng.randint(0, 45)
        posted_at = now - timedelta(days=posted_days_ago, hours=rng.randint(0, 23))
        deadline = posted_at + timedelta(days=30)

        focus_note = f"Cohort #{i + 1:04d} focusing on {', '.join(req_skills[:3])}."
        description = f"{tmpl['desc_template'].format(company=company, title=title)} {focus_note}"

        jobs.append(
            {
                "external_id": f"SYNTH-{i + 1:05d}",
                "title": title,
                "company": company,
                "company_description": comp_desc,
                "description": description,
                "responsibilities": tmpl["responsibilities"],
                "required_skills": req_skills,
                "preferred_skills": pref_skills,
                "required_qualifications": [
                    f"Strong proficiency in {', '.join(req_skills[:2])}",
                    "Solid problem-solving, debugging, and collaborative communication skills",
                ],
                "preferred_qualifications": [
                    f"Hands-on project or internship exposure with {', '.join(pref_skills[:2])}"
                ]
                if pref_skills
                else [],
                "experience_level": tmpl["exp_level"],
                "min_experience_years": tmpl["min_exp"],
                "max_experience_years": tmpl["max_exp"],
                "job_type": tmpl["job_type"],
                "work_mode": work_mode,
                "location": location,
                "compensation_min": comp_min,
                "compensation_max": comp_max,
                "compensation_currency": currency,
                "compensation_period": period,
                "is_unpaid": is_unpaid,
                "industry": tmpl["industry"],
                "application_url": None,
                "source": "synthetic_benchmark",
                "is_synthetic": True,
                "freshness_status": "unverified",
                "posted_at": posted_at.isoformat(),
                "application_deadline": deadline.isoformat(),
            }
        )

    return jobs


def main() -> None:
    out_path = Path(__file__).resolve().parent.parent / "data" / "jobs_5000.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    jobs = generate_jobs(5200)
    with out_path.open("w", encoding="utf-8") as f:
        for job in jobs:
            f.write(json.dumps(job) + "\n")
    print(f"Generated {len(jobs)} synthetic jobs at {out_path}")


if __name__ == "__main__":
    main()
