
import json
import re
import random
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from services.ai import generate
from services.db import get_conn

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# ── Helpers ────────────────────────────────────────────────────────────────────

def load_taxonomy() -> dict:
    with open("data/taxonomy.json") as f:
        return json.load(f)


def get_studied_topics() -> list[str]:
    """Return the specific article titles the user has read."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT article FROM generated_content"
        ).fetchall()
    titles = []
    for r in rows:
        try:
            a = json.loads(r["article"])
            titles.append(a.get("topic", ""))
        except Exception:
            pass
    return [t for t in titles if t]


# ── Core question-generation prompt ───────────────────────────────────────────

UC_SYSTEM = (
    "You are an expert University Challenge question writer with deep knowledge across "
    "all academic disciplines. You write questions exactly in the style of the BBC "
    "television programme University Challenge. Return valid JSON only."
)


def build_uc_prompt(subject_instruction: str, n: int = 10) -> str:
    return f"""Write exactly {n} University Challenge-style questions.

{subject_instruction}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
QUESTION CONSTRUCTION METHOD — follow this for EVERY question:

Step 1 — Choose an interesting, specific answer: a person, place, event, work,
         scientific concept, mathematical object, or term. The answer must be
         unambiguous and have a single correct response.

Step 2 — Find 2 or 3 independent facts about that answer drawn from DIFFERENT
         contexts or domains. For example:
         • A mathematician might also appear in physics, a city name, a conjecture.
         • A sporting event might also appear in internet culture, legislation, or slang.
         • A novel might also appear in film adaptations, the author's biography, or a phrase.

Step 3 — Order the clues from MOST OBSCURE to MOST ACCESSIBLE. A specialist
         should be able to answer after clue 1. A generalist should be able to
         answer after clue 3.

Step 4 — Write the clues as a single flowing sentence or two, joined naturally.
         The question must read as if spoken aloud by a University Challenge host.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STRICT RULES — these must NEVER be broken:

✗ NEVER phrase a question as "What is X?" or "Who is known for Y?" — this is forbidden.
✗ NEVER include only a single clue pointing to the answer.
✗ NEVER embed the answer or an obvious synonym of it in the question text.
✗ NEVER ask questions whose answer is a vague or broad category.
✓ ALWAYS include at least two clues from different contexts.
✓ ALWAYS make the question read as a single fluent, formal piece of prose.
✓ Mix difficulty across the set: some answers will be obscure, some accessible.
✓ Answers must be specific: a name, date, precise term, or place.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FACTUAL ACCURACY RULES — non-negotiable:

✗ NEVER state a nationality, birthplace, or affiliation unless you are completely certain.
✗ NEVER state a date unless you are completely certain.
✗ NEVER state an institutional affiliation (university, country, team) unless certain.
✓ If you are not certain of a fact, OMIT that clue entirely rather than guess.
✓ Every factual claim in the question must be verifiable and correct.
✓ When in doubt, use a clue you ARE certain about instead.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Return this exact JSON shape — nothing else:
{{
  "questions": [
    {{
      "question": "Full question text with 2-3 clues from different contexts, building obscure to accessible",
      "answer": "The single correct answer",
      "acceptable_answers": ["Alternative spellings or equally valid phrasings"],
      "explanation": "Brief explanation identifying the clues and why they all point to the answer",
      "hint": "A subtle nudge that does not give the answer away",
      "difficulty": "easy | medium | hard"
    }}
  ]
}}"""


# ── Factual verification pass ─────────────────────────────────────────────────

async def verify_questions(questions: list) -> list:
    """
    Second AI call that checks every question for factual errors.
    Questions with unfixable errors are dropped. Correctable errors are fixed.
    """
    result = await generate(
        system_prompt=(
            "You are a meticulous fact-checker for University Challenge questions. "
            "Return valid JSON only."
        ),
        user_prompt=f"""Check every question below for factual errors, paying particular
attention to: nationalities, birthdates, death dates, institutional affiliations,
country of origin, and any specific numerical claims.

For each question:
- If all facts are correct, return it unchanged with "status": "ok".
- If a fact is wrong but fixable, correct it and return with "status": "fixed".
- If a fact is wrong and cannot be confidently corrected, return with "status": "drop".

Return JSON:
{{
  "questions": [
    {{
      "status": "ok | fixed | drop",
      "question": "corrected or original question text",
      "answer": "answer",
      "acceptable_answers": [],
      "explanation": "explanation",
      "hint": "hint",
      "difficulty": "easy | medium | hard"
    }}
  ]
}}

Questions to check:
{json.dumps(questions, ensure_ascii=False)}"""
    )

    checked = result.get("questions", [])
    return [q for q in checked if q.get("status") != "drop"]


# ── Practice home ──────────────────────────────────────────────────────────────

@router.get("/practice", response_class=HTMLResponse)
async def practice_home(request: Request):
    taxonomy = load_taxonomy()
    subjects = list(taxonomy.keys())
    return templates.TemplateResponse(request, "practice.html", {
        "subjects": subjects
    })


# ── Topic mode ─────────────────────────────────────────────────────────────────

@router.post("/api/questions/topic")
async def topic_questions(subject: str, restricted: bool = False):
    taxonomy = load_taxonomy()

    if subject not in taxonomy:
        raise HTTPException(status_code=400, detail=f"Unknown subject: {subject}")

    if restricted:
        studied = get_studied_topics()
        if not studied:
            raise HTTPException(
                status_code=400,
                detail="You have not read any articles yet. Turn off the restriction or visit the Learn page first."
            )
        subject_topics = taxonomy[subject]
        relevant = [t for t in studied if any(
            st.lower() in t.lower() or t.lower() in st.lower()
            for st in subject_topics
        )]
        if not relevant:
            relevant = studied

        subject_instruction = (
            f"Draw questions ONLY from the following specific topics the user has studied:\n"
            f"{chr(10).join(f'• {t}' for t in relevant)}\n\n"
            f"Do not introduce topics outside this list."
        )
    else:
        subject_instruction = (
            f"Draw questions from the broad subject of {subject}. "
            f"Cover a wide range of topics within {subject} — do not focus on just one area. "
            f"The full range of {subject} should be represented across the question set."
        )

    result = await generate(
        system_prompt=UC_SYSTEM,
        user_prompt=build_uc_prompt(subject_instruction, n=10)
    )

    questions = result.get("questions")
    if not isinstance(questions, list) or not questions:
        raise HTTPException(
            status_code=502,
            detail="The AI returned an invalid question set. Please try again."
        )

    questions = await verify_questions(questions)
    if not questions:
        raise HTTPException(
            status_code=502,
            detail="All generated questions failed fact-checking. Please try again."
        )

    return {"mode": "topic", "subject": subject, "restricted": restricted, "questions": questions}


# ── Random mode ────────────────────────────────────────────────────────────────

@router.post("/api/questions/random")
async def random_questions(restricted: bool = False):
    taxonomy = load_taxonomy()

    if restricted:
        studied = get_studied_topics()
        if not studied:
            raise HTTPException(
                status_code=400,
                detail="You have not read any articles yet. Turn off the restriction or visit the Learn page first."
            )
        subject_instruction = (
            f"Draw questions ONLY from the following specific topics the user has studied:\n"
            f"{chr(10).join(f'• {t}' for t in studied)}\n\n"
            f"Spread the questions across as many of these topics as possible. "
            f"Do not focus on just one."
        )
    else:
        all_topics = [t for topics in taxonomy.values() for t in topics]
        sample = random.sample(all_topics, min(10, len(all_topics)))
        subject_instruction = (
            f"Draw questions from a completely random spread of topics across all academic "
            f"disciplines. Here is a suggested spread to draw from, but feel free to range "
            f"widely beyond it:\n"
            f"{chr(10).join(f'• {t}' for t in sample)}\n\n"
            f"The goal is maximum variety — history, science, literature, music, sport, "
            f"mathematics, geography, philosophy, and beyond."
        )

    result = await generate(
        system_prompt=UC_SYSTEM,
        user_prompt=build_uc_prompt(subject_instruction, n=10)
    )

    questions = result.get("questions")
    if not isinstance(questions, list) or not questions:
        raise HTTPException(
            status_code=502,
            detail="The AI returned an invalid question set. Please try again."
        )

    questions = await verify_questions(questions)
    if not questions:
        raise HTTPException(
            status_code=502,
            detail="All generated questions failed fact-checking. Please try again."
        )

    return {"mode": "random", "restricted": restricted, "questions": questions}


# ── Answer marking ─────────────────────────────────────────────────────────────

class AnswerSubmission(BaseModel):
    question_text:      str
    correct_answer:     str
    acceptable_answers: list[str]
    user_answer:        str
    difficulty:         str
    time_taken_ms:      int
    hint_used:          bool
    mode:               str = "topic"


def normalise(s: str) -> str:
    return re.sub(r"[^\w\s]", "", s.lower().strip())


@router.post("/api/mark")
async def mark_answer(submission: AnswerSubmission):
    all_correct = [submission.correct_answer] + submission.acceptable_answers
    exact_match = normalise(submission.user_answer) in [
        normalise(a) for a in all_correct
    ]

    if exact_match:
        correct = True
        feedback = "Correct!"
    else:
        result = await generate(
            system_prompt="You are a University Challenge question marker. Return valid JSON only.",
            user_prompt=f"""The correct answer is "{submission.correct_answer}".
Acceptable alternatives: {submission.acceptable_answers}.
The contestant answered: "{submission.user_answer}".

Mark as correct if the answer is essentially right, allowing for:
- Minor spelling errors
- Abbreviations (e.g. "WW2" for "Second World War")
- Partial but unambiguous answers (e.g. "Nero" for "Emperor Nero")
- Different but equivalent formulations

Mark as incorrect if it names the wrong thing entirely.

Return: {{"correct": boolean, "feedback": "One sentence of marking feedback."}}"""
        )
        correct = result.get("correct", False)
        feedback = result.get("feedback", "Incorrect.")

    with get_conn() as conn:
        conn.execute(
            """INSERT INTO question_history
               (topic, question_text, answered_correctly, difficulty, time_taken_ms, hint_used)
               VALUES (?,?,?,?,?,?)""",
            (
                submission.mode,
                submission.question_text,
                int(correct),
                submission.difficulty,
                submission.time_taken_ms,
                int(submission.hint_used),
            )
        )

    return {
        "correct":        correct,
        "feedback":       feedback,
        "correct_answer": submission.correct_answer,
        "mode":           submission.mode,
    }
