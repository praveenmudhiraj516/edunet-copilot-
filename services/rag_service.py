import math
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any
import config
from database.db_manager import fetch_all, execute_write

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None


def extract_text_from_file(file_path: str) -> list[tuple[int, str]]:
    """Extract text per page/section. Returns list of (page_number, text)."""
    ext = Path(file_path).suffix.lower()
    pages: list[tuple[int, str]] = []

    if ext == ".pdf":
        if fitz is not None:
            doc = fitz.open(file_path)
            for idx, page in enumerate(doc, start=1):
                txt = page.get_text("text").strip()
                if txt:
                    pages.append((idx, txt))
            doc.close()
        elif PdfReader is not None:
            reader = PdfReader(file_path)
            for idx, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    pages.append((idx, txt))
        else:
            pages.append((1, "PDF parser unavailable. Install pypdf or pymupdf."))
    else:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = f.read().strip()
        if raw:
            sections = [s.strip() for s in re.split(r"\n\s*---\s*\n", raw) if s.strip()]
            for idx, sec in enumerate(sections, start=1):
                pages.append((idx, sec))

    return pages


def chunk_text(text: str, chunk_size: int = config.CHUNK_SIZE_WORDS, overlap: int = config.CHUNK_OVERLAP_WORDS) -> list[str]:
    words = text.split()
    if len(words) <= chunk_size:
        return [text]
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = max(0, end - overlap)
    return chunks


def save_and_register_resource(course_id: int, uploaded_name: str, file_bytes: bytes) -> dict[str, Any]:
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", uploaded_name)
    dest_path = config.COURSE_FILES_DIR / f"course_{course_id}_{safe_name}"
    with open(dest_path, "wb") as f:
        f.write(file_bytes)

    ext = dest_path.suffix.lower().lstrip(".") or "txt"
    resource_id = execute_write(
        """
        INSERT INTO resources (course_id, title, file_uri, resource_type, is_indexed)
        VALUES (?, ?, ?, ?, 1)
        """,
        (course_id, uploaded_name, str(dest_path), ext),
    )
    return {"resource_id": resource_id, "title": uploaded_name, "file_uri": str(dest_path)}


def get_course_resources(course_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        "SELECT resource_id, course_id, title, file_uri, resource_type, is_indexed, uploaded_at "
        "FROM resources WHERE course_id = ? ORDER BY uploaded_at DESC",
        (course_id,),
    )


def _tokenize(text: str) -> list[str]:
    stop = {
        "the", "is", "in", "at", "of", "a", "an", "and", "or", "to", "for", "on", "with",
        "by", "as", "are", "was", "were", "be", "this", "that", "it", "from", "what", "how",
        "why", "when", "where", "which", "who", "can", "does", "do", "explain", "about",
    }
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in stop]


def retrieve_relevant_chunks(course_id: int, query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Retrieve top-k course-scoped chunks using TF-IDF cosine similarity."""
    resources = get_course_resources(course_id)
    corpus: list[dict[str, Any]] = []

    for res in resources:
        uri = res["file_uri"]
        if not os.path.exists(uri):
            continue
        pages = extract_text_from_file(uri)
        for page_num, page_text in pages:
            for chunk in chunk_text(page_text):
                corpus.append({
                    "resource_title": res["title"],
                    "page": page_num,
                    "text": chunk,
                    "tokens": _tokenize(chunk),
                })

    if not corpus:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        return [{"resource_title": c["resource_title"], "page": c["page"], "text": c["text"], "score": 1.0} for c in corpus[:top_k]]

    doc_count = len(corpus)
    df: Counter = Counter()
    for doc in corpus:
        for tok in set(doc["tokens"]):
            df[tok] += 1

    def tfidf_vec(tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        vec = {}
        for tok, count in tf.items():
            idf = math.log((doc_count + 1) / (df.get(tok, 0) + 1)) + 1.0
            vec[tok] = (count / max(len(tokens), 1)) * idf
        return vec

    q_vec = tfidf_vec(query_tokens)
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

    scored = []
    for doc in corpus:
        d_vec = tfidf_vec(doc["tokens"])
        d_norm = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
        dot = sum(q_vec.get(k, 0.0) * v for k, v in d_vec.items())
        sim = dot / (q_norm * d_norm)
        scored.append({
            "resource_title": doc["resource_title"],
            "page": doc["page"],
            "text": doc["text"],
            "score": round(sim, 4),
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    best = [s for s in scored if s["score"] > 0][:top_k]
    return best if best else scored[:min(2, len(scored))]


def get_full_course_text(course_id: int, max_chars: int = 8000) -> tuple[str, list[str]]:
    resources = get_course_resources(course_id)
    texts = []
    sources = []
    total = 0
    for res in resources:
        if not os.path.exists(res["file_uri"]):
            continue
        pages = extract_text_from_file(res["file_uri"])
        for page_num, txt in pages:
            if total >= max_chars:
                break
            snippet = txt[: max_chars - total]
            texts.append(f"[{res['title']} - Section/Page {page_num}]\n{snippet}")
            sources.append(f"{res['title']} (Section/Page {page_num})")
            total += len(snippet)
    return "\n\n".join(texts), list(dict.fromkeys(sources))
