"""
agents/apply_prep_agent.py — Agent: One-Click Application Pack
المسؤولية: تجميع كل ما يحتاجه الطالب (Tailored Summary + Cover Letter + بيانات للنسخ + CV + رابط + خطوات)
مع نقطة توقف إجبارية للمراجعة البشرية (Human-in-the-Loop): النظام لا يضغط Submit أبداً.
"""
from schemas import StudentProfile, Opportunity, ApplyPrepResult


def prepare(p: StudentProfile, o: Opportunity, cover_letter: str, tailored_summary: str) -> ApplyPrepResult:
    fields = {"Full name": p.full_name, "Email": p.email, "Phone": p.phone, "City": p.city,
              "University": p.university, "Major": p.major}
    steps = ["Open the application page.",
             "Copy your details from the list and paste them into the form.",
             "Upload your CV and paste the cover letter.",
             "Review every field yourself, then press Submit manually. UniIntern Hub never submits for you."]
    return ApplyPrepResult(opportunity_id=o.id, url=o.url, tailored_summary=tailored_summary,
                           copy_fields={k: v for k, v in fields.items() if v}, cover_letter=cover_letter,
                           cv_path=p.cv_path, steps=steps, requires_human_review=True)


def open_form_for_review(url: str):
    """اختياري (Playwright): يفتح المتصفح على النموذج ويتوقف. لا يضغط إرسال إطلاقاً."""
    from playwright.sync_api import sync_playwright   # import متأخر لأن الحزمة اختيارية
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(url)
        input("Review the form in the browser, then press Enter here to close it (nothing is submitted).")
        browser.close()
