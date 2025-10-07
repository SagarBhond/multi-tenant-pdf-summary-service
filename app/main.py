import os
import uuid
import subprocess
import json
from datetime import datetime
from fastapi import FastAPI, File, UploadFile, Form, HTTPException, Depends, Header
from fastapi.responses import JSONResponse
from utils.pdf_utils import extract_text_from_pdf_bytes
from utils.llm import summarize_text
from utils.db import (
    get_tenant_record, save_master_tenant,
    connect_tenant_pg, ensure_tenant_table, insert_document
)
import boto3

app = FastAPI(title="Multi-Tenant PDF Summary Service")

# --- Auth ---
API_TOKEN = os.getenv("API_TOKEN", "supersecret-token")
def verify_token(x_api_token: str = Header(None)):
    if API_TOKEN and x_api_token != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid token")

# --- S3 / MinIO ---
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "minioadmin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "minioadmin")
S3_BUCKET = os.getenv("S3_BUCKET", "pdf-storage")

s3 = boto3.client(
    "s3",
    endpoint_url=S3_ENDPOINT,
    aws_access_key_id=S3_ACCESS_KEY,
    aws_secret_access_key=S3_SECRET_KEY,
)

def ensure_bucket():
    try:
        s3.head_bucket(Bucket=S3_BUCKET)
    except Exception:
        s3.create_bucket(Bucket=S3_BUCKET)

def upload_pdf_to_s3(file_bytes: bytes, filename: str) -> str:
    ensure_bucket()
    key = f"{uuid.uuid4()}-{filename}"
    s3.put_object(Bucket=S3_BUCKET, Key=key, Body=file_bytes, ContentType="application/pdf")
    return f"{S3_ENDPOINT}/{S3_BUCKET}/{key}"

@app.post("/upload", dependencies=[Depends(verify_token)])
async def upload(tenantName: str = Form(...), file: UploadFile = File(...)):
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDFs supported")

    file_bytes = await file.read()
    filename = file.filename

    # Check tenant
    tenant = get_tenant_record(tenantName)
    if tenant is None:
        # Create tenant DB via Terraform
        terraform_dir = os.path.join(os.getcwd(), "terraform_templates", "tenant_db")
        tenant_dbname = f"tenant_{tenantName.lower()}"
        tenant_user = f"user_{tenantName.lower()}"
        tenant_password = uuid.uuid4().hex[:12]

        tfvars = {
            "pg_host": os.getenv("CENTRAL_PG_HOST", "postgres"),
            "pg_port": int(os.getenv("CENTRAL_PG_PORT", 5432)),
            "pg_admin_user": os.getenv("CENTRAL_PG_ADMIN_USER", "postgres"),
            "pg_admin_password": os.getenv("CENTRAL_PG_ADMIN_PASSWORD", "postgres"),
            "tenant_dbname": tenant_dbname,
            "tenant_username": tenant_user,
            "tenant_password": tenant_password
        }
        tfvars_path = os.path.join(terraform_dir, f"{tenantName}.tfvars.json")
        with open(tfvars_path, "w") as f:
            json.dump(tfvars, f)

        subprocess.check_call(["terraform", "init"], cwd=terraform_dir)
        subprocess.check_call(["terraform", "apply", "-auto-approve", f"-var-file={tfvars_path}"], cwd=terraform_dir)

        save_master_tenant(tenantName, {
            "pg_dbname": tenant_dbname,
            "pg_user": tenant_user,
            "pg_password": tenant_password,
            "created_at": datetime.utcnow()
        })
        tenant = get_tenant_record(tenantName)

    # Extract + Summarize
    text = extract_text_from_pdf_bytes(file_bytes)
    summary = summarize_text(text)
    pdf_url = upload_pdf_to_s3(file_bytes, filename)

    conn = connect_tenant_pg(
        os.getenv("CENTRAL_PG_HOST", "postgres"),
        int(os.getenv("CENTRAL_PG_PORT", 5432)),
        tenant["pg_dbname"],
        tenant["pg_user"],
        tenant["pg_password"]
    )
    ensure_tenant_table(conn)
    inserted = insert_document(conn, filename, text, summary, pdf_url)
    return {"status": "ok", "tenant": tenantName, "doc_id": inserted[0], "uploaded_at": str(inserted[1])}
