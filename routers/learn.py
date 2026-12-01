import json, random
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from services.ai import generate
from services.db import get_conn

router = APIRouter()
templates = Jinja2Templates(directory="templates")

def load_taxonomy():
    with open("data/taxonomy.json") as f:
        return json.load(f)

@router.get("/learn", response_class=HTMLResponse)
async def learn_home(request: Request):
    taxonomy = load_taxonomy()
    return templates.TemplateResponse(request, "learn.html", {
        "taxonomy": taxonomy
    })

@router.post("/api/article")
async def get_article(topic: str, subject: str):
    # Always generate a fresh article — no cache check
    article = await generate(
        system_prompt="You are an expert educator. Return valid JSON only.",
        user_prompt=f"""Generate an in-depth learning article about a specific aspect of "{topic}" (subject: {subject}).

        Do not write a general overview of {topic} as a whole. Instead, choose one specific person,
        event, place, concept, or period within {topic} and write in depth about that.
        For example, if the topic is Ancient Rome, you might write about the Colosseum,
        Emperor Nero, the Battle of Actium, or the Roman Senate — but choose a different
        specific aspect each time, not the same one repeatedly.

        The article should be detailed and substantial — aim for the level of a good encyclopaedia
        entry. Each section should contain several sentences of real depth, not just a summary.
        Include at least 5 sections, 8 key facts, and at least 4 key people where relevant.

        Return JSON:
        {{
          "topic": "the specific subject of the article (e.g. Emperor Nero, not just Ancient Rome)",
          "parent_topic": "{topic}",
          "overview": "a detailed 3-4 sentence introduction",
          "sections": [{{"title": string, "content": "at least 3-4 sentences of detailed content"}}],
          "key_facts": [string],
          "key_people": [{{"name": string, "significance": string}}],
          "key_dates":  [{{"date": string, "event": string}}],
          "terminology":[{{"term": string, "definition": string}}],
          "connections":[string],
          "further_reading": [{{"title": string, "description": "one sentence on why this is worth reading"}}]
        }}"""
    )

    # Save to archive — store every generated article, not just one per topic
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO generated_content (topic, article) VALUES (?,?)",
            (topic, json.dumps(article))
        )
        conn.execute(
            "INSERT INTO topic_history (subject, topic) VALUES (?,?)",
            (subject, topic)
        )

    return article

@router.get("/api/archive")
async def get_archive():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, topic, article FROM generated_content ORDER BY id DESC"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "topic": r["topic"],
            "title": json.loads(r["article"]).get("topic", r["topic"]),
            "parent_topic": json.loads(r["article"]).get("parent_topic", "")
        }
        for r in rows
    ]

@router.get("/api/article/{article_id}")
async def get_article_by_id(article_id: int):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT article FROM generated_content WHERE id = ?", (article_id,)
        ).fetchone()
    if not row:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Article not found")
    return json.loads(row["article"])