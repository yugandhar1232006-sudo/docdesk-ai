# DocDesk

DocDesk searches five fictional manual sections and shows the exact source sentence chosen by the model. The sign-in page and returned passages are deliberately simple. The API rejects signed-out requests. No school or customer data is included.

## Versions

- Local Mac preview: Ollama, `mxbai-embed-large`, Llama 3.2, and an isolated PostgreSQL/pgvector container.
- Vercel: FastAPI, hosted PostgreSQL with pgvector enabled, and Vercel AI Gateway. The hosted embedding model is separate; index the corpus again. Vercel cannot access the Mac's database or Ollama server.

## Cloud setup

Use a **fresh** PostgreSQL database. Set `DOCDESK_DATABASE_URL` to its TLS connection URL, `AI_GATEWAY_API_KEY` to a server-side key, and the three owner sign-in variables below. Never commit these values. Only enable an approved free tier or budget.

- `DOCDESK_OWNER`: owner username.
- `DOCDESK_PASSWORD_HASH`: output of `python setup_owner.py` (the program never outputs the plaintext password).
- `DOCDESK_SESSION_KEY`: output of `python setup_owner.py` (store it securely).

From an environment with those server variables, install dependencies and run `DOCDESK_HOSTED=1 python -m docdesk.rag` once to seed the corpus and sign-in rate-limit table. Deploy this FastAPI project and check signed-out API denial, sign-in, one grounded answer with a citation, one refusal, and sign-out before sharing. A similarity threshold is only a conservative heuristic; it doesn't prove the selected sentence answers the question. Never treat the demo as production-ready without broader evaluation.
