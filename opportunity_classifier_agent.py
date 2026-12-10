"""
agents/opportunity_classifier_agent.py — Agent رقم 3: تصنيف الوضع المالي ونظام الحضور
المسؤولية: قراءة وصف الفرصة وتحديد (مالي: بتاخد/مجاني/بتدفع/غير محدد) + (أونلاين/أوفلاين/هايبرد).
لا يحذف أي فرصة أبداً؛ التصنيف معلومة فقط.
"""
import re
import config, llm
from schemas import Opportunity, Classification

# كلمات دالة (إنجليزي + عربي). الترتيب مهم: نبدأ بالمجاني الصريح لتفادي الخلط مع "paid".
FREE = r"unpaid|free internship|free online|free remote|free training|no fee|free of charge|free program|volunteer|مجاني|بدون رسوم|تطوعي"
FEE = r"program fee|tuition|enrollment fee|registration fee|participants pay|pay a fee|fee of|رسوم|مصاريف"
PAID = r"\bpaid\b|stipend|salary|monthly allowance|مكافأة|راتب|بدل"
HYBRID = r"hybrid|هايبرد"
ONLINE = r"\bremote\b|\bonline\b|virtual|عن بعد|أونلاين"
OFFLINE = r"on-?site|in-?person|at our office|offline|حضوري"


def _rules(o: Opportunity) -> Classification:
    t = f"{o.title} {o.description} {o.location_text}".lower()
    if re.search(FREE, t):
        fin, why = "free", "Listing states it is free or unpaid with no fee"
    elif re.search(FEE, t):
        fin, why = "student_pays_fee", "Listing mentions a fee paid by the student"
    elif re.search(PAID, t):
        fin, why = "paid_to_student", "Listing mentions a stipend, salary or allowance"
    else:
        fin, why = "unspecified", "Compensation is not clearly stated"
    if re.search(HYBRID, t):
        mode = "Hybrid"
    elif re.search(ONLINE, t):
        mode = "Online"
    elif re.search(OFFLINE, t) or o.location_text:
        mode = "Offline"
    else:
        mode = "Online"
    place = "" if mode == "Online" else o.location_text
    return Classification(financial=fin, financial_reason=why, mode=mode, place=place, student_friendly=True)


def classify(o: Opportunity) -> Classification:
    if config.LLM_CLASSIFY:
        d = llm.ask_json("Classify an internship. Keys: financial(paid_to_student|free|student_pays_fee|unspecified), "
                         "financial_reason(short English), mode(Online|Offline|Hybrid), place, student_friendly(bool).",
                         o.model_dump_json())
        try:
            if d:
                d.setdefault("place", o.location_text)
                return Classification(**d)
        except Exception:
            pass   # Fallback للقواعد
    return _rules(o)
