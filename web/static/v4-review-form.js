/* Human-supplied reference and independent tests. Parsing is only a projection
 * of the bounded grammar. Server preflight/owner review remain authoritative. */
window.AlgoXRayReviewForm=(()=>{
 const el=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e};
 const txt=(label,value,rows=3)=>{const wrap=el("label",label),input=el("textarea");input.dir="ltr";input.rows=rows;input.spellcheck=false;input.value=value??"";wrap.append(input);return {wrap,input}};
 function parse(m,raw){
  if(typeof raw!=="string"||new TextEncoder().encode(raw).length>(m.schema_version===2?2*1024*1024:16384))throw Error("حجم المدخل يتجاوز الحد المسموح.");
  if(!Array.isArray(m.fields)||!m.fields.length||m.fields.length>16)throw Error("قيود المسألة غير جاهزة.");
  const tokens=raw.trim()?raw.trim().split(/\s+/):[];let i=0;
  const take=()=>{if(i>=tokens.length)throw Error("المدخل ناقص بالنسبة إلى قيود المسألة.");return tokens[i++]};
  const integer=()=>{const token=take();if(!/^[+-]?[0-9]{1,16}$/.test(token))throw Error("توقعنا عدداً صحيحاً.");const n=Number(token);if(!Number.isSafeInteger(n))throw Error("العدد خارج النطاق المدعوم.");return n};
  const dim=(f,axis,c,cap)=>{
   const d=f[axis]??c[f[axis+"_from"]];
   if(!Number.isInteger(d)||d<0||d>cap)throw Error("طول أو بُعد غير صالح.");return d;
  };
  function body(){
   const c=Object.create(null);
   for(const f of m.fields){
    if(!f||typeof f.name!=="string"||! /^[a-z][a-z0-9_]{0,30}$/.test(f.name))throw Error("اسم حقل غير صالح.");
    if(f.kind==="int"){const n=integer();if(f.positive_steps_from){const digits=String(c[f.positive_steps_from]);const bound=Array.from(digits).reduce((a,x)=>a+Number(x),0)+digits.length-2;if(n>bound)throw Error("Positive decimal transition bound violated: "+f.name);}if(n<f.min||n>f.max)throw Error("الحقل "+f.name+" خارج النطاق "+f.min+" .. "+f.max+".");c[f.name]=n;}
    else if(f.kind==="word"){const w=take();if(f.decimal_min!==undefined&&(!/^[1-9][0-9]{0,39}$/.test(w)||BigInt(w)<BigInt(f.decimal_min)||BigInt(w)>BigInt(f.decimal_max)))throw Error("Exact integer range violated: "+f.name);if(f.exclude_repeated_token&&w===f.exclude_repeated_token.repeat(Math.floor(w.length/f.exclude_repeated_token.length)))throw Error("Repeated-token-only word forbidden: "+f.name);if(f.required_groups?.some(g=>!Array.from(w).some(x=>g.includes(x))))throw Error("Required character group missing: "+f.name);if(f.separator&&w.split(f.separator).some(x=>x.length!==1||!f.alphabet.includes(x)))throw Error("تركيب النص المفصول غير صالح: "+f.name);if(f.length_from){const parent=c[f.length_from],length=typeof parent==="string"?parent.length:parent;if(w.length!==length)throw Error("طول النص لا يطابق الحقل المرتبط: "+f.length_from);}if(w.length<f.min||w.length>f.max||(f.choices?!f.choices.includes(w):[...w].some(ch=>!f.alphabet.includes(ch))))throw Error("الحقل "+f.name+": طول الكلمة أو أحرفها لا تطابق القيود.");c[f.name]=w;}
    else if(f.kind==="ints"){
     const a=Array.from({length:dim(f,"length",c,m.schema_version===2?150000:100)},integer);
     const lo=Math.max(f.min,f.min_from?c[f.min_from]:f.min),hi=Math.min(f.max,f.max_from?c[f.max_from]*(f.max_from_factor??1):f.max);
     if(a.some(x=>x<lo||x>hi))throw Error("List element outside declared bounds: "+f.name);
     if(f.sorted&&a.some((x,j)=>j>0&&a[j-1]>x))throw Error("List must be non-decreasing: "+f.name);
     if(f.descending&&a.some((x,j)=>j>0&&a[j-1]<x))throw Error("List must be non-increasing: "+f.name);
     if(f.unique&&new Set(a).size!==a.length)throw Error("List must be unique: "+f.name);
     c[f.name]=a;
    }
    else if(f.kind==="matrix"){const a=Array.from({length:dim(f,"rows",c,32)},()=>Array.from({length:dim(f,"cols",c,32)},integer));
      if(a.flat().some(x=>x<f.min||x>f.max))throw Error("Matrix value outside bounds: "+f.name);
      if(f.ones!==undefined&&a.flat().filter(x=>x===1).length!==f.ones)throw Error("عدد الواحدات داخل المصفوفة لا يطابق القيود: "+f.name);
      c[f.name]=a;}
    else throw Error("نوع مدخل غير مدعوم في النموذج.");
   }
   for(const r of m.relations||[]){
    const a=c[r.left],b=c[r.right];
    if(!({le:a<=b,lt:a<b,ge:a>=b,gt:a>b,eq:a===b}[r.op]))throw Error("Scalar relation violated: "+r.left+" "+r.op+" "+r.right);
   }
   return c;
  }
  let c;
  if(m.repeat){
   const t=integer();const f=m.fields[0],cap=m.fields.length===1&&f.kind==="word"&&Array.isArray(f.choices)&&f.max<=2?100000:1000;if(t<m.repeat.min||t>m.repeat.max||t>cap)throw Error("عدد الحالات يجب أن يكون بين "+m.repeat.min+" و "+m.repeat.max+".");
   c={t,cases:Array.from({length:t},body)};
   const out=m.fields.find(f=>f.flow_role==="out"),enter=m.fields.find(f=>f.flow_role==="in");
   if(out||enter){
    if(!out||!enter)throw Error("Incomplete flow roles");
    let balance=0;
    for(const row of c.cases){if(row[out.name]>balance)throw Error("Flow departure exceeds balance");balance+=row[enter.name]-row[out.name];}
    if(balance!==0||c.cases[t-1][enter.name]!==0)throw Error("Flow must end empty");
   }
  }else c=body();
  if(i!==tokens.length)throw Error("توجد "+(tokens.length-i)+" قيمة إضافية بعد قراءة المدخل. راجع عدد الحالات وترتيب الحقول.");
  return c;
 }
 function format(m,c){
  const body=c=>m.lines.map(row=>row.map(k=>{
   const v=c[k];return Array.isArray(v)?(Array.isArray(v[0])?v.map(r=>r.join(" ")).join("\n"):v.join(" ")):String(v);
  }).join(" ")).join("\n")+"\n";
  return m.repeat?String(c.t)+"\n"+c.cases.map(body).join(""):body(c);
 }
 function normalizeInput(m,raw){
  // All supported fields are token-based. Preserve potentially meaningful
  // empty lines (zero-length words/lists); never normalize Python source.
  const canBeEmpty=m.fields.some(f=>f.kind==="word"&&f.min===0||f.kind==="ints"&&(f.length===0||f.length_from&&m.fields.find(x=>x.name===f.length_from)?.min===0));
  let lines=raw.replace(/\r\n?/g,"\n").split("\n").map(line=>line.trim().replace(/[ \t]+/g," "));
  if(!canBeEmpty){while(lines.length&&lines[0]==="")lines.shift();while(lines.length&&lines[lines.length-1]==="")lines.pop();}
  else if(lines[lines.length-1]==="")lines.pop();
  return lines.join("\n")+"\n";
 }
 function form(readPackage,writePackage,api,isBusy){
  const panel=el("div");panel.className="ux-human-review";
  const ref=txt("الحل المرجعي الذي راجعته","",5);ref.input.id="ux-reference-source";
  const note=el("p","أدخل حلّاً مرجعياً واختبارين على الأقل بنتائج تعرفها بشكل مستقل. لا تُستنتج النتائج من المرجع تلقائياً.");note.className="ux-description";
  const testList=el("div");testList.id="ux-control-form-list";
  let rows=[],manifestKey=null,baseline=null,dirty=false;
  const status=el("p");status.id="ux-control-form-status";status.setAttribute("role","status");status.className="ux-description";
  function addRow(stdin="",expected=""){
   if(rows.length>=8)return;
   const row=el("div");row.className="ux-human-test";
   const title=el("strong","اختبار مستقل "+(rows.length+1));const input=txt("المدخل",stdin,2),output=txt("الخرج المتوقع",expected,2);
   const remove=el("button","حذف");remove.type="button";
   const item={row,input:input.input,output:output.input,remove};
   remove.onclick=()=>{if(isBusy()||rows.length<=2)return;rows=rows.filter(x=>x!==item);row.remove();dirty=true;syncButtons()};
   input.input.oninput=output.input.oninput=()=>{dirty=true};row.append(title,input.wrap,output.wrap,remove);testList.append(row);rows.push(item);syncButtons();
  }
  function syncButtons(){
   for(const [index,r] of rows.entries()){r.remove.disabled=isBusy()||rows.length<=2;r.row.querySelector("strong").textContent="اختبار مستقل "+(index+1);}
   extra.disabled=isBusy()||rows.length>=8;
  }
  const extra=el("button","إضافة اختبار");extra.type="button";extra.onclick=()=>{if(!isBusy()){addRow();dirty=true}};
  ref.input.oninput=()=>{dirty=true};
  const save=el("button","حفظ المرجع والاختبارات");save.type="button";save.className="ux-primary";save.id="ux-save-controls";
  save.onclick=async()=>{
   if(isBusy())return;
   let pkg;
   try{
    pkg=readPackage();
    if(JSON.stringify(pkg)!==baseline||JSON.stringify(pkg.manifest)!==manifestKey)throw Error("تغيّرت القيود. افتح نموذج المراجعة مرة أخرى.");
    if(!ref.input.value.trim())throw Error("أضف الحل المرجعي أولاً.");
    pkg.reference=ref.input.value;
    pkg.controls=rows.map((r,index)=>{
     try{
      if(new TextEncoder().encode(r.input.value).length>65536)throw Error("المدخل الملصق كبير جداً.");
      const raw=normalizeInput(pkg.manifest,r.input.value);
      const c=parse(pkg.manifest,raw);
      if(raw!==format(pkg.manifest,c))
       throw Error("رتب المدخل على نفس أسطر المسألة. لا تغيّر الأسطر الداخلية المطلوبة.");
      const expected=["tokens","unordered_tokens","float_tokens"].includes(pkg.manifest.output)?r.output.value.trim():r.output.value;
      return {case:c,expected};
     }catch(e){throw Error("الاختبار "+(index+1)+": "+e.message);}
    });
    // Pure validation. A successful preflight neither executes nor approves.
    const checked=await api(pkg);
    if(isBusy()||JSON.stringify(readPackage())!==baseline)throw Error("تغيّرت المسألة أثناء الفحص.");
    dirty=false;baseline=JSON.stringify(pkg);writePackage(pkg);
    const blockers=[...(checked.uncited_attributes||[]),...(checked.sample_issues||[]),...(checked.unresolved||[]).filter(x=>!x.startsWith("Manual semantic review:"))];
    status.textContent=blockers.length?"حُفظت المسودة، لكن النشر يحتاج تصحيح القيود: "+blockers.join(" · "):"حُفظت المدخلات والمرجع. راجع القيود والنتائج قبل النشر؛ الحفظ ليس اعتماداً.";
   }catch(e){status.textContent=String(e.message||e)}
  };
  const reset=el("button","إلغاء التعديلات");reset.type="button";reset.onclick=()=>{if(!isBusy())refresh()};
  panel.append(note,ref.wrap,testList,extra,save,reset,status);
  function refresh(){
   let pkg;
   try{pkg=readPackage();if(!pkg?.manifest)throw Error()}catch(e){manifestKey=baseline=null;dirty=false;ref.input.value="";testList.replaceChildren();rows=[];save.disabled=true;status.textContent="جهّز قيود المسألة أولاً.";return}
   manifestKey=JSON.stringify(pkg.manifest);baseline=JSON.stringify(pkg);dirty=false;status.textContent="";
  note.textContent="أدخل حلاً مرجعياً واختبارين مستقلين على الأقل، وراجع الأمثلة المستوردة. "+(pkg.manifest.repeat?"السطر الأول عدد الحالات ("+pkg.manifest.repeat.min+"–"+pkg.manifest.repeat.max+")، ثم لكل حالة: ":"ترتيب المدخل: ")+pkg.manifest.lines.map(line=>line.join(" ")).join(" / ")+". تُنظّف الفراغات الزائدة دون حذف الأسطر الداخلية.";
   ref.input.value=typeof pkg.reference==="string"?pkg.reference:"";
   testList.replaceChildren();rows=[];
   try{for(const c of (pkg.controls||[]).slice(0,8))addRow(format(pkg.manifest,c.case),c.expected)}
   catch(e){status.textContent="تعذر عرض بعض الحالات؛ راجع العقد التقني."}
   if(!rows.length)for(const sample of (pkg.intake?.samples||[]).slice(0,8)){
   try{const raw=normalizeInput(pkg.manifest,sample.stdin);const c=parse(pkg.manifest,raw);if(raw===format(pkg.manifest,c))addRow(raw,sample.stdout);}catch(e){/* Invalid samples cannot become controls. */}
  }
  while(rows.length<2)addRow();
   syncButtons();save.disabled=isBusy();
  }
  function setBusy(v){ref.input.disabled=v;save.disabled=v||manifestKey===null;reset.disabled=v;for(const r of rows){r.input.disabled=v;r.output.disabled=v}syncButtons()}
  return {panel,refresh,setBusy,isDirty:()=>dirty};
 }
 return {form,parse,format,normalizeInput};
})();
