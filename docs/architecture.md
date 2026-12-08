# Architecture & Design Reference

## Modular Monolith Overview

The backend is structured as a Django modular monolith with domain-isolated apps (`accounts`, `patients`, `doctors`, `mappings`) and shared cross-cutting primitives (`common`):

```mermaid
flowchart LR
    Client["Client / Swagger / Postman"] --> WSGI["Gunicorn WSGI / Django URLs"]
    WSGI --> Auth["apps.accounts (JWT Auth & User)"]
    WSGI --> Patients["apps.patients (Patient CRUD)"]
    WSGI --> Doctors["apps.doctors (Doctor Directory)"]
    WSGI --> Mappings["apps.mappings (Assignments)"]
    Patients --> Common["common (Permissions, Pagination, Exceptions, Validators)"]
    Doctors --> Common
    Mappings --> Common
    Auth --> DB[("PostgreSQL 16")]
    Patients --> DB
    Doctors --> DB
    Mappings --> DB
```

## Authorization & Data Isolation Matrix

| Resource | Endpoint | Unauthenticated | Authenticated Non-Owner | Owner / Creator | Staff / Superuser |
|---|---|---|---|---|---|
| Auth | `POST /api/auth/*` | Allowed (throttled) | Allowed (throttled) | Allowed | Allowed |
| Patients | `GET /api/patients/` | `401` | Own records only | Own records | Own records |
| Patients | `GET/PUT/PATCH/DELETE /api/patients/{id}/` | `401` | `404` (queryset isolation) | Allowed | `404` unless owner |
| Doctors | `GET /api/doctors/`, `GET /api/doctors/{id}/` | `401` | Allowed | Allowed | Allowed |
| Doctors | `POST /api/doctors/` | `401` | Allowed | Allowed | Allowed |
| Doctors | `PUT/PATCH/DELETE /api/doctors/{id}/` | `401` | `403` | Allowed | Allowed |
| Mappings | `POST /api/mappings/` | `401` | `403` (patient not owned) | Allowed | `403` unless patient owner |
| Mappings | `GET /api/mappings/` | `401` | Own patient mappings only | Allowed | Own patient mappings only |
| Mappings | `GET /api/mappings/{patient_id}/` | `401` | `404` (queryset isolation) | Allowed | `404` unless patient owner |
| Mappings | `DELETE /api/mappings/{id}/` | `401` | `404` (queryset isolation) | Allowed | `404` unless patient owner |

## Query Optimization Strategy

- `PatientViewSet`, `DoctorViewSet`, and `MappingListCreateView` use `select_related(...)` to fetch foreign key relations in a single SQL `JOIN`.
- `MappingDetailView.get` and `MappingByPatientView.get` fetch the owned `Patient` and join `Doctor` via `select_related("doctor")` in bounded constant queries (`O(1)` queries regardless of number of doctors).
- Database indexes exist on `(created_by, created_at)` for `Patient`, `(specialization)` and `(name)` for `Doctor`, and `(patient, assigned_at)` plus a unique `(patient, doctor)` constraint for `PatientDoctorMapping`.
