"""
Configuration for Angola Newspaper Agent.
Reads sensitive values from environment variables.
"""
import os

# ── Newspaper credentials ──────────────────────────────────────────────────
NEWSPAPER_URL = "https://jornaldeangola.ao/area-reservada/assinaturas"
NEWSPAPER_LOGIN = os.environ.get("ANGOLA_NEWSPAPER_LOGIN", "jade.wenjing@gmail.com")
NEWSPAPER_PASSWORD = os.environ.get("ANGOLA_NEWSPAPER_PASSWORD", "")

# ── OpenAI (GPT-4o) ────────────────────────────────────────────────────────
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")

# ── Google Gemini (alternative) ────────────────────────────────────────────
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# Which LLM to use for OCR+translation: "openai" | "gemini"
TRANSLATION_BACKEND = os.environ.get("TRANSLATION_BACKEND", "openai")

# ── Email ──────────────────────────────────────────────────────────────────
EMAIL_RECIPIENT = os.environ.get("EMAIL_RECIPIENT", "wen.jing@profundoqfz.com")
EMAIL_SENDER = os.environ.get("EMAIL_SENDER", "")          # e.g. alerts@yourdomain.com
EMAIL_SENDER_PASSWORD = os.environ.get("EMAIL_SENDER_PASSWORD", "")
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))

# ── Scheduling ─────────────────────────────────────────────────────────────
# 4 PM Beijing time = 08:00 UTC (UTC+8)
SCHEDULE_HOUR_UTC = int(os.environ.get("SCHEDULE_HOUR_UTC", "8"))
SCHEDULE_MINUTE_UTC = int(os.environ.get("SCHEDULE_MINUTE_UTC", "0"))
# Retry 2 hours later if no new edition detected
RETRY_DELAY_HOURS = 2

# ── Keyword list (oil & gas tenders in Portuguese) ─────────────────────────
# Based on common O&G procurement terms. Extend via KEYWORDS_EXTRA env var
# (comma-separated).
OIL_GAS_KEYWORDS = [
    # Core industry terms
    "petróleo",
    "gás",
    "gás natural",
    "hidrocarbonetos",
    "refinaria",
    "upstream",
    "downstream",
    "offshore",
    "onshore",
    "exploração",
    "produção",
    "perfuração",
    "poço",
    "oleoduto",
    "gasoduto",
    "plataforma",
    "FPSO",
    "LNG",
    "GNL",
    "combustível",
    # Procurement / tender terms
    "concurso público",
    "concurso limitado",
    "consulta de preços",
    "ajuste direto",
    "licitação",
    "contratação",
    "aquisição",
    "fornecimento",
    "prestação de serviços",
    "empreitada",
    "obra",
    "manutenção",
    "serviços técnicos",
    "equipamento",
    "materiais",
    # Companies / entities active in Angola
    "Sonangol",
    "TotalEnergies",
    "BP Angola",
    "ENI",
    "Chevron",
    "ExxonMobil",
    "Azule Energy",
    "MINPET",
    "ANPG",
]

# Allow extra keywords injected at runtime
_extra = os.environ.get("KEYWORDS_EXTRA", "")
if _extra:
    OIL_GAS_KEYWORDS += [k.strip() for k in _extra.split(",") if k.strip()]
