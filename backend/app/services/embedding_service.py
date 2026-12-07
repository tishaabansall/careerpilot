"""Embedding and cross-encoder reranking services with configurable providers and deterministic semantic fallback."""

import hashlib
import math
import re
from typing import Sequence

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.taxonomy import RELATED_SKILLS, ROLE_FAMILIES, normalize_skill

logger = get_logger(__name__)

# Semantic cluster expansion map so deterministic local embeddings capture domain relationships
# (e.g., AI Engineer <-> NLP Engineer <-> LLM Engineer <-> RAG <-> vector databases)
SEMANTIC_EXPANSION: dict[str, list[str]] = {
    "ai": ["artificial intelligence", "machine learning", "llm", "nlp", "neural", "deep learning"],
    "llm": ["large language model", "generative ai", "rag", "langchain", "prompt", "nlp", "ai"],
    "genai": ["generative ai", "llm", "rag", "diffusion", "transformers", "ai"],
    "generative": ["generative ai", "llm", "rag", "ai", "nlp"],
    "nlp": ["natural language processing", "llm", "embeddings", "transformers", "text", "ai"],
    "rag": ["retrieval augmented generation", "vector database", "embeddings", "semantic search", "llm"],
    "embeddings": ["semantic search", "vector", "rag", "nlp", "similarity"],
    "vector": ["pgvector", "embeddings", "semantic search", "rag", "database"],
    "fastapi": ["python", "backend", "api", "rest", "pydantic", "web"],
    "django": ["python", "backend", "api", "web", "sql"],
    "backend": ["api", "server", "database", "microservices", "python", "fastapi", "sql"],
    "frontend": ["react", "typescript", "javascript", "ui", "tailwind", "css"],
    "react": ["frontend", "typescript", "javascript", "ui", "web"],
    "ml": ["machine learning", "data science", "pytorch", "scikit-learn", "ai"],
    "pytorch": ["deep learning", "machine learning", "neural network", "ai"],
    "docker": ["container", "kubernetes", "devops", "deployment", "cloud"],
    "internship": ["intern", "student", "entry level", "fresher", "trainee"],
    "intern": ["internship", "student", "entry level", "fresher"],
}


class EmbeddingService:
    """Generates normalized dense embeddings via SentenceTransformers, OpenAI, or deterministic semantic projection."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._st_model = None
        self._st_attempted = False
        self._reranker = None
        self._reranker_attempted = False
        self.active_provider = "local_semantic"

    def _load_sentence_transformer(self) -> None:
        if self._st_attempted:
            return
        self._st_attempted = True
        if self.settings.embedding_provider != "sentence_transformers":
            return
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._st_model = SentenceTransformer(self.settings.embedding_model_name)
            self.active_provider = "sentence_transformers"
            logger.info("sentence_transformer_loaded", model=self.settings.embedding_model_name)
        except Exception as exc:
            logger.warning(
                "sentence_transformer_unavailable_using_semantic_projection",
                reason=str(exc),
            )
            self._st_model = None

    def _load_reranker(self) -> None:
        if self._reranker_attempted:
            return
        self._reranker_attempted = True
        if not self.settings.enable_reranker or self.settings.reranker_provider != "cross_encoder":
            return
        try:
            from sentence_transformers import CrossEncoder  # type: ignore

            self._reranker = CrossEncoder(self.settings.reranker_model_name)
            logger.info("cross_encoder_loaded", model=self.settings.reranker_model_name)
        except Exception as exc:
            logger.warning("cross_encoder_unavailable_using_lexical_semantic_reranker", reason=str(exc))
            self._reranker = None

    def _expand_tokens(self, text: str) -> list[str]:
        tokens = re.findall(r"[a-z0-9\+\.#]+", text.lower())
        expanded: list[str] = list(tokens)
        # Add bigrams
        for i in range(len(tokens) - 1):
            expanded.append(f"{tokens[i]}_{tokens[i + 1]}")
        # Add semantic cluster expansions
        for tok in tokens:
            norm = normalize_skill(tok)
            if tok in SEMANTIC_EXPANSION:
                for extra in SEMANTIC_EXPANSION[tok]:
                    expanded.append(extra.replace(" ", "_"))
            for related in RELATED_SKILLS.get(norm, set()):
                expanded.append(related.replace(" ", "_"))
        for family, members in ROLE_FAMILIES.items():
            if any(m in text.lower() for m in members):
                expanded.append(family.replace(" ", "_"))
        return expanded

    def _deterministic_semantic_embed(self, text: str, dim: int) -> list[float]:
        """Deterministic 384-d L2-normalized semantic projection vector."""
        vec = np.zeros(dim, dtype=np.float32)
        tokens = self._expand_tokens(text)
        if not tokens:
            vec[0] = 1.0
            return vec.tolist()

        for idx, token in enumerate(tokens):
            weight = 1.0 if idx < len(tokens) // 2 + 1 else 0.65
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
            bucket1 = int.from_bytes(digest[:4], "little") % dim
            bucket2 = int.from_bytes(digest[4:8], "little") % dim
            sign1 = 1.0 if (digest[8] & 1) == 0 else -1.0
            sign2 = 1.0 if (digest[9] & 1) == 0 else -1.0
            vec[bucket1] += sign1 * weight
            vec[bucket2] += sign2 * (weight * 0.5)

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return [round(float(x), 6) for x in vec]

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate normalized dense vectors for a batch of texts."""
        if not texts:
            return []

        if self.settings.embedding_provider == "openai" and self.settings.openai_api_key:
            try:
                from openai import OpenAI

                client = OpenAI(
                    api_key=self.settings.openai_api_key,
                    base_url=self.settings.openai_base_url,
                    timeout=self.settings.llm_timeout_seconds,
                )
                resp = client.embeddings.create(
                    model="text-embedding-3-small",
                    input=list(texts),
                    dimensions=self.settings.embedding_dim,
                )
                self.active_provider = "openai"
                return [item.embedding for item in resp.data]
            except Exception as exc:
                logger.warning("openai_embeddings_failed_falling_back", error=str(exc))

        self._load_sentence_transformer()
        if self._st_model is not None:
            vectors = self._st_model.encode(
                list(texts),
                normalize_embeddings=True,
                batch_size=64,
                show_progress_bar=False,
            )
            return [[round(float(x), 6) for x in v] for v in vectors]

        dim = self.settings.embedding_dim
        return [self._deterministic_semantic_embed(t, dim) for t in texts]

    def embed_text(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
        """Compute relevance scores in [0, 1] for query-document pairs."""
        if not documents:
            return []
        self._load_reranker()
        if self._reranker is not None:
            pairs = [[query, doc] for doc in documents]
            raw_scores = self._reranker.predict(pairs)
            return [round(1.0 / (1.0 + math.exp(-float(s))), 4) for s in raw_scores]

        # Deterministic semantic + phrase-overlap cross-reranker fallback
        q_tokens = set(self._expand_tokens(query))
        q_vec = np.array(self.embed_text(query), dtype=np.float32)
        doc_vecs = np.array(self.embed_batch(documents), dtype=np.float32)
        cos_scores = doc_vecs @ q_vec

        scores: list[float] = []
        for idx, doc in enumerate(documents):
            d_tokens = set(self._expand_tokens(doc))
            overlap = len(q_tokens & d_tokens) / max(len(q_tokens), 1)
            combined = 0.65 * max(float(cos_scores[idx]), 0.0) + 0.35 * min(overlap * 1.5, 1.0)
            scores.append(round(min(max(combined, 0.0), 1.0), 4))
        return scores


embedding_service = EmbeddingService()
