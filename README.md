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

## Account activation (Supabase Auth)

The Mac can still use its local owner login. Vercel fails closed until managed accounts are configured. Do not use a Supabase service-role key here.

1. Create or select a dedicated Supabase project with email/password enabled and **Confirm email** on. Add `DOCDESK_SUPABASE_URL`, `DOCDESK_SUPABASE_KEY` (publishable/anon key) and `DOCDESK_ORIGIN` (the exact Vercel HTTPS URL) to Vercel. Use a separate Auth project from real college data.
2. Change the **Confirm signup** and **Reset password** email templates to display `{{ .Token }}` (the one-time code) instead of a link. The user types the code into DocDesk. Configure a verified SMTP sender before opening account creation beyond the project's restricted default recipients. Preserve Supabase Auth rate limits.
3. Enable the Google provider and configure Google's OAuth client ID and secret **in Supabase**, not in GitHub. In Google Cloud, authorize the Supabase callback `https://<project-ref>.supabase.co/auth/v1/callback`. In Supabase redirect allowlist, allow the exact `https://<docdesk-host>/auth/google/callback`. Add your Gmail account as a Google test user if the consent app is in testing.
4. Verify all three flows with a test account before sending the public URL. The browser receives only HTTP-only, short-lived access cookies; expired sessions require sign-in again. Hosted questions are limited to 10 per account and 50 total per UTC day, in addition to the model provider's spend controls.

Official references: [Supabase password auth](https://supabase.com/docs/guides/auth/passwords), [email templates](https://supabase.com/docs/guides/auth/auth-email-templates), [Google provider](https://supabase.com/docs/guides/auth/social-login/auth-google).
