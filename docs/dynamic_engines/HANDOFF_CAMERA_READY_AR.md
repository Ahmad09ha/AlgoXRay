---
title: "AlgoXRay — تسليم مسار النسخة النهائية للورقة والعرض (camera-ready + demo)"
updated: "2026-11-30 (حوالي 01:30 بتوقيت دمشق)"
branch: "feature/dynamic-engines"
head_commit: "ffac735"
status: "IN_PROGRESS — الخطوة 3.1 خالصة. مسار الورقة والعرض (موعد التسليم يوم واحد) شغّال. الجولة الحية 10 شغّالة"
---

# AlgoXRay — تسليم مسار النسخة النهائية للورقة والعرض

> هاد الملف لحاله كافي لتكمّل الشغل بمحادثة جديدة. ابدأ بالجملة الموجودة بالقسم 11.
> الملف الأقدم `HANDOFF_AR.md` بيضل مرجع لتاريخ المحركات الديناميكية (DE-01..DE-05 والمرحلة 1).

## 1. الهدف الحالي

- الورقة **AlgoX-Ray (ICIPS 2026، رقمها 20)** انقبلت. المراجع #1 قال «poster»، والمراجع #3 قال «Accept with Major Revision».
- **الموعد:** يوم واحد للنسخة النهائية والعرض. حسب قرار المالك بـ 30/11/2026، الساعة 01:10.
- **قرار المالك:** نمشي بمسار الورقة والعرض، ونصلّح Dijkstra (938D). الخطوة 3.3 والمرحلة 2 بيتأجّلوا لبعد المؤتمر.
- **صيغة الورقة:** المالك ما قرر لسا («اتركها لبعدين»). المحتوى عم ينكتب Markdown بـ `docs/paper/AlgoXRay_revision_draft.md`.

### 1.1 شو طلب المراجع #3 (من ملف `Conference_Management_Toolkit_-_View_review.pdf`)

| المطلب | الوضع |
|---|---|
| مسائل وأنواع أخطاء أكتر | جزئياً: 7 مسائل Codeforces جديدة عدّت رحلة كاملة (القسم 5). أنواع الأخطاء الإضافية (mutants) بتطلع من تجربة المقارنة (القسم 7، B) |
| كود طلاب حقيقي | **المالك عنده حلول طلاب حقيقية ورح يرفعها.** لسا ما وصلت |
| مقارنة مع الاختبار العشوائي | السكربت جاهز: `D:/icips-dynamic-runs/compare_baselines.py`، ولسا ما انشغّل |
| كيف بينتتبّع كود الطالب | الجواب مكتوب بمسودة الورقة، القسم 3.4. التتبع حقيقي على كود الطالب بدون تعديل، والتفاصيل بالقسم 4.4 تحت |
| صور للواجهة | لسا ما انعملت. منستعمل `tools/verify_graph_diagram_browser.py` على منفذ تجريبي، **مو 8014** |
| رابط artifact مجهول الهوية | **قرار المالك، لأنو نشر عام.** منجهّز الحزمة، والمالك بينشرها |
| تقصير الورقة وتركيزها على المنفّذ | المسودة مكتوبة، وفيها خانات ⟦…⟧ لسا لازم تنعبّى بالأرقام |
| مراجع ناقصة: Code Hunt/Pex4Fun، Python Tutor، ITAP، CodeHelp، و[8] و[9] مو مذكورين بالنص | **خلص.** المراجع اتحقق منها وانضافت للمسودة كـ [10]–[14] (القسم 4.6) |
| «المولّد فيه النمط يلي بيكشف الخطأ سلفاً» | ما عاد بينطبق، لأنو المولّد عام والمسائل ما شافها النظام قبل |

## 2. بيئة العمل

| العنصر | القيمة |
|---|---|
| المستودع | https://github.com/Hussam-alwan/AlgoXRay، الفرع `feature/dynamic-engines`، مرفوع |
| مجلد العمل | `D:/icips-dynamic-engines`، مفتوح بـ Rider. الوصول بيكون عبر أدوات Rider (`mcp__rider-hussam__*`). طلب الوصول للمجلد عبر device_request_folder_access ما بيزبط |
| Python | `D:/icips-v4/.venv/Scripts/python.exe` مع `PYTHONPATH=D:/icips-dynamic-engines/backend/src` |
| صورة Docker | `sha256:92a069b7123eb1a8878e5942cc20a6b0500aef3fde03bc20f6b45e8ff33ea107` |
| النموذج | Ollama `qwen2.5-coder:7b`، محلي، شغّال |
| نتائج التجارب (برّا Git) | `D:/icips-dynamic-runs/`. المصادر المستوردة بـ `sources/`، وفيها كمان `381A.html` و`445B.html` |
| النسخ المجمّدة | `D:/icips-dynamic-runs/src-<commit>/` (يعني `backend/src` و`tools` من `git archive`) |
| الموقع | `127.0.0.1:8014`، **ما انلمس** |

**ملاحظات عملية مهمة:**
- **القراءة:** `read_file` تبع Rider بيقصّ نص الملفات الطويلة. الأفضل `Get-Content -Encoding UTF8` مع `[Console]::OutputEncoding=[Text.Encoding]::UTF8`.
- **الكتابة:** إعادة توجيه بايثون بـ `>` بـ PowerShell بتخرّب الـ UTF-8. خلّي بايثون يكتب الملف بنفسه، أو استعمل `$env:PYTHONIOENCODING='utf-8'`.
- **رسائل الـ commit:** اكتبها بـ `[IO.File]::WriteAllText(path, msg, (New-Object Text.UTF8Encoding($false)))`. لأنو `Set-Content -Encoding UTF8` بيحط BOM، وهاد صار بـ commit `2ac0448`.
- **تعديل الكود:** كنا منعدّل الملفات بسكربتات بايثون صغيرة (`edit(old,new)` مع تأكيد إنو `old` موجود مرة وحدة بس)، وبنحطها بـ `D:/icips-dynamic-runs/scratch_*.py`.
- **الأوامر الطويلة:** دايماً بالخلفية: `Start-Process ... -RedirectStandardOutput ...` أو ملف `ps1`. ومنتابعها بأوامر أقصر من 90 ثانية.

## 3. قواعد التنفيذ (من المالك، ما بتتغير)

1. **بعد كل خطوة:** الاختبارات المركزة، المجموعة الكاملة، فحص البصمات (لازم تطبع `Differential domains: 48 cases: 537`)، commit، push، وتحديث التقدّم.
2. **التوقف بس عند:** نموذج سحابي أو أكبر، صيغة نشر عامة، دمج أو نشر، حذف، أو تعطّل Docker/Ollama/الشبكة لأكتر من محاولة.
3. **السحابة:** لمرحلة الفهم بس (نص المسألة والأمثلة)، بسقف 20 محاولة باليوم لكل نموذج، ومع عدّاد محاولات مشترك. بهالجلسة **ما انستعملت السحابة أبداً.**
4. **الرحلات:** ما منعدّل الكود وفي رحلة شغالة، ومنشغّل الرحلات دايماً من نسخة مجمّدة (`ALGOXRAY_SRC`).
5. **ممنوع:** الدمج، النشر، تغيير الحزم المخزّنة، ولمس الموقع على 8014، بدون موافقة المالك.
6. **البوابات:** ما منرخّي أي بوابة، ومنبلّغ عن الفشل متل ما هو.

## 4. شو انعمل بهالجلسة

### 4.1 الـ commits بالترتيب (كلها مرفوعة)

| Commit | المحتوى |
|---|---|
| `2ac0448` | **3.1** بوابة التغطية على مستوى البند: `backend/src/algoxray/v4_clause_coverage.py` (جديد)، وربطها بـ `compile_ir`. كمان `tools/measure_clause_coverage.py`، و`backend/tests/test_clause_coverage.py`، وتحديث DE-12 و`MASTER_PLAN.md` |
| `df4f477` | **3.1 متابعة:** تلميحات إصلاح مع «Not represented»، واقتباس أعلام الغراف من الجملة يلي بتصرّح فيها (`cite_graph_flags` و`stating_sentences`) |
| `d1127c0` | **التحضير:** الحالة المولّدة يلي بيتجاوز فيها المرجع الوقت بتنحسب سعة، مو oracle معطّل (`reference_time_capacity_cases`) |
| `ffac735` | **التحضير:** منحتفظ بالاختبار المولّد بس إذا كان في هامش وقت. القاعدة `TIME_HEADROOM = 0.5`: المرجع غير المُتتبَّع لازم ياخد ≤ نص حد العامل |

**الاختبارات عند `ffac735`:** 659 ناجح، 3 متخطاة، 0 فاشل. والبصمات 537/537.

### 4.2 الخطوة 3.1: تصميم البوابة (التفاصيل بـ DE-12، قسم «3.1 implemented»)

- **البنود:** بتنقسم البنود من قسم Input، ومن الجمل يلي فيها «guaranteed / it is known / you may assume / you are given a … graph».
- **متى البند بيحمل قيد:** إذا فيه علاقة (≤ < ≥ > ≠ =)، أو حد بالكلمات («does not exceed 100»، «from 1 to 100»)، أو مقارنة بالكلمات، أو كلمة ضمان (tree، connected، acyclic، directed، no loops/multiple edges/at most one، distinct، permutation، sorted، non-increasing، exactly، at least once)، أو علامة ضمان.
- **الربط:** كل ذرّة بالبند لازم ترتبط بعنصر بالـ manifest. يعني: حد مقتبس بالقيمة والموقع، علاقة، علم غراف أو قائمة، عدد التكرار، قيد يغطيه اقتباسه، أو اقتباس legacy دقيق.
- **البند غير المربوط:** بيوقف المسودة برسالة `Not represented: «البند» (تلميح)`، وهي نفسها بترجع تغذية راجعة للنموذج.
- **ملاحظة النموذج:** بتصير `compiler.model_notes` (للمشغّل) بشرط إنو كل البنود مربوطة، وإنو الملاحظة **بتقول إنو النص ما فيه قيد** («does not provide…»، «not explicitly stated…»)، ومو عن المخرج، وما بتقتبس نص غير مغطّى. أي ملاحظة تانية بتضل توقف المسودة. ضيّقنا القاعدة الأصلية بـ DE-12 هيك، لأنو بصيغتها الكاملة كانت بتضعف البوابة.
- **ضمانات وجود الجواب** («the answer exists») بتنحط بـ `oracle_guarantees` للمشغّل، وما بتوقف.
- **الصياغة النافية والمتساهلة** («may contain loops»، «not necessarily distinct») ما بتعتبر ضمان. ونطاقات الفهارس `(1 ≤ i ≤ n)` بتتجاهل. وعبارات «that is / i.e. / more formally» بتعيد صياغة يلي قبلها لآخر الجملة.
- **اقتباس أعلام الغراف:** إذا العلم محطوط وما إله اقتباس صحيح، المترجم بيقتبسه من جملة Input أو جملة الضمان يلي بتصرّح فيه بكلماتها. أبداً ما بيقتبس من صياغة نافية أو متساهلة.
- **الاختبارات:** 23 اختبار، و12 خطأ مزروع عمداً بالموديول انمسكوا كلهم (`D:/icips-dynamic-runs/scratch_mut31.py`).

### 4.3 التحضير وDijkstra

- **سبب وقوف 938D:** العامل بيشتغل بـ `--cpus 0.5`، و128 MB، وحد ثانية وحدة. الحل المرجعي لـ Dijkstra على n≈51k بيقرب من الحد، فكانت أي مهلة منتهية توقف كل التحضير بـ `oracle_unavailable`.
- **الإصلاح العام:** هو امتداد لقرار السعة (توليد ضمن السعة) ليشمل الوقت. الحالة المولّدة الاختيارية بتنحسب سعة إذا (أ) المرجع تجاوز الوقت، أو (ب) أخد أكتر من نص الحد. والحالات المنشورة والمرجعية والثابتة بتضل توقف التحضير إذا تجاوزت. كلشي بينسجّل بـ `quality.reference_time_capacity_cases`.

### 4.4 كيف بينتتبّع كود الطالب (للورقة)

- **العزل:** الكود بينفَّذ بدون أي تعديل، جوّا Docker: `--network none --read-only --cap-drop ALL --security-opt no-new-privileges --user 10001:10001 --memory 128m --cpus 0.5 --pids-limit 32`، مع tmpfs بحجم 8m. المرجع: `v4_isolation.docker_command`.
- **التتبع:** الـ bootstrap ثابت (`GUEST`)، وبيركّب `sys.settrace` على `submission.py` بس. بيسجّل أحداث call وline وreturn وexception، مع معرّفات الإطارات، ولقطات محدودة من المتغيرات المحلية (قيم بسيطة، ومجموعات لحد 24 عنصر بعمق 2). السقف `trace_limit ≤ 256` حدث، و180 KB.
- **الحكم والتوقيت:** بيصيروا بتشغيل منفصل غير مُتتبَّع (`benchmark_uninstrumented`).
- **قيم الرؤوس المرسومة** (`vertex_overlays`) بتنختار من شكل القائمة وتغيّرها بس، مو من أسماء المتغيرات.

### 4.5 المستورد (3.3، مؤجّلة)

- **381A:** المستورد **ما ضيّع شي.** صفحة Codeforces نفسها ما فيها `n` بـ «The second line contains space-separated numbers». هاد تصحيح لـ `HANDOFF_AR.md`.
- **445B:** الحدود `1 ≤ n ≤ 50, 0 ≤ m ≤ n(n-1)/2` موجودة كصورة `<img class="tex-formula">` **بدون alt**، فما فيها نص نسترجعه.
- **التصميم الجاهز لـ 3.3:** `Parser` بـ `v4_authoring.py` بيحط نص الـ alt إذا موجود، وإلا بيحط `[formula image not transcribed]` مع سطر بـ limitations. وبوابة التغطية بتوقف أي جملة Input أو ضمان فيها هالعلامة، مع تلميح «لازم المشغّل يعطي النص». وبعدين بنعيد استيراد الـ 18 مسألة بكاش منفصل، ومنقارن.

### 4.6 المراجع يلي اتحقق منها (انضافت للمسودة)

- [10] Bishop, Horspool, Xie, Tillmann, de Halleux — Code Hunt: Experience with Coding Contests at Scale — ICSE (JSEET) 2015, pp. 398–407.
- [11] Tillmann, de Halleux, Xie, Gulwani, Bishop — Teaching and Learning Programming and Software Engineering via Interactive Gaming (Pex4Fun) — ICSE 2013.
- [12] Guo — Online Python Tutor — SIGCSE 2013, pp. 579–584, DOI 10.1145/2445196.2445368.
- [13] Rivers, Koedinger — Data-Driven Hint Generation in Vast Solution Spaces (ITAP) — IJAIED 27(1):37–64, 2017, DOI 10.1007/s40593-015-0070-z.
- [14] Liffiton, Sheese, Savelka, Denny — CodeHelp — Koli Calling 2023, DOI 10.1145/3631802.3631830.

## 5. النتائج المقاسة لهلق

### 5.1 فحص البوابة بدون نموذج (`tools/measure_clause_coverage.py`، الناتج `D:/icips-dynamic-runs/cov31-g.json`)

- **الـ 48 manifest التاريخية:** **0** حزمة موافَق عليها انوقفت. بس حزمة مرحلية وحدة (136A) انوقفت على «It is guaranteed that each friend received exactly one gift»، لأنها ممثّلة بـ unique وmax_from بس مو مقتبسة.
- **إعادة ترجمة ردود النموذج المسجّلة** (run6–run7، graph-run4–6، cloud-gptoss4): كل مسودة بتعدّي بتولّد **0** مدخلات غير قانونية، و**0** probes مقبولة. و938D بتضل موقوفة على «vi ≠ ui» متل ما طالب DE-12.
- **ثغرة لقيناها وسكّرناها قبل الـ commit:** نسخة أولى من البوابة خلّت 825E تعدّي مع 8/18 مدخل غير قانوني، لأنو «You are given a directed acyclic graph» ما كانت مقروءة.

### 5.2 الرحلات الحية (Qwen 7B محلي، من نسخ مجمّدة)

| الجولة | النسخة | DE-05 | الغراف |
|---|---|---|---|
| قبل الجلسة (run6، graph-run5) | — | 4/10 | 1/8 |
| run7 + graph-run6 | `2ac0448` | **5/10** (492B، 520A، 1030A، 1335A، **486A** جديدة) | 1/8 (862B) |
| run8 + graph-run8 (بالتوازي) | `df4f477` | 5/10 (نفس المسائل) | 0/8: 862B وقفت بـ infrastructure، و825E و938D بـ oracle_unavailable. السبب الضغط |
| graph-run8-solo (لحالهم) | `df4f477` | — | **862B ✓ و825E ✓**، و938D بـ oracle_unavailable |
| graph-run9-938D (لحالها) | `d1127c0` | — | 938D: التحضير خلص (7 اختبارات)، والحل الغلط انكشف على `2 1 / 1 2 1 / 1 10` مع 53 حدث تتبع وغراف مرسوم. بس الحل الصحيح طلع **inconclusive**، والأداة بتسمّيه `false_accusation` بقاعدتها الصارمة |
| **graph-run10 + run10 (واحد واحد)** | `ffac735` | **شغّالة** | **شغّالة** |

- بكل الجولات: ولا مدخل غير قانوني وصل للتحضير، وولا اتهام فعلي لحل صحيح.
- 938D وقفت بالـ inconclusive، والأداة بتعدّها فشل.
- **الحصيلة لهلق:** 7 رحلات كاملة على 18 مسألة جديدة. DE-05 خمسة (492B، 520A، 1030A، 1335A، 486A)، والغراف اتنين (862B، 825E).

### 5.3 العوائق الباقية (من آخر جولة كاملة)

- **25A:** ضمان الزوجية مو ممثّل. الـ 7B ما بيكتب القيد.
- **381A:** «distinct» مو ممثّل، و`length_from` مو مقتبس.
- **69A و141A و785A:** اقتباسات حدود أو choices مرفوضة.
- **601A:** الـ 7B صار يحط `simple` بعد التلميح، بس اقتباسه «at most one railway» ما بيطابق `GRAPH_WORDS["simple"]` (يلي فيه «at most one edge» بس). هاد إصلاح عام صغير ممكن نعمله بعدين.
- **690C2:** الضمان «valid» بالإشارة لنسخة أسهل من المسألة.
- **445B:** صورة صيغة بدون alt، وكمان علاقة `x < y` بين أطراف الضلع.
- **580C:** اقتباس `cats.max` ناقص.
- **977E:** بتعتمد على اقتباس النموذج.

## 6. شو شغّال هلق

- **الجولة:** `D:/icips-dynamic-runs/run10.ps1` بتشغّل الغراف ثم DE-05 واحد واحد (`--parallel 1`) من `src-ffac735`.
- **المخرجات:** `graph-run10/` و`run10/` مع ملفات `.txt` و`.err`. ولما تخلص بينكتب الملف `run10.done`.
- **للمتابعة:** `D:/icips-dynamic-runs/scratch_rows_g10.py` بيطبع حالة كل مسألة. ولـ run10 بدّل المسار بالسكربت.

## 7. الخطة الباقية (مسار الورقة والعرض)، بالترتيب

| # | الشغل | الحالة | الملاحظة |
|---|---|---|---|
| A | قراءة نتائج run10 وgraph-run10، وتعبئة جدول الرحلات بالمسودة | بانتظار الجولة | إذا 938D عدّت، Dijkstra بتصير مثال العرض الرئيسي، متل الورقة الأصلية بس على مسألة حقيقية |
| B | **تجربة المقارنة** B0/B1/B5 | السكربت جاهز | `D:/icips-dynamic-runs/compare_baselines.py`، وبعد التجربة بننقله لـ `tools/`. الأمر: `$env:ALGOXRAY_SRC='D:/icips-dynamic-runs/src-ffac735/backend/src'; python compare_baselines.py --rows D:/icips-dynamic-runs/run10 D:/icips-dynamic-runs/graph-run10 --cache D:/icips-dynamic-runs/sources --image <الصورة> --mutants 6 --output D:/icips-dynamic-runs/baselines.json`. بيعيد التحضير (نفس الحدود والنموذج المحلي)، والميزانية N = حجم المجموعة المحضّرة، وB1 عشوائي على 3 seeds، والـ oracle مستقل. **شغّله بعد ما تخلص run10، مو بالتوازي معها** (~30–50 دقيقة) |
| C | **صور الواجهة** لمسار العرض: حل غلط، ثم المدخل يلي بيكسره والتصغير، ثم التتبع والرسم، ثم التلميحات، ثم الأداء | لسا | الأداة `tools/verify_graph_diagram_browser.py` (Edge headless، منفذ تجريبي 18961، مخزن تجريبي). **مو 8014** |
| D | تعبئة مسودة الورقة بالأرقام، والصور، والتقصير | المسودة جاهزة | `docs/paper/AlgoXRay_revision_draft.md`. الصيغة النهائية (Word أو LaTeX) قرار المالك |
| E | **حلول الطلاب الحقيقية** | بانتظار رفعها من المالك | منشغّلهم بنفس المسار على المسائل يلي إلها رحلة كاملة، ومنضيف جدول |
| F | حزمة artifact مجهولة الهوية | لسا | منجهّزها، بس النشر قرار المالك |
| G | (اختياري) إصلاح `GRAPH_WORDS["simple"]` لـ «at most one <noun>» (601A) | لسا | إصلاح عام. لازم بعده اختبارات وبصمات وجولة |

### 7.1 المؤجّل لبعد المؤتمر

- **3.3:** المستورد وعلامة الصيغ الضائعة (القسم 4.5).
- **3.2** قيد الرصيد التراكمي، **3.4** اختيار النموذج (قرار المالك)، **3.5** إعادة كل المجموعات.
- **المرحلة 2** (عائلات الفرز، البحث الثنائي، المجاميع التراكمية، المؤشرين، DP)، **والمرحلة 4** (واجهة المراجعة)، **والمرحلة 5** (165 حالة مؤرشفة، المتصفح، والدمج والنشر بقرار المالك).
- **ملاحظة من المالك:** إذا ممكن، نعمل خطوة «الكود المرجعي كدليل لبنية المدخل» قبل المرحلة 2. لسا ما انوافق عليها رسمياً.

## 8. قرارات معلّقة عند المالك

1. صيغة الورقة النهائية.
2. نشر رابط الـ artifact المجهول.
3. رفع حلول الطلاب الحقيقية.
4. 3.4 اختيار النموذج. هلق منستعمل Qwen 7B المحلي، وما في أي سحابة.
5. استعمال الكود المرجعي كدليل لبنية المدخل.
6. الدمج والنشر (5.3).

## 9. أوامر مفيدة (PowerShell)

```powershell
$env:PYTHONPATH='D:/icips-dynamic-engines/backend/src'; $env:PYTHONIOENCODING='utf-8'
# المجموعة الكاملة (بالخلفية)
& D:/icips-v4/.venv/Scripts/python.exe -m pytest D:/icips-dynamic-engines/backend/tests -q -p no:cacheprovider
# البصمات (537)
& D:/icips-v4/.venv/Scripts/python.exe D:/icips-dynamic-engines/tools/verify_v4_domain_differential.py --data D:/icips-deep-preparation/results --sources D:/icips-deep-preparation/results/corpus40-sources --output D:/icips-dynamic-runs/diff.json --compare D:/icips-problem-v3/results/composed-lifecycle-differential.json
# فحص البوابة بدون نموذج (تاريخي + إعادة ترجمة ردود مسجّلة)
& D:/icips-v4/.venv/Scripts/python.exe -u D:/icips-dynamic-engines/tools/measure_clause_coverage.py --data D:/icips-deep-preparation/results --sources D:/icips-deep-preparation/results/corpus40-sources --cache D:/icips-dynamic-runs/sources --runs D:/icips-dynamic-runs/run7 D:/icips-dynamic-runs/graph-run6 --output D:/icips-dynamic-runs/cov.json
# تجميد نسخة ثم رحلة
$h=(git -C D:/icips-dynamic-engines rev-parse --short HEAD); git -C D:/icips-dynamic-engines archive --format=tar -o D:/icips-dynamic-runs/src-$h.tar $h backend/src tools; mkdir D:/icips-dynamic-runs/src-$h; tar -xf D:/icips-dynamic-runs/src-$h.tar -C D:/icips-dynamic-runs/src-$h
$env:ALGOXRAY_SRC="D:/icips-dynamic-runs/src-$h/backend/src"
& D:/icips-v4/.venv/Scripts/python.exe D:/icips-dynamic-runs/src-$h/tools/verify_dynamic_journey.py --set graph --output D:/icips-dynamic-runs/graph-runN --cache D:/icips-dynamic-runs/sources --image sha256:92a069b7123eb1a8878e5942cc20a6b0500aef3fde03bc20f6b45e8ff33ea107 --parallel 1
# مسائل بعينها: --only 938D 825E
```

## 10. مخاطر معروفة

- **النموذج 7B** كتير مرات ما بيطبّق التصحيح، ويرجع نفس الاقتراح (`duplicate_proposal`).
- **الرحلات بالتوازي (`--parallel 2`)** بتعمل أعطال تحضير من الضغط. للأرقام يلي بتروح عالورقة، شغّل واحد واحد.
- **قاعدة الهامش (0.5)** بتشيل الاختبارات الكبيرة جداً. ولازم ينذكر بالورقة إنو الاختبارات محدودة بسعة العامل.
- **العيّنة صغيرة:** 18 مسألة جديدة، ولازم تنوصف كقياس عرض، مو benchmark.

## 11. جملة البداية لمحادثة جديدة

> كمّل على AlgoXRay بفرع `feature/dynamic-engines` بالمجلد `D:/icips-dynamic-engines`، والمشروع مفتوح بـ Rider. اقرأ `docs/dynamic_engines/HANDOFF_CAMERA_READY_AR.md` كامل أول، وبعدين `docs/paper/AlgoXRay_revision_draft.md`. نحن بمسار النسخة النهائية للورقة والعرض، والموعد يوم واحد. ابدأ من القسم 7 (A، B، C، D بالترتيب)، واتبع قواعد القسم 3. تأكد أول إذا جولة run10 وgraph-run10 خلصت (`D:/icips-dynamic-runs/run10.done`). لا تعدّل الكود وفي رحلة شغالة، وشغّل الرحلات من نسخة مجمّدة. السحابة للفهم بس وبسقف 20 باليوم. لا تدمج ولا تنشر ولا تلمس 8014 بدون موافقتي.
﻿
## 12. حالة التسليم بعد التنفيذ (2026-11-30)

تم تنفيذ الخطة كاملة على الكود 6988a12 (تشغيل نهائي واحد، مسألة واحدة في كل مرة، من نسخة مجمّدة).

**الملف النهائي:** `docs/paper/AlgoXRay_ICIPS2026_camera_ready.docx` (Word، 6 صفحات A4، شكلان، جدولان، 14 مرجعاً). فتحه Word على الجهاز بدون أخطاء.

**كيف يُعاد بناؤه:** `docs/paper/build_paper.js` (يحتاج حزمة `docx` من npm، غير مثبتة على اللابتوب):
`node build_paper.js journeys_final.json baselines_final.json figures_paper.json out.docx`
الصور: `docs/paper/fig1.jpg` (الحكم + أول تلميح لـ938D) و`fig2.jpg` (التتبّع + الغراف مع قيم d). أداة الالتقاط `tools/capture_demo.py` (منفذ 18961، ليس 8014) والقص `tools/make_figs.py`.

**الأرقام النهائية (في الورقة):**
- 9/18 رحلة كاملة (DE-05: 1030A, 1335A, 486A, 492B, 520A؛ غراف: 601A, 825E, 862B, 938D). 0 مدخل غير قانوني، 0 مسبار مقبول، 0 حل صحيح متّهم. التلميح وصل لسطر الخطأ في 3/9.
- المقارنة بنفس الميزانية (59 متغيراً): B0 = 52، B1 عشوائي = 51.3 (متوسط 3 بذور)، B5 = 53. الكشف متقارب؛ الفرق في الدليل: أكبر شاهد مصغّر من B5 = 7 رموز مقابل 199,959 للعشوائي على الغراف. العشوائي كشف 1030A (suffix-only) و862B (loop bound −1) وB5 لم يكشفهما — مذكور صراحة في الورقة. 42 اختباراً خارج سعة العامل استُبعدت وسُجّلت.

**ما زال على المالك:**
1. نشر رابط الـartifact المجهّل: `D:/icips-dynamic-runs/algoxray-artifact.zip` (242 ملفاً، 809 KB، فحص تسريب الأسماء نجح) ثم وضع الرابط مكان «[Anonymised artifact link to be inserted by the authors.]».
2. التأكد من حد الصفحات لفئة Poster/Demo في ICIPS 2026 (الورقة الآن 6 صفحات؛ إن كان الحد 4 فالأسهل حذف الشكل 2 وقائمة التوقفات المفصّلة).
3. لا دمج ولا نشر ولا لمس للموقع على 8014 — لم يحدث شيء من ذلك.

**ملاحظة:** واجهة لقطات الشاشة بالعربية، والتعليق على الشكل يذكر ذلك.
