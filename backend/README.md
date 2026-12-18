# Andaaz Se Backend

Python 3.11+ and PostgreSQL are required.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
cp .env.example .env
```

Start PostgreSQL using your OS or package manager's service manager. Create the database using the role configured for your local PostgreSQL authentication:

```bash
createdb andaaz_se
# Or, on systems using the postgres administrative role and peer authentication:
sudo -u postgres createdb andaaz_se
```

`DATABASE_URL` must match your local PostgreSQL authentication configuration: its username, password (if required), host, and port must let the application connect. For example, a password-authenticated local role might use `postgresql+psycopg://USER:PASSWORD@localhost:5432/andaaz_se`. With peer authentication, use a matching local database role or configure password authentication and set the corresponding URL. URL-encode reserved characters in passwords.

Available settings in `.env` are `APP_NAME`, `APP_ENV`, `DEBUG`, `API_V1_PREFIX`, `DATABASE_URL`, `LOG_LEVEL`, `AWS_REGION`, `S3_BUCKET_NAME`, and `CORS_ORIGINS`. S3 bucket name is optional until S3 integration is added. Local CORS origins default to `http://localhost:3000` and `http://localhost:5173`; override `CORS_ORIGINS` as a comma-separated list for your local client.

Run API: `uvicorn app.main:app --reload` (docs at `/docs`; liveness `/health`; readiness `/api/v1/health/ready`).

Run checks: `pytest`, `ruff check .`, and `ruff format --check .`.

Alembic commands for future schema changes: `alembic revision --autogenerate -m "describe change"` and `alembic upgrade head`. No domain models or automatic table creation are included yet. AWS credentials use the standard provider chain and are not placed in `.env`.
