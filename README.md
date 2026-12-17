# RAG Mail Agent

Search and summarize user-exported email with FastAPI, SQLite FTS5, and optional LLM synthesis. It imports an explicitly supplied JSON export; it does not silently connect to a mailbox.

## Run
```bash
cp .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --reload
```
API docs: http://localhost:8000/docs

## API
- `POST /emails/import`: import an array of email messages.
- `POST /ask`: retrieve relevant messages and optionally summarize them.
- `GET /health`: health check.

Example request:
```json
{"emails":[{"id":"m-1","subject":"Release plan","sender":"alex@example.com","date":"2025-01-01","body":"The release review is Friday."}]}
```

Never commit mailbox exports, credentials, or OAuth tokens. A real Gmail integration should use explicit consent, least-privilege OAuth scopes, encrypted token storage, and revocation.
