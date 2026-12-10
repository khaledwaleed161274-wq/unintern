"""
schemas.py — نماذج البيانات الصارمة (Pydantic v2)
المسؤولية: تعريف شكل كل البيانات التي تتبادلها الـ Agents والـ API والواجهة.
أي بيانات تدخل أو تخرج من النظام لازم تمر على واحد من هذه النماذج.
"""
from typing import Literal, Optional
from pydantic import BaseModel, Field

# ---------- القيم المسموحة (Enums نصية) ----------
Financial = Literal["paid_to_student", "free", "student_pays_fee", "unspecified"]
Mode = Literal["Online", "Offline", "Hybrid"]
Badge = Literal["In Your Zone", "Adjacent Match", "General Explore"]
TrackStatus = Literal["Saved", "Prepared", "Applied"]


# ---------- بيانات السيرة الذاتية (مدخلات CV Builder) ----------
class TrainingItem(BaseModel):
    org: str = ""
    title: str
    duration: str = ""
    description: str = ""


class Education(BaseModel):
    university: str = ""
    city: str = ""
    degree: str = "Bachelor's"
    major: str = ""
    grad_year: str = ""


class LanguageSkill(BaseModel):
    name: str
    level: str = ""


class CVInput(BaseModel):
    full_name: str
    phone: str = ""
    email: str = ""
    linkedin: str = ""
    city: str = ""
    military_status: Optional[str] = None      # اختياري
    target_role: str = ""
    education: Education = Field(default_factory=Education)
    training: list[TrainingItem] = []
    technical_skills: dict[str, list[str]] = {}  # {"Programming": ["Python"]}
    soft_skills: list[str] = []
    languages: list[LanguageSkill] = []
    summary: str = ""                          # لو فاضي يتولد من البيانات الحقيقية فقط


# ---------- بروفايل الطالب (الصيغة الموحدة التي تستخدمها كل الـ Agents) ----------
class StudentProfile(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    university: str = ""
    major: str = ""
    target_role: str = ""
    skills: list[str] = []
    soft_skills: list[str] = []
    languages: list[str] = []
    interests: list[str] = []                  # المجال المختار في Quick Start (بدون CV)
    training: list[TrainingItem] = []
    summary: str = ""
    cv_path: Optional[str] = None


# ---------- الفرص ----------
class Opportunity(BaseModel):
    id: str
    title: str
    company: str
    description: str
    url: str = ""
    location_text: str = ""
    source: str = "seed"            # من أي مصدر جت الفرصة
    last_seen: str = ""             # آخر مرة ظهرت في مصدر (ISO)


class Classification(BaseModel):
    financial: Financial
    financial_reason: str
    mode: Mode
    place: str = ""
    student_friendly: bool = True


class Proximity(BaseModel):
    badge: Badge
    message: str


class EnrichedOpportunity(Opportunity):
    classification: Classification
    proximity: Proximity
    status: Optional[TrackStatus] = None   # حالة المتابعة، لا تخفي الفرصة أبداً


# ---------- طلبات/ردود الـ API ----------
class OpportunityRef(BaseModel):
    opportunity_id: str


class ApplicationResult(BaseModel):
    cover_letter: str
    summary_suggestion: str
    used_llm: bool


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    opportunity_id: Optional[str] = None


class ChatReply(BaseModel):
    reply: str
    used_llm: bool
    declined: bool = False          # True when the question was outside the internship scope


class ApplyPrepResult(BaseModel):
    opportunity_id: str
    tailored_summary: str = ""
    url: str
    copy_fields: dict[str, str]
    cover_letter: str
    cv_path: Optional[str]
    steps: list[str]
    requires_human_review: bool = True        # دائماً True: لا إرسال بدون مراجعة الطالب


# ---------- Quick Start / Sync / Tracking / Compare ----------
class QuickStart(BaseModel):
    field: str = ""                 # فارغ = Any


class SyncResult(BaseModel):
    added: int
    total: int
    last_sync: str
    errors: list[str] = []
    via: str = ""                   # search_api | sources | sources_fallback | failed


class TrackRequest(BaseModel):
    opportunity_id: str
    status: Optional[TrackStatus] = None   # None = Clear


class CompareRequest(BaseModel):
    ids: list[str] = Field(min_length=2, max_length=3)
