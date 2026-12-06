# Existing application with the new migration head and a read-only safety boundary.
ARG BASE_IMAGE=insighthr-api:phase13-before-phase14
FROM ${BASE_IMAGE}
COPY apps/api/alembic /app/alembic
COPY infrastructure/docker/phase14-readonly-rollback.py /rollback/phase14_readonly_rollback.py
CMD ["uvicorn", "phase14_readonly_rollback:app", "--app-dir", "/rollback", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
