const $=i=>document.getElementById(i),ARMS={none:"Enquiry only",table:"Hours table",all_notes:"Every note pasted in",meko:"Meko, shop notes only",gaffer:"Gaffer, with debriefs"};
const blank=()=>({v:2,packs:null,next:0,debriefs:{},rows:{practice:{gaffer:{}},final:Object.fromEntries(Object.keys(ARMS).map(a=>[a,{}]))},scores:{practice:{},final:{}},loop:null,model:""});
let shaky=true,lock=null,auto=false,info=null,busy=false,halt=false,st=blank();
try{const s=JSON.parse(localStorage.gaffer2||"null");if(s&&s.v===2)st=s}catch{}
const keep=()=>{try{localStorage.gaffer2=JSON.stringify(st)}catch{say("This browser is out of space to save progress. Download the results before you leave.",true)}};
const say=(t,bad)=>{$("msg").textContent=t;$("msg").className=bad?"bad":"mute"},size=o=>Object.keys(o).length;
async function api(b){const r=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json","X-Run-Password":$("pw").value.replace(/[^\x21-\x7e]/g,"")},body:JSON.stringify({packs:st.packs,...b}),signal:AbortSignal.timeout(150000)});if(r.status===401){info=null;throw Object.assign(Error("Wrong password, or you need to sign in to Vercel again."),{fatal:1})}
 let d;try{d=await r.json()}catch{throw Error("Server error "+r.status+". Press the button again to carry on.")}if(!r.ok)throw Error(d.error);return d}
const button=b=>document.querySelector(`[data-b=${b}]`);
function state(){const L=info&&st.packs&&st.next>=info.notes,D=info&&L&&size(st.debriefs)>=info.debriefs.length,P=!!st.scores.practice.gaffer,F=size(st.scores.final)===5;return{L,D,P,F}}
function draw(){const s=state(),on=(b,v)=>button(b).disabled=busy||!info||!info.meko||!info.anthropic||!v;
 on("load",!s.L);on("debrief",s.L&&!s.D);on("practice",s.D&&!s.P);on("final",s.P&&!s.F);on("loop",s.F&&!st.loop);$("auto").disabled=busy||!info||!info.meko||!info.anthropic||s.P;$("stop").disabled=!busy;$("reset").disabled=busy;
 const lessons=Object.values(st.debriefs).reduce((n,d)=>n+d.lessons.length,0),luck=Object.values(st.debriefs).reduce((n,d)=>n+d.bad_luck.length,0);
 $("s-load").textContent=`${st.next} notes loaded.`;$("s-debrief").textContent=`${size(st.debriefs)}${info?" of "+info.debriefs.length:""} jobs debriefed. ${lessons} lessons saved, ${luck} set aside as bad luck.`;
 $("s-practice").textContent=`${size(st.rows.practice.gaffer)} of 40 priced.`;$("s-final").textContent=`${Object.values(st.rows.final).reduce((n,r)=>n+size(r),0)} of 200 quotes done.`;
 $("s-loop").textContent=st.loop?`Before: ${st.loop.before.hours}h. After: ${st.loop.after.hours}h.`:"Not recorded.";
 const of=v=>v?v.replace("/"," of "):"-",row=(n,r,x)=>{const tr=document.createElement("tr");[n,size(r)+" of 40",x?x.avg_error_pct+"%":"-",of(x?.loss_makers),of(x?.overpriced_clean),of(x?.fell_for_fixed_problem),of(x?.explained),x?x.tokens_in.toLocaleString("en-GB"):"-"].forEach(v=>{const c=document.createElement("td");c.textContent=v;tr.append(c)});return tr};
 $("out").replaceChildren(row("Practice: Gaffer",st.rows.practice.gaffer,st.scores.practice.gaffer),...Object.entries(ARMS).map(([k,n])=>row("Final: "+n,st.rows.final[k],st.scores.final[k])))}
async function job(f){busy=true;halt=false;draw();try{await f()}catch(e){say(e.message,true)}busy=false;keep();draw()}
async function each(ids,done,work,label){const todo=ids.filter(i=>!done[i]);let n=ids.length-todo.length,err=null;
 await Promise.all([0,1,2].map(async()=>{while(todo.length&&!halt&&!err){const id=todo.shift();try{done[id]=await work(id);keep();say(`${label}: ${++n} of ${ids.length}`);draw()}catch(e){err=e}}}));if(err)throw err}
async function price(set,arm,ids){const r=st.rows[set][arm];if(st.scores[set][arm])return;await each(ids,r,id=>api({action:"quote",set,arm,id}),`${set==="final"?"Final test":"Practice"}, ${ARMS[arm]}`);
 if(ids.every(i=>r[i]))st.scores[set][arm]=await api({action:"score",set,rows:ids.map(i=>r[i])})}
$("f").onsubmit=e=>{e.preventDefault();job(async()=>{info=await api({action:"check"});$("keys").textContent=`Anthropic key: ${info.anthropic?"found":"missing"}. Meko key: ${info.meko?"found":"missing"}. Model: ${info.model}.`;
 if(st.model&&st.model!==info.model){info=null;throw Error(`These results used ${st.model}, but Vercel is set to another model. Change it back, or start over.`)}st.model=info.model;say("Ready.")})};
const run={async load(){if(!st.packs){st.packs=await api({action:"packs"});st.next=0;keep()}while(st.next<info.notes&&!halt){const d=await api({action:"load",start:st.next,resumed:shaky});shaky=false;st.next=d.next;keep();draw();say(`Loading notes: ${st.next} of ${info.notes}`);if(d.error)throw Error(`Stopped at note ${st.next}. ${d.error}`)}},
 async debrief(){await each(info.debriefs,st.debriefs,id=>api({action:"debrief",id}),"Debriefs")},
 async practice(){await price("practice","gaffer",info.practice)},
 async final(){for(const a of Object.keys(ARMS)){if(halt)break;await price("final",a,info.final)}},
 async loop(){const before=await api({action:"loop_quote"});say("Priced once. Telling Gaffer how the other job went.");const learned=await api({action:"loop_debrief"});if(!learned.lessons.length)throw Error("The debrief found no lesson, so there is nothing to show.");
  let after;for(let i=0;i<5;i++){say("Waiting for Meko to index the lesson.");await new Promise(r=>setTimeout(r,6000));after=await api({action:"loop_quote",after:true});if(after.found)break}st.loop={before,learned,after}}};
for(const b in run)button(b).onclick=()=>job(async()=>{await run[b]();say(halt?"Stopped. Press the same button to carry on.":"Done. The next step is ready.")});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function awake(){if(!auto||lock||document.hidden)return;try{lock=await navigator.wakeLock.request("screen");lock.addEventListener("release",()=>{lock=null});$("awake").textContent="Screen staying on."}catch{$("awake").textContent="This browser won't keep the screen on. Set your phone's auto-lock to Never for now."}}
document.addEventListener("visibilitychange",awake);
$("auto").onclick=()=>job(async()=>{auto=true;awake();let fails=0;const ready={load:"L",debrief:"D",practice:"P"};
 for(const b in ready)while(!state()[ready[b]]&&!halt){const mark=JSON.stringify([st.next,size(st.debriefs),size(st.rows.practice.gaffer)]);
  try{await run[b]()}catch(e){if(e.fatal){auto=false;lock?.release();throw e}shaky=true;fails=mark===JSON.stringify([st.next,size(st.debriefs),size(st.rows.practice.gaffer)])?fails+1:1;if(fails>8){auto=false;lock?.release();throw Error("Stopped after several tries. "+e.message)}
   say(`Interrupted, carrying on in a few seconds. (${e.message})`);await wait(12000)}}
 auto=false;lock?.release();$("awake").textContent="";say(halt?"Stopped. Press the button to carry on.":"All done. Press Download results and send the file to Claude. Don't run the final test yet.")});
$("stop").onclick=()=>{halt=true;say("Stopping after the current jobs.")};
$("reset").onclick=()=>{const b=$("reset");if(b.dataset.sure){st=blank();delete b.dataset.sure;b.textContent="Start over";keep();draw();say("Cleared.")}else{b.dataset.sure=1;b.textContent="Press again to clear everything"}};
$("save").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(st)],{type:"application/json"}));a.download="gaffer-results-2.json";a.click()};
draw();
