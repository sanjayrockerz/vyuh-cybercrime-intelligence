# Remaining Work (Post-Phase 6)

1. **Browser Visual & Responsive Screenshot Audit:** Capture and inspect rendered screenshots at `1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, and `390x844` using Chrome DevTools or Playwright.
2. **PostgreSQL 17 Live Integration Run:** Run `pytest` with `TEST_DATABASE_URL` set to PostgreSQL 17 and `docker compose -f infra/docker-compose.yml up --build`.
3. **Production IdP (OIDC/MFA):** Replace development-only `X-Dev-User-Id` header before production deployment.
4. **Authorized Messaging Sandbox:** Configure authorized WhatsApp Cloud API & Telegram Bot API credentials.
