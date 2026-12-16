"""Arranque productivo de PrestaLab en EC2 leyendo credenciales desde AWS Secrets Manager."""
import json
import os
import boto3

REGION = os.environ.get("AWS_REGION", "us-east-2")
SECRET_ID = os.environ.get("SECRET_NAME", "prestalab/prod/app-secrets")

sm = boto3.client("secretsmanager", region_name=REGION)
resp = sm.get_secret_value(SecretId=SECRET_ID)
data = json.loads(resp["SecretString"])

env = os.environ.copy()
env["DATABASE_URL"] = data["DATABASE_URL"]
env["JWT_SECRET_KEY"] = data["JWT_SECRET_KEY"]
env.setdefault("APP_ENV", "production")
env.setdefault("DEMO_MODE", "true")
env.setdefault("AUTO_SEED", "true")
env.setdefault("ENABLE_DOCS", "false")
env.setdefault("QR_EXPIRE_MINUTES", "15")
env.setdefault(
    "CORS_ORIGINS",
    "https://d3m9xgdl76phz5.cloudfront.net,http://52.14.55.185,http://ec2-52-14-55-185.us-east-2.compute.amazonaws.com",
)
env.setdefault("UPLOAD_DIR", "/opt/prestalab-final/backend/uploads")

uvicorn_bin = "/opt/prestalab-final/.venv/bin/uvicorn"
os.chdir("/opt/prestalab-final")
os.execve(
    uvicorn_bin,
    [
        uvicorn_bin,
        "backend.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
        "--proxy-headers",
        "--forwarded-allow-ips=*",
    ],
    env,
)
