"""
agents/application_writer_agent.py — Agent رقم 5: Cover Letter + تعديل Summary
المسؤولية: كتابة خطاب تقديم مخصص للفرصة واقتراح Summary معدّل،
مع الالتزام الصارم بعدم اختلاق أي معلومة غير موجودة في بروفايل الطالب.
"""
import llm
from schemas import StudentProfile, Opportunity, ApplicationResult

SYSTEM = ("You write internship cover letters. Use ONLY facts from the student profile. "
          "Never invent skills, certificates, experience or numbers. 150-200 words, professional English. "
          'Return JSON: {"cover_letter": "...", "summary_suggestion": "..."} '
          "(summary_suggestion = 2-sentence CV summary tailored to this internship).")


def _fallback(p: StudentProfile, o: Opportunity) -> ApplicationResult:
    skills = ", ".join(p.skills[:5]) or "my academic background"
    letter = (f"Dear {o.company} Hiring Team,\n\nI am writing to apply for the {o.title} position. "
              f"I am a {p.major or 'university'} student at {p.university or 'my university'}"
              f"{', skilled in ' + skills if p.skills else ''}. "
              f"This opportunity matches my goal of building practical experience"
              f"{' as ' + p.target_role if p.target_role else ''}.\n\n"
              f"I would welcome the chance to contribute and learn with your team. Thank you for your time.\n\n"
              f"Sincerely,\n{p.full_name}")
    summary = (f"{p.major or 'University'} student at {p.university or 'university'} with skills in {skills}. "
               f"Seeking the {o.title} internship at {o.company}.")
    return ApplicationResult(cover_letter=letter, summary_suggestion=summary, used_llm=False)


def write_application(p: StudentProfile, o: Opportunity) -> ApplicationResult:
    d = llm.ask_json(SYSTEM, f"PROFILE: {p.model_dump_json()}\nINTERNSHIP: {o.model_dump_json()}")
    if d and d.get("cover_letter"):
        return ApplicationResult(cover_letter=str(d["cover_letter"]),
                                 summary_suggestion=str(d.get("summary_suggestion", p.summary)), used_llm=True)
    return _fallback(p, o)
