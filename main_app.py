import base64
import hashlib
import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("prestalab")

AWS_REGION = os.getenv("AWS_REGION", "us-east-2")
EVIDENCIAS_BUCKET = os.getenv("EVIDENCIAS_BUCKET", "prestalab-evidencias-950051899408")
DYNAMO_TABLE = os.getenv("DYNAMO_TABLE", "prestalab-evidencias")
REKOGNITION_REGION = os.getenv("REKOGNITION_REGION", "us-east-2")

app = FastAPI(title="PrestaLab API", version="3.0.0")

# Cliente Rekognition con timeout estricto (2s conexion, 3s lectura, 1 intento)
# Autenticacion exclusiva mediante IAM Role (Instance Profile), sin credenciales en codigo
rek_config = Config(connect_timeout=2, read_timeout=3, retries={"max_attempts": 1})
rekognition_client = boto3.client("rekognition", region_name=REKOGNITION_REGION, config=rek_config)
s3_client = boto3.client("s3", region_name=AWS_REGION)
dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
cw_client = boto3.client("cloudwatch", region_name=AWS_REGION)
sts_client = boto3.client("sts", region_name=AWS_REGION)

EQUIPMENT_LABELS = {
    "laptop", "computer", "pc", "electronics", "computer hardware", "hardware",
    "electronic device", "electrical device", "monitor", "screen", "display",
    "keyboard", "mouse", "cable", "cord", "wire", "adapter", "charger",
    "power supply", "plug", "tool", "multimeter", "measuring instrument",
    "oscilloscope", "router", "modem", "circuit", "microphone", "camera",
    "tablet", "tablet computer", "projector", "switch", "headset", "headphones",
}

PRIVACY_LABELS = {"person", "face", "human", "head", "selfie", "portrait", "id cards", "passport", "driving license"}


class EvidenciaRequest(BaseModel):
    prestamo_id: str = Field(..., min_length=2, max_length=64)
    codigo_esperado: str = Field(..., min_length=3, max_length=64)
    imagen_base64: str = Field(..., min_length=32)
    notas_tecnicas: str = Field(default="", max_length=500)
    simular_fallo_servicio: bool = Field(default=False)


def _process_memory_mib() -> float:
    """Lee memoria RSS real del proceso actual en Linux (/proc/self/status)."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    return round(kb / 1024.0, 2)
    except Exception:
        pass
    return 0.0


def _host_memory_summary() -> dict:
    """Lee memoria total y disponible del host desde /proc/meminfo."""
    info = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if parts[0] in ("MemTotal:", "MemAvailable:"):
                    info[parts[0].rstrip(":")] = round(int(parts[1]) / 1024.0, 1)
    except Exception:
        pass
    total = info.get("MemTotal", 0.0)
    avail = info.get("MemAvailable", 0.0)
    used = round(max(0.0, total - avail), 1)
    pct = round((used / total) * 100.0, 1) if total > 0 else 0.0
    return {"total_mib": total, "used_mib": used, "available_mib": avail, "used_pct": pct}


def _normalize_code(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _publish_metric(name: str, value: float, unit: str = "Milliseconds") -> None:
    try:
        cw_client.put_metric_data(
            Namespace="PrestaLab/P18",
            MetricData=[
                {
                    "MetricName": name,
                    "Value": value,
                    "Unit": unit,
                    "Dimensions": [{"Name": "Environment", "Value": "prod"}],
                }
            ],
        )
    except Exception as exc:
        logger.warning("No se pudo publicar metrica CloudWatch %s: %s", name, exc)


def _save_dynamo(item: dict) -> bool:
    try:
        table = dynamodb.Table(DYNAMO_TABLE)
        safe_item = json.loads(json.dumps(item), parse_float=Decimal)
        table.put_item(Item=safe_item)
        return True
    except Exception as exc:
        logger.warning("Error guardando en DynamoDB: %s", exc)
        return False


@app.get("/")
@app.get("/api/health")
def health_check():
    t0 = time.perf_counter()
    identity_arn = "unknown"
    try:
        identity_arn = sts_client.get_caller_identity().get("Arn", "unknown")
    except Exception as exc:
        identity_arn = f"error:{type(exc).__name__}"

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "status": "ok",
        "service": "PrestaLab API",
        "version": "3.0.0",
        "aws_region": AWS_REGION,
        "rekognition_region": REKOGNITION_REGION,
        "iam_identity": identity_arn,
        "env_has_aws_keys": bool(os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_SECRET_ACCESS_KEY")),
        "compute": {
            "cpu_count": os.cpu_count(),
            "process_rss_mib": _process_memory_mib(),
            "host_memory": _host_memory_summary(),
        },
        "storage": {
            "evidencias_bucket": EVIDENCIAS_BUCKET,
            "dynamodb_table": DYNAMO_TABLE,
        },
        "health_latency_ms": latency_ms,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/evidencias/validar")
def validar_evidencia(req: EvidenciaRequest):
    """
    Valida una fotografia de entrega/devolucion de equipo usando Amazon Rekognition
    (DetectLabels + DetectText) mediante IAM Role, sin biometria facial y con fallback seguro.
    """
    t_total_start = time.perf_counter()
    evidencia_id = f"EV-{uuid.uuid4().hex[:10].upper()}"

    try:
        img_bytes = base64.b64decode(req.imagen_base64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="imagen_base64 invalida") from exc

    if len(img_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="La imagen excede el limite de 5 MB")

    img_sha256 = hashlib.sha256(img_bytes).hexdigest()[:16]
    rek_latency_ms = 0.0
    degradado = False
    motivo_fallback = None
    labels_detectadas = []
    textos_detectados = []
    alerta_privacidad = False
    es_equipo_valido = False
    codigo_coincide = False
    codigo_detectado = None
    estado = "PENDIENTE_REVISION_MANUAL"
    s3_key = None

    t_rek_start = time.perf_counter()
    try:
        if req.simular_fallo_servicio:
            # Simula indisponibilidad real intentando conectar a endpoint inexistente en mx-central-1
            broken_client = boto3.client(
                "rekognition",
                region_name="mx-central-1",
                config=Config(connect_timeout=1, read_timeout=1, retries={"max_attempts": 1}),
            )
            broken_client.detect_labels(Image={"Bytes": img_bytes}, MaxLabels=5)

        lbl_resp = rekognition_client.detect_labels(
            Image={"Bytes": img_bytes},
            MaxLabels=12,
            MinConfidence=70.0,
        )
        txt_resp = rekognition_client.detect_text(Image={"Bytes": img_bytes})
        rek_latency_ms = round((time.perf_counter() - t_rek_start) * 1000.0, 2)

        labels_detectadas = [
            {"nombre": l["Name"], "confianza": round(l["Confidence"], 2)}
            for l in lbl_resp.get("Labels", [])
        ]
        textos_detectados = [
            {"texto": t["DetectedText"], "tipo": t["Type"], "confianza": round(t["Confidence"], 2)}
            for t in txt_resp.get("TextDetections", [])
            if t.get("Type") in ("LINE", "WORD") and t.get("Confidence", 0) >= 65.0
        ]

        # 1) Control de privacidad: rechazar persistencia si aparece persona/rostro/credencial
        for lbl in labels_detectadas:
            if lbl["nombre"].lower() in PRIVACY_LABELS and lbl["confianza"] >= 75.0:
                alerta_privacidad = True
                break

        # 2) Validacion de objeto de laboratorio
        matched_equip = [l["nombre"] for l in labels_detectadas if l["nombre"].lower() in EQUIPMENT_LABELS]
        es_equipo_valido = len(matched_equip) > 0

        # 3) Validacion de codigo de inventario via OCR
        target_norm = _normalize_code(req.codigo_esperado)
        all_lines = " ".join(t["texto"] for t in textos_detectados if t["tipo"] == "LINE")
        if target_norm and target_norm in _normalize_code(all_lines):
            codigo_coincide = True
            codigo_detectado = req.codigo_esperado
        else:
            # Buscar cualquier token parecido a codigo de inventario PLAB-XXX-000
            m = re.search(r"PLAB[-_\s]?[A-Z]{2,5}[-_\s]?\d{2,5}", all_lines.upper())
            if m:
                codigo_detectado = m.group(0)

        if alerta_privacidad:
            estado = "RECHAZADA_PRIVACIDAD_PII"
        elif es_equipo_valido and codigo_coincide:
            estado = "APROBADA_AUTOMATICA"
        elif es_equipo_valido and not codigo_coincide:
            estado = "REVISION_MANUAL_ETIQUETA"
        else:
            estado = "RECHAZADA_OBJETO_NO_VALIDO"

    except (ClientError, BotoCoreError, Exception) as exc:
        rek_latency_ms = round((time.perf_counter() - t_rek_start) * 1000.0, 2)
        degradado = True
        motivo_fallback = f"{type(exc).__name__}: {str(exc).splitlines()[0][:180]}"
        estado = "PENDIENTE_REVISION_MANUAL"
        logger.error("Fallback activado en Rekognition (%s): %s", evidencia_id, motivo_fallback)

    # Subir a S3 solo si NO contiene rostro/persona (minimización de datos personales)
    if not alerta_privacidad:
        s3_key = f"evidencias/{req.prestamo_id}/{evidencia_id}.png"
        try:
            s3_client.put_object(
                Bucket=EVIDENCIAS_BUCKET,
                Key=s3_key,
                Body=img_bytes,
                ContentType="image/png",
                ServerSideEncryption="AES256",
                Metadata={
                    "prestamo-id": req.prestamo_id,
                    "codigo-esperado": req.codigo_esperado,
                    "estado": estado,
                },
            )
        except Exception as exc:
            logger.warning("No se pudo subir evidencia a S3: %s", exc)
            s3_key = None

    total_latency_ms = round((time.perf_counter() - t_total_start) * 1000.0, 2)
    _publish_metric("RekognitionLatenciaMs", rek_latency_ms)
    _publish_metric("ValidacionTotalLatenciaMs", total_latency_ms)

    record = {
        "evidencia_id": evidencia_id,
        "prestamo_id": req.prestamo_id,
        "codigo_esperado": req.codigo_esperado,
        "codigo_detectado": codigo_detectado or "NO_DETECTADO",
        "codigo_coincide": codigo_coincide,
        "es_equipo_valido": es_equipo_valido,
        "alerta_privacidad": alerta_privacidad,
        "estado": estado,
        "degradado": degradado,
        "motivo_fallback": motivo_fallback or "NONE",
        "imagen_sha256_prefix": img_sha256,
        "s3_key": s3_key or "NO_ALMACENADA_POR_PRIVACIDAD",
        "rekognition_latency_ms": rek_latency_ms,
        "total_latency_ms": total_latency_ms,
        "top_labels": labels_detectadas[:6],
        "textos_detectados": [t["texto"] for t in textos_detectados if t["tipo"] == "LINE"][:6],
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    record["saved_to_dynamodb"] = _save_dynamo(record)
    return record
