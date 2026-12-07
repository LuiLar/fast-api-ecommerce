import os

# Variables de test. Se setean antes de importar la app: las env vars del proceso
# ganan sobre cualquier .env que pydantic-settings encuentre en el cwd.
os.environ["JWT_SECRET"] = "test-secret"
os.environ["DATABASE_URL"] = "postgresql://localhost/ecommerce_fastapi_test"
os.environ.pop("ADMIN_EMAIL", None)
os.environ.pop("ADMIN_PASSWORD_HASH", None)
os.environ.pop("PORT", None)
