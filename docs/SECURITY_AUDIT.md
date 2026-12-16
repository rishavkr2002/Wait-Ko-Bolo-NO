# WKBN Security & Production Readiness Audit (Baseline Commit `d05d133`)

> Scope: Wait Ko Bolo NO (WKBN) Django + DRF backend (`backend/`) and React 19 + Vite frontend (`frontend/`).
> Note: This audit documents findings identified at commit `d05d133` prior to Step 9 hardening. It is an engineering risk assessment and does not constitute formal security certification.

---

## Risk Matrix Summary

| Severity | Count | Area |
| --- | --- | --- |
| Critical | 0 | — |
| High | 4 | Production secret fallback & missing TLS/cookie hardening, unauthenticated token identifier/BOLA exposure, unsafe SVG/unvalidated file upload handling, unthrottled auth endpoints |
| Medium | 6 | Broad preference/retry rate limits, N+1 queries on list endpoints & display board, missing DB indexes, unbounded token/list responses, missing structured logging & exception sanitization, `STATIC_ROOT` / media serving hardening |
| Low | 4 | LocalStorage token storage trade-offs, SPA client routing fallback docs, SQLite write-concurrency note for production, minor WCAG focus/keyboard polish |

---

## Detailed Findings

### High Risk

1. **Production `SECRET_KEY` Fallback & Missing HTTPS/Cookie Security Settings (`backend/config/settings.py`)**
   - `SECRET_KEY` defaults to `'dev-only-insecure-fallback-key-change-in-env'` even when `DJANGO_DEBUG=False`.
   - `python manage.py check --deploy` reports 5 security warnings (`security.W004` HSTS, `security.W008` `SECURE_SSL_REDIRECT`, `security.W012` `SESSION_COOKIE_SECURE`, `security.W016` `CSRF_COOKIE_SECURE`, `security.W018` `DEBUG=True`).
   - Missing `SECURE_CONTENT_TYPE_NOSNIFF`, `SECURE_REFERRER_POLICY`, `X_FRAME_OPTIONS = 'DENY'`, proxy SSL headers (`SECURE_PROXY_SSL_HEADER`, `USE_X_FORWARDED_HOST`), and `STATIC_ROOT`.

2. **Permissive Token Tracking Lookup / Sequential ID & UUID Exposure (`GET /api/tokens/<identifier>/` in `backend/core/views.py`)**
   - `TokenTrackingView` currently uses `permission_classes = [AllowAny]` and permits numeric primary-key lookup (`identifier.isdigit(): base_qs.filter(pk=int(identifier))`).
   - Serializes via `QueueTokenSerializer`, returning `tracking_token` (secret UUIDv4), `id`, `queue`, and `served_by_counter`. Any unauthenticated caller enumerating `/api/tokens/1/` or guessing `GCC-001` could obtain `tracking_token` and use `/api/public/tokens/<tracking_token>/preferences/` to alter another customer's notification preferences, or an authenticated User B could inspect Org A tokens.

3. **File Upload XSS & Spoofing Risks (`backend/core/serializers.py`, `backend/core/models.py`)**
   - `OrganizationSerializer.validate_logo_file` permits `.svg` uploads and checks only extension and `value.size` without parsing SVG content or inspecting binary magic bytes for raster files (PNG/JPEG/GIF/WEBP).
   - Malicious `.svg` payloads (`<script>`, `onload=`, `<!DOCTYPE>`, `<foreignObject>`, `javascript:`) or spoofed `.html`/script files renamed to `.png` would be stored under `media/organization_logos/` using unsanitized client filenames.
   - `Organization.logo` (`URLField`) does not explicitly restrict schemes to `http`/`https`.

4. **Unthrottled Authentication & Preference Mutation Endpoints (`backend/core/auth_views.py`, `notification_views.py`)**
   - `RegisterView` and `LoginView` have no DRF rate throttling (`AnonRateThrottle`), leaving credential stuffing, password brute-force, and account registration spam unmitigated.
   - `PublicTokenPreferencesView` shares `public_track` (`240/minute`) for both reads and `PATCH` mutations, and `RetryNotificationEventView` lacks user-scoped throttling.

---

### Medium Risk

5. **N+1 Query Patterns Across Core List & Display APIs (`serializers.py`, `views.py`)**
   - `OrganizationSerializer` executes per-object queries (`access_role`, `assigned_counter_ids`, `queue_count`, `waiting_count`, `counter_count`) for each organization in `/api/auth/me/` and `/api/organizations/`.
   - `QueueSerializer` executes 6+ per-queue queries (`waiting_count`, `serving_count`, `skipped_count`, `completed_count`, `active_counters_count`, `currently_serving`).
   - `ServiceCounterSerializer` executes 3 per-counter queries (`queue_count`, `active_tokens_count`, `assigned_staff_count`).
   - `PublicDisplayBoardView` executes per-queue `.tokens.filter(...).count()` / `.first()` queries inside a loop.

6. **Missing Composite Database Indexes (`backend/core/models.py`)**
   - `QueueToken`, `TokenHistory`, `NotificationEvent`, and `InAppNotification` lack composite indexes matching high-frequency filters (`(queue, status, token_number)`, `(queue, joined_at)`, `(organization, delivery_status, created_at)`, `(delivery_status, next_retry_at)`, `(recipient, organization, is_read, created_at)`).

7. **Unbounded Query Sets & Missing Optional Pagination (`views.py`, `notification_views.py`)**
   - `QueueDetailView` returns all `SKIPPED` tokens unbounded; list views lack optional pagination support for growing multi-organization datasets.

8. **Logging & Sanitized Error Handling Gaps (`settings.py`, `views.py`)**
   - No structured Django `LOGGING` configuration or centralized DRF exception handler ensuring unhandled errors return clean, consistent non-leaking JSON errors in production.

9. **Environment-Driven Production Database & Proxy Config Missing (`settings.py`)**
   - `DATABASES` is hardcoded to SQLite (`BASE_DIR / 'db.sqlite3'`) without environment-driven PostgreSQL support (`DB_ENGINE`, `DB_HOST`, etc.) and proxy `NUM_PROXIES` awareness for throttles.

10. **Backup & Disaster Recovery Automation Missing**
    - No atomic SQLite hot-backup/media archival script or documented PostgreSQL backup/restore runbook exists.

---

### Low Risk

11. **Token Persistence in `localStorage` (`frontend/src/api/client.js`)**: Acceptable for SPA DRF token auth provided strict XSS prevention (no `dangerouslySetInnerHTML`, SVG upload sanitization, `X-Content-Type-Options: nosniff`); documented cleanly for future HttpOnly cookie migration if needed.
12. **SQLite Concurrency Limitations**: Mitigated for development/small workloads via `transaction.atomic()` + `select_for_update()`, while PostgreSQL is recommended for multi-worker production workloads.
13. **Dependency Hygiene**: `npm audit --json` reports 0 vulnerabilities across 98 JS packages; Python `requirements.txt` uses current minimal packages (`Django==6.1.4`, `djangorestframework==3.18.3`).
14. **Minor Accessibility & Responsive Polish**: Keyboard focus indicators, ARIA labels on icon/filter controls, and consistent form error announcements across desktop (`1280x800`) and mobile (`390x844`).
