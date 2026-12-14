import os
from dotenv import load_dotenv
from supabase import create_client
from werkzeug.security import generate_password_hash

load_dotenv()

supabase_url = os.environ.get("SUPABASE_URL")
supabase_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
teacher_email = os.environ.get("TEACHER_EMAIL", "").strip().lower()
teacher_password = os.environ.get("TEACHER_PASSWORD", "")

if not all([supabase_url, supabase_key, teacher_email, teacher_password]):
    raise RuntimeError("Required settings are missing from .env")

supabase = create_client(supabase_url, supabase_key)

existing = (
    supabase.table("teacher_credentials")
    .select("id")
    .eq("id", 1)
    .limit(1)
    .execute()
)

if existing.data:
    print("Teacher credentials already exist. No changes made.")
else:
    supabase.table("teacher_credentials").insert({
        "id": 1,
        "email": teacher_email,
        "password_hash": generate_password_hash(teacher_password)
    }).execute()

    print("Teacher credentials securely saved in Supabase.")