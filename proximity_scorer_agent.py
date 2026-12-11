"""
agents/proximity_scorer_agent.py — Agent: قياس القرب بمرونة (بدون استبعاد)
المسؤولية: مقارنة اهتمامات/مهارات الطالب بالفرصة وإعطاء شارة + جملة ربط قصيرة.
الشارات: In Your Zone / Adjacent Match / General Explore. أسوأ نتيجة = General Explore وليست الإخفاء.
يعمل بدون CV: يكفي أن يختار الطالب مجاله في Quick Start.
"""
import re
import config, llm
from schemas import Opportunity, StudentProfile, Proximity

# المجالات المتاحة في Quick Start ومفرداتها (تُستخدم لفهم الفرصة والطالب معاً)
FIELDS = {
    "Software & Web": {"web", "frontend", "backend", "software", "developer", "javascript", "react", "fastapi", "django", "python", "html", "java", "api", "fullstack", "full-stack", "git", "devops"},
    "Data & AI": {"data", "analyst", "analytics", "sql", "machine", "learning", "ai", "ml", "statistics", "python", "excel", "dashboards"},
    "Design & UX": {"design", "ui", "ux", "figma", "graphic", "branding", "photoshop", "product"},
    "Marketing & Content": {"marketing", "content", "seo", "social", "writer", "copy", "media", "campaigns"},
    "Engineering": {"engineering", "mechanical", "industrial", "autocad", "manufacturing", "electrical", "civil", "production"},
    "Business & Finance": {"accounting", "finance", "audit", "hr", "recruiting", "operations", "bookkeeping", "business", "sales"},
    "Cyber Security": {"cyber", "security", "network", "networking", "linux", "soc", "infosec"},
}
# مجالات مجاورة: لو الطالب في مجال، فرص المجالات دي تعتبر Adjacent
ADJACENT = {
    "Data & AI": {"Software & Web", "Business & Finance"}, "Software & Web": {"Data & AI", "Cyber Security", "Design & UX"},
    "Design & UX": {"Software & Web", "Marketing & Content"}, "Marketing & Content": {"Design & UX", "Business & Finance"},
    "Engineering": {"Data & AI"}, "Business & Finance": {"Marketing & Content", "Data & AI"}, "Cyber Security": {"Software & Web"},
}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#-]{2,}", text.lower()))


def fields_of(tokens: set[str]) -> dict[str, set[str]]:
    """المجالات التي تتقاطع مع مجموعة كلمات (والكلمات المتقاطعة نفسها)."""
    return {f: kw & tokens for f, kw in FIELDS.items() if kw & tokens}


def _rules(p: StudentProfile, o: Opportunity) -> Proximity:
    mine = _tokens(" ".join([p.major, p.target_role, *p.skills]))
    my_fields = set(p.interests) | set(fields_of(mine))
    if not my_fields:
        return Proximity(badge="General Explore", message="Pick a field in Quick Start or add a CV to see how this fits you.")
    opp_fields = fields_of(_tokens(f"{o.title} {o.description}"))
    shared = my_fields & set(opp_fields)
    if shared:
        f = sorted(shared)[0]
        kws = ", ".join(sorted(opp_fields[f])[:3])
        return Proximity(badge="In Your Zone", message=f"Matches your {f} focus ({kws}).")
    adj = {a for f in my_fields for a in ADJACENT.get(f, set())} & set(opp_fields)
    if adj:
        a = sorted(adj)[0]
        return Proximity(badge="Adjacent Match", message=f"Related {a} work: a solid starting point to broaden your skills.")
    return Proximity(badge="General Explore", message="A different field you can explore to learn something new.")


def score(p: StudentProfile, o: Opportunity) -> Proximity:
    if config.LLM_PROXIMITY and (p.skills or p.major or p.interests):
        d = llm.ask_json("Compare student profile to internship, be encouraging. Keys: badge "
                         "(In Your Zone|Adjacent Match|General Explore), message (one short English sentence).",
                         f"PROFILE: {p.model_dump_json()}\nINTERNSHIP: {o.model_dump_json()}")
        try:
            if d:
                return Proximity(**d)
        except Exception:
            pass
    return _rules(p, o)
