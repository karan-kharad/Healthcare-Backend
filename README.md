# Healthcare Backend API

[![CI](https://github.com/karan-kharad/Healthcare-Backend/actions/workflows/ci.yml/badge.svg)](https://github.com/karan-kharad/Healthcare-Backend/actions/workflows/ci.yml)

A modular, security-hardened healthcare backend built with Django, Django REST Framework, Simple JWT, and PostgreSQL. It supports email-based user registration and JWT authentication, user-isolated patient record management, shared doctor directory management with creator/admin write controls, and many-to-many patient-doctor assignments.

> **Disclaimer:** This is an educational healthcare backend assignment. It is not certified for HIPAA, GDPR, or any healthcare privacy regulation and must not be used to store or process real medical records without dedicated compliance, infrastructure, auditing, and security assessments.

---

## Features

- **Custom Email Authentication (`apps.accounts`)**: Custom `AbstractUser` using email as `USERNAME_FIELD`, normalized lowercase emails, PBKDF2 password hashing, Django password validators, `trim_whitespace=False` password preservation across registration and login, and JWT access/refresh tokens (15-minute access, 7-day refresh).
- **User-Isolated Patient Management (`apps.patients`)**: Full CRUD with queryset-level isolation (`created_by=request.user`), object-level `IsOwner` permissions, read-only ownership enforcement against spoofing, search/pagination isolation, and validation for dates of birth, phone numbers, and gender choices.
- **Doctor Directory Management (`apps.doctors`)**: Full CRUD where any authenticated user can list/search/filter doctors (`?specialization=`, `?search=`, `?ordering=`) and create records, while updates/deletes are restricted to the creator or an administrator (`is_staff` / `is_superuser`).
- **Patient-Doctor Mapping (`apps.mappings`)**: Many-to-many relationship enforced by `UniqueConstraint(fields=["patient", "doctor"])`, atomic transactions, `OwnedPatientPrimaryKeyRelatedField` preventing patient ID existence probing (`400` on nonexistent or inaccessible patient IDs), cascade deletion, method-specific `/api/mappings/{id}/` handling (`GET` by `patient_id`, `DELETE` by `mapping_id`), and `GET /api/mappings/patient/{patient_id}/`.
- **SQLSTATE-Aware Error Handling & Throttling (`common`)**: Standardized JSON error responses for `400`, `401`, `403`, `404`, `405`, `429`, and `500`, classifying PostgreSQL `23xxx` integrity errors cleanly without leaking internal SQL, credentials, or stack traces.
- **OpenAPI & Postman**: Interactive Swagger UI (`/api/docs/`), ReDoc (`/api/redoc/`), OpenAPI 3 schema (`/api/schema/`), and an end-to-end Postman collection with positive/negative test cases and Newman assertions in `postman/`.
- **Docker & CI**: Non-root production Gunicorn WSGI container, PostgreSQL 16 health checks, persistent storage, and GitHub Actions CI running Ruff lint/formatting, `pip-audit`, Django system/migration checks, OpenAPI validation, and PostgreSQL `pytest` with coverage.

---

## Technology Stack

- **Language & Framework**: Python 3.12, Django 6.1.4, Django REST Framework 3.18.3
- **Authentication**: `djangorestframework-simplejwt` 5.5.1
- **Database**: PostgreSQL 16 (`psycopg` 3.3.9)
- **Configuration**: `django-environ` 0.14.0
- **API Documentation**: `drf-spectacular` 0.30.0 (OpenAPI 3.0 / Swagger UI / ReDoc)
- **Production WSGI & Static**: `gunicorn` 27.0.1, `whitenoise` 6.12.0
- **Testing & Quality**: `pytest` 9.2.0, `pytest-django` 4.14.0, `pytest-cov` 7.1.0, `ruff` 0.17.5, `pip-audit`
- **Containers & CI**: Docker, Docker Compose, GitHub Actions

---

## Architecture Diagram

```mermaid
flowchart TD
    Client["REST Client / Swagger UI / Postman"] --> NginxOrDirect["HTTP Request"]
    NginxOrDirect --> Gunicorn["Gunicorn WSGI Server"]
    Gunicorn --> Middleware["Security, WhiteNoise & Django Middleware"]
    Middleware --> Router["config.urls"]

    Router --> Accounts["apps.accounts (Auth & JWT)"]
    Router --> Patients["apps.patients (Patient CRUD)"]
    Router --> Doctors["apps.doctors (Doctor Directory)"]
    Router --> Mappings["apps.mappings (Patient-Doctor Links)"]
    Router --> Docs["drf-spectacular (/api/schema, /api/docs, /api/redoc)"]

    Accounts --> Common["common (Permissions, Exceptions, Pagination, Validators)"]
    Patients --> Common
    Doctors --> Common
    Mappings --> Common

    Accounts --> Postgres[("PostgreSQL 16")]
    Patients --> Postgres
    Doctors --> Postgres
    Mappings --> Postgres
```

Additional authorization matrix details are available in [docs/architecture.md](docs/architecture.md). Audits and technical Q&A are in [docs/final-audit-report.md](docs/final-audit-report.md) and [docs/interview-preparation.md](docs/interview-preparation.md).

---

## Entity Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ PATIENT : "creates / owns"
    USER ||--o{ DOCTOR : "creates"
    PATIENT ||--o{ PATIENT_DOCTOR_MAPPING : "assigned to"
    DOCTOR ||--o{ PATIENT_DOCTOR_MAPPING : "assigned to"

    USER {
        bigint id PK
        string name
        string email UK
        string password
        boolean is_active
        boolean is_staff
        boolean is_superuser
        datetime created_at
        datetime updated_at
    }

    PATIENT {
        bigint id PK
        bigint created_by_id FK
        string name
        date date_of_birth
        string gender
        string phone
        text address
        text medical_history
        datetime created_at
        datetime updated_at
    }

    DOCTOR {
        bigint id PK
        bigint created_by_id FK
        string name
        string email UK
        string phone
        string specialization
        int experience_years
        string hospital
        datetime created_at
        datetime updated_at
    }

    PATIENT_DOCTOR_MAPPING {
        bigint id PK
        bigint patient_id FK
        bigint doctor_id FK
        datetime assigned_at
    }
```

---

## Repository Structure

```text
healthcare-backend/
├── config/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── apps/
│   ├── accounts/
│   │   ├── migrations/
│   │   │   └── 0001_initial.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── managers.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   ├── patients/
│   │   ├── migrations/
│   │   │   └── 0001_initial.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   ├── doctors/
│   │   ├── migrations/
│   │   │   ├── 0001_initial.py
│   │   │   └── 0002_remove_duplicate_specialization_index.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   └── mappings/
│       ├── migrations/
│       │   └── 0001_initial.py
│       ├── admin.py
│       ├── apps.py
│       ├── models.py
│       ├── serializers.py
│       ├── tests.py
│       ├── urls.py
│       └── views.py
├── common/
│   ├── __init__.py
│   ├── exceptions.py
│   ├── pagination.py
│   ├── permissions.py
│   └── validators.py
├── docs/
│   ├── architecture.md
│   ├── final-audit-report.md
│   └── interview-preparation.md
├── postman/
│   ├── healthcare_backend.postman_collection.json
│   └── healthcare_backend.postman_environment.json
├── .github/
│   └── workflows/
│       └── ci.yml
├── .dockerignore
├── .env.example
├── .gitignore
├── compose.yaml
├── conftest.py
├── Dockerfile
├── manage.py
├── pyproject.toml
├── README.md
└── requirements.txt
```

---

## Local Installation & PostgreSQL Configuration

### 1. Create and Activate Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Environment Variables

Copy `.env.example` to `.env` and populate strong, non-placeholder values:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

| Variable | Description | Example / Default |
|---|---|---|
| `SECRET_KEY` | Django cryptographic key (>= 32 bytes required in production) | `<random-50+-char-string>` |
| `DEBUG` | Enable debug mode (`False` in production) | `False` |
| `ALLOWED_HOSTS` | Comma-separated hostnames (wildcard `*` blocked in production) | `localhost,127.0.0.1` |
| `TRUST_PROXY_SSL_HEADER` | Enable `X-Forwarded-Proto` header trust only behind a trusted proxy | `False` |
| `DB_NAME` | PostgreSQL database name | `healthcare_db` |
| `DB_USER` | PostgreSQL role name | `healthcare_user` |
| `DB_PASSWORD` | PostgreSQL password (placeholders rejected in production) | `<strong-password>` |
| `DB_HOST` | PostgreSQL host | `localhost` |
| `DB_PORT` | PostgreSQL port | `5432` |

> **Production Startup Guard:** When `DEBUG=False`, `config/settings.py` blocks startup (`ImproperlyConfigured`) if `SECRET_KEY` is shorter than 32 bytes or matches placeholder strings, if `DB_PASSWORD` is empty/placeholder, or if `*` appears in `ALLOWED_HOSTS`.

### 3. Provision Local PostgreSQL

```sql
CREATE USER healthcare_user WITH PASSWORD 'your_strong_password';
CREATE DATABASE healthcare_db OWNER healthcare_user;
ALTER USER healthcare_user CREATEDB; -- required for Django/pytest test database creation
```

### 4. Apply Migrations & Run

```bash
python manage.py check
python manage.py migrate --noinput
python manage.py runserver
```

For production-like WSGI serving behind TLS:

```bash
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --no-control-socket
```

---

## Docker Installation

`compose.yaml` requires `SECRET_KEY` and `DB_PASSWORD` from `.env` or environment variables (no hardcoded fallback secrets are embedded):

- `db`: `postgres:16-alpine` with persistent `postgres_data` volume, `pg_isready` health check, and loopback-only host binding `127.0.0.1:${DB_EXTERNAL_PORT:-5433}:5432` (preventing public PostgreSQL exposure while `web` communicates internally via `db:5432`).
- `web`: Non-root `appuser` Gunicorn WSGI container running `python manage.py migrate --noinput` on startup, exposing `8000:8000`, and verified via `/api/health/` health check.

### Build, Start & Verify

```bash
cp .env.example .env
# Populate SECRET_KEY, DB_PASSWORD, and set DEBUG=True for local HTTP testing (or SECURE_SSL_REDIRECT=False)
docker compose up --build -d
docker compose ps
curl -f http://localhost:8000/api/health/
```

### Run Commands Inside Container

```bash
docker compose exec web python manage.py createsuperuser
docker compose exec web pytest -v --cov=apps --cov=common --cov-report=term-missing
```

### Stop Services (Preserving Database Volume)

```bash
docker compose down
```

---

## API Documentation

### Interactive OpenAPI Docs

- **Swagger UI**: `GET /api/docs/` (supports Bearer JWT **Authorize**)
- **ReDoc**: `GET /api/redoc/`
- **OpenAPI 3 Schema**: `GET /api/schema/`
- **Health Check**: `GET /api/health/` (`200` when PostgreSQL is reachable, `503` otherwise)

### Authentication Flow

1. **Register**: `POST /api/auth/register/` with `{"name": "John Smith", "email": "john@example.com", "password": "SecurePassword@123"}`.
2. **Login**: `POST /api/auth/login/` -> returns `{"access": "...", "refresh": "..."}`.
3. **Authorize Requests**: Send header `Authorization: Bearer <access_token>`.
4. **Refresh**: `POST /api/auth/token/refresh/` with `{"refresh": "<refresh_token>"}` -> returns `{"access": "..."}`.

### Endpoints Summary

| Domain | Method | Endpoint | Access / Notes | Status Codes |
|---|---|---|---|---|
| Auth | `POST` | `/api/auth/register/` | Public, auth-throttled (`60/min`) | `201`, `400`, `429` |
| Auth | `POST` | `/api/auth/login/` | Public, auth-throttled (`60/min`) | `200`, `400`, `401`, `429` |
| Auth | `POST` | `/api/auth/token/refresh/` | Public, auth-throttled (`60/min`) | `200`, `400`, `401`, `429` |
| Patients | `POST` | `/api/patients/` | Authenticated; `created_by` auto-assigned | `201`, `400`, `401` |
| Patients | `GET` | `/api/patients/` | Authenticated; paginated (`?page=`, `?page_size=`, `?search=`, `?ordering=`), owner-only | `200`, `401` |
| Patients | `GET/PUT/PATCH/DELETE` | `/api/patients/{id}/` | Authenticated; owner-only (`404` otherwise) | `200`/`204`, `400`, `401`, `404` |
| Doctors | `POST` | `/api/doctors/` | Authenticated; `created_by` auto-assigned | `201`, `400`, `401` |
| Doctors | `GET` | `/api/doctors/` | Authenticated; paginated, `?specialization=`, `?search=`, `?ordering=` | `200`, `401` |
| Doctors | `GET` | `/api/doctors/{id}/` | Authenticated read access | `200`, `401`, `404` |
| Doctors | `PUT/PATCH/DELETE` | `/api/doctors/{id}/` | Creator or administrator (`is_staff`/`is_superuser`) only | `200`/`204`, `400`, `401`, `403`, `404` |
| Mappings | `POST` | `/api/mappings/` | Authenticated; `patient` field restricted to owned patients (`400` if nonexistent or unowned) | `201`, `400`, `401` |
| Mappings | `GET` | `/api/mappings/` | Authenticated; paginated mappings for owned patients | `200`, `401` |
| Mappings | `GET` | `/api/mappings/{patient_id}/` | Method-specific: `GET` treats `{id}` as `patient_id` (`404` if unowned/missing) | `200`, `401`, `404` |
| Mappings | `GET` | `/api/mappings/patient/{patient_id}/` | Explicit patient-doctor retrieval endpoint (`404` if unowned/missing) | `200`, `401`, `404` |
| Mappings | `DELETE` | `/api/mappings/{mapping_id}/` | Method-specific: `DELETE` treats `{id}` as `mapping_id` (`404` if unowned/missing) | `204`, `401`, `404` |

### Pagination & Error Format

Collection endpoints return `{"count": <int>, "next": <url|null>, "previous": <url|null>, "results": [...]}` (`page_size=10`, max `100`).

Errors return a consistent envelope without stack traces or internal SQL details:

```json
{
  "success": false,
  "status_code": 400,
  "error": "Validation failed.",
  "details": {
    "patient": ["Invalid pk \"999999\" - object does not exist."]
  }
}
```

---

## Postman Collection

Import both files from `postman/`:
- [healthcare_backend.postman_collection.json](postman/healthcare_backend.postman_collection.json)
- [healthcare_backend.postman_environment.json](postman/healthcare_backend.postman_environment.json)

The collection includes pre-request unique synthetic generators, automatic JWT `access_token` / `refresh_token` capture, automatic `patient_id` / `doctor_id` / `mapping_id` capture, `pm.test(...)` status assertions across all 31 requests, and dedicated **Error & Security Scenarios** (`400`, `401`, `404`).

Run via Newman against a running stack:

```bash
npx newman run postman/healthcare_backend.postman_collection.json \
  -e postman/healthcare_backend.postman_environment.json
```

---

## Testing & Verification Results

### Run Automated Tests & Checks

```bash
# Against Docker Compose PostgreSQL on host port 5433 (or local Postgres on 5432)
DB_PORT=5433 pytest -v --cov=apps --cov=common --cov-report=term-missing

ruff check .
ruff format --check .
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --file /tmp/schema.yaml
```

### Verified Results

- **Pytest against PostgreSQL 16**: **63 passed**, **0 warnings** (`apps` + `common` coverage: **99%**, 526 statements, 7 missed).
- **In-Container Pytest (`docker compose exec web pytest`)**: **63 passed**, **99% coverage**.
- **Postman / Newman End-to-End Suite**: **31/31 requests passed**, **38/38 assertions passed**.
- **Linting, Formatting & Dependencies**: `ruff check .` passed, `ruff format --check .` passed, `pip-audit -r requirements.txt` reported `No known vulnerabilities found`.

---

## Security Implementation

- **Authentication & Password Handling**: `IsAuthenticated` and `JWTAuthentication` enabled globally; `trim_whitespace=False` enforced on registration and login password fields; lowercase email normalization; PBKDF2 hashing; Django password validators; inactive users and expired tokens rejected (`401`).
- **IDOR & Existence Disclosure Prevention**: Patient and mapping querysets filter by `created_by=request.user` / `patient__created_by=request.user`, paired with `IsOwner` and `IsMappingPatientOwner` permissions. `OwnedPatientPrimaryKeyRelatedField` restricts writable `patient` IDs on `POST /api/mappings/` to owned patients so nonexistent and unowned patient IDs both return `400`.
- **Ownership & Constraint Integrity**: `created_by` is read-only and populated solely from `request.user`. `PatientDoctorMapping` enforces `UniqueConstraint(fields=["patient", "doctor"])` inside `transaction.atomic()`, and `common/exceptions.py` inspects PostgreSQL SQLSTATE (`23505`, `23503`, `23502`, `23514`) safely without leaking raw SQL errors or PHI.
- **Transport & Secrets Hardening**: Production mode (`DEBUG=False`) enforces `SECURE_SSL_REDIRECT`, secure HttpOnly SameSite cookies, HSTS, `X_FRAME_OPTIONS="DENY"`, `SECURE_CONTENT_TYPE_NOSNIFF`, opt-in `TRUST_PROXY_SSL_HEADER`, and startup secret checks.

---

## Architectural Decisions & Trade-offs

1. **Consistent `400` on `POST /api/mappings/` via `OwnedPatientPrimaryKeyRelatedField`**: Restricting the serializer field queryset prevents attackers from probing valid patient IDs (`400` vs `403` oracle) while keeping `404` on `/api/mappings/{patient_id}/` and `/api/patients/{id}/`.
2. **Doctor Deletion Policy (`CASCADE` on `PatientDoctorMapping.doctor`, `SET_NULL` on `Doctor.created_by`)**: Deleting a doctor removes join rows across mapped patients without deleting any `Patient` records and keeps `DELETE /api/doctors/{id}/` functional without forcing cross-user unassignment. A clinical production system needing historical audit trails would replace hard deletes with soft deletion (`is_active`/`archived_at`).
3. **Stateless Refresh Tokens (`ROTATE_REFRESH_TOKENS=False`)**: Preserves simple stateless JWT behavior (15-min access, 7-day refresh) without requiring a `token_blacklist` table or breaking multi-use refresh workflows; production deployments requiring immediate token revocation should enable `rest_framework_simplejwt.token_blacklist`, `ROTATE_REFRESH_TOKENS=True`, and a logout endpoint.

---

## Known Limitations

- **Stateless Token Revocation**: Access tokens remain valid for up to 15 minutes until expiry unless token blacklisting/rotation is enabled.
- **Per-Process Rate Limiting**: DRF's default `LocMemCache` throttling tracks request counts per Gunicorn worker process rather than globally across workers (a shared cache such as Redis would be needed for multi-worker global rate limiting).
- **No Email Verification or Password Reset**: Registered accounts become active immediately (`is_active=True`).
