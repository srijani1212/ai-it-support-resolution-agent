
import os
import re
import json
import math
import urllib.request
import urllib.error
from pathlib import Path

import chromadb
from dotenv import load_dotenv


load_dotenv()


# Cloudflare Workers AI configuration
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

CLOUDFLARE_MODEL = "@cf/baai/bge-small-en-v1.5"


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate normalized embeddings using Cloudflare Workers AI."""

    if not CLOUDFLARE_ACCOUNT_ID or not CLOUDFLARE_API_TOKEN:
        raise ValueError("Cloudflare credentials are missing.")

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/{CLOUDFLARE_MODEL}"
    )

    all_embeddings = []

    for start in range(0, len(texts), 100):
        batch = texts[start:start + 100]

        payload = json.dumps({
            "text": batch
        }).encode("utf-8")

        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                result = json.loads(
                    response.read().decode("utf-8")
                )

        except urllib.error.HTTPError as error:
            details = error.read().decode(
                "utf-8", errors="replace"
            )
            raise RuntimeError(
                f"Cloudflare embedding API error: {details}"
            ) from error

        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Could not connect to Cloudflare: {error}"
            ) from error

        if not result.get("success"):
            raise RuntimeError(
                f"Cloudflare embedding failed: {result.get('errors')}"
            )

        embeddings = result["result"]["data"]

        if len(embeddings) != len(batch):
            raise RuntimeError(
                "Cloudflare returned an unexpected number of embeddings."
            )

        for embedding in embeddings:
            magnitude = math.sqrt(
                sum(value * value for value in embedding)
            )

            if magnitude == 0:
                raise RuntimeError(
                    "Cloudflare returned a zero-length embedding."
                )

            normalized = [
                value / magnitude for value in embedding
            ]

            all_embeddings.append(normalized)

    return all_embeddings


# Knowledge base location
KB_PATH = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "data"
    / "knowledge_base.md"
)


# ChromaDB storage location
DEFAULT_CHROMA_PATH = (
    Path(__file__).resolve().parents[2] / "chroma_data"
)

CHROMA_PATH = Path(
    os.getenv("CHROMA_PERSIST_DIR", str(DEFAULT_CHROMA_PATH))
).resolve()


class EmbeddingRAG:

    def __init__(self, top_k: int = 2):
        self.top_k = top_k

        self.documents = self._load_documents()

        if not self.documents:
            raise ValueError(
                f"No knowledge-base documents found at: {KB_PATH}"
            )

        CHROMA_PATH.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(CHROMA_PATH)
        )

        self.collection = self.client.get_or_create_collection(
            name="it_support_sops_cloudflare",
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

        self._sync_documents()

    def _load_documents(self) -> list[str]:
        """Load SOP articles from the Markdown knowledge base."""

        if not KB_PATH.exists():
            raise FileNotFoundError(
                f"Knowledge base file not found at: {KB_PATH}"
            )

        text = KB_PATH.read_text(encoding="utf-8")

        sections = re.split(r"\n(?=# )", text)

        return [
            section.strip()
            for section in sections
            if section.strip() and "**ID:**" in section
        ]

    def _get_document_id(
        self, document: str, index: int
    ) -> str:
        """Extract the unique SOP ID."""

        for line in document.splitlines():
            if line.lower().strip().startswith("**id:**"):
                document_id = line.split(":", 1)[1].strip()

                if document_id:
                    return document_id

        return f"sop-{index}"

    def _get_category(self, document: str) -> str:
        """Extract and normalize the category metadata from an SOP."""

        for line in document.splitlines():
            if line.lower().strip().startswith("**category:**"):
                category = line.split(":", 1)[1].strip()
                category = category.replace("*", "").strip()
                return category.lower()

        return "unknown"

    def _sync_documents(self) -> None:
        """Synchronize knowledge-base documents with ChromaDB."""

        ids = [
            self._get_document_id(document, index)
            for index, document in enumerate(self.documents)
        ]

        if len(ids) != len(set(ids)):
            raise ValueError(
                "Duplicate SOP IDs found in knowledge_base.md"
            )

        metadatas = [
            {
                "category": self._get_category(document),
                "source": "knowledge_base.md",
                "title": document.splitlines()[0].lstrip("# ").strip(),
            }
            for document in self.documents
        ]

        embeddings = generate_embeddings(self.documents)

        existing_ids = self.collection.get(include=[])["ids"]
        current_ids = set(ids)

        stale_ids = [
            document_id
            for document_id in existing_ids
            if document_id not in current_ids
        ]

        if stale_ids:
            self.collection.delete(ids=stale_ids)

        self.collection.upsert(
            ids=ids,
            documents=self.documents,
            metadatas=metadatas,
            embeddings=embeddings,
        )

    def retrieve_scored(
        self,
        query: str,
        top_k: int | None = None,
        issue_type: str | None = None,
    ) -> list[dict[str, str | float]]:
        """Retrieve and rank relevant SOPs from ChromaDB."""

        if not query or not query.strip():
            return []

        requested_top_k = (
            self.top_k if top_k is None else top_k
        )

        if requested_top_k <= 0:
            return []

        document_count = self.collection.count()

        if document_count == 0:
            return []

        query_embedding = generate_embeddings([query])[0]

        matches = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=document_count,
            include=["documents", "metadatas", "distances"],
        )

        documents = matches["documents"][0]
        metadatas = matches["metadatas"][0]
        distances = matches["distances"][0]

        results: list[dict[str, str | float]] = []

        for document, metadata, distance in zip(
            documents, metadatas, distances
        ):
            score = 1.0 - float(distance)

            category = metadata.get("category", "unknown")

            # The category hint comes from the upstream LLM classifier.
            if issue_type and category == issue_type:
                score += 1.50

            results.append({
                "content": document,
                "score": score,
                "category": category,
            })

        results.sort(
            key=lambda result: result["score"],
            reverse=True,
        )

        return results[:requested_top_k]


# Shared RAG instance
embedding_rag = EmbeddingRAG()

import re
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer


# Sentence Transformers configuration
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

embedding_model = SentenceTransformer(MODEL_NAME)


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate normalized embeddings locally using Sentence Transformers."""

    if not texts:
        return []

    embeddings = embedding_model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    return embeddings.tolist()


# Knowledge base location
KB_PATH = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "data"
    / "knowledge_base.md"
)


# ChromaDB storage location
DEFAULT_CHROMA_PATH = (
    Path(__file__).resolve().parents[2] / "chroma_data"
)

import os

CHROMA_PATH = Path(
    os.getenv("CHROMA_PERSIST_DIR", str(DEFAULT_CHROMA_PATH))
).resolve()


class EmbeddingRAG:

    def __init__(self, top_k: int = 2):
        self.top_k = top_k

        self.documents = self._load_documents()

        if not self.documents:
            raise ValueError(
                f"No knowledge-base documents found at: {KB_PATH}"
            )

        CHROMA_PATH.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(CHROMA_PATH)
        )

        self.collection = self.client.get_or_create_collection(
            name="it_support_sops_minilm",
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

        self._sync_documents()

    def _load_documents(self) -> list[str]:
        """Load SOP articles from the Markdown knowledge base."""

        if not KB_PATH.exists():
            raise FileNotFoundError(
                f"Knowledge base file not found at: {KB_PATH}"
            )

        text = KB_PATH.read_text(encoding="utf-8")

        sections = re.split(r"\n(?=# )", text)

        return [
            section.strip()
            for section in sections
            if section.strip() and "**ID:**" in section
        ]

    def _get_document_id(
        self, document: str, index: int
    ) -> str:
        """Extract the unique SOP ID."""

        for line in document.splitlines():
            if line.lower().strip().startswith("**id:**"):
                document_id = line.split(":", 1)[1].strip()

                if document_id:
                    return document_id

        return f"sop-{index}"

    def _get_category(self, document: str) -> str:
        """Extract and normalize the category metadata from an SOP."""

        for line in document.splitlines():
            if line.lower().strip().startswith("**category:**"):
                category = line.split(":", 1)[1].strip()
                category = category.replace("*", "").strip()
                return category.lower()

        return "unknown"

    def _sync_documents(self) -> None:
        """Synchronize knowledge-base documents with ChromaDB."""

        ids = [
            self._get_document_id(document, index)
            for index, document in enumerate(self.documents)
        ]

        if len(ids) != len(set(ids)):
            raise ValueError(
                "Duplicate SOP IDs found in knowledge_base.md"
            )

        metadatas = [
            {
                "category": self._get_category(document),
                "source": "knowledge_base.md",
                "title": document.splitlines()[0].lstrip("# ").strip(),
            }
            for document in self.documents
        ]

        embeddings = generate_embeddings(self.documents)

        existing_ids = self.collection.get(include=[])["ids"]
        current_ids = set(ids)

        stale_ids = [
            document_id
            for document_id in existing_ids
            if document_id not in current_ids
        ]

        if stale_ids:
            self.collection.delete(ids=stale_ids)

        self.collection.upsert(
            ids=ids,
            documents=self.documents,
            metadatas=metadatas,
            embeddings=embeddings,
        )

    def retrieve_scored(
        self,
        query: str,
        top_k: int | None = None,
        issue_type: str | None = None,
    ) -> list[dict[str, str | float]]:
        """Retrieve and rank relevant SOPs from ChromaDB."""

        if not query or not query.strip():
            return []

        requested_top_k = (
            self.top_k if top_k is None else top_k
        )

        if requested_top_k <= 0:
            return []

        document_count = self.collection.count()

        if document_count == 0:
            return []

        query_embedding = generate_embeddings([query])[0]

        matches = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=document_count,
            include=["documents", "metadatas", "distances"],
        )

        documents = matches["documents"][0]
        metadatas = matches["metadatas"][0]
        distances = matches["distances"][0]

        results: list[dict[str, str | float]] = []

        for document, metadata, distance in zip(
            documents, metadatas, distances
        ):
            score = 1.0 - float(distance)

            category = metadata.get("category", "unknown")

            # Boost SOPs matching the LLM-classified issue type.
            if issue_type and category == issue_type:
                score += 1.50

            results.append({
                "content": document,
                "score": score,
                "category": category,
            })

        results.sort(
            key=lambda result: result["score"],
            reverse=True,
        )

        return results[:requested_top_k]


# Shared RAG instance
embedding_rag = EmbeddingRAG()
