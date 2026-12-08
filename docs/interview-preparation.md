# Healthcare Backend — Technical Interview Preparation Guide

All answers below reference the exact modules, classes, settings, and design choices in this repository.

---

### 1. Django Request Lifecycle
**Q: Trace what happens when an authenticated client sends `GET /api/patients/` to this backend.**
**A:**
1. **WSGI / Gunicorn**: `gunicorn` receives the HTTP request via `config/wsgi.py` (`application`) and passes the WSGI environ into Django's `WSGIHandler`.
2. **Middleware Pipeline (`config/settings.py` `MIDDLEWARE`)**: Runs `SecurityMiddleware` (HTTPS redirect/HSTS/content-type headers when `DEBUG=False`), `WhiteNoiseMiddleware`, `SessionMiddleware`, `CommonMiddleware`, `CsrfViewMiddleware`, `AuthenticationMiddleware`, `MessageMiddleware`, and `XFrameOptionsMiddleware`.
3. **URL Routing (`config/urls.py` -> `apps/patients/urls.py`)**: Matches `api/patients/` via `DefaultRouter` to `PatientViewSet.as_view({"get": "list"})`.
4. **DRF `APIView.dispatch()`**:
   - **Authentication**: `JWTAuthentication` (configured in `REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]`) validates the `Bearer` JWT signature with `SECRET_KEY`, checks expiration (`15` min), and loads `User` (`is_active=True`).
   - **Permissions**: Evaluates `IsAuthenticated` and `IsOwner.has_permission()`.
   - **Throttling**: Evaluates `AnonRateThrottle` / `UserRateThrottle` (`1000/min` for authenticated users).
   - **View Logic**: `PatientViewSet.list()` calls `get_queryset()` (`Patient.objects.select_related("created_by").filter(created_by=self.request.user)`), applies `SearchFilter` / `OrderingFilter`, paginates via `StandardResultsSetPagination` (`page_size=10`), and serializes with `PatientSerializer`.
5. **Exception Handling**: Any raised exception passes through `common.exceptions.custom_exception_handler` to produce a uniform JSON envelope (`{"success": false, "status_code": ..., "error": ..., "details": ...}`).

---

### 2. Django ORM Internals
**Q: How are querysets evaluated, and why does `PatientViewSet.get_queryset()` return `Patient.objects.none()` when `swagger_fake_view` is True?**
**A:** Django QuerySets are lazy—constructing `.filter(...)` or `.select_related(...)` builds an internal `sql.Query` AST without hitting PostgreSQL until evaluation (iteration, `len()`, `list()`, slicing, `.count()`). During OpenAPI schema generation, `drf-spectacular` invokes `get_queryset()` with an `AnonymousUser`; filtering `created_by=AnonymousUser` raises `TypeError`. Returning `Patient.objects.none()` (`EmptyQuerySet`, which never executes SQL) lets `drf-spectacular` inspect `Patient._meta` cleanly.

---

### 3. Custom User Model
**Q: Why did we subclass `AbstractUser` with `username = None` instead of `AbstractBaseUser`, and why do we set `AUTH_USER_MODEL = "accounts.User"` before initial migrations?**
**A:** Subclassing `AbstractUser` (`apps/accounts/models.py`) inherits Django's permissions (`PermissionsMixin`), `is_staff`, `is_superuser`, `is_active`, `password`, and `last_login` while setting `username = None`, `first_name = None`, `last_name = None`, `USERNAME_FIELD = "email"`, and `REQUIRED_FIELDS = ["name"]` with a custom `UserManager` (`apps/accounts/managers.py`). Setting `AUTH_USER_MODEL` before running initial migrations is critical because Django's `admin`, `auth`, `patients`, and `doctors` foreign keys resolve `settings.AUTH_USER_MODEL` into migration dependency graphs—changing it mid-project requires resetting or rewriting migration history.

---

### 4. JWT Authentication
**Q: Explain the token configuration in `SIMPLE_JWT` and your evaluation of refresh token rotation.**
**A:** Configured in `config/settings.py`: `ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)`, `REFRESH_TOKEN_LIFETIME = timedelta(days=7)`, `AUTH_HEADER_TYPES = ("Bearer",)`, and minimal claims (`user_id`, `token_type`, `exp`, `iat`, `jti`—never passwords, emails, or patient medical history). `ROTATE_REFRESH_TOKENS` was evaluated and kept `False` to preserve stateless horizontal simplicity and backward-compatible multi-use refresh semantics without extra `token_blacklist` database writes; if immediate logout revocation is required in production, enabling `rest_framework_simplejwt.token_blacklist` with `ROTATE_REFRESH_TOKENS=True` is the documented upgrade path.

---

### 5. Password Hashing
**Q: How are passwords stored and validated, and why was `trim_whitespace=False` added?**
**A:** `UserManager.create_user()` calls `user.set_password(password)`, which hashes passwords using Django's PBKDF2-SHA256 password hasher with a unique per-user random salt and work factor, never storing plaintext. Registration (`apps/accounts/serializers.py`) enforces all 4 `AUTH_PASSWORD_VALIDATORS` (`UserAttributeSimilarityValidator`, `MinimumLengthValidator`, `CommonPasswordValidator`, `NumericPasswordValidator`). By default, DRF `CharField` (and SimpleJWT's `PasswordField`) has `trim_whitespace=True`, which silently strips leading/trailing spaces—causing registration and login mismatches or weakening passphrases. Explicitly setting `trim_whitespace=False` on both `UserRegistrationSerializer` and `CustomTokenObtainPairSerializer` preserves exact user input.

---

### 6. Authentication vs Authorization
**Q: How does this project separate authentication from authorization?**
**A:**
- **Authentication** verifies *who* the caller is: `JWTAuthentication` validates the Bearer JWT and binds `request.user`. Unauthenticated requests to protected endpoints fail with `401 Unauthorized`.
- **Authorization** verifies *what* that user can do: globally `IsAuthenticated` blocks anonymous callers, while domain views layer role/ownership checks—`IsOwner` for `Patient` (`404` via queryset isolation), `IsCreatorOrAdminOrReadOnly` for `Doctor` (`403` when non-creators/non-admins mutate), and `OwnedPatientPrimaryKeyRelatedField` + `IsMappingPatientOwner` for `PatientDoctorMapping`.

---

### 7. Object-Level Permissions
**Q: Why do `PatientViewSet` and `MappingDetailView` combine queryset filtering with object-level permission classes?**
**A:** Relying on object permissions alone would return `403` for existing unauthorized IDs and `404` for nonexistent IDs—leaking valid IDs. Filtering `get_queryset()` by `created_by=request.user` (or `patient__created_by=request.user`) guarantees collection endpoints (`GET /api/patients/`, `GET /api/mappings/`) and search/pagination never leak other users' rows and detail endpoints return `404` consistently. Keeping `IsOwner` and `IsMappingPatientOwner` in `permission_classes` provides defense-in-depth if any view method ever accesses an unfiltered object directly.

---

### 8. IDOR Prevention
**Q: What IDOR vulnerability was discovered during the audit in `apps/mappings/serializers.py` and how was it fixed?**
**A:** Previously, `PatientDoctorMappingSerializer.patient` used `PrimaryKeyRelatedField(queryset=Patient.objects.all())` and then raised `PermissionDenied` (`403`) in `validate()` if `patient.created_by_id != request.user.id`. An attacker could probe `POST /api/mappings/` with sequential patient IDs: `400` revealed nonexistent IDs while `403` revealed another user's existing patient ID. Replacing it with `OwnedPatientPrimaryKeyRelatedField` (filtering `created_by=request.user`) ensures both nonexistent and unowned patient IDs produce identical `400 Bad Request` validation errors.

---

### 9. Database Relationships
**Q: Explain the foreign keys and deletion behaviors (`CASCADE` vs `SET_NULL`) across the four models.**
**A:**
- `Patient.created_by -> User` (`on_delete=models.CASCADE`): Patients are owned solely by their creator.
- `Doctor.created_by -> User` (`on_delete=models.SET_NULL, null=True`): Doctors are shared directory entries across users; deleting a user preserves doctors assigned to other users' patients (administrators retain management access).
- `PatientDoctorMapping.patient -> Patient` and `PatientDoctorMapping.doctor -> Doctor` (`on_delete=models.CASCADE`): Represents a normalized M:N join table with `assigned_at`. Deleting a patient or doctor cleanly deletes join links without deleting the opposite entity (`Patient` survives doctor deletion; `Doctor` survives patient deletion).

---

### 10. PostgreSQL Indexes
**Q: What indexes exist and what indexing defect did the audit fix?**
**A:**
- `User.email`: unique constraint creates a PostgreSQL unique B-tree index (`accounts_user_email_key`).
- `Patient`: composite index `patient_owner_created_idx` on `(created_by, created_at)` matches `PatientViewSet` filtering (`WHERE created_by_id = ? ORDER BY created_at DESC`).
- `Doctor`: `doctor_specialization_idx` and `doctor_name_idx`. The audit found `specialization` had both `db_index=True` and `models.Index(fields=["specialization"])`, generating two identical B-tree indexes; `0002_remove_duplicate_specialization_index.py` removed the redundant one.
- `PatientDoctorMapping`: `mapping_patient_assigned_idx` on `(patient, assigned_at)` plus the unique index on `(patient, doctor)`.

---

### 11. Unique Constraints
**Q: Why enforce `(patient, doctor)` uniqueness at both the serializer layer and PostgreSQL constraint level?**
**A:** Serializer checks (`PatientDoctorMapping.objects.filter(...).exists()`) give users clear validation feedback before hitting the database, but are vulnerable to TOCTOU (time-of-check-to-time-of-use) race conditions under concurrent requests. Declaring `models.UniqueConstraint(fields=["patient", "doctor"], name="unique_patient_doctor_mapping")` in `PatientDoctorMapping.Meta.constraints` delegates atomic uniqueness enforcement to PostgreSQL's B-tree unique index.

---

### 12. Transaction Atomicity
**Q: How does `transaction.atomic()` protect `UserRegistrationSerializer.create()` and `PatientDoctorMappingSerializer.create()`?**
**A:** Wrapping `.create()` in `with transaction.atomic():` guarantees all-or-nothing execution inside a PostgreSQL transaction/savepoint. If an `IntegrityError` occurs inside the atomic block (for example during a concurrent insert), Django automatically rolls back that block so the database connection remains in a clean, non-aborted state before `custom_exception_handler` handles the exception.

---

### 13. Race Conditions
**Q: Walk through how concurrent duplicate registration or duplicate mapping requests behave.**
**A:** Suppose two concurrent requests pass `validate_email()` or duplicate mapping validation at the exact same millisecond. PostgreSQL serializes unique index insertion: the first request commits, and the second raises `IntegrityError` with SQLSTATE `23505` (`UniqueViolation`). The `transaction.atomic()` context rolls back cleanly, and `common/exceptions.py` catches `IntegrityError`, inspects `sqlstate == "23505"`, and returns a clean `400 Bad Request` (`"Duplicate resource conflict."`) without leaking constraint names or raw values.

---

### 14. Query Optimization
**Q: How many SQL queries do collection endpoints execute, and how is that verified?**
**A:** Both `PatientViewSet.list`, `DoctorViewSet.list`, `MappingListCreateView.get`, and `MappingDetailView.get` execute **exactly 3 SQL queries** regardless of dataset size (verified by `django_assert_num_queries(3)` tests):
1. `SELECT ... FROM accounts_user WHERE id = ...` (JWT authentication user lookup).
2. `SELECT COUNT(*) ...` (DRF pagination count, or `Patient` ownership lookup in `MappingDetailView`).
3. `SELECT ... INNER JOIN ... LIMIT ...` (paginated/joined result fetch).

---

### 15. N+1 Query Prevention
**Q: Where could N+1 queries occur in this codebase, and how are they prevented?**
**A:** Serializing `PatientDoctorMapping` accesses `mapping.patient.name` and `mapping.doctor.*` for every row on the page; without `select_related`, rendering 10 mappings would fire 1 + 10 + 10 = 21 queries. Using `.select_related("patient", "doctor", "patient__created_by")` in `MappingListCreateView` and `.select_related("doctor")` in `_get_patient_assigned_doctors_response` executes a single SQL `INNER JOIN` instead.

---

### 16. API Error Handling
**Q: How does `common/exceptions.py` handle exceptions consistently while avoiding misclassifying internal errors?**
**A:** `custom_exception_handler` normalizes DRF `APIException`s and Django `ValidationError`s into `{"success": false, "status_code": ..., "error": ..., "details": ...}`. For `IntegrityError`, it checks PostgreSQL `sqlstate` (`23505` duplicate, `23503` invalid FK, `23502` not-null, `23514` check constraint) and returns `400` only for those client-caused `23xxx` codes. Unrecognized `IntegrityError`s (e.g., internal `42P01`) and unhandled exceptions log only the exception class, HTTP method, and path (no request body, tokens, or PHI) and return a generic `500` JSON payload when `not settings.DEBUG`.

---

### 17. Docker Networking
**Q: How does `compose.yaml` isolate PostgreSQL from the public network while supporting both containerized `web` and host-side `pytest`?**
**A:** Docker Compose creates an internal bridge network where `web` connects to `db` via Docker's embedded DNS at `DB_HOST=db` and `DB_PORT=5432` after `db` passes its `pg_isready` health check. For local developer/test convenience, `db` binds `"127.0.0.1:${DB_EXTERNAL_PORT:-5433}:5432"` strictly to loopback `127.0.0.1` (never `0.0.0.0`), preventing external network exposure and avoiding port `5432` conflicts with host PostgreSQL. Meanwhile `web` executes migrations and runs Gunicorn as non-root `appuser` using `exec gunicorn ... --no-control-socket` so PID 1 handles `SIGTERM` gracefully.

---

### 18. GitHub Actions CI
**Q: What safeguards are built into `.github/workflows/ci.yml`?**
**A:** The workflow grants minimal `permissions: contents: read`, sets `timeout-minutes: 10`, spins up a health-checked `postgres:16-alpine` service, installs pinned `requirements.txt`, runs `pip check` and `pip-audit -r requirements.txt` for dependency CVEs, verifies formatting and linting (`ruff check .`, `ruff format --check .`), validates Django system checks, migration drift (`makemigrations --check --dry-run`), and OpenAPI schema generation (`spectacular --validate`), applies migrations, and runs `pytest -v --cov=apps --cov=common --cov-report=term-missing`.

---

### 19. Architecture Decisions and Trade-offs
**Q: Why keep a modular monolith without Redis, Celery, or a Repository pattern?**
**A:** A modular monolith with domain-separated Django apps (`accounts`, `patients`, `doctors`, `mappings`) and shared `common` primitives preserves clean boundaries while avoiding distributed deployment overhead, eventual consistency bugs, and boilerplate layers over Django ORM. Similarly, `PatientDoctorMapping.doctor` uses `CASCADE` rather than `PROTECT` or soft-delete to satisfy `DELETE /api/doctors/{id}/` cleanly; the explicit trade-offs (stateless 15-min token revocation window, per-worker `LocMemCache` throttling without Redis, hard-delete history loss) are documented transparently so scaling upgrades can be introduced only when real traffic or compliance requires them.
