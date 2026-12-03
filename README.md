# AlgoXRay

Counterexample-driven debugging and evidence-grounded hints for competitive-programming problems (ICIPS 2026, paper #20).

AlgoXRay runs a student's Python solution (`input()` / `print()`) against a reviewed test package for the problem, finds the smallest input that breaks it, shows the run step by step, and gives a hint whose every claim points to evidence from that run. A teacher can import a new problem statement, review the generated tests, and publish the package for students.

## الصفحات

| الصفحة | لمين | شو فيها |
|---|---|---|
| `/` | الكل | الصفحة الرئيسية: باب للطالب وباب للمعلم |
| `/v4/catalog` | الطالب | يختار مسألة، يلصق حله، يشوف المدخل اللي كسره والتتبّع والتلميح، ويعيد الفحص |
| `/v4/teacher` | المعلم | يستورد نص مسألة، يراجع الفهم والاختبارات، وينشر الحزمة |
| `/v4` | متقدّم | الصفحة الكاملة لكل الأدوات (للتطوير والعرض) |
| `/poster` | — | ملصق المؤتمر |

## التشغيل على Windows

المتطلبات: Python 3.12 و Docker Desktop (Linux containers). الكود بينفّذ جوّا حاوية معزولة.

```powershell
setup.bat                                   # ينشئ .venv ويثبّت الحزمة
.\.venv\Scripts\python.exe tools/prepare_v4_worker.py   # يبني صورة العامل المعزول مرة وحدة
start.bat                                   # يفتح http://127.0.0.1:8000
```

## مزوّدات النماذج

التلميحات والفهم بيمرّوا عبر طبقة مزوّد وحدة (`v4_provider.py`). كل المزوّدات موجودة، وكل واحد بيشتغل إذا مفتاحه موجود:

| المزوّد | المتغيّر |
|---|---|
| Ollama (محلي) | ما بدو مفتاح، `ollama pull qwen2.5-coder:7b` |
| Gemini | `GEMINI_API_KEY` أو `GOOGLE_API_KEY` (انظر [docs/V4_GEMINI_SETUP.md](docs/V4_GEMINI_SETUP.md)) |
| Groq | `GROQ_API_KEY` |
| OpenRouter | `OPENROUTER_API_KEY` |
| Qwen Cloud | `DASHSCOPE_API_KEY` |

النموذج ما بيقرر لحاله: كل ادّعاء بالتلميح لازم يمرّ على بوابة تتحقق منه مقابل التتبّع، والتلميح اللي ما بيمرّ ما بينعرض.

## الاختبارات والبصمات

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe tools/verify_v4_domain_differential.py   # لازم يطبع: Differential domains: 48 cases: 537
```

أدوات القياس والرحلات الكاملة موجودة بـ `tools/` (`verify_dynamic_journey.py`، `dynamic_journey_*.py`، `measure_*.py`).

## هيكل المستودع

- `backend/src/algoxray`: الخادم (FastAPI)، محرّك التنفيذ المعزول، فهم المسائل، توليد الاختبارات، التلميحات.
- `backend/tests`: الاختبارات.
- `web`: صفحات الطالب والمعلم والصفحة المتقدّمة.
- `fixtures/v4_catalog`: كتالوج المسائل الجاهزة.
- `benchmarks/mvp_research`: بيانات التقييم اللي بتعتمد عليها بعض الاختبارات.
- `tools`: الأدوات المستخدمة فعلاً (تحضير العامل، البصمات، الرحلات، القياس، النشر).
- `docs/paper`، `docs/manuscript_draft.*`، `docs/poster.*`: الورقة والملصق.
- `docs/dynamic_engines`: توثيق محرّكات الفهم والتلميح (DE-xx).

## Docker

```bash
docker compose up -d --build     # http://localhost:8000 ، الصحة: /api/health
docker compose down
```

نسخة Compose بتطفي كود الطالب الحر (`ALGOXRAY_CUSTOM_CODE=0`) وبتشتغل بمستخدم غير root ونظام ملفات للقراءة فقط. للعرض الخاص على Dokploy شوف [docs/DOKPLOY_PRIVATE_DEMO.md](docs/DOKPLOY_PRIVATE_DEMO.md). لا تفتح تنفيذ الكود الحر على خادم عام بدون sandbox منفصل.

## الأمان

الخادم بيسمع على 127.0.0.1 بشكل افتراضي، ومضيفات الطلبات محصورة بـ `ALGOXRAY_ALLOWED_HOSTS`. كود الطالب بينفّذ بحاوية بلا شبكة وبحدود وقت وذاكرة.

## النسخة السابقة

هالفرع (`release/final`) نسخة منظّفة. كل شي انشال (الصفحة الكلاسيكية، المحرّك الأول، Option B، الوثائق والنتائج التاريخية) موجود بالوسم `pre-cleanup-2026-12-03`. تفاصيل التنظيف بـ [docs/FINAL_BRANCH_AR.md](docs/FINAL_BRANCH_AR.md).

انظر [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) و [LICENSE](LICENSE).
