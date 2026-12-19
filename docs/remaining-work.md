# Remaining Work (Post-Phase 4)

1. **PostgreSQL 17 Live Integration Run:** Run `pytest` with `TEST_DATABASE_URL` set to PostgreSQL 17 and `docker compose -f infra/docker-compose.yml up --build` on a host with Docker daemon running.
2. **Production IdP (OIDC/MFA):** Replace development-only `X-Dev-User-Id` header before any production deployment.
3. **Sovereign 8B LLM & BGE-M3 Integration:** Connect quantized sovereign model weights behind `ContextualProposal` once MeghRaj / 24 GB GPU enclave is provisioned.
4. **Authorized Messaging Sandbox:** Configure authorized WhatsApp Cloud API & Telegram Bot API test credentials.
5. **Browser Visual Audit:** Run Chrome DevTools inspection at `1440px`, `1280px`, `768px`, and `390px` with remote debugging enabled.
