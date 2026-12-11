# UniIntern Hub

منصة لطلاب الجامعات: اكتشاف فرص التدريب وتصنيفها، بناء CV بصيغة PDF، تجهيز Cover Letter، وشات ذكي.

## خريطة الملفات (كل ملف مسؤول عن إيه)
| الملف | المسؤولية |
|---|---|
| `config.py` | كل الإعدادات (النموذج، المسارات، المهلة) |
| `schemas.py` | شكل البيانات الصارم بين الـ Agents والـ API |
| `llm.py` | الاتصال بـ Ollama/السحابة + استخراج JSON + الـ Fallback |
| `agents/cv_builder_agent.py` | بناء CV من الصفر وتوليد PDF متوافق مع ATS |
| `agents/cv_parser_agent.py` | قراءة CV موجود (PDF/نص) وتحويله لبروفايل |
| `agents/opportunity_classifier_agent.py` | تصنيف مالي + أونلاين/أوفلاين/هايبرد |
| `agents/proximity_scorer_agent.py` | شارة القرب بدون استبعاد أي فرصة |
| `agents/application_writer_agent.py` | Cover Letter + اقتراح Summary بدون اختلاق |
| `agents/daily_scout_agent.py` | البحث اليومي عن الفرص الحقيقية (JSON/RSS) + إزالة التكرار + Cache |
| `agents/hub_chat_agent.py` | الشات بسياق البروفايل والفرص |
| `agents/apply_prep_agent.py` | حزمة التقديم + مراجعة بشرية إجبارية |
| `main.py` | سيرفر FastAPI يربط الواجهة بالـ Agents |
| `templates/index.html` + `static/` | الواجهة (هيكل + تنسيق + منطق) |
| `data/internships.json` | 12 فرصة تجريبية وهمية لحين أول مزامنة |
| `data/sources.json` | مصادر البحث اليومي (عدّلها بحرية) |
| `.env.example` | نموذج إعدادات اختيارية |

## التثبيت والتشغيل
```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      Linux/macOS:  source .venv/bin/activate
pip install -r requirements.txt
python main.py          # افتح http://127.0.0.1:8000
```

## تشغيل النموذج (اختياري: المنصة تشتغل بدونه)
**محلي مجاني:** ثبّت Ollama ثم `ollama pull llama3.2` وسيبه شغال، وخلاص.
**سحابي:** اضبط متغيرات البيئة قبل التشغيل:
```bash
# Linux/macOS
export LLM_PROVIDER=openai_compatible CLOUD_API_KEY=your_key CLOUD_MODEL=gpt-4o-mini
# Windows PowerShell
$env:LLM_PROVIDER="openai_compatible"; $env:CLOUD_API_KEY="your_key"
```
**بدون نموذج:** `LLM_PROVIDER=none`. لتفعيل النموذج في التصنيف/القرب: `LLM_CLASSIFY=1` و`LLM_PROXIMITY=1`.

## الـ PDF والعربي
الافتراضي خط Helvetica (ممتاز لـ ATS بالإنجليزي). لو عايز عربي داخل الـ CV:
`pip install uharfbuzz` وحدد خط: `PDF_FONT_PATH=/path/Cairo-Regular.ttf`.

## اختبار سريع
1. افتح الصفحة: تظهر الفرص، جرّب الفلاتر.
2. CV Builder Studio: املأ الخطوات الأربع ونزّل الـ PDF، وشوف شارات القرب اتحدثت.
3. "تجهيز Cover Letter": تظهر الحزمة مع تنبيه المراجعة.
4. الشات: اكتب "عايز فرص مجانية" (يشتغل حتى بدون Ollama).

## التسهيلات اللي بتمنع التعطل
- النموذج واقع أو بطيء؟ `llm.py` يرجع None وكل Agent عنده بديل بالقواعد، مع فترة راحة 30 ثانية.
- JSON بايظ؟ `extract_json` ينضفه ويعيد المحاولة مرة قبل البديل.
- مفيش CV؟ الـ CV Builder أو الرفع، والفرص تظهر كلها في كل الحالات.
- التقديم: المنصة لا ترسل أي شيء؛ المراجعة البشرية إجبارية (`requires_human_review`).

## البحث اليومي والمزامنة
- يعمل تلقائياً كل 24 ساعة (thread خلفي، يفحص كل ساعة) وعند أول تشغيل لو ما حدثتش مزامنة قبل كده، وزر **Sync Now** بالهيدر.
- المصادر في `data/sources.json`: نوع `json` (أي API عام مع `items_path` و`fields`) أو `rss` (RSS/Atom). المصدر الافتراضي المفعّل هو Remotive العام؛ اذكر المصدر وما تزيدش عن بضع طلبات يومياً.
- أول مزامنة ناجحة تستبدل الفرص التجريبية بالحقيقية. فشل مصدر لا يوقف الباقي ولا السيرفر.
- `SCOUT_REQUIRE_KEYWORD=1` يستبعد الوظائف غير التدريبية من المصادر المختلطة فقط؛ ما فيش استبعاد بسبب عدم ملاءمة الطالب.
- الجدولة بتشتغل طالما السيرفر شغال. لتشغيل مستقل عن السيرفر: استدعِ `python -c "from agents.daily_scout_agent import run_sync; print(run_sync())"` من Task Scheduler (Windows) أو cron (Linux/macOS).

## الواجهة
Quick Start بدون CV (المجال يحدّث الشارات، ونظام العمل والدفع يعيدان الترتيب فقط)، Quick Compare لـ 2-3 فرص، حالات Saved/Prepared/Applied، ولا يوجد أي إيموشن.
