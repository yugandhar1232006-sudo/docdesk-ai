# DocDesk

DocDesk searches five fictional manual sections and shows the exact source sentence chosen by the model. The sign-in page and returned passages are deliberately simple. The API rejects signed-out requests. No school or customer data is included.

## Versions

- Local Mac preview: Ollama, `mxbai-embed-large`, Llama 3.2, and an isolated PostgreSQL/pgvector container.
- Vercel: FastAPI, hosted PostgreSQL with pgvector enabled, and Vercel AI Gateway. The hosted embedding model is separate; index the corpus again. Vercel cannot access the Mac's database or Ollama server.

## Cloud setup

Use a dedicated PostgreSQL database. The Vercel Supabase integration supplies the PostgreSQL URL and publishable Auth key; explicit `DOCDESK_DATABASE_URL`, `DOCDESK_SUPABASE_URL` and `DOCDESK_SUPABASE_KEY` take precedence. Never commit these values or any OAuth secrets. The hosted demo uses Vercel AI Gateway OIDC by default and supports a server-side `AI_GATEWAY_API_KEY` override.

For private profile sign-in history, apply `sql/profile_sign_ins.sql` once in the dedicated DocDesk Supabase project. The server's database role must be able to read and insert records in this table; do not grant table access to browser roles.

From a securely configured project environment, run `DOCDESK_HOSTED=1 python -m docdesk.rag` once to seed the fictional manual and usage limits in the dedicated `docdesk` schema. The app remains signed-out by default until authentication is configured. Verify hosted sign-in, one citation, no-answer handling, and sign-out before sharing the URL.

## Account activation (Supabase Auth)

The Mac can still use its local owner login. Vercel fails closed until managed accounts are configured. Do not use a Supabase service-role key here.

1. Create or select a dedicated Supabase project with email/password enabled and **Confirm email** on. Add `DOCDESK_SUPABASE_URL`, `DOCDESK_SUPABASE_KEY` (publishable/anon key) and `DOCDESK_ORIGIN` (the exact Vercel HTTPS URL) to Vercel. Use a separate Auth project from real college data.
2. Change the **Confirm signup** and **Reset password** email templates to display `{{ .Token }}` (the one-time code) instead of a link. The user types the code into DocDesk. Configure a verified SMTP sender before opening account creation beyond the project's restricted default recipients. Preserve Supabase Auth rate limits.
3. Enable the Google provider and configure Google's OAuth client ID and secret **in Supabase**, not in GitHub. In Google Cloud, authorize the Supabase callback `https://<project-ref>.supabase.co/auth/v1/callback`. In Supabase redirect allowlist, allow the exact `https://<docdesk-host>/auth/google/callback`. Add your Gmail account as a Google test user if the consent app is in testing.
4. Verify all three flows with a test account before sending the public URL. The browser receives only HTTP-only, short-lived access cookies; expired sessions require sign-in again. Hosted model calls are limited to 10 per account and 50 total per UTC day, in addition to the model provider's spend controls.

Official references: [Supabase password auth](https://supabase.com/docs/guides/auth/passwords), [email templates](https://supabase.com/docs/guides/auth/auth-email-templates), [Google provider](https://supabase.com/docs/guides/auth/social-login/auth-google).

## Optional Gemini free-tier preview

For an unbilled Gemini Developer API project, set `DOCDESK_MODEL_PROVIDER=gemini`
and the server-only `GEMINI_API_KEY`. Re-index the manual using the normal hosted
seed step. Gemini uses a separate vector table so providers' embeddings cannot
be mixed. Only the three built-in sample questions and the bundled fictional
manual may be sent to Gemini; free-form questions remain available on the Mac.
Never enable billing or add personal information to this synthetic demo.

## Hosted custom questions

After Google sign-in, ask about the fictional manual in your own words. Only the three exact samples run pgvector retrieval and Gemini. Other questions use a local, conservative handbook lookup on the app server: it returns a verbatim cited answer for covered intents and abstains on unknown or ambiguous questions. Custom wording is not sent to a model provider. The separate Mac/Ollama path still supports open-ended local RAG.

## Your-document workspace

After Google sign-in, select up to five PDFs with selectable text, TXT, or Markdown files (10 MB each; 100 pages per PDF). The browser builds a keyword index and returns matching verbatim excerpts with a filename and page or line citation. It abstains without enough evidence. This default workspace is not generative and does not upload documents or questions. Data is cleared on navigation or refresh. The optional sample handbook is still available separately.

For local PDF support, run `sh scripts/build-browser-assets.sh` from the repository before starting FastAPI. The script installs pinned PDF.js assets and includes their license.
