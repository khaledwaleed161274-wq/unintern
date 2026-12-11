"""
agents/cv_parser_agent.py — Agent رقم 2: قراءة وتحليل CV موجود
المسؤولية: استخراج النص من PDF (أو نص مباشر) وتحويله إلى StudentProfile.
الخطة: النموذج أولاً، وإن فشل نستخدم Regex وقائمة مهارات معروفة.
"""
import io
import re
from pypdf import PdfReader
import llm
from schemas import StudentProfile

KNOWN_SKILLS = ["python", "java", "javascript", "sql", "excel", "power bi", "html", "css", "react", "c++",
                "machine learning", "data analysis", "figma", "photoshop", "autocad", "networking",
                "cyber security", "git", "linux", "marketing", "accounting", "seo", "fastapi", "django"]


def extract_text(pdf_bytes: bytes) -> str:
    """يستخرج النص من كل صفحات الـ PDF."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join((p.extract_text() or "") for p in reader.pages)


def _heuristic(text: str) -> StudentProfile:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    phone = re.search(r"\+?\d[\d\s-]{8,14}\d", text)
    low = text.lower()
    skills = [s.title() if len(s) > 3 else s.upper() for s in KNOWN_SKILLS if s in low]
    return StudentProfile(full_name=lines[0] if lines else "", email=email.group(0) if email else "",
                          phone=phone.group(0) if phone else "", skills=skills, summary="")


def parse_cv(text: str) -> StudentProfile:
    data = llm.ask_json(
        "Extract a student profile from this CV text. Keys: full_name,email,phone,city,university,major,"
        "target_role,skills(list),soft_skills(list),languages(list of names),summary. "
        "Use only what is written; leave empty if absent.", text[:6000])
    base = _heuristic(text)
    if data:
        try:
            p = StudentProfile(**{k: v for k, v in data.items() if k in StudentProfile.model_fields and k != "training"})
            # ندمج: لو النموذج ماحدّدش حاجة نكمل من القواعد البسيطة
            p.email = p.email or base.email
            p.phone = p.phone or base.phone
            p.skills = p.skills or base.skills
            p.full_name = p.full_name or base.full_name
            return p
        except Exception:
            pass
    return base
