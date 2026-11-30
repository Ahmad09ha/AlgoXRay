"use strict";
const $=id=>document.getElementById(id);
let token="",demos={},activeDemo="hamburgers",result=null,side="student",index=0,sources={},busy=false,analysisId=null,profileSelection=null,activeIntake=null,preparedStatement=null,benchmarkResult=null;
let traceTimer=null;
let reviewedDraft=null;
async function api(path,body){
 const opts=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-AlgoXRay-Token":token},body:JSON.stringify(body)};
 const response=await fetch(path,opts);const data=await response.json();if(!response.ok){let detail=typeof data.detail==="string"?data.detail:JSON.stringify(data.detail);
  if(detail.startsWith("Resolve unmatched constraint quotations"))detail="تعذر مطابقة القيود مع النص الأصلي. أعد تجهيز القيود أو راجع مصدرها: "+detail.split(": ").slice(1).join(": ");
  else if(detail.startsWith("Resolve draft constraints"))detail="توجد قيود غير محسومة. راجع تفاصيل المسودة وأعد تجهيز القيود قبل النشر.";
  else if(detail.startsWith("Draft does not match supplied input examples"))detail="القيود لا تطابق أمثلة المسألة: "+detail.split(": ").slice(1).join(": ");
  else if(data.detail?.message==="V3 could not compile an exact supported contract"){
    const reason=data.detail.reason||"";
    const map={"Element bounds require an earlier integer field":"خلط بين حدود عناصر القائمة وعلاقة الأعداد السابقة.",
      "List must be non-increasing":"القائمة يجب أن تكون مرتبة تنازلياً."};
    detail="لم يكتمل فهم القيود دون تغيير معناها: "+(map[reason]||reason)+" — لم تُحفظ مسودة غير صالحة.";
  }
  else if(data.detail?.message==="Unsupported or invalid draft; review and edit manually"){
    const reason=data.detail.reason||"راجع نص المسألة.";
    detail="تعذر تجهيز قيود صحيحة بعد إعادة المحاولة: "+(reason.includes("Unique list length exceeds available values")?"قيد عدم تكرار عناصر القائمة يتعارض مع مجال القيم. راجع صيغة المسألة.":reason);
  }
  const error=Error(detail);error.payload=data.detail;throw error}return data;
}
function msg(id,value){$(id).textContent=value}
function aiOptions(){return {model:$("model").value,cloud_consent:$("cloud-consent").checked,use_cache:$("use-cache").checked&&$("model").value.startsWith("qwen2.5-coder:")}}
async function refreshModels(){const h=await api("/api/v4/health");msg("health","Ollama: "+h.model.status+" · "+h.model.models.join(", ")+" | Gemini: "+(h.gemini.configured?"key configured":"key missing")+" | OpenRouter: "+(h.openrouter.configured?"key configured":"key missing")+" | Groq: "+(h.groq.configured?"key configured":"key missing"));msg("cache-state","Cache: "+h.cache.entries+"/"+h.cache.max_entries+" · "+h.cache.bytes+" bytes | Qwen Cloud: "+h.qwen_cloud.configuration_state);const q=({...h.gemini.budget,...h.openrouter.budget,...h.groq.budget,...h.qwen_cloud.budget})[$("model").value];msg("quota",q?"طلبات الموقع خلال آخر 24 ساعة: "+q.local_attempts_24h+"/"+q.local_cap_24h+" · آخر دقيقة: "+q.local_attempts_60s+"/"+q.local_cap_60s+" (ليست الحصة المتبقية لدى المزود)":"النموذج المحلي لا يستهلك حصة سحابية");}
$("refresh-models").onclick=()=>refreshModels().catch(e=>msg("health",e.message));
$("model").onchange=()=>{$("cloud-consent").checked=false;$("cloud-consent-label").hidden=$("model").value.startsWith("qwen2.5-coder:");refreshModels().catch(e=>msg("health",e.message))};

function setBusy(value){busy=value;if(value){lastRunReport=null;$("run-report-panel").hidden=true}for(const id of ["session-seconds","analysis-case","run-report-import","prepare-replay","run-report-export","candidate","patch-reviewed","package","reviewed","trusted","packages","demo","generator","guided","spectrum","count","reduce-count","observe-run","plain-benchmark","scaling-benchmark","manual-stdin","manual-expected","sample-reviewed","sample-comparison","size-field","size-values","timing-repetitions","timing-seconds","prepare-statement","statement","statement-kind","manual-samples","draft-schema","problem-url","approve","run","draft","load","correct","mutant","propose","verify-patch","model","cloud-consent","import-problem","draft-reference","profile-run","source","profile-case","ai","clear-cache","use-cache","audit-reference"])$(id).disabled=value}
async function packages(selected){const p=await api("/api/v4/packages");$("packages").replaceChildren();for(const x of p){const opt=document.createElement("option");opt.value=x.key;opt.textContent=x.manifest.title+" · "+x.key.slice(0,8);$("packages").append(opt)}if(selected)$("packages").value=selected;}
function loadDemo(includeSource=true){resetIntake();$("manual-samples").value="";activeDemo=$("demo").value;const d=demos[activeDemo];if(!d)return;$("package").value=JSON.stringify(d.package,null,2);$("statement").value=d.package.manifest.statement;if(includeSource)$("source").value=d.mutant;$("trusted").checked=false;msg("approval","مسودة مثال؛ يجب المراجعة قبل الاعتماد.");}
$("load").onclick=()=>loadDemo();
$("correct").onclick=()=>{$("source").value=demos[activeDemo].correct;$("trusted").checked=false};
$("mutant").onclick=()=>{$("source").value=demos[activeDemo].mutant;$("trusted").checked=false};
function displayIntake(r){
 clearDraftReview();
 activeIntake=r.intake;preparedStatement=r.statement;
 $("intake-review").hidden=false;msg("intake-review",JSON.stringify(r.intake,null,2));$("reviewed").checked=false;
 const fields=$("formula-fields");fields.replaceChildren();
 for(let i=0;i<r.formula_count;i++){
  const label=document.createElement("label");label.textContent="الصيغة "+(i+1);
  const input=document.createElement("input");input.type="text";input.dir="auto";input.maxLength=200;
  label.append(input);fields.append(label);
 }
 $("formula-review").hidden=!fields.children.length;
}
function clearDraftReview(){reviewedDraft=null;$("constraint-review-panel").hidden=true;$("draft-review").hidden=true}
function resetIntake(){activeIntake=null;preparedStatement=null;$("intake-review").hidden=true;$("reviewed").checked=false;$("formula-review").hidden=true;$("formula-fields").replaceChildren();clearDraftReview()}
function draftIdentity(pkg){return JSON.stringify([pkg.manifest,pkg.provenance,pkg.intake])}
$("package").addEventListener("input",()=>{
 $("reviewed").checked=false;
 if(reviewedDraft===null)return;
 try{if(draftIdentity(JSON.parse($("package").value))!==reviewedDraft)clearDraftReview()}catch{clearDraftReview()}
});
function showDraftReview(d,pkg){
 reviewedDraft=draftIdentity(pkg);
 const fields=$("constraint-fields"),evidence=$("constraint-review-evidence");
 fields.replaceChildren();evidence.replaceChildren();
 for(const field of d.manifest.fields){
  const {name,kind,...attributes}=field;
  const row=fields.insertRow();
  for(const value of [name,kind,Object.entries(attributes).map(([key,val])=>key+" = "+JSON.stringify(val)).join(" · ")]){
   const cell=row.insertCell();cell.dir="ltr";cell.textContent=value;
  }
 }
 function addList(label,items){
  if(!items?.length)return;
  const details=document.createElement("details"),summary=document.createElement("summary"),list=document.createElement("ul");
  summary.textContent=label+" ("+items.length+")";
  for(const text of items){const item=document.createElement("li");item.dir="auto";item.textContent=text;list.append(item)}
  details.append(summary,list);evidence.append(details);
 }
 const compiler=d.compiler,review=d.constraint_review;
 const blockers=compiler?.blockers??(d.provenance?.unresolved??[]).filter(note=>!note.startsWith("Manual semantic review:"));
 msg("constraint-review-summary",blockers.length?"قيود تحتاج إلى تصحيح قبل الاعتماد.":"راجع القيود والاقتباسات والنتائج المستقلة قبل الاعتماد.");
 addList("قيود تحتاج إلى تصحيح",blockers);
 addList("اقتباسات من نص المسألة",review?.checks?.map(row=>row.field+"."+row.attribute+" · «"+row.quote+"» · "+
   (row.status==="unmatched_requires_review"?"بحاجة إلى مطابقة":"تحقّق من المعنى")));
 const clauseStatus={unmapped:"غير ممثّل",mapped:"ممثّل",restates:"إعادة صياغة"};
 addList("بنود القيود من النص",compiler?.clause_coverage?.clauses?.map(row=>"«"+row.text+"» · "+clauseStatus[row.status]));
 addList("العلاقات والشروط المركّبة",[...(d.manifest.relations??[]),...(d.manifest.constraints??[])].map(row=>JSON.stringify(row)));
 addList("تعديلات المترجم",compiler?.canonicalization);
 addList("ملاحظات النموذج",compiler?.model_notes);
 $("constraint-review-panel").hidden=false;
 $("draft-review").hidden=false;
 msg("draft-review",JSON.stringify(compiler?{compiler,constraint_review:review}:review,null,2));
}
$("statement").addEventListener("input",resetIntake);
$("manual-samples").addEventListener("input",resetIntake);
$("statement-kind").addEventListener("change",resetIntake);
async function prepareCurrent(){
 if(activeIntake&&preparedStatement===$("statement").value)return activeIntake;
 const raw=$("manual-samples").value.trim();
 const r=await api("/api/v4/packages/intake",{kind:$("statement-kind").value,text:$("statement").value,samples:raw?JSON.parse(raw):[]});
 displayIntake(r);return activeIntake;
}
$("apply-formulas").onclick=async()=>{
 if(busy||!activeIntake)return;
 const inputs=[...$("formula-fields").querySelectorAll("input")],formulas=inputs.map(input=>input.value.trim());
 const missing=formulas.indexOf("");if(missing>=0){inputs[missing].focus();msg("approval","أكمل كل الصيغ الظاهرة.");return}
 setBusy(true);$("apply-formulas").disabled=true;for(const input of inputs)input.disabled=true;
 try{
  const result=await api("/api/v4/packages/intake/transcribe",{statement:preparedStatement,intake:activeIntake,formulas});
  $("statement").value=result.statement;displayIntake(result);msg("approval","حُفظت الصيغ مع مصدرها. جهّز مسودة القيود من النص المحدّث.");
  $("draft").focus();
 }catch(error){msg("approval",error.message)}finally{
  setBusy(false);$("apply-formulas").disabled=false;for(const input of inputs)input.disabled=false;
 }
};
$("prepare-statement").onclick=async()=>{if(busy)return;setBusy(true);try{await prepareCurrent();msg("approval","Prepared; review statement and examples before drafting.")}catch(e){msg("approval",e.message)}finally{setBusy(false)}};
$("draft").onclick=async()=>{if(busy)return;setBusy(true);clearDraftReview();msg("approval","توليد مسودة باستخدام الموديل المختار...");try{const intake=await prepareCurrent();const version=Number($("draft-schema").value);const d=await api(version===3?"/api/v4/problem-engine/draft":"/api/v4/packages/draft",{statement:$("statement").value,schema_version:version===3?2:version,intake,...aiOptions()});const pkg={manifest:d.manifest,reference:"",controls:[],provenance:d.provenance,...(d.intake?{intake:d.intake}:{})};$("package").value=JSON.stringify(pkg,null,2);$("reviewed").checked=false;showDraftReview(d,pkg);msg("approval","تم تجهيز مسودة القيود. راجعها وأضف المرجع والاختبارات المستقلة.")}catch(e){if(e.payload?.draft?.manifest){$("reviewed").checked=false;$("draft-review").hidden=false;msg("draft-review",JSON.stringify(e.payload,null,2))}msg("approval",e.message)}finally{setBusy(false);refreshModels().catch(()=>{})}};
async function importProblemStatement(url){
 if(busy)return;
 setBusy(true);
 try{
  const r=await api("/api/v4/packages/intake",{kind:"codeforces",url});
  $("statement").value=r.statement;$("manual-samples").value=JSON.stringify(r.samples,null,2);displayIntake(r);
  $("catalog-tags").value=(r.tags||[]).join(", ");
  $("import-samples").hidden=false;msg("import-samples",JSON.stringify({source:r.source_url,samples:r.samples},null,2));
  msg("approval",r.warning);return r;
 }catch(e){msg("approval",e.message)}finally{setBusy(false)}
}
$("import-problem").onclick=()=>importProblemStatement($("problem-url").value);
$("draft-reference").onclick=async()=>{if(busy)return;setBusy(true);try{const p=JSON.parse($("package").value);const r=await api("/api/v4/packages/reference",{manifest:p.manifest,...aiOptions()});p.reference=r.reference;delete p.reference_alt;p.controls=[];$("package").value=JSON.stringify(p,null,2);$("reviewed").checked=false;msg("approval",r.warning+" — "+r.rationale)}catch(e){msg("approval",e.message)}finally{setBusy(false);refreshModels().catch(()=>{})}};
$("approve").onclick=async()=>{if(busy)return;setBusy(true);msg("approval","فحص المرجع ضمن Docker...");try{let p=JSON.parse($("package").value);let r=await api("/api/v4/packages/approve",{package:p,owner_reviewed:$("reviewed").checked});msg("approval",JSON.stringify(r.review,null,2));if(r.key)await packages(r.key)}catch(e){msg("approval",e.message)}finally{setBusy(false);refreshModels().catch(()=>{})}};
$("run").onclick=async()=>{if(busy)return;let caseValue=null;try{caseValue=$("analysis-case").value.trim()?JSON.parse($("analysis-case").value):null}catch(e){msg("status","Invalid JSON test case");return}setBusy(true);analysisId=crypto.randomUUID().replaceAll("-","");$("cancel").hidden=false;$("results").hidden=true;$("benchmark-results").hidden=true;msg("status","تنفيذ الحالات والبحث وإعادة التحقق...");try{const source=$("source").value;result=await api("/api/v4/analyze",{package_key:$("packages").value,source,trusted_local_source:$("trusted").checked,use_ai:$("ai").checked,...aiOptions(),generator:$("generator").value,guided:$("guided").checked,spectrum:$("spectrum").checked,count:Number($("count").value),reduce_calls:Number($("reduce-count").value),case:caseValue,session_seconds:Number($("session-seconds").value),analysis_id:analysisId});if(result.analysis_id!==analysisId||source!==$("source").value)return;showRunReport(result);msg("status",result.status+" · "+(result.attempts||0)+" attempts");if(result.status==="observed_mismatch"){sources={student:source,reference:result.reference_source||""};side="student";index=0;show() }else msg("status",result.status+" — "+((result.scope||"No supported conclusion")+" | "+JSON.stringify(result.guidance||{})))}catch(e){msg("status",e.message)}finally{analysisId=null;$("cancel").hidden=true;setBusy(false);refreshModels().catch(()=>{})}};
$("cancel").onclick=async()=>{const id=analysisId;if(!id)return;for(let i=0;i<12&&analysisId===id;i++){try{await api("/api/v4/analysis/"+id+"/cancel",{});msg("status","Cancellation requested");return}catch(e){await new Promise(r=>setTimeout(r,150))}}};
function show(){
 stopTracePlayback();
 $("repair-panel").hidden=result.status!=="observed_mismatch";
 msg("result-title",result.status==="profiled_execution"?"3. قياس تنفيذ واحد · "+result.kind:"3. الشاهد وأدلة التنفيذ");
 profileSelection=null;$("ast-tree").dataset.sourceKey="";$("candidate").value="";$("patch-reviewed").checked=false;
 for(const id of ["patch-status","patch-diff","repair-history-view"])msg(id,"");
 if(result.package_sha256)refreshRepairs().catch(()=>{});
 const w=result.witness;const manual=result.status==="manual_observation",sample=result.status==="codeforces_samples";
 $("results").hidden=false;$("benchmark-results").hidden=true;
 $("reference").disabled=manual||sample;$("cmp-reference").closest("div").hidden=manual||sample;
 $("expected").previousElementSibling.textContent=manual?"خرج عينة معلوم (إن روجع)":w.judgment?.reference_output_is_example?"مثال خرج مقبول (ليس الوحيد)":"المرجع";
 $("actual").previousElementSibling.textContent=manual?"خرج البرنامج":"الطالب";
 msg("stdin",w.stdin);msg("expected",manual?(result.judgment.expected??"لا يوجد مرجع متحقق"):w.reference.stdout);msg("actual",w.student.stdout||w.student.detail||w.student.status);
 if(manual)msg("result-title","ملاحظة تنفيذ مستقل — "+result.kind+" · "+result.judgment.status);
 msg("scope",result.scope+(w.judgment?" | "+JSON.stringify(w.judgment):"")+" | replay: "+result.replay_count+" | trace: "+w.student.trace_status+" | AI: "+result.ai_status+" · "+(result.ai_model||""));
 const reduction=result.reduction;
 $("reduction-panel").hidden=!reduction;
 if(reduction){
   msg("reduction-summary", "Size / magnitude: "+reduction.original_complexity.join(" / ")+" → "+reduction.reduced_complexity.join(" / ")+" · "+reduction.probes+"/"+reduction.budget+" probes");
   msg("reduction-original",result.original_witness?.stdin||JSON.stringify(result.original_case));
   msg("reduction-best",w.stdin);
   msg("reduction-evidence",JSON.stringify({signature:reduction.signature,accepted_steps:reduction.accepted.length,original_replays:reduction.original_replay_count||0,reduced_replays:reduction.reduced_replay_count,stop:reduction.stop_reason,scope:reduction.scope},null,2));
 }
 setupComparison();showRanking();render();showExecutionDiagnostics();showAI();showLocalization();showBranchRanking();
}
function jumpToEvidence(line,eventId,endLine=line){
 stopTracePlayback();
 side="student";const events=result.witness.student.events||[];
 const pos=events.findIndex(e=>eventId?e.event_id===eventId:e.line===line);
 if(pos>=0)index=pos;profileSelection={line,end_line:endLine};
 $("graph-frame").value="all";$("graph-kind").value="all";render();
 $("code").scrollIntoView({block:"center",behavior:"smooth"});
}
function evidenceButton(label,line,eventId,endLine){
 const b=document.createElement("button");b.className="finding-jump";b.dir="ltr";b.textContent=label;
 b.onclick=()=>jumpToEvidence(line,eventId,endLine||line);return b;
}
function showExecutionDiagnostics(){
 const d=result.execution_diagnostics,panel=$("execution-diagnostics"),container=$("execution-findings");
 panel.hidden=!d;container.replaceChildren();if(!d)return;
 const timeout=d.status==="timeout";
 msg("execution-summary",timeout?"تجاوز البرنامج مهلة التنفيذ وأُوقف. الملاحظات أدناه تربط الأعراض بالأسطر المسجلة؛ لا تثبت وحدها وجود حلقة لا نهائية أو سبب نهائي للخطأ.":result.kind==="match"?"طابق الخرج المرجع على هذا المدخل. القياس يصف تنفيذاً واحداً؛ لا يثبت صحة الحل لكل المدخلات.":"راجع حالة التنفيذ والمخرجات واللقطات المسجلة لهذا المدخل.");
 for(const f of d.findings||[]){
  const card=document.createElement("div");card.className="diagnostic-card";
  const title=document.createElement("strong");title.textContent="تكرار قيم شرط الحلقة · L"+f.line+"–"+f.end_line;card.append(title);
  const p=document.createElement("p");p.textContent="الشرط "+f.condition_source+" أعطى true بنفس القيم في "+f.observed_repeated_headers+" فحوص مسجلة متتالية: "+Object.entries(f.condition_values).map(([k,v])=>k+" = "+JSON.stringify(v)).join("،");card.append(p);
  card.append(evidenceButton("L"+f.line+" · "+f.condition_source,f.line,f.last_event_id,f.end_line));
  for(const a of f.assignments||[]){
   const text=document.createElement("p");text.textContent="في السطر "+a.line+" بقيت "+a.variable+" = "+JSON.stringify(a.before)+" قبل التحديث وبعده. راجع هذا التحديث وحدود الحلقة.";card.append(text);
   card.append(evidenceButton("L"+a.line+" · "+a.source,a.line,a.before_event_id));
  }
  const note=document.createElement("p");note.textContent="هذه مقارنة للقطات داخل الجزء المسجل"+(d.trace_status==="truncated"?"؛ التتبع مقتطع والأعداد المرصودة حدود دنيا.":".");card.append(note);container.append(card);
 }
 if(timeout&&!(d.findings||[]).length){const p=document.createElement("p");p.textContent="لم تكفِ اللقطات لإثبات نمط تكرار مدعوم لقيم شرط الحلقة. يمكن أن يكون السبب بطئاً أو انتظاراً أو تكراراً غير مدعوم؛ لا نحدد سطر خطأ بالتخمين.";container.append(p)}
 if(timeout&&(d.timed_loops||[]).length){
  const p=document.createElement("p");p.textContent="أكثر الحلقات زيارةً في القياس — كثرة الزيارات لا تثبت الخطأ:";container.append(p);
  for(const loop of d.timed_loops)container.append(evidenceButton("L"+loop.line+"–"+loop.end_line+" · "+loop.kind+" · "+loop.hits+" visits",loop.line,null,loop.end_line));
 }
}
function showAI(){
 const state=result.ai_status||"disabled",ok=state==="ok";
 const errors={local_model_unavailable:"الموديل المحلي غير متاح؛ تأكد من تشغيل Ollama.",model_busy:"الموديل مشغول بطلب آخر.",invalid_model_json:"رد الموديل لم يكن JSON صالحاً.",invalid_model_schema:"رد الموديل لم يطابق المخطط المطلوب.",invalid_model_output:"تعذّر التحقق من رد الموديل.",local_model_incomplete_response:"انتهت ميزانية الرد قبل اكتماله.",inference_cancelled:"أُلغي طلب الموديل.",inference_deadline:"انتهت مهلة طلب الموديل."};
 const message=state==="disabled"?"لم يُطلب تحليل AI. فعّل «فرضيات الموديل المختار» ثم أعد البحث أو قياس الزمن.":ok?"اكتمل طلب الموديل. الفرضيات غير مؤكدة، والحقائق أدناه مفحوصة ضمن اللقطات المقدمة فقط.":"تعذّر تحليل AI: "+(errors[result.ai_error]||result.ai_error||state)+" أدلة التنفيذ تبقى متاحة.";
 msg("ai-state",message);
 $("hypotheses").replaceChildren();
 for(const h of result.hypotheses||[]){
  const div=document.createElement("div");div.className="hypothesis";
  const basis={recorded:"فرضية حول أحداث مسجلة",static:"فرضية ساكنة (لا تثبت تنفيذ السطر)",missing_condition:"فرضية شرط ناقص (لا تدعي وجود سطر منفذ)"};
  div.textContent=(h.status==="hypothesis"?(basis[h.basis]||"فرضية غير مؤكدة"):"إحالات غير مدعومة")+
    (h.conflicting_claims?" · يحتوي الرد على ادعاءات متناقضة":"")+" — "+h.text+" ("+h.event_ids.join(", ")+")";
  if(h.status==="hypothesis"){
   const b=document.createElement("button");b.textContent="L"+h.line+" · proposed location";
   const jump=()=>jumpToEvidence(h.line,h.basis==="recorded"?h.event_ids.find(i=>result.witness.student.events.some(e=>e.event_id===i&&e.line===h.line)):null);div.onclick=jump;b.onclick=e=>{e.stopPropagation();jump()};div.append(b);
  }
  $("hypotheses").append(div);
 }
 if(!($("hypotheses").children.length))msg("hypotheses",ok?"الموديل لم يرجع فرضية؛ لا نستنتج سبباً من فراغ الرد.":message);
 const statuses={matches_recorded_snapshot:"مطابق للقطة المسجلة",matches_recorded_condition:"مطابق للشرط المعاد حسابه",contradicted:"مناقض للقطة",unsupported:"غير مدعوم بالأدلة المقدمة"};
 const facts=result.ai_facts||[],branches=result.ai_branches||[];
 msg("facts",facts.length?facts.map(f=>f.event_id+" · "+f.variable+" = "+JSON.stringify(f.value)+" · "+(statuses[f.status]||f.status)).join("\n"):ok?"لم يرجع الموديل مطالبات بقيم متغيرات لفحصها.":message);
 msg("branch-facts",branches.length?branches.map(f=>f.event_id+" · L"+f.line+" · الشرط المقترح "+f.condition+" · "+(statuses[f.status]||f.status)).join("\n"):ok?"لم يرجع الموديل مطالبات عن شروط if/while لفحصها.":message);
 const context=result.ai_context||{};
 msg("ai-context",Object.keys(context).length?JSON.stringify(context,null,2):state==="disabled"?"لم يُجهّز سياق للموديل لأن التحليل غير مفعّل.":"لا يتوفر سياق موديل محفوظ لهذا الطلب.");
 if(result.status==="profiled_execution")msg("probes","اختبارات الفرضيات لا تُنفّذ ضمن قياس مدخل واحد. هي خيار مستقل «اختبارات موجهة بفرضيات AI» أثناء البحث عن الخطأ.");
 else if(!result.guidance||result.guidance.status==="disabled")msg("probes","اختبارات الفرضيات غير مفعّلة. فعّل الخيار المستقل إذا أردت تنفيذ حالات إضافية مقترحة من الموديل.");
 else msg("probes",JSON.stringify(result.guidance,null,2));
}
function setupComparison(){
 for(const s of ["student","reference"]){const events=result.witness[s].events||[];const slider=$("cmp-"+s);slider.max=Math.max(0,events.length-1);slider.value=Math.max(0,events.findIndex(e=>e.kind==="line"&&e.line>=1));drawComparison(s)}
 const view=$("matrix-view");view.replaceChildren();
 for(const [name,value] of Object.entries(result.witness.case||{})){
  if(!Array.isArray(value))continue;
  const rows=Array.isArray(value[0])?value:[value];const heading=document.createElement("p");heading.textContent=name;view.append(heading);const table=document.createElement("table");
  for(const row of rows){const tr=document.createElement("tr");for(const cell of row){const td=document.createElement("td");td.textContent=typeof cell==="object"?JSON.stringify(cell):String(cell);tr.append(td)}table.append(tr)}view.append(table)
 }
 if(!view.children.length)msg("matrix-view","لا توجد مصفوفة أو قائمة في المدخل المختار.")
}
function drawComparison(s){
 if(!result)return;const events=result.witness[s].events||[],ev=events[Number($("cmp-"+s).value)];msg("cmp-"+s+"-meta",ev?ev.event_id+" · L"+ev.line+" · "+ev.kind+" · "+result.witness[s].trace_status:"No trace");
 msg("cmp-"+s+"-locals",ev?JSON.stringify(ev.locals,null,2):"");
 const pre=$("cmp-"+s+"-code");pre.replaceChildren();(sources[s]||"").split("\n").forEach((line,i)=>{const span=document.createElement("span");span.textContent=String(i+1).padStart(3)+"  "+line;if(ev&&ev.line===i+1)span.className="active";pre.append(span)});
}
for(const s of ["student","reference"])$("cmp-"+s).oninput=()=>drawComparison(s);
function showRanking(){
 const container=$("ranking");container.replaceChildren();const ranking=result.suspiciousness||{};
 if(!ranking.ranked||!ranking.ranked.length){msg("ranking",ranking.status||"غير مفعل");return}
 for(const line of ranking.ranked.slice(0,20)){const b=document.createElement("button");b.textContent="L"+line.line+" · "+line.ochiai;b.onclick=()=>{side="student";index=result.witness.student.events.findIndex(e=>e.line===line.line);render()};container.append(b)}
}
$("graph-zoom").oninput=()=>{if(result)render()};
function svgEl(tag,attrs){const e=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);return e}
function refreshGraphFrames(g){
 const picker=$("graph-frame"),selected=picker.value;picker.replaceChildren();
 const all=document.createElement("option");all.value="all";all.textContent="كل الإطارات";picker.append(all);
 for(const frame of g.frames||[]){const o=document.createElement("option");o.value=frame.id;o.textContent=frame.id+" · "+frame.function;picker.append(o)}
 picker.value=Array.from(picker.options).some(o=>o.value===selected)?selected:"all";
}
function drawObservedGraph(g,events,ev){
 const container=$("graph");container.replaceChildren();
 const selectedFrame=$("graph-frame").value,kind=$("graph-kind").value,compact=$("graph-layout").value==="compact";
 const visibleIds=new Set(events.filter(e=>(selectedFrame==="all"||e.frame_id===selectedFrame)&&(kind==="all"||e.kind===kind)).map(e=>e.event_id));
 const candidates=g.nodes.filter(n=>n.event_ids.some(id=>visibleIds.has(id))),nodes=candidates.slice(0,128);
 const columns=compact?2:1,width=compact?680:440,boxWidth=compact?260:200,height=Math.max(100,Math.ceil(nodes.length/columns)*58+35);
 const positions=new Map(),svg=svgEl("svg",{viewBox:"0 0 "+width+" "+height,width,height});
 const defs=svgEl("defs",{}),marker=svgEl("marker",{id:"arrow",markerWidth:7,markerHeight:7,refX:6,refY:3,orient:"auto"});
 marker.append(svgEl("path",{d:"M0 0 L6 3 L0 6",stroke:"#94a3b8",fill:"#94a3b8"}));defs.append(marker);svg.append(defs);
 nodes.forEach((n,i)=>positions.set(n.id,{x:compact?30+(i%2)*320:110,y:16+Math.floor(i/columns)*58}));
 for(const [i,e] of g.edges.entries()){
  const a=positions.get(e.from),b=positions.get(e.to);if(!a||!b)continue;
  const bend=8+i%9*10;
  const pathData=e.from===e.to?"M "+(a.x+boxWidth)+" "+(a.y+12)+" C "+(a.x+boxWidth+40)+" "+(a.y-16)+" "+(a.x+boxWidth+40)+" "+(a.y+45)+" "+(a.x+boxWidth)+" "+(a.y+28):
   compact?"M "+(a.x+boxWidth/2)+" "+(a.y+40)+" C "+(a.x+boxWidth/2)+" "+(a.y+52)+" "+(b.x+boxWidth/2)+" "+(b.y-12)+" "+(b.x+boxWidth/2)+" "+b.y:
   "M "+a.x+" "+(a.y+20)+" H "+bend+" V "+(b.y+20)+" H "+(b.x-2);
  const path=svgEl("path",{d:pathData,"marker-end":"url(#arrow)"}),tip=svgEl("title",{});
  tip.textContent=e.count+" observed transitions";path.append(tip);svg.append(path);
 }
 const peak=Math.max(0,...nodes.map(n=>n.timing?.self_wall_ns||0));
 for(const n of nodes){
  const pos=positions.get(n.id),group=svgEl("g",{class:"node"+(ev&&n.event_ids.includes(ev.event_id)?" selected":""),tabindex:0,role:"button","aria-label":n.frame_id+" line "+n.line});
  group.append(svgEl("rect",{x:pos.x,y:pos.y,width:boxWidth,height:40,rx:7}));
  const label=svgEl("text",{x:pos.x+8,y:pos.y+24});
  label.textContent=n.frame_id+" · L"+n.line+" · "+n.event_ids.length+"×"+(n.timing?" · "+(n.timing.self_wall_ns/1e6).toFixed(3)+"ms":"");group.append(label);
  const tip=svgEl("title",{});tip.textContent=n.timing?"Self wall: "+(n.timing.self_wall_ns/1e6).toFixed(6)+" ms · CPU: "+(n.timing.self_cpu_ns/1e6).toFixed(6)+" ms":"Timing unavailable";group.append(tip);
  if(peak>0&&n.timing?.self_wall_ns>=peak*.6)group.classList.add("timing-hot");
  const jump=()=>{index=events.findIndex(e=>n.event_ids.includes(e.event_id)&&visibleIds.has(e.event_id));render()};
  group.onclick=jump;group.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();jump()}};svg.append(group);
 }
 const zoom=Number($("graph-zoom").value)/100;svg.style.width=(width*zoom)+"px";svg.style.height=(height*zoom)+"px";container.append(svg);
 msg("graph-status","عرض "+nodes.length+" من "+g.nodes.length+" عقدة مرصودة"+(candidates.length>128?" · حد العرض 128":"")+(ev&&!visibleIds.has(ev.event_id)?" · الحدث الحالي خارج المرشح":""));
}
function renderSourceLine(line, number, active){
 const element=document.createElement("span");
 element.textContent=String(number).padStart(3)+"  ";
 if(active)element.classList.add("active");
 const selection=profileSelection;
 if(!selection||number<selection.line||number>selection.end_line){element.append(line);return element}
 element.classList.add("profile-range");
 const span=selection.sourceSpan;
 if(!span){element.append(line);return element}
 const bytes=new TextEncoder().encode(line), decoder=new TextDecoder();
 const start=number===span.line?span.column_utf8:0;
 const end=number===span.end_line?span.end_column_utf8:bytes.length;
 const highlight=document.createElement("mark");
 highlight.className="ast-span";
 highlight.textContent=decoder.decode(bytes.slice(start,end));
 element.append(decoder.decode(bytes.slice(0,start)),highlight,decoder.decode(bytes.slice(end)));
 return element;
}
function stopTracePlayback(){
 if(traceTimer!==null){clearInterval(traceTimer);traceTimer=null}
 msg("play-trace","تشغيل التتبع");
}
function render(){
 const w=result.witness[side],events=w.events||[],g=result[side+"_graph"];index=Math.max(0,Math.min(index,events.length-1));const ev=events[index];
 $("slider").max=Math.max(0,events.length-1);$("slider").value=index;
 $("slider").disabled=events.length<2;
 $("prev").disabled=index===0;
 $("next").disabled=index>=events.length-1;
 $("play-trace").disabled=events.length<2;
 const traceStatus={complete:"تتبع مكتمل",truncated:"تتبع جزئي · بلغ حد التسجيل",disabled:"التتبع معطل",not_run:"لم يشغّل"};
 const eventLabel=ev?.snapshot_timing==="before_line"?"قبل تنفيذ السطر":ev?.kind;
 const statusText=traceStatus[w.trace_status]||"حالة التتبع غير متاحة";
 msg("step",ev?ev.event_id+" · "+eventLabel+" · L"+ev.line+" · "+statusText:
  "لا توجد أحداث مسجلة"+(w.trace_status==="complete"?"":" · "+statusText));
 msg("locals",ev?JSON.stringify(ev.locals,null,2):"");
 const previous=ev?[...events.slice(0,index)].reverse().find(e=>e.frame_id===ev.frame_id):null;
 msg("previous-locals",previous?JSON.stringify(previous.locals,null,2):"لا توجد لقطة سابقة في هذا الإطار.");
 const snapshotChanges=[];
 for(const name of new Set([...Object.keys(previous?.locals||{}),...Object.keys(ev?.locals||{})])){
  const before=previous?.locals?.[name],after=ev?.locals?.[name];
  if(JSON.stringify(before)!==JSON.stringify(after))snapshotChanges.push({name,before:before===undefined?"not_recorded":before,after:after===undefined?"not_recorded":after});
 }
 msg("snapshot-changes",JSON.stringify(snapshotChanges,null,2));
 const frames=new Map((g.frames||[]).map(f=>[f.id,f]));let stack=[],id=ev&&ev.frame_id;
 while(id&&frames.has(id)&&stack.length<32){const f=frames.get(id);stack.push(f.id+" · "+f.function);id=f.parent}msg("stack",stack.reverse().join("\n"));
 const code=$("code");
 code.replaceChildren(...(sources[side]||"").split(/\r\n?|\n/).map((line,i)=>renderSourceLine(line,i+1,ev?.line===i+1)));
 refreshGraphFrames(g);drawObservedGraph(g,events,ev);
 $("changes").replaceChildren();for(const change of g.changes){const d=document.createElement("div");d.className="change";d.textContent=change.name+": "+JSON.stringify(change.before)+" → "+JSON.stringify(change.after)+" ("+change.before_event_id+"→"+change.after_event_id+")";$("changes").append(d)}
 $("relations").replaceChildren();
 for(const rel of [...g.relations.data,...g.relations.control]){
  const b=document.createElement("button");b.className="change";b.textContent=rel.write?JSON.stringify(rel.reads)+" → "+rel.write.name+"="+rel.write.value:"L"+rel.line+" → L"+rel.target_line+" · "+rel.condition;
  b.onclick=()=>{index=events.findIndex(e=>e.event_id===rel.after_event_id);render()};$("relations").append(b);
 }
 for(const rel of g.relations.def_use||[]){const b=document.createElement("button");b.className="change";b.textContent=rel.name+"="+rel.value+" · "+rel.producer_event_id+" → "+rel.consumer_event_id;b.onclick=()=>{index=events.findIndex(e=>e.event_id===rel.consumer_event_id);render()};$("relations").append(b)}
 if(!$("relations").children.length)msg("relations","لا توجد علاقة مدعومة ضمن النطاق الحالي.");
 $("loops").replaceChildren();
 for(const loop of g.loop_summary?.loops||[]){
  const b=document.createElement("button");b.className="change";
  b.textContent=loop.frame_id?"L"+loop.line+" · "+loop.frame_id+" · رأس الحلقة: "+loop.header_visits+" · دخول الجسم المرصود: "+loop.observed_body_entries+" · "+loop.status:"L"+loop.line+" · "+loop.status;
  b.onclick=()=>{const first=loop.body_event_ids?.[0]||loop.header_event_ids?.[0];const pos=events.findIndex(e=>e.event_id===first);if(pos>=0){index=pos;render()}};$("loops").append(b);
 }
 if(!$("loops").children.length)msg("loops","لا توجد حلقات مدعومة مرصودة في هذا الجزء من التتبع.");
 renderProfile();msg("output-chain",JSON.stringify(g.output_chain||{},null,2));msg("static-cfg",JSON.stringify(g.static_cfg||{},null,2));renderAst(g,events);showBranchCoverage(g);
}
for(const id of ["graph-frame","graph-kind","graph-layout"])$(id).onchange=()=>{if(result)render()};
let graphDrag=null;
$("graph").addEventListener("pointerdown",e=>{if(e.button!==0||e.target.closest(".node"))return;graphDrag={x:e.clientX,y:e.clientY,left:$("graph").scrollLeft,top:$("graph").scrollTop};$("graph").setPointerCapture(e.pointerId)});
$("graph").addEventListener("pointermove",e=>{if(!graphDrag)return;$("graph").scrollLeft=graphDrag.left-(e.clientX-graphDrag.x);$("graph").scrollTop=graphDrag.top-(e.clientY-graphDrag.y)});
for(const kind of ["pointerup","pointercancel","lostpointercapture"])$("graph").addEventListener(kind,()=>{graphDrag=null});

$("student").onclick=()=>{stopTracePlayback();side="student";index=0;profileSelection=null;render()};
$("reference").onclick=()=>{stopTracePlayback();side="reference";index=0;profileSelection=null;render()};
$("prev").onclick=()=>{stopTracePlayback();index--;render()};
$("next").onclick=()=>{stopTracePlayback();index++;render()};
$("slider").oninput=()=>{stopTracePlayback();index=Number($("slider").value);render()};
$("play-trace").onclick=()=>{
 if(traceTimer!==null){stopTracePlayback();return}
 const playbackResult=result, playbackSide=side;
 const events=playbackResult?.witness?.[playbackSide]?.events||[];
 if(events.length<2)return;
 if(index>=events.length-1){index=0;render()}
 msg("play-trace","إيقاف التتبع");
 traceTimer=setInterval(()=>{
  if(result!==playbackResult||side!==playbackSide||$("results").hidden){stopTracePlayback();return}
  index++;render();
  if(index>=events.length-1)stopTracePlayback();
 },550);
};
$("export").onclick=()=>{if(!result)return;const u=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=u;a.download="algoxray-v4-evidence.json";a.click();URL.revokeObjectURL(u)};
(async()=>{try{token=(await api("/api/session")).custom_code_token;demos=await (await fetch("/static/v4-demos.json")).json();loadDemo(!document.body.classList.contains("guided-workspace")&&!$("source").value);await packages()}catch(e){msg("health",e.message)}finally{refreshModels().catch(e=>msg("health",e.message))}})();

function repairBody(){return {package_key:result.package_sha256,source:result.student_source,case:result.witness.case,original_case:result.original_case||null}}
$("propose").onclick=async()=>{if(busy||!result)return;setBusy(true);msg("patch-status","Generating a proposal using the selected model...");try{const r=await api("/api/v4/repair/propose",{...repairBody(),...aiOptions()});$("candidate").value=r.candidate;$("patch-reviewed").checked=false;msg("patch-status",r.status+" — "+r.rationale);msg("patch-diff",r.diff||"")}catch(e){msg("patch-status",e.message)}finally{setBusy(false);refreshModels().catch(()=>{})}};
$("verify-patch").onclick=async()=>{
 if(busy||!result)return;
 setBusy(true);analysisId=crypto.randomUUID().replaceAll("-","");$("cancel").hidden=false;
 msg("patch-status","Testing candidate against original and reduced witnesses and regression cases...");
 const candidate=$("candidate").value;
 try{
  const r=await api("/api/v4/repair/verify",{...repairBody(),candidate,reviewed:$("patch-reviewed").checked,analysis_id:analysisId});
  if(r.analysis_id!==analysisId||candidate!==$("candidate").value)return;
  showRunReport(r);msg("patch-status",JSON.stringify(r,null,2));await refreshRepairs()
 }catch(e){msg("patch-status",e.message)}
 finally{analysisId=null;$("cancel").hidden=true;setBusy(false);refreshModels().catch(()=>{})}
};
$("candidate").addEventListener("input",()=>{if(lastRunReport?.run_report?.operation==="repair"){lastRunReport=null;$("run-report-panel").hidden=true}$("patch-reviewed").checked=false;msg("patch-status","");msg("patch-diff","")});

async function refreshRepairs(){
 if(!result)return;
 const rows=await api("/api/v4/repairs/"+result.package_sha256);$("repair-history").replaceChildren();
 for(const r of rows){const opt=document.createElement("option");opt.value=r.key;opt.textContent=r.status+" · "+r.key.slice(0,10);$("repair-history").append(opt)}
}
$("load-repair").onclick=async()=>{try{const key=$("repair-history").value;if(!key)return;const r=await api("/api/v4/repair/version/"+key);msg("repair-history-view",JSON.stringify(r,null,2))}catch(e){msg("repair-history-view",e.message)}};

function invalidateResult(){if(!busy){stopTracePlayback();lastRunReport=null;$("run-report-panel").hidden=true;result=null;benchmarkResult=null;$("results").hidden=true;$("benchmark-results").hidden=true;profileSelection=null}}
$("source").addEventListener("input",invalidateResult);
$("profile-case").addEventListener("input",invalidateResult);
for(const id of ["analysis-case","session-seconds"])$(id).addEventListener("input",invalidateResult);
$("packages").addEventListener("change",invalidateResult);
for(const id of ["manual-stdin","manual-expected","size-field","size-values","timing-repetitions","timing-seconds"])$(id).addEventListener("input",invalidateResult);
$("sample-reviewed").addEventListener("change",invalidateResult);
$("sample-comparison").addEventListener("change",invalidateResult);

for(const id of ["correct","mutant","load"])$(id).addEventListener("click",invalidateResult);
$("profile-run").onclick=async()=>{
 if(busy)return;
 let caseValue=null;
 try{caseValue=$("profile-case").value.trim()?JSON.parse($("profile-case").value):null}catch(e){msg("status","مدخل JSON غير صالح");return}
 setBusy(true);analysisId=crypto.randomUUID().replaceAll("-","");$("cancel").hidden=false;$("results").hidden=true;$("benchmark-results").hidden=true;msg("status","قياس التنفيذ للطالب والمرجع...");
 try{
  const source=$("source").value;
  result=await api("/api/v4/profile",{package_key:$("packages").value,source,case:caseValue,trusted_local_source:$("trusted").checked,use_ai:$("ai").checked,...aiOptions(),session_seconds:Number($("session-seconds").value),analysis_id:analysisId});
  if(result.analysis_id!==analysisId||source!==$("source").value)return;
  showRunReport(result);
  msg("status",result.status+" · "+(result.kind||""));
  if(result.status==="profiled_execution"){sources={student:source,reference:result.reference_source||""};side="student";index=0;show()}
 }catch(e){msg("status",e.message)}finally{analysisId=null;$("cancel").hidden=true;setBusy(false);refreshModels().catch(()=>{})}
};
function profileRows(){
 const p=result?.[side+"_graph"]?.profile||{};
 const key=$("profile-cost").value+"_"+$("profile-clock").value+"_ns";
 return [...(p[$("profile-level").value]||[])].sort((a,b)=>(b[key]||0)-(a[key]||0)||a.line-b.line);
}
function renderProfile(){
 const p=result[side+"_graph"].profile||{status:"unavailable"};
 const ns=n=>Number.isFinite(n)?(n/1e6).toFixed(3):"—";
 msg("profile-summary",(side==="student"?"الطالب":"المرجع")+" · "+p.status+" · زمن التنفيذ "+ns(p.execution_wall_ns)+" ms · CPU "+ns(p.execution_cpu_ns)+" ms · كلفة أداة التتبع "+ns(p.callback_wall_ns)+" ms · زمن الطلب مع الحاوية "+(result.witness[side].elapsed_ms??"—")+" ms");
 const tbody=$("profile-table").tBodies[0];tbody.replaceChildren();
 const rows=profileRows(),key=$("profile-cost").value+"_"+$("profile-clock").value+"_ns",peak=Math.max(0,...rows.map(r=>r[key]||0));
 for(const row of rows){
  const tr=document.createElement("tr"),name=document.createElement("td"),button=document.createElement("button");
  button.textContent=(row.kind?row.kind+" "+row.name:row.function+" · "+row.frame_id)+" · L"+row.line+(row.end_line&&row.end_line!==row.line?"–"+row.end_line:"");
  button.onclick=()=>{profileSelection={line:row.line,end_line:row.end_line||row.line};const events=result.witness[side].events||[];const i=events.findIndex(e=>e.kind==="line"&&e.line>=row.line&&e.line<=(row.end_line||row.line)&&(!row.frame_id||e.frame_id===row.frame_id));if(i>=0)index=i;render();msg("profile-detail",i>=0?"تم تحديد البلوك في الكود والانتقال إلى حدثه.":"لم يسجل التتبع حدثاً لهذا البلوك؛ قد يكون غير منفذ أو خارج الجزء المسجل.")};
  name.append(button);tr.append(name);
  for(const value of [row.hits,ns(row[key]),row.hits?ns(row[key]/row.hits):"—"]){const td=document.createElement("td");td.textContent=String(value);tr.append(td)}
  const cell=document.createElement("td"),bar=document.createElement("meter");bar.min=0;bar.max=peak||1;bar.value=row[key]||0;bar.setAttribute("aria-label","Relative measured time");cell.append(bar);tr.append(cell);tbody.append(tr);
 }
 if(!rows.length)msg("profile-detail","لا توجد قياسات متاحة لهذا التنفيذ.");
}
for(const id of ["profile-level","profile-clock","profile-cost"])$(id).onchange=()=>{if(result)renderProfile()};
$("profile-csv").onclick=()=>{
 if(!result)return;
 const columns=["kind","name","function","frame_id","line","end_line","hits","self_wall_ns","self_cpu_ns","inclusive_wall_ns","inclusive_cpu_ns"];
 const quote=v=>'"'+String(v??"").replaceAll('"','""')+'"';
 const csv=[columns,...profileRows().map(r=>columns.map(c=>r[c]))].map(r=>r.map(quote).join(",")).join("\r\n");
 const url=URL.createObjectURL(new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="algoxray-"+side+"-timing.csv";a.click();URL.revokeObjectURL(url);
};

$("clear-cache").onclick=async()=>{if(busy)return;try{await api("/api/v4/cache/clear",{});await refreshModels()}catch(e){msg("cache-state",e.message)}};

$("audit-reference").onclick=async()=>{if(busy)return;setBusy(true);try{const r=await api("/api/v4/packages/audit",{package:JSON.parse($("package").value),owner_reviewed:$("reviewed").checked,max_cases:16});$("reference-audit").hidden=false;msg("reference-audit",JSON.stringify(r,null,2))}catch(e){$("reference-audit").hidden=false;msg("reference-audit",e.message)}finally{setBusy(false)}};

async function runIndependent(path,body){
 if(busy)return;
 setBusy(true);analysisId=crypto.randomUUID().replaceAll("-","");$("cancel").hidden=false;
 result=null;benchmarkResult=null;$("results").hidden=true;$("benchmark-results").hidden=true;msg("status","Executing isolated program...");
 try{
  const source=$("source").value;
  const data=await api(path,{...body,source,trusted_local_source:$("trusted").checked,analysis_id:analysisId});
  if(data.analysis_id!==analysisId||source!==$("source").value)return;
  showRunReport(data);
  msg("status",data.status+" · "+(data.kind||data.stop_reason||""));
  if(data.status==="manual_observation"){
   result=data;sources={student:source,reference:""};side="student";index=0;show();
  }else if(data.status==="benchmark_observation"){
   benchmarkResult=data;showBenchmark();
  }
 }catch(e){msg("status",e.message)}
 finally{analysisId=null;$("cancel").hidden=true;setBusy(false)}
}
$("observe-run").onclick=()=>runIndependent("/api/v4/observe",{stdin:$("manual-stdin").value,
 expected:$("sample-reviewed").checked?$("manual-expected").value:null,expected_reviewed:$("sample-reviewed").checked,
 comparison:$("sample-comparison").value,mode:"trace_profile",seconds:Number($("timing-seconds").value)});
$("plain-benchmark").onclick=()=>runIndependent("/api/v4/benchmark",{stdin:$("manual-stdin").value,repetitions:Number($("timing-repetitions").value),seconds:Number($("timing-seconds").value)});
$("scaling-benchmark").onclick=()=>runIndependent("/api/v4/benchmark",{package_key:$("packages").value,size_field:$("size-field").value.trim(),
 sizes:$("size-values").value.split(",").map(x=>Number(x.trim())),repetitions:Number($("timing-repetitions").value),seconds:Number($("timing-seconds").value)});
function showBenchmark(){
 const b=benchmarkResult;if(!b)return;
 $("benchmark-results").hidden=false;
 msg("benchmark-summary",b.stop_reason+" · "+b.physical_executions+" worker executions · "+b.elapsed_ms+" ms session");
 msg("benchmark-scope",b.scope);msg("benchmark-growth",JSON.stringify(b.growth,null,2));
 const tbody=$("benchmark-table").tBodies[0];tbody.replaceChildren();
 const ms=n=>Number.isFinite(n)?(n/1e6).toFixed(4):"—";
 for(const point of b.points){
  const s=point.summary,tr=document.createElement("tr");
  for(const v of [point.size??"manual",s.completed+"/"+s.requested,ms(s.wall_ns?.median),ms(s.cpu_ns?.median),
   s.wall_ns?ms(s.wall_ns.min)+" – "+ms(s.wall_ns.max):"—",s.timeouts,point.correctness]){
   const td=document.createElement("td");td.textContent=String(v);tr.append(td);
  }tbody.append(tr);
 }
 const view=$("benchmark-chart");view.replaceChildren();
 const sizes=b.points.filter(p=>Number.isFinite(p.size));
 if(sizes.length<2){msg("benchmark-chart","يلزم حجمان على الأقل لرسم منحنى.");return}
 const xMin=sizes[0].size,xMax=sizes.at(-1).size;
 const yMax=Math.max(1,...sizes.map(p=>p.summary.wall_ns?.max??0));
 const x=v=>50+520*(v-xMin)/Math.max(1,xMax-xMin),y=v=>215-175*v/yMax;
 const svg=svgEl("svg",{viewBox:"0 0 620 255",role:"img","aria-label":"وسيط زمن التنفيذ حسب الحجم. علامة × تشير إلى انتهاء المهلة وتظهر أسفل المحور دون قيمة زمنية."});
 svg.style.width="100%";svg.style.maxWidth="720px";
 svg.append(svgEl("path",{d:"M50 20 V215 H590",stroke:"currentColor",fill:"none"}));
 const units=svgEl("text",{x:55,y:15,fill:"currentColor","font-size":12});units.textContent="Wall time (ms)";svg.append(units);
 let previous=null;
 for(const p of sizes){
  const {wall_ns:wall,timeouts,completed,requested}=p.summary;
  const px=x(p.size);
  const label=svgEl("text",{x:px,y:239,fill:"currentColor","font-size":11,"text-anchor":"middle"});label.textContent=String(p.size);svg.append(label);
  if(timeouts){
   const mark=svgEl("text",{x:px,y:227,fill:"currentColor","font-size":14,"text-anchor":"middle",class:"benchmark-timeout"});
   const tip=svgEl("title",{});tip.textContent=p.size+" · انتهاء المهلة في "+timeouts+" من "+requested;mark.textContent="×";mark.append(tip);svg.append(mark);
  }
  if(!wall||completed!==requested){previous=null;continue}
  const py=y(wall.median);
  if(previous)svg.append(svgEl("line",{x1:previous[0],y1:previous[1],x2:px,y2:py,stroke:"#2563eb","stroke-width":2}));
  svg.append(svgEl("line",{x1:px,y1:y(wall.min),x2:px,y2:y(wall.max),stroke:"currentColor","stroke-width":1}));
  const circle=svgEl("circle",{cx:px,cy:py,r:4,fill:"#2563eb"}),tip=svgEl("title",{});
  tip.textContent=p.size+": "+ms(wall.median)+" ms · MAD "+ms(wall.mad)+" ms · "+p.correctness;circle.append(tip);svg.append(circle);
  previous=[px,py];
 }
 view.append(svg);
}
$("benchmark-export").onclick=()=>{
 if(!benchmarkResult)return;
 const url=URL.createObjectURL(new Blob([JSON.stringify(benchmarkResult,null,2)],{type:"application/json"}));
 const a=document.createElement("a");a.href=url;a.download="algoxray-benchmark.json";a.click();URL.revokeObjectURL(url);
};

function showLocalization(){
 const view=$("localization-rows"),bounds=$("bounds-findings");view.replaceChildren();bounds.replaceChildren();
 const loc=result?.evidence_localization||{};
 msg("localization-scope",loc.scope||"لا تتوفر أدلة كافية لترشيح موضع.");
 const effect=loc.effect_site;
 msg("effect-site",effect?"موضع ظهور الأثر · "+effect.kind:"لم يحدد موضع ظهور الأثر من اللقطات.");
 if(effect)$("effect-site").append(evidenceButton("L"+effect.line+(effect.event_id?" · "+effect.event_id:""),effect.line,effect.event_id));
 for(const row of loc.ranked||[]){
  const div=document.createElement("div");div.className="diagnostic-card";
  const button=document.createElement("button");button.textContent="L"+row.line+" · "+row.score.toFixed(3)+" · suspected";
  button.onclick=()=>jumpToEvidence(row.line,row.event_ids?.[0]);div.append(button);
  for(const signal of row.signals){
   const p=document.createElement("p");p.textContent=signal.kind+" (+"+signal.weight+"): "+signal.detail;div.append(p);
  }view.append(div);
 }
 if(!view.children.length)msg("localization-rows","لا يوجد ترشيح مسند كافٍ؛ قد يكون الشرط أو الكود المفقود سبباً محتملاً.");
 for(const finding of loc.loop_bounds||[]){
  const div=document.createElement("div");div.className="diagnostic-card";
  const b=document.createElement("button");b.textContent="L"+finding.line+" · "+finding.range_source;
  b.onclick=()=>jumpToEvidence(finding.line,finding.header_event_id);div.append(b);
  const p=document.createElement("p");p.textContent=finding.array+" length "+finding.array_length+
   " · recorded read indices "+JSON.stringify(finding.observed_read_indices)+" · omitted "+JSON.stringify(finding.omitted_indices);div.append(p);
  const h=document.createElement("p");h.textContent=finding.hypothesis;div.append(h);bounds.append(div);
 }
}
function renderAst(g,events){
 const tree=g.structure,view=$("ast-tree");
 if(!tree){view.replaceChildren();msg("ast-scope","No source structure");return}
 const key=side+":"+tree.source_sha256;
 if(view.dataset.sourceKey===key)return;
 view.dataset.sourceKey=key;view.replaceChildren();
 const unsupported=[...new Set((tree.unsupported||[]).map(node=>node.kind))];
 const scope=tree.status+" · "+tree.nodes.length+" nodes · "+tree.scope+
  (unsupported.length?" · دعم تحليل التحكم أو البيانات محدود لهذه البنى: "+unsupported.join(", "):"");
 msg("ast-scope",scope);
 const children=new Map();
 for(const n of tree.nodes){
  const list=children.get(n.parent_id)||[];list.push(n);children.set(n.parent_id,list);
 }
 const eventLinks=tree.event_links||[];
 function branch(parent){
  const ul=document.createElement("ul");
  for(const n of children.get(parent)||[]){
   const li=document.createElement("li"),b=document.createElement("button");
   b.type="button";b.className="ast-node";b.textContent=n.label+(n.source_span?" · L"+n.source_span.line+":"+n.source_span.column_utf8:"");
   b.title=n.preview||n.kind;
   if(n.source_span){
    const link=eventLinks.find(e=>e.candidate_node_ids.includes(n.id));
    b.onclick=()=>{
     stopTracePlayback();
     profileSelection={line:n.source_span.line,end_line:n.source_span.end_line,sourceSpan:n.source_span};
     if(link){const pos=events.findIndex(e=>e.event_id===link.event_id);if(pos>=0)index=pos}
     render();$("code").scrollIntoView({block:"center"});
     msg("ast-scope",scope+" · "+n.id+" · "+(link?link.association+" / "+link.event_id:"Static node; no recorded event association."));
    };
   }else b.disabled=true;
   li.append(b);
   if(children.has(n.id)){
    const details=document.createElement("details"),summary=document.createElement("summary");
    summary.textContent="children ("+children.get(n.id).length+")";details.open=n.depth<2;
    details.append(summary,branch(n.id));li.append(details);
   }ul.append(li);
  }
  return ul;
 }
 view.append(branch(null));
}

function showBranchCoverage(g){
 const rows=$("branch-coverage"),b=g.branches||{};rows.replaceChildren();
 msg("branch-coverage-scope",b.scope||"لا تتوفر ملاحظات فروع لهذا المسار.");
 for(const r of b.observed||[]){
  const button=document.createElement("button");
  button.textContent="L"+r.line+" → L"+r.target_line+" · "+r.kind+" · "+r.count+"×";
  button.onclick=()=>{
   const id=r.event_pairs?.[0]?.[0];const pos=result.witness[side].events.findIndex(e=>e.event_id===id);
   if(pos>=0)index=pos;profileSelection={line:r.line,end_line:r.line};render();
  };rows.append(button);
 }
 if(!rows.children.length)msg("branch-coverage","لا توجد انتقالات فروع مدعومة ضمن اللقطات.");
}
function showBranchRanking(){
 const rows=$("branch-ranking");rows.replaceChildren();const b=result?.suspiciousness?.branches||{};
 for(const r of b.ranked||[]){
  const button=document.createElement("button");
  button.textContent="L"+r.line+" → L"+r.target_line+" · "+r.kind+" · "+r.ochiai+" · F"+r.failing_coverage+"/P"+r.passing_coverage;
  button.onclick=()=>jumpToEvidence(r.line,r.witness_event_pairs?.[0]?.[0]);rows.append(button);
 }
 if(!rows.children.length)msg("branch-ranking","ترتيب الفروع يحتاج عينات ناجحة وفاشلة كاملة؛ غير متاح في هذا الطلب.");
}

let lastRunReport=null, importedReport=null, importGeneration=0;
const reportLimit=8*1024*1024;
async function reportHash(value){
 const bytes=new TextEncoder().encode(value);
 return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
}
function showRunReport(data){
 const r=data.run_report;if(!r||r.version!==1)return;
 lastRunReport=data;$("run-report-panel").hidden=false;
 msg("run-report-summary",r.operation+" | "+r.status+" | "+r.stop_reason+" | "+r.physical_executions+" worker calls | "+r.elapsed_ms+" ms");
 const tbody=$("run-report-stages").tBodies[0];tbody.replaceChildren();
 for(const stage of r.stages||[]){
  const tr=document.createElement("tr");
  for(const v of [stage.name,stage.status,stage.elapsed_ms,stage.executions]){
   const td=document.createElement("td");td.textContent=String(v??"");tr.append(td)
  }tbody.append(tr)
 }
 msg("run-report-detail",JSON.stringify(r,null,2));
}
$("run-report-export").onclick=async()=>{
 const data=lastRunReport;if(!data)return;
 try{
  const payload=JSON.stringify(data);
  const blob=new Blob([JSON.stringify({format:"algoxray_mvp_report",version:1,sha256:await reportHash(payload),payload})],{type:"application/json"});
  if(blob.size>reportLimit)throw Error("Report exceeds 8 MiB export limit");
  const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="algoxray-run-"+data.run_report.run_id+".json";a.click();URL.revokeObjectURL(url)
 }catch(e){msg("run-report-summary",e.message)}
};
$("run-report-import").onchange=async()=>{
 const generation=++importGeneration;
 importedReport=null;$("prepare-replay").hidden=true;$("reopen-details").hidden=true;
 const file=$("run-report-import").files[0];if(!file)return;
 try{
  if(file.size>reportLimit)throw Error("Report exceeds 8 MiB limit");
  const e=JSON.parse(await file.text());
  if(e.format!=="algoxray_mvp_report"||e.version!==1||typeof e.payload!=="string"||await reportHash(e.payload)!==e.sha256)throw Error("Invalid envelope or content hash");
  const data=JSON.parse(e.payload),r=data.run_report;
  if(!r||r.version!==1||typeof data.student_source!=="string"||new TextEncoder().encode(data.student_source).length>32768||await reportHash(data.student_source)!==r.source_sha256)throw Error("Invalid source identity");
  if(generation!==importGeneration)return;
  importedReport=data;msg("reopen-summary","Content hash checked; imported observations are NOT authenticated. "+r.operation+" | "+r.status+" | "+r.stop_reason);
  msg("reopen-detail",JSON.stringify(data,null,2));$("reopen-details").hidden=false;
  $("prepare-replay").hidden=!["analysis","profile","observe"].includes(r.operation)
 }catch(e){if(generation===importGeneration)msg("reopen-summary",e.message)}
};
$("prepare-replay").onclick=()=>{
 if(busy||!importedReport)return;
 const data=importedReport,r=data.run_report,p=r.parameters||{};
 if(r.operation!=="observe"&&(!/^[a-f0-9]{64}$/.test(r.package_sha256||"")||!Array.from($("packages").options).some(o=>o.value===r.package_sha256))){
  msg("reopen-summary","The identical locally approved package is required; imported files cannot approve it.");return
 }
 invalidateResult();$("source").value=data.student_source;$("trusted").checked=false;$("ai").checked=false;$("guided").checked=false;$("cloud-consent").checked=false;$("sample-reviewed").checked=false;$("patch-reviewed").checked=false;
 if(r.operation==="observe"){
  $("manual-stdin").value=typeof p.stdin==="string"?p.stdin:"";
  $("manual-expected").value="";
  if(Number.isFinite(p.seconds)&&p.seconds>=.05&&p.seconds<=3)$("timing-seconds").value=String(p.seconds)
 }else{
  $("packages").value=r.package_sha256;
  const c=data.witness?.case??data.partial_observation?.witness?.case??p.case??null;
  $(r.operation==="profile"?"profile-case":"analysis-case").value=c===null?"":JSON.stringify(c);
  // Replay the selected witness itself, not a new shrinking experiment.
  // For a search without a witness, restore the available search settings.
  if(r.operation==="analysis"){
   if(c!==null)$("reduce-count").value="0";
   else if(Number.isInteger(p.reduce_calls)&&p.reduce_calls>=0&&p.reduce_calls<=32)$("reduce-count").value=String(p.reduce_calls);
   if(Number.isInteger(p.count)&&p.count>=1&&p.count<=12)$("count").value=String(p.count);
   if(["boundary_random","hypothesis"].includes(p.generator))$("generator").value=p.generator;
   $("spectrum").checked=Boolean(p.spectrum);
  }
  if(Number.isFinite(r.limits?.session_wall_seconds)&&r.limits.session_wall_seconds>=1&&r.limits.session_wall_seconds<=300)$("session-seconds").value=String(r.limits.session_wall_seconds);
 }
 msg("reopen-summary","Prepared locally; source review and a new explicit Run/Profile/Observe action are required. AI and imported approvals are disabled.")
};

async function publishedCatalog() {
 const entries = await api("/api/v4/catalog");
 const select = $("catalog-published"), previous = select.value;
 select.replaceChildren(...entries.map(item => {
  const option = new Option(item.title + " · v" + item.version, item.key);
  option.dataset.problemId = item.id;
  return option;
 }));
 if (entries.some(item => item.key === previous)) select.value = previous;
}
$("catalog-authoring").addEventListener("toggle", () => {
 if ($("catalog-authoring").open) publishedCatalog().catch(error => msg("catalog-author-status", error.message));
});
$("catalog-visualization").addEventListener("change", event => {
 $("catalog-visual-fields").hidden = !event.target.value;
 $("catalog-graph-settings").hidden = event.target.value !== "graph";
});

function catalogVisualSettings(existing) {
 const kind = $("catalog-visualization").value;
 if (!kind) return {visualization: existing?.visualization || "execution",
   ...(existing?.visual_config ? {visual_config: existing.visual_config} : {})};
 const field = $("catalog-visual-field").value.trim();
 if (!field) throw Error("اكتب اسم حقل المدخل اللي بدك ترسمه.");
 const visual_config = {field};
 if (kind === "graph") {
  visual_config.vertex_base = Number($("catalog-graph-base").value);
  visual_config.function = $("catalog-graph-function").value.trim() || "<module>";
  visual_config.trace = Object.fromEntries(["current", "visited", "frontier", "distances", "parents"]
   .map(role => [role, $("catalog-graph-" + role).value.trim()]).filter(([, name]) => name));
  const output = $("catalog-path-output").value;
  const endpoint = id => {
    const value = $(id).value.trim();
    if (/^-?\d+$/.test(value)) {
      const number = Number(value);
      if (!Number.isSafeInteger(number)) throw Error("عقدة خارج نطاق الأعداد المدعومة.");
      return number;
    }
    return value;
  };
  if (output === "vertices" || output === "distance") {
    visual_config.path_comparison = {output, source: endpoint("catalog-path-source"), target: endpoint("catalog-path-target")};
  } else if (!output && existing?.visual_config?.field === field && existing.visual_config.path_comparison) {
    visual_config.path_comparison = existing.visual_config.path_comparison;
  }
 }
 return {visualization: kind, visual_config};
}

async function approveCatalogDraft() {
   const p = JSON.parse($("package").value);
   const origin = $("catalog-origin").value.trim();
   if (!origin) throw Error("اكتب مصدر المرجع قبل النشر.");
   const labels = $("catalog-tags").value.split(/[,،]/).map(value => value.trim()).filter(Boolean);
   const tags = [...new Map(labels.map(tag => [tag.normalize("NFC").toLowerCase(), tag])).values()];
   p.catalog = {
    version: $("catalog-version").valueAsNumber, reference_language: "python", reference_origin: origin,
    trust_basis: $("catalog-accepted").checked ? "accepted_reported_by_curator" : "curator_supplied_reference",
    url: $("catalog-url").value || (document.body.classList.contains("guided-workspace") ? "" : $("problem-url").value) || "",
    ...catalogVisualSettings(p.catalog),
    tags
   };
   p.test_plan ??= {version: 1, patterns: {}};
   p.controls = p.controls.map(control => ({...control, origin: control.origin || "owner_reviewed"}));
   const result = await api("/api/v4/packages/approve", {package: p, owner_reviewed: $("reviewed").checked});
   if (!result.key) {
    msg("approval", JSON.stringify(result.review, null, 2));
    throw Error("فشلت مراجعة المرجع على بعض الاختبارات المعلومة.");
   }
   return result.key;
}

async function catalogMutation(enabled) {
 if (busy) return;
 setBusy(true);
 $("catalog-publish").disabled = $("catalog-disable").disabled = true;
 try {
  let key = $("catalog-published").value;
  if (enabled) {
   key = await approveCatalogDraft();
  }
  if (!key) throw Error("اختر النسخة التي تريد تعطيلها.");
  const result = await api("/api/v4/catalog/publish", {package_key: key, enabled});
  msg("catalog-author-status", enabled ? "أصبحت المسألة متاحة في كتالوج الطالب." : "عُطّلت النسخة " + result.problem.version + ".");
  await publishedCatalog();
 } catch(error) {
  msg("catalog-author-status", error.message);
 } finally {
  $("catalog-publish").disabled = $("catalog-disable").disabled = false;
  setBusy(false);
 }
}
$("catalog-publish").addEventListener("click", () => catalogMutation(true));
$("catalog-disable").addEventListener("click", () => catalogMutation(false));


// Private preparation workspace. It never sends student source to the model,
// and a finished job does not publish until the operator explicitly reviews it.
(() => {
 const panel = document.createElement("section");
 panel.id = "catalog-preparation";
 panel.className = "panel";
 panel.innerHTML = `<h3>التحضير العميق للمسألة</h3>
 <p>يجهّز النظام اختبارات موجهة ونتائج مرجعية محفوظة لاستخدامها مع حلول الطلاب. ميزانية التحضير الافتراضية 10 دقائق.</p>
 <div class="toolbar">
 <button type="button" id="deep-prepare-start" class="ux-primary">جهّز المسألة الحالية</button>
 <button type="button" id="deep-prepare-existing">جهّز المسألة المنشورة المحددة</button>
 </div>
 <details><summary>ميزانية التحضير (إعدادات متقدمة)</summary>
 <label>الوقت بالثواني <input type="number" id="deep-seconds" value="600" min="1" max="3600"></label>
 <label>أقصى تشغيلات <input type="number" id="deep-workers" value="256" min="1" max="2000"></label>
 <label>أقصى اختبارات <input type="number" id="deep-cases" value="40" min="1" max="500"></label>
 <label>نسخ معيبة محتملة <input type="number" id="deep-mutants" value="6" min="1" max="32"></label>
 <label>خطوات الموديل <input type="number" id="deep-model-steps" value="8" min="1" max="100"></label>
 <label>ميزانية توسيع مصفوفة الأخطاء <input type="number" id="deep-matrix-calls" value="256" min="0" max="1000"></label>
 </details>
 <p id="deep-prepare-status" role="status" aria-live="polite">لم يبدأ التحضير.</p>
 <p id="deep-prepare-revision" dir="ltr"></p>
 <div id="deep-quality-summary" hidden><p id="deep-quality-counts"></p><p id="deep-reference-timing" hidden></p><p id="deep-matrix-summary"></p><ul id="deep-quality-gaps"></ul></div>
 <details id="deep-prepare-quality-details" hidden><summary>تفاصيل أدلة التحضير</summary><pre id="deep-prepare-quality" dir="ltr"></pre></details>
 <div class="toolbar"><button type="button" id="deep-prepare-cancel" disabled>إلغاء</button>
 <button type="button" id="deep-prepare-resume" disabled>استئناف / توسيع الحزمة</button></div>
 <label><input type="checkbox" id="deep-prepare-reviewed"> راجعت جودة الحزمة وحدودها؛ النشر التجريبي لا يثبت صحة جميع الحلول.</label>
 <button type="button" id="deep-prepare-publish" disabled>نشر الحزمة المحضرة</button>
 <div id="deep-publish-result" class="ux-status-message" hidden>
 <p id="deep-publish-message" role="status" aria-live="polite"></p>
 <a id="deep-publish-student" href="/v4/catalog" target="_blank" rel="noopener" hidden>افتح واجهة الطالب لمشاهدة المسألة</a></div>
 <details id="deep-publication-history"><summary>سجل النشر والرجوع لإصدار سابق</summary>
 <button type="button" id="deep-load-history">تحميل سجل المسألة المحددة</button>
 <label>الإصدار السابق <select id="deep-editions"></select></label>
 <button type="button" id="deep-rollback" disabled>استعادة الإصدار المحدد</button>
 <p id="deep-edition-status" role="status"></p></details>
 <details><summary>المعرفة المحلية للموديل (اختياري)</summary>
 <p>لا تدخل هذه البيانات في الحكم على الطالب أو التدريب. يُسترجع فقط ملخص قرارات الأدوات، دون الكود أو المدخلات والمخرجات.</p>
 <label><input type="checkbox" id="deep-knowledge-review"> راجعت المصدر والحقوق وأؤكد أن الحزمة بيانات تطوير، وليست بيانات تقييم محجوبة.</label>
 <label>أساس حق الاستخدام <input id="deep-knowledge-rights" minlength="12" maxlength="1000" placeholder="المرجع من تأليفنا، للاستخدام التطويري الخاص"></label>
 <button type="button" id="deep-knowledge-approve" disabled>اعتماد للاسترجاع المحلي فقط</button>
 <label>معرف الدليل للسحب <input id="deep-knowledge-id" dir="ltr" maxlength="64"></label>
 <button type="button" id="deep-knowledge-revoke">سحب الدليل من الاسترجاع</button>
 <p id="deep-knowledge-status" role="status"></p></details>`;
 $("catalog-authoring").append(panel);
 const memoryKey = "algoxray-preparation-job";
 let job = null, timer = null, inFlight = false, editions = null, publicationState = "unknown";
 const active = () => job && ["queued", "running", "cancelling"].includes(job.status);
 const canPublish = () => job?.status === "completed" && !job.readiness?.blocking?.length && !["checking","published"].includes(publicationState);
 function publicationMessage(state, message) {
  publicationState=state;
  const panel=$("deep-publish-result");
  panel.hidden=!message;
  panel.dataset.tone=state==="published"?"success":state==="error"?"warning":"neutral";
  msg("deep-publish-message",message);
  $("deep-publish-student").hidden=state!=="published";
 }
 function markPublished(count) {
  publicationMessage("published","تم نشر المسألة بنجاح في كتالوج الطالب — "+count+" اختباراً محفوظاً.");
  $("deep-prepare-reviewed").checked=false;
  if(job) render(job);
 }
 async function syncPublication(id) {
  if(!job || job.job_id!==id || job.status!=="completed" || inFlight) return;
  publicationMessage("checking","جاري التحقق من حالة النشر...");
  render(job);
  try {
   const result=await api("/api/v4/catalog/publication/history",{problem_id:job.problem_id});
   if(job?.job_id!==id || inFlight) return;
   const current=result.current;
   if(current?.enabled && current.key===job.package_key && current.prepared_key===job.artifact_key) markPublished(job.tests);
   else publicationMessage("unpublished","الحزمة جاهزة للمراجعة. لم تُنشر هذه النسخة بعد.");
  } catch(error) {
   if(job?.job_id===id && !inFlight) publicationMessage("error","تعذر التحقق من حالة النشر: "+error.message);
  } finally {if(job?.job_id===id) render(job);}
 }
 const qualityLabels = {
  preparation_incomplete: "التحضير جزئي أو ملغى.",
  mandatory_tests_missing: "بعض الاختبارات الإلزامية غير متوفرة.",
  local_planning_incomplete: "لم يؤكد المحرك خطوة تخطيط محلية صالحة.",
  no_additional_legal_tests: "لم يضف التحضير أي اختبار قانوني جديد.",
  single_reference: "الضوابط مغطاة ويعتمد الحكم على مرجع واحد.",
  no_confirmed_logic_mutants: "لم يُثبت شاهد لأي خطأ منطقي مولّد.",
  incomplete_mutation_matrix: "بعض أزواج الأخطاء والاختبارات لم تُحسم.",
  unobserved_test_levels: "بعض مستويات التوليد غير ممثلة.",
  independent_quality_evaluation_required: "أدلة هذه الحزمة تكفي للنشر التجريبي بعد المراجعة."
 };
 function options() {
  for (const id of ["deep-seconds","deep-workers","deep-cases","deep-mutants","deep-model-steps","deep-matrix-calls"])
   if (!$(id).checkValidity()) throw Error("راجع حدود ميزانية التحضير");
  return {wall_seconds: $("deep-seconds").valueAsNumber, worker_calls: $("deep-workers").valueAsNumber,
   cases: $("deep-cases").valueAsNumber, mutants: $("deep-mutants").valueAsNumber, model_steps: $("deep-model-steps").valueAsNumber, matrix_calls: $("deep-matrix-calls").valueAsNumber};
 }
 function render(data) {
  const changed = !job || job.job_id !== data.job_id || job.status !== data.status;
  if(!job || job.job_id!==data.job_id) publicationMessage("unknown","");
  job = data;
  if (changed) {
   $("deep-prepare-reviewed").checked = false;
   $("deep-knowledge-review").checked = false;
  }
  try { sessionStorage.setItem(memoryKey, job.job_id); } catch (_) {}
  const labels = {queued:"بانتظار التنفيذ", running:"عم يتحضر", cancelling:"جاري الإلغاء", cancelled:"أُلغي التحضير", partial:"حزمة جزئية", completed:"انتهت خطوات التحضير. راجع الجودة", failed:"تعذر التحضير"};
  const phases = {quality_refinement:"تحسين جودة الحزمة",oracle_and_boundaries:"المرجع والحدود", structure_and_relations:"بنية المدخل والعلاقات",
    adaptive_search:"اختيار أدوات الاستكشاف", mutation_matrix:"قياس كشف الأخطاء"};
  msg("deep-prepare-status", (labels[job.status] || job.status) + " | اختبارات: " + job.tests +
    " | تشغيلات: " + job.workers + " | خطوات AI: " + job.model_steps +
    (active() && phases[job.phase] ? " | " + phases[job.phase] : "") +
    (Number.isFinite(job.elapsed_seconds) ? " | " + job.elapsed_seconds + " ث" : "") +
    (job.stop_reason ? " | " + job.stop_reason : ""));
  msg("deep-prepare-revision", job.problem_id + " / " + job.package_key.slice(0,16));
  $("deep-prepare-quality-details").hidden = !job.quality;
  $("deep-quality-summary").hidden = !job.quality;
  msg("deep-prepare-quality", job.quality ? JSON.stringify(job.quality,null,2) : "");
  if (job.quality) {
   msg("deep-quality-counts", "المجموعة الأساسية: " + job.core + "، الموسّعة: " + job.tests +
    "، أخطاء منطقية مثبتة: " + job.quality.confirmed_wrong_answer_mutants);
   const q=job.quality;
   const total=q.possible_pairs||0;
   msg("deep-matrix-summary","مصفوفة الأخطاء: "+q.resolved_pairs+" / "+total+" زوج محسوم ("+(total?Math.round(100*q.resolved_pairs/total):0)+"%)؛ غير محسومة: "+(total-q.resolved_pairs)+". تغطية المستويات (قد يغطي الاختبار أكثر من مستوى): "+Object.entries(q.coverage_levels||q.levels||{}).map(([level,count])=>({published:"المنشورة",minimum:"الدنيا",maximum:"القصوى",near_limits:"قرب الحدود",middle:"الوسطى",varied:"المتنوعة"}[level]||level)+": "+count).join("، "));
   const finite=q.finite_body_coverage, rel=q.relation_observations;
   const detail=[];
   if(finite?.applicable)detail.push("تركيبات المدخل المحدودة: "+finite.covered+"/"+finite.possible+"؛ معزولة عند الحد الأدنى: "+finite.isolated+"/"+finite.possible);
   if(rel)detail.push("فرضيات العلاقات: "+rel.supported_on_observed_pair+" مدعومة تجريبياً، "+rel.falsified_on_observed_pair+" مرفوضة بالشاهد؛ ليست قواعد حكم.");
   if(q.mutation_families)detail.push("عائلات الأخطاء المثبتة: "+Object.values(q.mutation_families).filter(x=>x.confirmed>0).length);
   if(q.knowledge_review_eligible)detail.push("ملخص تطوير محلي محفوظ؛ السجلات المسترجعة المراجعة: "+q.knowledge_records+" (الاسترجاع بين المسائل يتطلب اعتماد الحقوق).");
   if(detail.length)msg("deep-matrix-summary",$("deep-matrix-summary").textContent+" — "+detail.join(" | "));
   const timing = job.quality.reference_performance;
   $("deep-reference-timing").hidden = !timing?.measured_cases;
   if (timing?.measured_cases) msg("deep-reference-timing", "زمن المرجع داخل العامل · الوسيط " +
    timing.median_case_wall_ms + " ms · أبطأ وسيط " + timing.slowest_case_wall_ms +
    " ms · المدخلات المقاسة: " + timing.measured_cases);
   const gaps = [...(job.readiness?.blocking || []), ...(job.readiness?.limitations || [])];
   $("deep-quality-gaps").replaceChildren(...gaps.map(code => {
    const item = document.createElement("li");
    item.textContent = qualityLabels[code] || code;
    return item;
   }));
  }
  $("deep-prepare-start").disabled = !!active() || inFlight;
  $("deep-prepare-existing").disabled = !!active() || inFlight;
  $("deep-prepare-cancel").disabled = !active() || job.status === "cancelling";
  $("deep-prepare-resume").disabled = !!active() || !job.resumable || inFlight;
  $("deep-prepare-reviewed").disabled = publicationState==="published" || publicationState==="checking" || inFlight;
  $("deep-prepare-publish").textContent=publicationState==="published"?"تم النشر":publicationState==="publishing"?"جاري النشر...":"نشر الحزمة المحضرة";
  $("deep-prepare-publish").disabled = !canPublish() || !$("deep-prepare-reviewed").checked || inFlight;
  $("deep-knowledge-approve").disabled = job.status !== "completed" || !$("deep-knowledge-review").checked || $("deep-knowledge-rights").value.trim().length < 12 || inFlight;
 }
 async function poll(id) {
  clearTimeout(timer);
  try {
   if (!token) { timer = setTimeout(() => poll(id),1000); return; }
   const data = await api("/api/v4/preparation/status", {job_id:id});
   if (job && job.job_id !== id) return;
   render(data);
   if(data.status==="completed") await syncPublication(id);
   if (active()) timer = setTimeout(() => poll(id),2000);
  } catch(error) {
   msg("deep-prepare-status", error.message);
   // A lost network response is not evidence that the job failed.
   if (active()) timer = setTimeout(() => poll(id),3000);
  }
 }
 async function start(kind) {
  if (inFlight || active() || busy) return;
  inFlight = true;
  if(job) render(job);
  $("deep-prepare-start").disabled = $("deep-prepare-existing").disabled = true;
  try {
   let key, resume = null, seed = 2026;
   if (kind === "resume") { key = job.package_key; resume = job.job_id; seed = job.seed; }
   else if (kind === "existing") key = $("catalog-published").value;
   else {
    setBusy(true);
    try { key = await approveCatalogDraft(); } finally { setBusy(false); }
   }
   if (!key) throw Error("اختر أو راجع مسألة أولاً");
   const data = await api("/api/v4/preparation/start", {package_key:key,seed,...options(),...(resume?{resume_job:resume}:{})});
   render(data);
   poll(data.job_id);
  } catch(error) { msg("deep-prepare-status", error.message); }
  finally { inFlight = false; if(job) render(job); else $("deep-prepare-start").disabled = $("deep-prepare-existing").disabled = false; }
 }
 $("deep-prepare-start").addEventListener("click", () => start("draft"));
 $("deep-prepare-existing").addEventListener("click", () => start("existing"));
 $("deep-prepare-resume").addEventListener("click", () => start("resume"));
 $("deep-prepare-cancel").addEventListener("click", async () => {
  if (!active()) return;
  try { render(await api("/api/v4/preparation/cancel",{job_id:job.job_id})); poll(job.job_id); }
  catch(error) { msg("deep-prepare-status",error.message); }
 });
 $("deep-prepare-reviewed").addEventListener("change", () => {if(job) render(job);});
 $("deep-knowledge-review").addEventListener("change", () => {if(job) render(job);});
 $("deep-knowledge-rights").addEventListener("input", () => {if(job) render(job);});
 $("deep-knowledge-approve").addEventListener("click", async () => {
  if (!job || job.status !== "completed" || !$("deep-knowledge-review").checked || inFlight) return;
  inFlight = true; render(job);
  try {
   const data = await api("/api/v4/preparation/knowledge/review", {job_id:job.job_id, owner_reviewed:true, eligible_development:true, rights_basis:$("deep-knowledge-rights").value.trim()});
   $("deep-knowledge-id").value = data.evidence_id;
   msg("deep-knowledge-status", "تم اعتماد الدليل للاسترجاع فقط؛ التدريب غير معتمد.");
  } catch(error) { msg("deep-knowledge-status", error.message); }
  finally {inFlight=false; $("deep-knowledge-review").checked=false; render(job);}
 });
 $("deep-knowledge-revoke").addEventListener("click", async () => {
  if(inFlight || active()) return;
  const id=$("deep-knowledge-id").value.trim();
  if(!/^[a-f0-9]{64}$/.test(id)) {msg("deep-knowledge-status", "أدخل معرف دليل صالح");return;}
  try {
   await api("/api/v4/preparation/knowledge/revoke",{evidence_id:id});
   msg("deep-knowledge-status","تم سحب الدليل من الاسترجاع المستقبلي؛ السجل التاريخي محفوظ.");
  } catch(error) {msg("deep-knowledge-status",error.message);}
 });
 $("deep-prepare-publish").addEventListener("click", async () => {
  if (!canPublish() || !$("deep-prepare-reviewed").checked || inFlight) return;
  inFlight = true;
  publicationMessage("publishing","جاري نشر الحزمة المحضرة...");
  render(job);
  try {
   const r = await api("/api/v4/preparation/publish",{job_id:job.job_id,owner_reviewed:true});
   if(r.status!=="published" || r.prepared_key!==job.artifact_key) throw Error("لم يؤكد الخادم نشر الحزمة المطلوبة.");
   markPublished(r.prepared_tests);
   try { await publishedCatalog(); } catch(error) {
    publicationMessage("published","تم نشر المسألة بنجاح — "+r.prepared_tests+" اختباراً محفوظاً. تعذر تحديث القائمة هنا؛ افتح واجهة الطالب.");
   }
  } catch(error) {
   publicationMessage("error","تعذر نشر الحزمة: "+error.message+" — يمكنك إعادة المحاولة.");
  }
  finally { inFlight = false; render(job); }
 });
 const selectedProblem = () => $("catalog-published").selectedOptions[0]?.dataset.problemId;
 function clearHistory() {
  editions = null;
  $("deep-editions").replaceChildren();
  $("deep-rollback").disabled = true;
  msg("deep-edition-status", "");
 }
 $("catalog-published").addEventListener("change", clearHistory);
 $("deep-load-history").addEventListener("click", async () => {
  clearHistory();
  const problem = selectedProblem();
  if (!problem) return;
  try {
   const data = await api("/api/v4/catalog/publication/history", {problem_id:problem});
   if (selectedProblem() !== problem) return;
   const history = data.history.filter(entry => !(entry.key === data.current?.key &&
    entry.prepared_key === data.current?.prepared_key && data.current.enabled));
   editions = {problem, revision:data.revision, history};
   $("deep-editions").replaceChildren(...history.map((entry, index) => new Option(
    "v" + entry.version + " · " + (entry.prepared_key || entry.key).slice(0, 12), String(index))));
   $("deep-rollback").disabled = !history.length;
   if (!history.length) msg("deep-edition-status", "لا يوجد إصدار سابق للاستعادة.");
  } catch (error) { msg("deep-edition-status", error.message); }
 });
 $("deep-rollback").addEventListener("click", async () => {
  const edition = editions?.history[Number($("deep-editions").value)];
  if (!edition || selectedProblem() !== editions.problem) return;
  $("deep-rollback").disabled = true;
  try {
   await api("/api/v4/catalog/publication/rollback", {problem_id:editions.problem,
    package_key:edition.key, prepared_key:edition.prepared_key || null, publication_revision:editions.revision});
   await publishedCatalog();
   clearHistory();
   if(job?.status==="completed") await syncPublication(job.job_id);
   msg("deep-edition-status", "تمت استعادة الإصدار " + edition.version + ".");
  } catch (error) { msg("deep-edition-status", error.message); }
 });
 try { const id=sessionStorage.getItem(memoryKey); if(id && /^[a-f0-9]{32}$/.test(id)) poll(id); } catch(_) {}
})();
