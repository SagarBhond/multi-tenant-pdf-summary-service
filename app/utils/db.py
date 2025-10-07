import os
import psycopg2
from pymongo import MongoClient
from datetime import datetime

MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017")
mongo = MongoClient(MONGO_URI)
master_db = mongo["master_db"]

TENANT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS documents (
    id SERIAL PRIMARY KEY,
    filename TEXT,
    extracted_text TEXT,
    summary TEXT,
    pdf_url TEXT,
    uploaded_at TIMESTAMPTZ DEFAULT now()
);
"""

def get_tenant_record(tenantName: str):
    return master_db.tenants.find_one({"tenantName": tenantName})

def save_master_tenant(tenantName: str, info: dict):
    info["tenantName"] = tenantName
    info["created_at"] = datetime.utcnow()
    master_db.tenants.insert_one(info)

def connect_tenant_pg(host, port, dbname, user, password):
    return psycopg2.connect(host=host, port=port, dbname=dbname, user=user, password=password)

def ensure_tenant_table(conn):
    with conn.cursor() as cur:
        cur.execute(TENANT_TABLE_SQL)
    conn.commit()

def insert_document(conn, filename, text, summary, pdf_url):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO documents (filename, extracted_text, summary, pdf_url) VALUES (%s,%s,%s,%s) RETURNING id, uploaded_at",
            (filename, text, summary, pdf_url)
        )
        result = cur.fetchone()
    conn.commit()
    return result
