"""
agents/cv_builder_agent.py — Agent رقم 1: بناء السيرة الذاتية من الصفر
المسؤولية:
  - يستقبل بيانات الطالب (CVInput) ويكتب Summary حقيقي من بياناته فقط (بدون اختلاق)
  - يولّد ملف PDF متوافق مع ATS (عمود واحد، خطوط عادية، عناوين قياسية)
  - يرجع (مسار الـ PDF، StudentProfile) لتستخدمه باقي الـ Agents
"""
import re
from pathlib import Path
from fpdf import FPDF
import config, llm
from schemas import CVInput, StudentProfile


# ---------- 1) كتابة الـ Summary ----------
def _template_summary(cv: CVInput) -> str:
    """Summary بقالب ثابت يعتمد على البيانات المدخلة فقط (آمن 100%)."""
    e = cv.education
    skills = [s for group in cv.technical_skills.values() for s in group][:6]
    parts = [f"{e.major} student at {e.university}".strip() if e.major or e.university else "University student"]
    if e.grad_year:
        parts[0] += f" (expected graduation {e.grad_year})"
    s = parts[0] + "."
    if skills:
        s += " Skills include " + ", ".join(skills) + "."
    if cv.training:
        s += f" Completed {len(cv.training)} training program(s)/project(s)."
    if cv.target_role:
        s += f" Seeking an internship as {cv.target_role}."
    return s


def _build_summary(cv: CVInput) -> str:
    if cv.summary.strip():
        return cv.summary.strip()
    base = _template_summary(cv)
    # تحسين الصياغة بالنموذج (اختياري) مع منع الاختلاق صراحةً
    data = llm.ask_json("You polish CV summaries. Use ONLY facts in the input. Never invent skills, "
                        "certificates or experience. Max 50 words. Return {\"summary\": \"...\"}.",
                        cv.model_dump_json())
    out = (data or {}).get("summary")
    return out if isinstance(out, str) and out.strip() else base


# ---------- 2) توليد الـ PDF ----------
class _Pdf(FPDF):
    """PDF بسيط. لو في خط TTF (للعربي) نستخدمه، وإلا Helvetica مع تنظيف الحروف."""
    def __init__(self):
        super().__init__()
        self.custom = False
        p = config.PDF_FONT_PATH
        if p and Path(p).exists():
            self.add_font("U", "", p)
            try:
                self.set_text_shaping(True)
            except Exception:
                pass
            self.custom = True

    def f(self, bold=False, size=10):
        if self.custom:
            self.set_font("U", "", size)
        else:
            self.set_font("Helvetica", "B" if bold else "", size)

    def t(self, s: str) -> str:
        return s if self.custom else s.encode("latin-1", "replace").decode("latin-1")

    def section(self, title: str):
        self.ln(3)
        self.f(True, 11)
        self.cell(0, 6, self.t(title.upper()), new_x="LMARGIN", new_y="NEXT")
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)
        self.f(False, 10)

    def para(self, s: str, bold=False):
        self.f(bold, 10)
        self.multi_cell(0, 5, self.t(s), new_x="LMARGIN", new_y="NEXT")


def _render_pdf(cv: CVInput, summary: str, out: Path):
    pdf = _Pdf()
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()
    # Header
    pdf.f(True, 20); pdf.cell(0, 9, pdf.t(cv.full_name), new_x="LMARGIN", new_y="NEXT")
    if cv.target_role:
        pdf.para(cv.target_role, True)
    contact = " | ".join(x for x in [cv.phone, cv.email, cv.linkedin, cv.city, cv.military_status or ""] if x)
    pdf.para(contact)
    # Summary
    pdf.section("Summary"); pdf.para(summary)
    # Education
    e = cv.education
    pdf.section("Education")
    pdf.para(f"{e.university} - {e.city}".strip(" -"), True)
    pdf.para(f"{e.degree} in {e.major} | Expected graduation: {e.grad_year}")
    # Training Experience
    if cv.training:
        pdf.section("Training Experience")
        for t in cv.training:
            pdf.para(" - ".join(x for x in [t.title, t.org, t.duration] if x), True)
            if t.description:
                pdf.para(t.description)
            pdf.ln(1)
    # Technical Skills
    if cv.technical_skills:
        pdf.section("Technical Skills")
        for cat, items in cv.technical_skills.items():
            pdf.para(f"{cat}: {', '.join(items)}")
    # Soft Skills
    if cv.soft_skills:
        pdf.section("Soft Skills"); pdf.para(", ".join(cv.soft_skills))
    # Languages
    if cv.languages:
        pdf.section("Language Competencies")
        pdf.para(", ".join(f"{l.name} ({l.level})" if l.level else l.name for l in cv.languages))
    pdf.output(str(out))


# ---------- 3) الدالة الرئيسية ----------
def build_cv(cv: CVInput) -> tuple[str, StudentProfile]:
    summary = _build_summary(cv)
    safe = re.sub(r"[^A-Za-z0-9]+", "_", cv.full_name).strip("_") or "student"
    out = config.OUTPUT_DIR / f"CV_{safe}.pdf"
    _render_pdf(cv, summary, out)
    profile = StudentProfile(
        full_name=cv.full_name, email=cv.email, phone=cv.phone, city=cv.city,
        university=cv.education.university, major=cv.education.major, target_role=cv.target_role,
        skills=[s for g in cv.technical_skills.values() for s in g], soft_skills=cv.soft_skills,
        languages=[l.name for l in cv.languages], training=cv.training, summary=summary, cv_path=str(out))
    return str(out), profile
