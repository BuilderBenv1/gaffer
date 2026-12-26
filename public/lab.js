const size=o=>Object.keys(o||{}).length,$=i=>document.getElementById(i),ARMS={table:"Hours table",all_notes:"Every note pasted in",meko:"Meko, shop notes only",lean:"Slimmer Gaffer"},HARD=Object.keys(ARMS);
const blank=()=>({v:3,packs:null,next:0,debriefs:{},rows:{practice:{lean:{}},hard:Object.fromEntries(HARD.map(a=>[a,{}]))},scores:{practice:{},hard:{}},loop:null,model:""});
let info=null,busy=false,halt=false,shaky=true,lock=null,auto=false,st=blank();
try{const s=JSON.parse(localStorage.gaffer3||"null"),old=JSON.parse(localStorage.gaffer2||"null");
 if(s&&s.v===3)st=s;else if(old&&old.v===2&&old.packs){Object.assign(st,{packs:old.packs,next:old.next,debriefs:old.debriefs,loop:old.loop,model:old.model})}}catch{}
// The search changed on 26 December, so quotes made with the old one are set aside, not mixed in.
if(!st.search){st.search="memory_search";const p=st.rows.practice.lean,m=st.rows.hard.meko,l=st.rows.hard.lean;if(size(p)+size(m)+size(l)){st.setAside={practice_lean:p,hard_meko:m,hard_lean:l,scores:st.scores};st.rows.practice.lean={};st.rows.hard.meko={};st.rows.hard.lean={};const{table,all_notes}=st.scores.hard;st.scores={practice:{},hard:{...(table&&{table}),...(all_notes&&{all_notes})}}}}
const say=(t,bad)=>{$("msg").textContent=t;$("msg").className=bad?"bad":"mute"},wait=ms=>new Promise(r=>setTimeout(r,ms));
let warned=false;
const keep=()=>{const put=()=>{localStorage.gaffer3=JSON.stringify(st)};try{put();return}catch{}try{localStorage.removeItem("gaffer2");localStorage.removeItem("gaffer");put()}catch{warned=true}};
async function api(b){const r=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json","X-Run-Password":$("pw").value.replace(/[^\x21-\x7e]/g,"")},body:JSON.stringify({packs:st.packs,...b}),signal:AbortSignal.timeout(150000)});
 if(r.status===401){info=null;throw Object.assign(Error("Wrong password, or you need to sign in to Vercel again."),{fatal:1})}
 let d;try{d=await r.json()}catch{throw Error("Server error "+r.status)}if(!r.ok)throw Error(d.error);return d}
const passed=()=>{const p=st.scores.practice.lean;return!!p&&p.avg_error_pct<=5&&+p.loss_makers.split("/")[0]<=2&&+p.explained.split("/")[0]>=26};
const stages=[["Shop notes in Meko",()=>st.next>=info.notes,()=>`${st.next} of ${info.notes}`,async()=>{if(!st.packs){st.packs=await api({action:"packs"});st.next=0;keep()}while(st.next<info.notes&&!halt){const d=await api({action:"load",start:st.next,resumed:shaky});shaky=false;st.next=d.next;keep();draw();if(d.error)throw Error(d.error)}}],
 ["Old jobs debriefed",()=>size(st.debriefs)>=info.debriefs.length,()=>`${size(st.debriefs)} of ${info.debriefs.length}`,()=>each(info.debriefs,st.debriefs,id=>api({action:"debrief",id}))],
 ["Practice: slimmer Gaffer",()=>!!st.scores.practice.lean,()=>`${size(st.rows.practice.lean)} of 40`+(st.scores.practice.lean?passed()?", passed":", didn't pass":""),()=>price("practice","lean",info.practice)],
 ["Hard test, four versions",()=>!passed()||HARD.every(a=>st.scores.hard[a]),()=>`${HARD.reduce((n,a)=>n+size(st.rows.hard[a]),0)} of 160`,async()=>{for(const a of HARD){if(halt)break;await price("hard",a,info.hard)}}]];
function draw(){const done=info&&stages.every(s=>s[1]()),ok=info&&info.meko&&info.anthropic;$("auto").disabled=busy||!ok||done;$("stop").disabled=!busy;$("reset").disabled=busy;$("loop").disabled=busy||!ok||!!st.loop||!(info&&stages[1][1]());
 $("list").replaceChildren(...(info?stages.map(s=>{const l=document.createElement("li");l.textContent=`${s[0]}: ${s[2]()}`;return l}):[]));
 $("s-loop").textContent=st.loop?`Before: ${st.loop.before.hours}h. After: ${st.loop.after.hours}h. It's in the download.`:"Not recorded.";
 const of=v=>v?v.replace("/"," of "):"-",row=(n,r,x)=>{const tr=document.createElement("tr");[n,size(r)+" of 40",x?x.avg_error_pct+"%":"-",of(x?.loss_makers),of(x?.overpriced_clean),of(x?.fell_for_fixed_problem),of(x?.explained),x?x.tokens_in.toLocaleString("en-GB"):"-"].forEach(v=>{const c=document.createElement("td");c.textContent=v;tr.append(c)});return tr};
 $("out").replaceChildren(row("Practice: "+ARMS.lean,st.rows.practice.lean,st.scores.practice.lean),...HARD.map(a=>row("Hard: "+ARMS[a],st.rows.hard[a],st.scores.hard[a])))}
async function job(f){busy=true;halt=false;draw();try{await f()}catch(e){say(e.message,true)}busy=false;auto=false;lock?.release();$("awake").textContent="";keep();draw()}
async function each(ids,done,work){const todo=ids.filter(i=>!done[i]);let err=null;await Promise.all([0,1,2].map(async()=>{while(todo.length&&!halt&&!err){const id=todo.shift();try{done[id]=await work(id);keep();draw()}catch(e){err=e}}}));if(err)throw err}
async function price(set,arm,ids){const r=st.rows[set][arm];if(st.scores[set][arm])return;await each(ids,r,id=>api({action:"quote",set,arm,id}));if(ids.every(i=>r[i]))st.scores[set][arm]=await api({action:"score",set,rows:ids.map(i=>r[i])})}
async function awake(){if(!auto||lock||document.hidden)return;try{lock=await navigator.wakeLock.request("screen");lock.addEventListener("release",()=>{lock=null});$("awake").textContent="Screen staying on."}catch{$("awake").textContent="This browser won't keep the screen on. Set your phone's auto-lock to Never for now."}}
document.addEventListener("visibilitychange",awake);
const mark=()=>JSON.stringify([st.next,size(st.debriefs),size(st.rows.practice.lean),HARD.map(a=>size(st.rows.hard[a])),st.scores]);
$("auto").onclick=()=>job(async()=>{auto=true;awake();let fails=0;say("Running.");
 for(const s of stages)while(!s[1]()&&!halt){const m=mark();try{await s[3]();if(!s[1]()&&!halt)throw Error("Still going")}catch(e){if(e.fatal)throw e;if(/free_tier_limit/.test(e.message))throw Error("Meko says the free allowance has run out. "+e.message);shaky=true;fails=m===mark()?fails+1:1;if(fails>8)throw Error("Stopped after several tries. "+e.message);say(`Interrupted, carrying on in a few seconds. (${e.message})`);await wait(12000);say("Running.")}}
 say(halt?"Stopped. Press Run it to carry on.":(passed()?"All done.":"Practice didn't pass, so the hard test hasn't been run.")+" Press Download results and send the file to Claude."+(warned?" This browser is out of space, so download before you close the page.":""))});
$("loop").onclick=()=>job(async()=>{say("Pricing the enquiry.");const before=await api({action:"loop_quote"});say("Telling Gaffer how the other job went.");const learned=await api({action:"loop_debrief"});if(!learned.lessons.length)throw Error("The debrief found no lesson, so there is nothing to show.");
 let after;for(let i=0;i<5;i++){say("Waiting for Meko to index the lesson.");await wait(6000);after=await api({action:"loop_quote",after:true});if(after.found)break}st.loop={before,learned,after};say("Recorded.")});
$("f").onsubmit=e=>{e.preventDefault();job(async()=>{const i=await api({action:"check"});$("keys").textContent=`Anthropic key: ${i.anthropic?"found":"missing"}. Meko key: ${i.meko?"found":"missing"}. Model: ${i.model}.`;if(st.model&&st.model!==i.model)throw Error(`These results used ${st.model}, but Vercel is set to another model. Change it back, or start over.`);info=i;st.model=i.model;say("Ready.")})};
$("stop").onclick=()=>{halt=true;say("Stopping after the current jobs.")};
$("reset").onclick=()=>{const b=$("reset");if(b.dataset.sure){st=blank();localStorage.removeItem("gaffer2");delete b.dataset.sure;b.textContent="Start over";keep();draw();say("Cleared.")}else{b.dataset.sure=1;b.textContent="Press again to clear everything"}};
$("save").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(st)],{type:"application/json"}));a.download="gaffer-results-3.json";a.click()};
draw();
