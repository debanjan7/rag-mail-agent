import os
import sqlite3

from fastapi import FastAPI, HTTPException
from openai import OpenAI
from pydantic import BaseModel, Field

DATABASE_PATH = os.getenv("DATABASE_PATH", "mail_agent.db")
app = FastAPI(title="RAG Mail Agent", version="1.0.0")

class Email(BaseModel):
    id: str
    subject: str
    sender: str
    date: str
    body: str

class ImportRequest(BaseModel):
    emails: list[Email] = Field(min_length=1, max_length=500)

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    limit: int = Field(default=8, ge=1, le=30)

def connect():
    db = sqlite3.connect(DATABASE_PATH)
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE IF NOT EXISTS emails ("
        "id TEXT PRIMARY KEY, subject TEXT, sender TEXT, date TEXT, body TEXT)"
    )
    db.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS email_fts "
        "USING fts5(id UNINDEXED, subject, sender, body)"
    )
    return db

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/emails/import")
def import_emails(request: ImportRequest):
    db = connect()
    try:
        for email in request.emails:
            db.execute(
                "INSERT OR REPLACE INTO emails VALUES (?, ?, ?, ?, ?)",
                (email.id, email.subject, email.sender, email.date, email.body),
            )
            db.execute("DELETE FROM email_fts WHERE id = ?", (email.id,))
            db.execute(
                "INSERT INTO email_fts VALUES (?, ?, ?, ?)",
                (email.id, email.subject, email.sender, email.body),
            )
        db.commit()
    finally:
        db.close()
    return {"imported": len(request.emails)}

@app.post("/ask")
def ask(request: AskRequest):
    terms = [term.replace('"', "") for term in request.question.split() if len(term) > 2]
    query = " OR ".join(f'"{term}"' for term in terms)
    if not query:
        raise HTTPException(status_code=400, detail="Question must contain searchable terms")
    db = connect()
    try:
        rows = db.execute(
            "SELECT e.id, e.subject, e.sender, e.date, e.body "
            "FROM email_fts f JOIN emails e ON e.id = f.id "
            "WHERE email_fts MATCH ? LIMIT ?",
            (query, request.limit),
        ).fetchall()
    except sqlite3.OperationalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()
    messages = [dict(row) for row in rows]
    if not messages:
        return {"answer": "No matching emails found.", "messages": []}
    context = "\n\n".join(
        f"[{idx + 1}] {msg['subject']} | {msg['sender']} | {msg['date']}\n{msg['body']}"
        for idx, msg in enumerate(messages)
    )
    answer = "Matching email context (set OPENAI_API_KEY for an AI summary):\n" + context
    if os.getenv("OPENAI_API_KEY"):
        result = OpenAI().chat.completions.create(
            model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini"),
            temperature=0,
            messages=[
                {"role":"system","content":"Answer only from the provided emails. Distinguish facts from uncertainty and cite messages as [1], [2]."},
                {"role":"user","content":f"Question: {request.question}\n\nEmails:\n{context}"},
            ],
        )
        answer = result.choices[0].message.content or ""
    references = [
        {key: msg[key] for key in ("id", "subject", "sender", "date")}
        for msg in messages
    ]
    return {"answer": answer, "messages": references}
