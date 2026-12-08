# Healthcare Backend API

A modular, security-focused healthcare backend built with Django, Django REST Framework, Simple JWT, and PostgreSQL. It supports email-based user registration and JWT authentication, user-isolated patient record management, shared doctor directory management with creator/admin write controls, and many-to-many patient-doctor assignments.

> **Disclaimer:** This is an educational backend engineering project. It is not certified for HIPAA, GDPR, or any healthcare privacy regulation and must not be used to store or process real patient data without dedicated compliance, infrastructure, auditing, and security assessments.

---

## Features

- **Custom Email Authentication (`apps.accounts`)**: Custom `AbstractUser` with email as `USERNAME_FIELD`, normalized lowercase emails, PBKDF2 password hashing, Django password strength validators, and JWT access/refresh tokens (15-minute access lifetime, 7-day refresh lifetime).
- **User-Isolated Patient Management (`apps.patients`)**: Full CRUD with queryset-level isolation (`created_by=request.user`), object-level `IsOwner` permissions, read-only ownership enforcement against spoofing, and validation for dates of birth, phone numbers, gender choices, and required text fields.
- **Doctor Directory Management (`apps.doctors`)**: Full CRUD where any authenticated user can view/search/filter doctors (`?specialization=`, `?search=`, `?ordering=`) and create records, while updates/deletes are restricted to the creator or an administrator (`is_staff` / `is_superuser`).
- **Patient-Doctor Mapping (`apps.mappings`)**: Many-to-many relationship enforced by a database-level `UniqueConstraint(fields=["patient", "doctor"])`, atomic transactions, ownership checks before duplicate checks (preventing existence probing), cascade deletes, and method-specific `/api/mappings/{id}/` handling (`GET` by `patient_id`, `DELETE` by `mapping_id`) plus `GET /api/mappings/patient/{patient_id}/`.
- **Consistent Error Handling & Throttling (`common`)**: Standardized JSON error responses for `400`, `401`, `403`, `404`, `405`, `429`, and `500` without leaking internal exceptions, SQL details, or stack traces.
- **OpenAPI & Postman**: Interactive Swagger UI (`/api/docs/`), ReDoc (`/api/redoc/`), OpenAPI 3 schema (`/api/schema/`), and ready-to-import Postman collection and environment in `postman/`.
- **Docker & CI**: Production Gunicorn WSGI server in Docker with PostgreSQL 16 health checks and GitHub Actions CI running Ruff lint/format checks, Django checks, migration checks, OpenAPI validation, and PostgreSQL tests.

---

## Technology Stack

- **Language & Framework**: Python 3.12, Django 6.1, Django REST Framework 3.18
- **Authentication**: `djangorestframework-simplejwt` 5.5
- **Database**: PostgreSQL 16 (`psycopg` 3.3)
- **Configuration**: `django-environ`
- **API Documentation**: `drf-spectacular` (OpenAPI 3.0 / Swagger UI / ReDoc)
- **Production WSGI & Static**: `gunicorn`, `whitenoise`
- **Testing & Quality**: `pytest`, `pytest-django`, `ruff`
- **Containers & CI**: Docker, Docker Compose, GitHub Actions

---

## System Architecture Diagram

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

Additional authorization matrix details are available in [docs/architecture.md](docs/architecture.md).

---

## Database ER Diagram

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

## Project Structure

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
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   ├── doctors/
│   │   ├── migrations/
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   └── mappings/
│       ├── migrations/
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
│   └── architecture.md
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

## Local Installation & PostgreSQL Setup

### 1. Create and Activate Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env` and set strong values:

```bash
cp .env.example .env
```

Generate a cryptographically strong `SECRET_KEY` (at least 50 characters):

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Key `.env` variables:

| Variable | Description | Example / Default |
|---|---|---|
| `SECRET_KEY` | Django cryptographic secret key | `<random-50+-char-string>` |
| `DEBUG` | Enable debug mode (`False` in production) | `False` |
| `ALLOWED_HOSTS` | Comma-separated allowed hostnames | `localhost,127.0.0.1` |
| `DB_NAME` | PostgreSQL database name | `healthcare_db` |
| `DB_USER` | PostgreSQL role name | `healthcare_user` |
| `DB_PASSWORD` | PostgreSQL role password | `<strong-password>` |
| `DB_HOST` | PostgreSQL hostname | `localhost` |
| `DB_PORT` | PostgreSQL port | `5432` |

### 3. Provision Local PostgreSQL Database

```sql
CREATE USER healthcare_user WITH PASSWORD 'your_secure_password';
CREATE DATABASE healthcare_db OWNER healthcare_user;
ALTER USER healthcare_user CREATEDB; -- needed to run Django/pytest test databases
```

### 4. Apply Database Migrations

```bash
python manage.py check
python manage.py migrate
```

### 5. Run the Server

For local development:

```bash
python manage.py runserver
```

For production-like WSGI serving (with TLS handled by a reverse proxy in front of Gunicorn):

```bash
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3
```

---

## Docker Setup

The `compose.yaml` defines:
- `db`: `postgres:16-alpine` with a persistent `postgres_data` volume and `pg_isready` health check. (Published to `127.0.0.1:${DB_EXTERNAL_PORT:-5433}:5432` to avoid colliding with a host PostgreSQL instance on `5432`, while `web` communicates internally over `db:5432`.)
- `web`: Production `gunicorn` WSGI server built from `Dockerfile`, waiting for `db` health check, running `python manage.py migrate --noinput`, and serving on `http://localhost:8000`.

### Build and Start

```bash
docker compose up --build
```

### Run Migrations & Commands in Docker

```bash
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
docker compose exec web pytest -v
```

### Stop Services

```bash
docker compose down        # Keep database volume
docker compose down -v     # Remove database volume as well
```

---

## Authentication Instructions

1. **Register** via `POST /api/auth/register/`:
   ```json
   {
     "name": "John Smith",
     "email": "john@example.com",
     "password": "SecurePassword@123"
   }
   ```
2. **Login** via `POST /api/auth/login/`:
   ```json
   {
     "email": "john@example.com",
     "password": "SecurePassword@123"
   }
   ```
   Response:
   ```json
   {
     "access": "<jwt-access-token>",
     "refresh": "<jwt-refresh-token>"
   }
   ```
3. **Authenticate Protected Requests**:
   Include the HTTP header:
   ```text
   Authorization: Bearer <jwt-access-token>
   ```
4. **Refresh Access Token** via `POST /api/auth/token/refresh/`:
   ```json
   {
     "refresh": "<jwt-refresh-token>"
   }
   ```

---

## API Endpoint Documentation

### Interactive Documentation

- **Swagger UI**: `GET /api/docs/` (includes Bearer JWT **Authorize** support)
- **ReDoc**: `GET /api/redoc/`
- **OpenAPI 3 Schema**: `GET /api/schema/`
- **Health Check**: `GET /api/health/`

### Postman Collection

Import both files from `postman/`:
- [healthcare_backend.postman_collection.json](postman/healthcare_backend.postman_collection.json)
- [healthcare_backend.postman_environment.json](postman/healthcare_backend.postman_environment.json)

The **Login** and **Refresh Access Token** requests include Postman test scripts that automatically populate `access_token` and `refresh_token` in the environment.

### Endpoints Summary

#### Authentication (Public, Throttled)

| Method | Endpoint | Description | Status Codes |
|---|---|---|---|
| `POST` | `/api/auth/register/` | Register new user | `201`, `400`, `429` |
| `POST` | `/api/auth/login/` | Obtain JWT access & refresh tokens | `200`, `400`, `401`, `429` |
| `POST` | `/api/auth/token/refresh/` | Refresh access token | `200`, `400`, `401`, `429` |

#### Patients (Authenticated, Owner-Isolated)

| Method | Endpoint | Description | Status Codes |
|---|---|---|---|
| `POST` | `/api/patients/` | Create patient (`created_by` auto-assigned) | `201`, `400`, `401` |
| `GET` | `/api/patients/` | List authenticated user's patients (paginated) | `200`, `401` |
| `GET` | `/api/patients/{id}/` | Retrieve owned patient | `200`, `401`, `404` |
| `PUT` | `/api/patients/{id}/` | Fully update owned patient | `200`, `400`, `401`, `404` |
| `PATCH` | `/api/patients/{id}/` | Partially update owned patient | `200`, `400`, `401`, `404` |
| `DELETE` | `/api/patients/{id}/` | Delete owned patient | `204`, `401`, `404` |

#### Doctors (Authenticated Read/Create, Creator/Admin Update/Delete)

| Method | Endpoint | Description | Status Codes |
|---|---|---|---|
| `POST` | `/api/doctors/` | Create doctor (`created_by` auto-assigned) | `201`, `400`, `401` |
| `GET` | `/api/doctors/` | List doctors (`?specialization=`, `?search=`, `?ordering=`) | `200`, `401` |
| `GET` | `/api/doctors/{id}/` | Retrieve doctor details | `200`, `401`, `404` |
| `PUT` | `/api/doctors/{id}/` | Update doctor (creator or admin only) | `200`, `400`, `401`, `403`, `404` |
| `PATCH` | `/api/doctors/{id}/` | Partially update doctor (creator or admin only) | `200`, `400`, `401`, `403`, `404` |
| `DELETE` | `/api/doctors/{id}/` | Delete doctor (creator or admin only) | `204`, `401`, `403`, `404` |

#### Patient-Doctor Mappings (Authenticated, Patient-Owner Isolated)

| Method | Endpoint | Description | Status Codes |
|---|---|---|---|
| `POST` | `/api/mappings/` | Assign doctor to owned patient (`{"patient": 1, "doctor": 3}`) | `201`, `400`, `401`, `403` |
| `GET` | `/api/mappings/` | List mappings for owned patients (paginated) | `200`, `401` |
| `GET` | `/api/mappings/{patient_id}/` | Retrieve doctors assigned to owned patient | `200`, `401`, `404` |
| `GET` | `/api/mappings/patient/{patient_id}/` | Explicit endpoint to retrieve doctors assigned to owned patient | `200`, `401`, `404` |
| `DELETE` | `/api/mappings/{id}/` | Remove assignment by `mapping_id` | `204`, `401`, `404` |

> **Note on `/api/mappings/{id}/`:** Per the API specification, `GET /api/mappings/{id}/` interprets `{id}` as `patient_id` and returns all doctors assigned to that patient, whereas `DELETE /api/mappings/{id}/` interprets `{id}` as `mapping_id` and removes that specific mapping record. Unsupported methods (`PUT`, `PATCH`, `POST`) return `405 Method Not Allowed`.

### Pagination Response Format

Collection endpoints (`GET /api/patients/`, `GET /api/doctors/`, `GET /api/mappings/`) return:

```json
{
  "count": 25,
  "next": "http://localhost:8000/api/patients/?page=2",
  "previous": null,
  "results": []
}
```

Query parameters: `page` (default `1`) and `page_size` (default `10`, maximum `100`).

### Error Response Format

All API error responses return a consistent JSON structure without stack traces or internal DB details:

```json
{
  "success": false,
  "status_code": 400,
  "error": "Validation failed.",
  "details": {
    "email": ["A user with this email address already exists."]
  }
}
```

---

## Testing Instructions

Tests execute against PostgreSQL (configured in `DATABASES` in `config/settings.py`).

### Run Automated Tests Locally (against PostgreSQL)

```bash
# Using .env (e.g., local PostgreSQL on 5432)
pytest -v

# Or targeting the Docker Compose PostgreSQL container on port 5433
DB_PORT=5433 pytest -v
```

### Run Linting, Formatting, System, and Schema Checks

```bash
ruff check .
ruff format --check .
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --file /tmp/schema.yaml
```

---

## Security Implementation

- **Authentication by Default**: `IsAuthenticated` and `JWTAuthentication` are configured globally in `REST_FRAMEWORK`; only registration, login, token refresh, health check, and OpenAPI docs are public.
- **Short-Lived JWTs & Clean Claims**: 15-minute access tokens, 7-day refresh tokens, `Bearer` prefix; JWT payloads contain no passwords, emails, or patient medical history.
- **IDOR & BOLA Prevention**: Patient and mapping querysets are filtered by `created_by=request.user` / `patient__created_by=request.user`, reinforced by `IsOwner` and `IsMappingPatientOwner` object permissions. Ownership is checked before duplicate checks in `PatientDoctorMappingSerializer` so unauthorized users cannot probe existing assignments.
- **Ownership Protection**: `created_by` is read-only in serializers and assigned strictly from `request.user` in `perform_create`.
- **Password & Input Hardening**: Emails normalized lowercase, Django's 4 built-in password validators enforced on registration, `IntegrityError` handled cleanly as `400`, rate throttling enabled (`anon`, `user`, and `auth` scopes).
- **Production HTTPS Hardening**: When `DEBUG=False`, `SECURE_SSL_REDIRECT`, secure cookies, HSTS, `X_FRAME_OPTIONS="DENY"`, and `SECURE_CONTENT_TYPE_NOSNIFF` are enabled by default (override `SECURE_SSL_REDIRECT=False` only for local HTTP container testing).
- **Safe Logging**: Configured loggers avoid recording request bodies, JWT tokens, passwords, or medical history.

---

## Design Decisions and Trade-offs

1. **Queryset Isolation (`404`) vs Existence Disclosure (`403`) on Owned Patient/Mapping Detail**:
   Filtering patient and mapping detail querysets by `created_by=request.user` returns `404` when another user requests `/api/patients/{id}/` or `/api/mappings/{id}/`, preventing ID enumeration while `IsOwner` / `IsMappingPatientOwner` still enforces `403` at the object-permission layer. By contrast, `POST /api/mappings/` with another user's `patient` ID explicitly returns `403 Forbidden`, and non-creator updates to `/api/doctors/{id}/` return `403 Forbidden` because doctors are readable by all authenticated users.
2. **Database-Level Constraints + Atomic Transactions**:
   `PatientDoctorMapping` enforces uniqueness via `UniqueConstraint(fields=["patient", "doctor"])` and wraps creation in `transaction.atomic()`. `custom_exception_handler` safely catches `IntegrityError` under concurrent requests.
3. **`Doctor.created_by` uses `on_delete=SET_NULL`**:
   Because doctors are shared directory entities across users' patients, deleting a user does not cascade-delete doctors used by other users' patients; remaining records remain manageable by administrators.
4. **Docker PostgreSQL Host Port Mapping (`5433` default)**:
   Internal container communication uses standard `db:5432`, while host exposure defaults to `127.0.0.1:${DB_EXTERNAL_PORT:-5433}:5432` to prevent conflicts when PostgreSQL is already running locally on port `5432`.

---

## Known Limitations

- **Access Token Revocation**: SimpleJWT access tokens are stateless for their 15-minute lifetime (refresh token blacklisting / logout revocation is not enabled to keep the architecture minimal without extra token tables).
- **In-Memory Throttling Backend**: Without a shared cache (e.g., Redis is intentionally omitted), DRF's default `LocMemCache` rate throttling is per worker process rather than shared across multiple Gunicorn workers.
- **No Email Verification / Password Reset Flow**: Registration immediately activates accounts (`is_active=True`) using console mailer configuration.
