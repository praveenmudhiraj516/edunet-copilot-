import json
import re
from typing import Any, Optional
import config
from database.db_manager import execute_write, fetch_all
from services.rag_service import retrieve_relevant_chunks, get_full_course_text


def _call_llm(system_prompt: str, user_prompt: str, api_key: str = "", provider: str = "") -> Optional[str]:
    """Call configured LLM API (Gemini or OpenAI). Returns None if unavailable."""
    active_provider = (provider or config.LLM_PROVIDER).lower()
    gem_key = api_key if active_provider == "gemini" and api_key else config.GEMINI_API_KEY
    oai_key = api_key if active_provider == "openai" and api_key else config.OPENAI_API_KEY

    if active_provider == "gemini" and gem_key:
        try:
            from google import genai
            client = genai.Client(api_key=gem_key)
            resp = client.models.generate_content(
                model=config.GEMINI_MODEL,
                contents=f"{system_prompt}\n\n{user_prompt}",
            )
            if resp and resp.text:
                return resp.text.strip()
        except Exception:
            return None

    if active_provider == "openai" and oai_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=oai_key)
            resp = client.chat.completions.create(
                model=config.OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
            )
            return resp.choices[0].message.content.strip()
        except Exception:
            return None

    return None


def ask_course_tutor(
    user_id: int,
    course_id: int,
    question: str,
    api_key: str = "",
    provider: str = "",
) -> dict[str, Any]:
    chunks = retrieve_relevant_chunks(course_id, question, top_k=3)
    citations = [f"{c['resource_title']} (Page/Section {c['page']})" for c in chunks]
    citations_str = "; ".join(dict.fromkeys(citations)) if citations else "No uploaded course resources found"

    context_block = "\n\n".join(
        f"[Source: {c['resource_title']}, Page/Section {c['page']}]\n{c['text']}" for c in chunks
    )

    sys_prompt = (
        "You are EduPilot, an academic AI teaching copilot. Answer the student's question "
        "strictly using the provided faculty-approved course excerpts. Cite the source document "
        "and page/section clearly. If the answer is not in the excerpts, state that clearly."
    )
    usr_prompt = f"Course Context:\n{context_block}\n\nStudent Question: {question}"

    llm_answer = _call_llm(sys_prompt, usr_prompt, api_key=api_key, provider=provider)
    mode = "Live LLM (RAG)"

    if not llm_answer:
        mode = "Grounded Local Retrieval Mode (No API Key)"
        if chunks:
            top = chunks[0]
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", top["text"]) if s.strip()]
            summary = " ".join(sentences[:4])
            llm_answer = (
                f"Based on your approved course notes (**{top['resource_title']}**, Page/Section {top['page']}):\n\n"
                f"{summary}\n\n"
                f"*Key Study Tip:* Review the full section in `{top['resource_title']}` for worked examples."
            )
        else:
            llm_answer = (
                "No approved course materials have been uploaded for this course yet. "
                "Ask your faculty to upload lecture notes or slides in the Faculty Studio."
            )

    execute_write(
        """
        INSERT INTO ai_chats (user_id, course_id, prompt, response, citations)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, course_id, question, llm_answer, citations_str),
    )

    return {
        "answer": llm_answer,
        "citations": citations_str,
        "chunks": chunks,
        "mode": mode,
    }


def summarize_course_materials(course_id: int, api_key: str = "", provider: str = "") -> dict[str, Any]:
    full_text, sources = get_full_course_text(course_id)
    if not full_text:
        return {"summary": "No course files uploaded yet to summarize.", "sources": []}

    sys_prompt = "Summarize the approved course materials into concise, exam-ready bullet points with key definitions."
    llm_out = _call_llm(sys_prompt, full_text, api_key=api_key, provider=provider)
    if llm_out:
        return {"summary": llm_out, "sources": sources}

    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip() and not ln.startswith("[")]
    bullets = "\n".join(f"- {ln}" for ln in lines[:10])
    return {
        "summary": f"**Course Material Summary (Grounded Local Mode):**\n\n{bullets}",
        "sources": sources,
    }


def generate_lesson_draft(course_id: int, topic: str, api_key: str = "", provider: str = "") -> tuple[str, str]:
    chunks = retrieve_relevant_chunks(course_id, topic, top_k=3)
    context_block = "\n\n".join(f"[{c['resource_title']} - Page {c['page']}]\n{c['text']}" for c in chunks)
    citations = ", ".join(dict.fromkeys(f"{c['resource_title']} (p.{c['page']})" for c in chunks)) or "Course Syllabus"

    sys_prompt = (
        "You are an academic instructional designer. Generate a structured lesson plan draft "
        "with Learning Objectives, Core Concepts, Worked Example, and Classroom Activity based on the course context."
    )
    usr_prompt = f"Topic: {topic}\n\nApproved Context:\n{context_block}"
    llm_out = _call_llm(sys_prompt, usr_prompt, api_key=api_key, provider=provider)
    if llm_out:
        return llm_out, citations

    excerpt = chunks[0]["text"][:450] if chunks else "Use uploaded lecture slides and textbook examples."
    fallback = (
        f"Lesson Plan Draft: {topic}\n"
        f"Source Grounding: {citations}\n\n"
        f"1. Learning Objectives:\n"
        f"   - Define the core principles of {topic}.\n"
        f"   - Apply concepts from {citations} to solve practical problems.\n\n"
        f"2. Key Concept Breakdown (from Approved Notes):\n"
        f"   {excerpt}\n\n"
        f"3. Guided Class Example:\n"
        f"   - Walk through one real-world case study step by step on the board.\n\n"
        f"4. Formative Check (5 mins):\n"
        f"   - Ask students to identify one common pitfall and discuss in pairs."
    )
    return fallback, citations


def generate_quiz_draft(course_id: int, topic: str, num_questions: int = 3, api_key: str = "", provider: str = "") -> list[dict[str, Any]]:
    chunks = retrieve_relevant_chunks(course_id, topic, top_k=3)
    context_block = "\n\n".join(c["text"] for c in chunks)

    sys_prompt = (
        "Return ONLY valid JSON: a list of multiple-choice question objects. "
        "Each object must have keys: 'question' (string), 'options' (list of 4 strings), "
        "'answer' (exact matching string from options), and 'explanation' (short string)."
    )
    usr_prompt = f"Create {num_questions} MCQs on '{topic}' strictly grounded in:\n{context_block}"
    llm_out = _call_llm(sys_prompt, usr_prompt, api_key=api_key, provider=provider)

    if llm_out:
        try:
            cleaned = re.sub(r"^```(?:json)?|```$", "", llm_out.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, list) and parsed and "question" in parsed[0]:
                return parsed[:num_questions]
        except Exception:
            pass

    # Deterministic local fallback quiz grounded in topic
    base_qs = [
        {
            "question": f"Which statement best describes the primary purpose of {topic}?",
            "options": [
                f"To apply structured principles of {topic} for reliable system design",
                "To eliminate the need for any data validation",
                "To replace relational schemas with unstructured text files",
                "To bypass faculty review in academic workflows",
            ],
            "answer": f"To apply structured principles of {topic} for reliable system design",
            "explanation": f"Course notes emphasize structured application of {topic}.",
        },
        {
            "question": f"When evaluating a practical scenario in {topic}, what should be checked first?",
            "options": [
                "Core definitions, constraints, and edge cases from the syllabus",
                "Randomly guessing parameters without evidence",
                "Ignoring primary dependencies and assumptions",
                "Skipping verification steps",
            ],
            "answer": "Core definitions, constraints, and edge cases from the syllabus",
            "explanation": "Always verify foundational constraints first.",
        },
        {
            "question": f"What is a common mistake students make when applying {topic}?",
            "options": [
                "Overlooking transitive or hidden dependencies in the problem",
                "Checking their solution against approved examples",
                "Documenting intermediate steps clearly",
                "Validating outputs against requirements",
            ],
            "answer": "Overlooking transitive or hidden dependencies in the problem",
            "explanation": "Spotting hidden dependencies prevents common conceptual errors.",
        },
    ]
    return base_qs[:num_questions]


def get_user_chat_history(user_id: int, course_id: int, limit: int = 10) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT chat_id, prompt, response, citations, created_at
        FROM ai_chats
        WHERE user_id = ? AND course_id = ?
        ORDER BY created_at DESC LIMIT ?
        """,
        (user_id, course_id, limit),
    )
