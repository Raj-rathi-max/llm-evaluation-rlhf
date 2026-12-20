"use strict";
const $ = id => document.getElementById(id);
const state = {cases:[], current:null, stats:null, reviews:[], pref:null, blind:false, swapped:false, result:null, seq:0, evaluationSeq:0, view:"review", busy:false, demoReviews:[]};
const el = (tag, text, className) => {const e=document.createElement(tag); if(text!==undefined)e.textContent=text; if(className)e.className=className; return e;};
function clear(node){node.replaceChildren();}
function toast(message){$("toast").textContent=message;$("toast").hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$("toast").hidden=true,4500);}
async function api(path, options={}) {
  const r=await fetch(path,{...options,headers:{"Content-Type":"application/json",...(options.headers||{})}});
  if(!r.ok){let detail="Request failed ("+r.status+")";try{const j=await r.json();if(typeof j.detail==="string")detail=j.detail;}catch{}throw new Error(detail);}
  return r.json();
}
function payload(){return {response_a:$("responseA").value,response_b:$("responseB").value};}
function metric(label,value,description){let box=el("div",undefined,"metric");box.append(el("span",label),el("strong",String(value)),el("small",description));return box;}
function showView(view){
  state.view=view;document.querySelectorAll(".view").forEach(v=>v.hidden=v.id!=="view-"+view);
  document.querySelectorAll(".nav-btn").forEach(n=>{n.classList.toggle("selected",n.dataset.view===view);if(n.dataset.view===view)n.setAttribute("aria-current","page");else n.removeAttribute("aria-current")});
  $("breadcrumb").textContent={review:"Pairwise review",benchmark:"Benchmark",history:"Feedback history"}[view];
  if(view==="benchmark")renderBenchmark();if(view==="history")refresh().catch(e=>toast(e.message));
}
function setStats(s){
  state.stats=s; const total=s.benchmark.total;
  $("metricCases").textContent=total;$("metricReviewed").textContent=s.reviewed_cases;$("metricAgreement").textContent=s.benchmark.agreement.toFixed(1)+"%";$("metricPairs").textContent=s.exportable;
  $("metricReviewSub").textContent=Math.round(s.reviewed_cases/Math.max(1,total)*100)+"% dataset coverage";$("caseCount").textContent=total;$("reviewProgress").style.width=Math.min(100,100*s.reviewed_cases/Math.max(1,total))+"%";
  $("progressText").textContent=s.reviewed_cases+" / "+total+" cases reviewed";
  $("modeLabel").textContent=s.api_judge_enabled?"API judge ready":"Offline ready";$("sidebarMode").textContent=s.api_judge_enabled?"Optional API enabled":"Local evaluation";
  $("judgeStatus").textContent=s.api_judge_enabled?"Configured":"Offline";
  $("demoNotice").hidden=!s.demo_mode;
  if(s.demo_mode){$("modeLabel").textContent="Public demo";$("sidebarMode").textContent="Browser-only feedback";$("judgeStatus").textContent="Disabled";}
  $("runJudge").disabled=!s.api_judge_enabled||state.blind;
  $("judgeHelp").textContent=s.demo_mode?"Disabled in the public demo. Run the local version to configure an external judge.":s.api_judge_enabled?"Send the current candidates to your configured judge only when requested. Provider fees and data policies may apply.":"Set LLM_API_KEY and LLM_MODEL on the server to enable judging. No external requests run by default.";
}
const DEMO_KEY = "evalstudio.demo.reviews.v1";
function readDemoReviews(){
  try{const data=sessionStorage.getItem(DEMO_KEY);if(data!==null){const parsed=JSON.parse(data);if(Array.isArray(parsed))state.demoReviews=parsed.slice(0,50);}}catch{}
  return state.demoReviews;
}
function storeDemoReviews(rows){state.demoReviews=rows;try{sessionStorage.setItem(DEMO_KEY,JSON.stringify(rows));}catch{toast("Browser storage is unavailable; export before refreshing.");}}
function demoStats(s,rows){
  const counts={A:0,B:0,tie:0,skip:0};
  rows.forEach(r=>{if(Object.hasOwn(counts,r.preference))counts[r.preference]++});
  return {...s,total:rows.length,reviewed_cases:new Set(rows.filter(r=>r.preference!=="skip").map(r=>r.case_id)).size,counts,exportable:counts.A+counts.B};
}
async function refresh(){const [s,r]=await Promise.all([api("/api/stats"),api("/api/feedback")]);state.reviews=s.demo_mode?readDemoReviews():r;setStats(s.demo_mode?demoStats(s,state.reviews):s);renderQueue();renderBenchmark();renderHistory();}
function renderQueue(){
  const q=$("searchCases").value.trim().toLowerCase(),cat=$("categoryFilter").value;
  const completed=new Set(state.reviews.filter(r=>r.preference!=="skip").map(r=>r.case_id));
  const list=state.cases.filter(c=>(!cat||cat===c.category)&&(!q||[c.title,c.id,c.category].join(" ").toLowerCase().includes(q)));
  $("queueCount").textContent=list.length;clear($("caseQueue"));
  if(!list.length){$("caseQueue").append(el("p","No matching cases.","muted"));return;}
  list.forEach(c=>{let btn=el("button",undefined,"queue-item"+(state.current?.id===c.id?" active":""));let label=el("div");label.append(el("strong",c.title),el("small",c.id+" · "+c.category));btn.append(label,el("span",completed.has(c.id)?"✓":"", "done"));btn.setAttribute("aria-current",state.current?.id===c.id?"true":"false");btn.addEventListener("click",()=>loadCase(c.id).catch(e=>toast(e.message)));$("caseQueue").append(btn);});
}
function selectPref(pref){state.pref=pref;document.querySelectorAll("[data-pref]").forEach(b=>{const yes=b.dataset.pref===pref;b.classList.toggle("active",yes);b.setAttribute("aria-pressed",String(yes));});$("saveFeedback").disabled=!pref||state.busy;}
function resetPair(){
  const c=state.current;if(!c)return;
  $("responseA").value=state.swapped?c.response_b:c.response_a;$("responseB").value=state.swapped?c.response_a:c.response_b;
  invalidate();selectPref(null);$("notes").value="";$("confidence").value="3";$("saveStatus").textContent="";
}
function invalidate(){
  state.evaluationSeq++;state.result=null;
  for(const k of ["A","B"]){$("score"+k).textContent="—";$("result"+k).textContent=state.blind?"Blind review · score hidden":"Not yet evaluated";}
  $("systemPreference").textContent="Not evaluated";clear($("scoreGrid"));clear($("checksGrid"));$("judgeResult").hidden=true;selectPref(null);
}
async function loadCase(id){
  const seq=++state.seq;
  const c=await api("/api/cases/"+encodeURIComponent(id));
  if(seq!==state.seq)return;
  state.current=c;state.swapped=state.blind&&Math.random()<.5;
  $("caseId").textContent=c.id;$("caseTitle").textContent=c.title;$("caseCategory").textContent=c.category;$("caseDifficulty").textContent=c.difficulty;$("casePrompt").textContent=c.prompt;$("caseReference").textContent=c.reference;$("caseRationale").textContent=c.reference_rationale;
  $("referencePanel").open=false;$("referencePanel").hidden=state.blind;
  const index=state.cases.findIndex(x=>x.id===id);$("casePosition").textContent=(index+1)+" / "+state.cases.length;$("prevCase").disabled=index<=0;$("nextCase").disabled=index>=state.cases.length-1;
  resetPair();renderQueue();if(!state.blind)await evaluate();
}
function bar(letter,value,isB=false){let row=el("div",undefined,"bar-row"),track=el("div",undefined,"bar-track"),fill=el("div",undefined,"bar-fill"+(isB?" b":""));fill.style.width=Math.max(0,Math.min(100,value))+"%";track.append(fill);row.append(el("span",letter),track,el("strong",value.toFixed(1)));return row;}
function metricBars(label,a,b){let item=el("div",undefined,"score-item");item.append(el("small",label),bar("A",a),bar("B",b,true));return item;}
function renderEvaluation(r){
  $("scoreA").textContent=r.a.score.toFixed(1);$("scoreB").textContent=r.b.score.toFixed(1);
  for(const key of ["a","b"]){const d=r[key];$("result"+key.toUpperCase()).textContent=d.word_count+" words · "+d.checks.filter(x=>x.passed).length+"/"+d.checks.length+" checks passed";}
  $("systemPreference").textContent=r.preference==="tie"?"Heuristic tie":"Heuristic favors "+r.preference;
  clear($("scoreGrid"));$("scoreGrid").append(metricBars("Weighted rule score",r.a.rule_score,r.b.rule_score),metricBars("Token F1 overlap",r.a.nlp.f1*100,r.b.nlp.f1*100),metricBars("Term-frequency cosine",r.a.nlp.cosine*100,r.b.nlp.cosine*100));
  Object.keys(r.a.dimensions).forEach(k=>$("scoreGrid").append(metricBars(k,r.a.dimensions[k],r.b.dimensions[k])));
  clear($("checksGrid"));
  for(const key of ["a","b"]){let col=el("div");col.append(el("strong","Response "+key.toUpperCase()));r[key].checks.forEach(c=>{let line=el("div",undefined,"check-line");line.append(el("span",c.passed?"✓":"×",c.passed?"pass":"fail"),el("span",c.label));col.append(line);});$("checksGrid").append(col);}
}
async function evaluate(){
  if(!state.current||state.blind)return;const seq=++state.evaluationSeq, id=state.current.id,p=payload();
  if(!p.response_a.trim()||!p.response_b.trim()){toast("Both candidate responses are required.");return;}
  $("evaluatePair").disabled=true;
  try{const result=await api("/api/cases/"+id+"/evaluate",{method:"POST",body:JSON.stringify(p)});if(seq===state.evaluationSeq){state.result=result;renderEvaluation(result);}}
  catch(e){if(seq===state.evaluationSeq)toast(e.message);}
  finally{$("evaluatePair").disabled=state.blind;}
}
function changeBlind(){
  state.blind=!state.blind;$("blindToggle").setAttribute("aria-pressed",String(state.blind));$("blindToggle").lastChild.textContent=state.blind?" Blind review on":" Blind review off";
  $("scoringPanel").hidden=state.blind;$("evaluatePair").disabled=state.blind;$("judgeHelp").textContent=state.blind?"API judging is disabled during blind review.":"";
  if(state.stats)setStats(state.stats);
  if(state.current)loadCase(state.current.id).catch(e=>toast(e.message));
}
async function save(){
  if(!state.current||!state.pref||state.busy)return;
  const p=payload(),id=state.current.id,seq=state.seq;
  if(!p.response_a.trim()||!p.response_b.trim()){toast("Both candidate responses are required.");return;}
  state.busy=true;selectPref(state.pref);$("saveStatus").textContent="Saving…";
  try{
    const item={...p,preference:state.pref,confidence:Number($("confidence").value),notes:$("notes").value,blind:state.blind};
    let saved;
    if(state.stats?.demo_mode){
      const rows=readDemoReviews();
      if(rows.length>=50)throw new Error("Demo limit: 50 reviews per tab. Export your dataset before starting a new tab.");
      const prompt=state.current.prompt;
      const result=await api("/api/cases/"+id+"/evaluate",{method:"POST",body:JSON.stringify(p)});
      // No human notes, preference or feedback record are transmitted to the server.
      const row={id:Date.now(),case_id:id,prompt,...item,created_at:new Date().toISOString(),score_a:result.a.score,score_b:result.b.score};
      storeDemoReviews([row,...rows]);saved={id:rows.length+1};
    }else{
      saved=await api("/api/cases/"+id+"/feedback",{method:"POST",body:JSON.stringify(item)});
    }
    if(seq===state.seq){$("saveStatus").textContent="Saved review #"+saved.id;selectPref(null);$("notes").value="";}
    await refresh();toast(state.stats?.demo_mode?"Preference saved in this browser tab.":"Preference saved to local feedback store.");
  }catch(e){$("saveStatus").textContent="Not saved";toast(e.message);}
  finally{state.busy=false;$("saveFeedback").disabled=!state.pref;}
}
async function runJudge(){
  if(state.blind||!state.current||!state.stats?.api_judge_enabled)return;
  if(!window.confirm("Send this prompt, reference and both responses to the configured LLM API? Provider charges and data policies may apply."))return;
  const p=payload(),id=state.current.id,seq=state.seq,es=state.evaluationSeq;
  $("runJudge").disabled=true;$("judgeResult").hidden=false;$("judgeResult").textContent="Requesting rubric…";
  try{const r=await api("/api/cases/"+id+"/judge",{method:"POST",body:JSON.stringify(p)});if(seq===state.seq&&es===state.evaluationSeq){let s="Judge: "+r.model+"\nPreference: "+r.preference+"\n";for(const k of Object.keys(r.a))s+=k.replaceAll("_"," ")+": A "+r.a[k]+"/5 · B "+r.b[k]+"/5\n";$("judgeResult").textContent=s+"\n"+r.rationale;}}
  catch(e){if(seq===state.seq){$("judgeResult").textContent=e.message;}}
  finally{$("runJudge").disabled=state.blind||!state.stats?.api_judge_enabled;}
}
function renderBenchmark(){
  if(!state.stats)return;const b=state.stats.benchmark;clear($("benchmarkMetrics"));$("benchmarkMetrics").append(metric("Cases",b.total,"Curated synthetic cases"),metric("Matches",b.correct,"Agreement with fixture labels"),metric("Agreement",b.agreement+"%","Not independent accuracy"),metric("Categories",Object.keys(b.categories).length,"Quality dimensions"));
  clear($("categoryBars"));for(const [name,s] of Object.entries(b.categories)){const row=el("div",undefined,"category-stat"),track=el("div",undefined,"bar-track"),fill=el("div",undefined,"bar-fill");fill.style.width=(100*s.correct/s.total)+"%";track.append(fill);row.append(el("span",name),track,el("strong",s.correct+" / "+s.total));$("categoryBars").append(row);}
  clear($("benchmarkRows"));b.results.forEach(r=>{let tr=el("tr");[r.id,r.category,r.score_a.toFixed(1),r.score_b.toFixed(1),r.expected,r.predicted,r.match?"Match":"Mismatch"].forEach((x,i)=>tr.append(el("td",x,i===6?(r.match?"pass":"fail"):"")));$("benchmarkRows").append(tr);});
}
function renderHistory(){
  if(!state.stats)return;const s=state.stats;clear($("historyMetrics"));$("historyMetrics").append(metric("Total reviews",s.total,"Includes ties and skips"),metric("A preferences",s.counts.A,"Human choices"),metric("B preferences",s.counts.B,"Human choices"),metric("Exportable pairs",s.exportable,"A/B only"));
  clear($("historyRows"));$("emptyHistory").hidden=state.reviews.length!==0;
  state.reviews.forEach(r=>{const tr=el("tr");[r.id,r.case_id,r.preference,r.confidence+"/5",r.notes||"—",new Date(r.created_at).toLocaleString()].forEach(x=>tr.append(el("td",String(x))));$("historyRows").append(tr);});
}
function download(kind){
  if(!state.stats?.demo_mode){window.location.assign("/api/export/"+kind);return;}
  let rows=readDemoReviews();
  if(kind==="preferences")rows=rows.filter(r=>["A","B"].includes(r.preference)).map(r=>({prompt:r.prompt,chosen:r.preference==="A"?r.response_a:r.response_b,rejected:r.preference==="A"?r.response_b:r.response_a,metadata:{case_id:r.case_id,feedback_id:r.id,confidence:r.confidence,source:"human_review"}}));
  const blob=new Blob([rows.map(r=>JSON.stringify(r)+"\n").join("")],{type:"application/x-ndjson"}),url=URL.createObjectURL(blob),a=el("a");
  a.href=url;a.download=kind+".jsonl";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.querySelectorAll(".nav-btn").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
document.querySelectorAll("[data-pref]").forEach(b=>b.addEventListener("click",()=>selectPref(b.dataset.pref)));
$("searchCases").addEventListener("input",renderQueue);$("categoryFilter").addEventListener("change",renderQueue);
$("prevCase").addEventListener("click",()=>{let i=state.cases.findIndex(c=>c.id===state.current?.id);if(i>0)loadCase(state.cases[i-1].id).catch(e=>toast(e.message));});
$("nextCase").addEventListener("click",()=>{let i=state.cases.findIndex(c=>c.id===state.current?.id);if(i<state.cases.length-1)loadCase(state.cases[i+1].id).catch(e=>toast(e.message));});
$("resetPair").addEventListener("click",()=>{resetPair();if(!state.blind)evaluate()});$("evaluatePair").addEventListener("click",evaluate);
for(const key of ["A","B"]){$("response"+key).addEventListener("input",invalidate);}
$("blindToggle").addEventListener("click",changeBlind);$("saveFeedback").addEventListener("click",save);$("runJudge").addEventListener("click",runJudge);
$("refreshBenchmark").addEventListener("click",()=>refresh().catch(e=>toast(e.message)));
$("topExport").addEventListener("click",()=>download("preferences"));$("exportPrefs").addEventListener("click",()=>download("preferences"));$("exportAudit").addEventListener("click",()=>download("audit"));
(async()=>{try{state.cases=await api("/api/cases");[...new Set(state.cases.map(c=>c.category))].forEach(c=>{let option=el("option",c);option.value=c;$("categoryFilter").append(option);});await refresh();if(state.cases.length)await loadCase(state.cases[0].id);}catch(e){toast("Unable to initialize: "+e.message);$("caseTitle").textContent="Unable to load dataset";}})();
