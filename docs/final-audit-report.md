# Healthcare Backend — Final Security & Engineering Audit Report

## 1. Executive Summary

A full security, database, API contract, error-handling, containerization, CI, and documentation audit was performed on the Healthcare Backend repository (`main` branch, base commit `969b37b`). All identified security, data-integrity, and operational findings were resolved without altering the existing modular monolithic architecture, and all verification checks—including PostgreSQL-backed `pytest` (63 tests, 99% coverage), Ruff lint/formatting, `manage.py check --deploy`, OpenAPI validation, Docker Compose runtime checks, `pip-audit`, and Newman Postman execution—passed.

## 2. Original Implementation Status

At audit start (`969b37b`), the repository already implemented:
- Custom email-based `User` model (`AbstractUser`, `UserManager`) and Simple JWT endpoints (`/api/auth/register/`, `/api/auth/login/`, `/api/auth/token/refresh/`).
- Domain apps `patients`, `doctors`, and `mappings` with CRUD/mapping endpoints, `IsOwner` / `IsCreatorOrAdminOrReadOnly` / `IsMappingPatientOwner` permissions, pagination, filtering, and initial migrations (`0001_initial.py` across all 4 apps).
- Shared `common` utilities (`permissions.py`, `exceptions.py`, `pagination.py`, `validators.py`), Swagger/ReDoc OpenAPI endpoints, Postman collection, Dockerfile, `compose.yaml`, GitHub Actions CI, and `README.md`.
- Baseline test suite: 53 tests passing against PostgreSQL (`98%` baseline coverage, with 66 PyJWT `InsecureKeyLengthWarning` warnings when using the local 30-byte `.env` secret).

## 3. Identified Issues with Severity Levels

| ID | Severity | Component | Finding | Status |
|---|---|---|---|---|
| SEC-01 | High | `apps/mappings/serializers.py` | `PatientDoctorMappingSerializer.patient` queried `Patient.objects.all()`, returning `403` for another user's patient ID vs `400` for nonexistent IDs—creating an existence-disclosure oracle (IDOR probing). | Fixed |
| SEC-02 | High | `compose.yaml`, `config/settings.py` | `compose.yaml` contained hardcoded fallback secrets (`local-docker-dev-secret-key...`, `healthcare_password`) alongside `DEBUG=False`, and `settings.py` did not block weak/placeholder secrets or wildcard `ALLOWED_HOSTS` on production startup. | Fixed |
| SEC-03 | High | `apps/accounts/serializers.py` | Both `UserRegistrationSerializer.password` and `CustomTokenObtainPairSerializer` (via SimpleJWT `PasswordField`) used DRF's default `trim_whitespace=True`, silently stripping leading/trailing password spaces. | Fixed |
| SEC-04 | Medium | `config/settings.py` | `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` was enabled unconditionally when `not DEBUG`, allowing `X-Forwarded-Proto` spoofing if deployed without a stripping reverse proxy. | Fixed |
| ERR-01 | Medium | `common/exceptions.py` | All `IntegrityError` exceptions were returned as `400` `"Database constraint violation or duplicate resource"`, regardless of PostgreSQL SQLSTATE (`23505` vs `23503` vs internal `42P01`). | Fixed |
| DB-01 | Low | `apps/doctors/models.py` | `Doctor.specialization` declared both `db_index=True` and `models.Index(fields=["specialization"], name="doctor_specialization_idx")`, creating duplicate B-tree indexes. | Fixed |
| CODE-01 | Low | `apps/patients/models.py`, `apps/patients/serializers.py`, `apps/accounts/serializers.py`, `apps/doctors/serializers.py` | `validate_date_of_birth` was duplicated in `patients/models.py` and `patients/serializers.py`; redundant blank-string checks existed after DRF `CharField` trimming. | Fixed |
| DOC-01 | Low | `postman/healthcare_backend.postman_collection.json`, `.github/workflows/ci.yml`, `apps/accounts/views.py`, `config/urls.py` | Postman lacked negative test cases, `pm.test` status assertions, sequential cleanup order, and had a top-level `const data` collision in Newman; CI lacked `permissions: contents: read`, `--cov`, and `pip-audit`; OpenAPI lacked explicit login/refresh/health response schemas. | Fixed |

## 4. Security Vulnerabilities and Their Fixes

1. **Patient Existence Disclosure in Mapping Creation (`SEC-01`)**:
   - **Fix**: Added `OwnedPatientPrimaryKeyRelatedField` in [apps/mappings/serializers.py](file:///home/karan/project/healthcare-bakcend/apps/mappings/serializers.py) so `get_queryset()` filters `Patient.objects.filter(created_by=request.user)` (returning `Patient.objects.none()` if unauthenticated). Unowned and nonexistent patient IDs now return identical `400 Bad Request` responses (`Invalid pk "..." - object does not exist.`).
2. **Production Credentials & Proxy Header Hardening (`SEC-02`, `SEC-04`)**:
   - **Fix**: Removed hardcoded fallback `SECRET_KEY` and `DB_PASSWORD` defaults from [compose.yaml](file:///home/karan/project/healthcare-bakcend/compose.yaml) using `${VAR:?...}` enforcement. Added explicit production startup validation in [config/settings.py](file:///home/karan/project/healthcare-bakcend/config/settings.py) blocking `DEBUG=False` startup with short/placeholder `SECRET_KEY`, placeholder `DB_PASSWORD`, or `"*"` in `ALLOWED_HOSTS`. Gated `SECURE_PROXY_SSL_HEADER` behind `TRUST_PROXY_SSL_HEADER` (`False` by default) and added `HttpOnly` / `SameSite="Lax"` cookie settings.
3. **Password Whitespace Preservation (`SEC-03`)**:
   - **Fix**: Set `trim_whitespace=False` on `UserRegistrationSerializer.password` and `self.fields["password"].trim_whitespace = False` in `CustomTokenObtainPairSerializer.__init__` ([apps/accounts/serializers.py](file:///home/karan/project/healthcare-bakcend/apps/accounts/serializers.py)). Also stripped `email` prior to `normalize_email` in [apps/accounts/managers.py](file:///home/karan/project/healthcare-bakcend/apps/accounts/managers.py).
4. **PostgreSQL SQLSTATE-Aware Error Classification (`ERR-01`)**:
   - **Fix**: Updated `custom_exception_handler` in [common/exceptions.py](file:///home/karan/project/healthcare-bakcend/common/exceptions.py) to inspect `exc.__cause__.sqlstate` (`23505`, `23503`, `23502`, `23514`) and map only client data-integrity violations to `400`, returning `500` without raw SQL details for unexpected internal `IntegrityError`s.

## 5. Architectural Decisions

- **Refresh Token Rotation & Blacklisting Evaluation**:
  - Keeping `ROTATE_REFRESH_TOKENS = False` (stateless 15-minute access token, 7-day refresh token) avoids breaking backward compatibility for multi-use refresh workflows and avoids adding `rest_framework_simplejwt.token_blacklist` database tables/migrations outside the assignment scope. Production deployments needing immediate token revocation should enable `token_blacklist`, `ROTATE_REFRESH_TOKENS=True`, `BLACKLIST_AFTER_ROTATION=True`, and a logout endpoint.
- **Doctor Deletion Policy (`CASCADE` vs `PROTECT` / `RESTRICT` / Soft Delete)**:
  - Retained `on_delete=models.CASCADE` on `PatientDoctorMapping.doctor` (with `on_delete=models.SET_NULL` on `Doctor.created_by`). `PROTECT` or `RESTRICT` would break `DELETE /api/doctors/{id}/` whenever another user's patient is mapped to that doctor; soft deletion adds schema/uniqueness complexity not required by the assignment. `CASCADE` cleanly removes mapping join rows while preserving all `Patient` records across users.
- **Database Index Deduplication (`DB-01`)**:
  - Removed redundant `db_index=True` on `Doctor.specialization` while retaining `doctor_specialization_idx` via additive migration `0002_remove_duplicate_specialization_index.py`.

## 6. Modified and Created Files

- **Modified**:
  - [config/settings.py](file:///home/karan/project/healthcare-bakcend/config/settings.py), [config/urls.py](file:///home/karan/project/healthcare-bakcend/config/urls.py)
  - [common/exceptions.py](file:///home/karan/project/healthcare-bakcend/common/exceptions.py), [common/validators.py](file:///home/karan/project/healthcare-bakcend/common/validators.py)
  - [apps/accounts/managers.py](file:///home/karan/project/healthcare-bakcend/apps/accounts/managers.py), [apps/accounts/serializers.py](file:///home/karan/project/healthcare-bakcend/apps/accounts/serializers.py), [apps/accounts/views.py](file:///home/karan/project/healthcare-bakcend/apps/accounts/views.py), [apps/accounts/tests.py](file:///home/karan/project/healthcare-bakcend/apps/accounts/tests.py)
  - [apps/patients/models.py](file:///home/karan/project/healthcare-bakcend/apps/patients/models.py), [apps/patients/serializers.py](file:///home/karan/project/healthcare-bakcend/apps/patients/serializers.py), [apps/patients/tests.py](file:///home/karan/project/healthcare-bakcend/apps/patients/tests.py)
  - [apps/doctors/models.py](file:///home/karan/project/healthcare-bakcend/apps/doctors/models.py), [apps/doctors/serializers.py](file:///home/karan/project/healthcare-bakcend/apps/doctors/serializers.py), [apps/doctors/tests.py](file:///home/karan/project/healthcare-bakcend/apps/doctors/tests.py)
  - [apps/mappings/serializers.py](file:///home/karan/project/healthcare-bakcend/apps/mappings/serializers.py), [apps/mappings/views.py](file:///home/karan/project/healthcare-bakcend/apps/mappings/views.py), [apps/mappings/tests.py](file:///home/karan/project/healthcare-bakcend/apps/mappings/tests.py)
  - [compose.yaml](file:///home/karan/project/healthcare-bakcend/compose.yaml), [.env.example](file:///home/karan/project/healthcare-bakcend/.env.example), [.gitignore](file:///home/karan/project/healthcare-bakcend/.gitignore), [requirements.txt](file:///home/karan/project/healthcare-bakcend/requirements.txt), [pyproject.toml](file:///home/karan/project/healthcare-bakcend/pyproject.toml)
  - [.github/workflows/ci.yml](file:///home/karan/project/healthcare-bakcend/.github/workflows/ci.yml), [postman/healthcare_backend.postman_collection.json](file:///home/karan/project/healthcare-bakcend/postman/healthcare_backend.postman_collection.json)
  - [docs/architecture.md](file:///home/karan/project/healthcare-bakcend/docs/architecture.md), [README.md](file:///home/karan/project/healthcare-bakcend/README.md)
- **Created**:
  - [apps/doctors/migrations/0002_remove_duplicate_specialization_index.py](file:///home/karan/project/healthcare-bakcend/apps/doctors/migrations/0002_remove_duplicate_specialization_index.py)
  - [docs/final-audit-report.md](file:///home/karan/project/healthcare-bakcend/docs/final-audit-report.md)
  - [docs/interview-preparation.md](file:///home/karan/project/healthcare-bakcend/docs/interview-preparation.md)

## 7. Database Migration Status

- All migrations (`accounts.0001_initial`, `patients.0001_initial`, `doctors.0001_initial`, `doctors.0002_remove_duplicate_specialization_index`, `mappings.0001_initial`, plus Django built-in apps) applied cleanly on PostgreSQL 16.
- `python manage.py makemigrations --check --dry-run` verified `No changes detected`.

## 8. API Verification Results

- **OpenAPI Schema (`manage.py spectacular --validate`)**: Validated cleanly with 0 warnings and 0 errors; `/api/schema/`, `/api/docs/`, and `/api/redoc/` all return `200 OK`.
- **Postman / Newman End-to-End Execution**: Executed against the live Dockerized Gunicorn + PostgreSQL stack (`http://localhost:8000`): **31 requests executed, 0 failed; 31 test-scripts, 0 failed; 38 assertions, 0 failed** (covering auth, patient CRUD, doctor CRUD + filtering, mapping CRUD + duplicate checks, negative `400`/`401`/`404` scenarios, and cleanup).

## 9. Automated Test Results

- **PostgreSQL Host Suite (`DB_PORT=5433 pytest -v`)**: **63 passed, 0 warnings**.
- **In-Container Suite (`docker compose exec -T web pytest -v`)**: **63 passed, 0 warnings** against `db:5432`.
- New regression tests cover whitespace password preservation, disabled user token rejection, expired access tokens, search/pagination isolation, doctor multi-user cascade deletion, concurrent mapping `IntegrityError` rollback, nonexistent vs inaccessible patient error parity, DB unavailable `/api/health/` (`503`), SQLSTATE integrity classification, and bounded query counts (`3` queries).

## 10. Code Coverage Results

- Measured via `pytest --cov=apps --cov=common --cov-report=term-missing` (configured in `pyproject.toml` omitting `*/migrations/*`, `*/__init__.py`, and `*/tests.py`):
  - **Total Coverage**: **99%** (`526` statements, `7` missed).
  - `apps/accounts`, `apps/patients`, `apps/doctors` (except `__str__` line 39), `apps/mappings` (except defense-in-depth `PermissionDenied` fallback line 69), `common/pagination.py`, `common/permissions.py`, and `common/validators.py`: `96%–100%`.
  - `common/exceptions.py`: `92%` (remaining uncovered lines are `DEBUG=True` fallback return paths).

## 11. Docker Verification Results

- `docker compose config --quiet`: passed.
- `docker compose build`: built `python:3.12-slim` image running as non-root `appuser` with Gunicorn 27.0.1 (`--no-control-socket`) and collected static files.
- `docker compose up -d`: both `db` (`postgres:16-alpine`) and `web` reached `(healthy)` status cleanly; `curl -f http://localhost:8000/api/health/` returned `{"status":"ok","database":"ok"}`.
- `docker compose logs web`: showed clean migration application, 3 Gunicorn workers booted without errors, and `GET /api/health/` `200` checks.
- Existing `postgres_data` database volume was preserved (not deleted).

## 12. Dependency Audit Results

- Executed `.venv/bin/pip-audit -r requirements.txt`: **`No known vulnerabilities found`**.
- `pip check` verified dependency compatibility across Django 6.1.4, DRF 3.18.3, SimpleJWT 5.5.1, `psycopg` 3.3.9, and `drf-spectacular` 0.30.0.

## 13. Remaining Limitations

- Access tokens are stateless for their 15-minute lifetime (no `token_blacklist` revocation table enabled by default).
- DRF's default `LocMemCache` throttling enforces rate limits per Gunicorn worker process rather than globally across workers (distributed rate limiting would require a shared backend such as Redis).
- Registration activates accounts immediately (`is_active=True`) without email verification or password reset workflows.
- GitHub-hosted Actions runners were not invoked directly from this local environment, though every CI step (`ruff`, `pip check`, `pip-audit`, `check`, `makemigrations --check`, `spectacular --validate`, `migrate`, `pytest --cov`) ran and passed locally.

## 14. Submission Readiness Assessment

The repository is **ready for technical assignment submission**: all mandatory endpoints, PostgreSQL constraints, security protections, regression tests (63/63 passing, 99% coverage), OpenAPI/Postman/Newman artifacts, Docker setup, CI workflow, and engineering documentation are verified and clean.
