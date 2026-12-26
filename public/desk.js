// Round four. This page only remembers how far the run has got. Each quote's own progress lives in Meko.
const $=i=>document.getElementById(i),size=o=>Object.keys(o||{}).length,wait=ms=>new Promise(r=>setTimeout(r,ms));
let st={v:4,desk:null,rulesKey:null,rules:false,next:0,lessons:null,decided:null,done:{},stopped:null,audits:{},table:{},paste:{},scores:{},model:""},info=null,busy=false,halt=false,lock=null;
try{const s=JSON.parse(localStorage.gaffer4||"null");if(s&&s.v===4)st=s}catch{}
const keep=()=>{try{localStorage.gaffer4=JSON.stringify(st)}catch{$("awake").textContent="This browser is out of space, so download the results before you close the page."}};
const say=(t,bad)=>{$("msg").textContent=t;$("msg").className=bad?"bad":"mute"};
async function api(action,b={}){const r=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json","X-Run-Password":$("pw").value.replace(/[^\x21-\x7e]/g,"")},body:JSON.stringify({desk:st.desk,...b,action:"desk_"+action}),signal:AbortSignal.timeout(200000)});
 if(r.status===401){info=null;throw Object.assign(Error("Wrong password, or you need to sign in to Vercel again."),{fatal:1})}
 let d;try{d=await r.json()}catch{throw Error("Server error "+r.status)}if(!r.ok)throw Error(d.error);return d}
async function each(ids,store,work,many=3){const todo=ids.filter(i=>!store[i]);let err=null;await Promise.all(Array.from({length:many},async()=>{while(todo.length&&!halt&&!err){const id=todo.shift();try{store[id]=await work(id);keep();draw()}catch(e){err=e}}}));if(err)throw err}
const steps=async id=>{for(;;){const r=await api("step",{id});if(r.done)return{steps:r.steps,meter:r.meter||null};if(halt)throw Error("Stopped.")}};
const all=o=>info.quotes.every(i=>o[i]),rows=o=>info.quotes.map(i=>o[i]);
const stages=[
 ["House rules in Meko's knowledge base",()=>st.rules,()=>st.rules?"done":"not yet",async()=>{if(!st.desk){st.desk=(await api("pack")).desk;keep()}if(!st.rulesKey){st.rulesKey=(await api("rules")).key;keep()}
  for(let i=0;i<30&&!halt;i++){const r=await api("rules_state",{key:st.rulesKey});if(r.state==="completed"){st.rules=true;keep();return}if(/failed|abandoned|oversized/.test(r.state)){st.rulesKey=null;throw Error("Meko couldn't read the house rules: "+(r.message||r.state))}await wait(4000)}}],
 ["Ten years of shop notes",()=>st.next>=info.notes,()=>`${st.next} of ${info.notes}`,async()=>{while(st.next<info.notes&&!halt){const d=await api("load",{start:st.next});st.next=d.next;keep();draw();if(d.error)throw Error(d.error)}}],
 ["Lessons for you to read",()=>!!st.lessons,()=>st.lessons?st.lessons.length+" suggested":"not yet",async()=>{const r=await api("suggest");st.lessons=r.lessons;st.suggested={usage:r.usage,debriefs:r.debriefs};keep()}],
 ["Your decisions",()=>!!st.decided,()=>st.decided?"saved":"waiting for you",async()=>{throw Object.assign(Error("Your turn. Read the lessons below, decide on each one, and press Save my decisions."),{fatal:1,ask:1})}],
 ["One quote stopped halfway on purpose",()=>!!st.stopped?.resumed,()=>st.stopped?.resumed?"stopped, then finished from Meko":"not yet",async()=>{const id=info.quotes[0];
  if(!st.stopped){const at=new Date().toISOString();let error=null;try{await api("step",{id,stop:true})}catch(e){if(!/on purpose/.test(e.message))throw e;error=e.message}if(!error)throw Error("The first quote was already under way, so it couldn't be stopped at the start.");st.stopped={id,at,error};keep()}
  await wait(20000);const resumed=new Date().toISOString();st.done[id]=await steps(id);st.stopped.resumed=resumed;keep()}],
 ["Quotes priced and checked",()=>all(st.done),()=>`${size(st.done)} of 40`,()=>each(info.quotes,st.done,steps)],
 ["Decisions read back from Meko",()=>all(st.audits),()=>`${size(st.audits)} of 40`,()=>each(info.quotes,st.audits,id=>api("audit",{id,expect:st.done[id].steps}))],
 ["Desk scored",()=>!!st.scores.desk,()=>st.scores.desk?"done":"not yet",async()=>{const audits=rows(st.audits);st.scores.first=await api("score",{audits,first:true});st.scores.desk=await api("score",{audits});keep()}],
 ["Compared with past hours only",()=>!!st.scores.table,()=>`${size(st.table)} of 40`,async()=>{await each(info.quotes,st.table,id=>api("table",{id}));if(all(st.table))st.scores.table=await api("score",{rows:rows(st.table)});keep()}],
 ["Compared with pasting everything in",()=>!!st.scores.paste,()=>`${size(st.paste)} of 40`,async()=>{const w=id=>api("paste",{id});if(!size(st.paste))await each(info.quotes.slice(0,1),st.paste,w,1);await each(info.quotes,st.paste,w,2);if(all(st.paste))st.scores.paste=await api("score",{rows:rows(st.paste)});keep()}]];
function draw(){const ok=info&&info.meko&&info.anthropic,asking=st.lessons&&!st.decided;$("go").disabled=busy||!ok||stages.every(s=>s[1]());$("stop").disabled=!busy;$("decide").disabled=busy||!ok;$("review").hidden=!asking;
 $("list").replaceChildren(...(info?stages.map(s=>{const l=document.createElement("li");l.textContent=`${s[0]}: ${s[2]()}`;return l}):[]));
 const of=v=>v.replace("/"," of "),N={first:"Gaffer, before the checker",desk:"Gaffer, after the checker",table:"Past hours only",paste:"Ten years pasted in"};
 $("out").replaceChildren(...Object.keys(N).filter(k=>st.scores[k]).map(k=>{const x=st.scores[k],tr=document.createElement("tr");[N[k],x.avg_error_pct+"%",of(x.loss_makers),of(x.overpriced_clean),of(x.fell_for_fixed_problem),of(x.explained),x.tokens_in.toLocaleString("en-GB")].forEach(v=>{const c=document.createElement("td");c.textContent=v;tr.append(c)});return tr}))
 if(asking&&!$("lessons").children.length)$("lessons").replaceChildren(...st.lessons.map((x,i)=>{const d=document.createElement("div");d.className="lesson";const add=(t,s,c)=>{const e=document.createElement(t);e.textContent=s;if(c)e.className=c;d.append(e);return e};
  add("h3",x.name);add("p",`${x.what_happens} Warning sign: ${x.warning_sign}`);add("p",x.notes.map(n=>`“${n.quote}”`).join(" "),"mute");add("p",`Seen on ${x.jobs.length} jobs, last on ${new Date(x.last+"T12:00").toLocaleDateString("en-GB",{day:"numeric",month:"long",year:"numeric"})}.`+(x.over_pct==null?"":` Those jobs took ${x.over_pct}% longer on average.`),"mute");
  [["yes","Still true"],["no","Put right since"]].forEach(([v,t])=>{const l=add("label","");const r=document.createElement("input");r.type="radio";r.name="l"+i;r.value=v;l.append(r," "+t)});return d}))}
async function run(){busy=true;halt=false;draw();say("Running.");let fails=0,asked=false;
 try{lock=await navigator.wakeLock.request("screen");$("awake").textContent="Screen staying on."}catch{$("awake").textContent="Keep this page open and the screen on."}
 const mark=()=>JSON.stringify([st.rulesKey,st.next,size(st.done),size(st.audits),size(st.table),size(st.paste),st.scores,st.stopped]);
 try{for(const s of stages)while(!s[1]()&&!halt){const m=mark();try{await s[3]();draw();if(!s[1]()&&!halt)throw Error("Still going")}catch(e){if(e.ask)asked=true;if(e.fatal)throw e;if(/free_tier_limit|quota/.test(e.message))throw Error("Meko says the free allowance has run out. "+e.message);
   fails=m===mark()?fails+1:1;if(fails>6)throw Error("Stopped after several tries. Download the results so far and send them to Claude. "+e.message);say(`Interrupted, carrying on in a few seconds. (${e.message})`);await wait(12000);if(!halt)say("Running.")}}
  say(halt?"Stopped. Press Run it to carry on.":"All done. Press Download results and send the file to Claude.")}catch(e){say(e.message,!asked)}
 busy=false;lock?.release();lock=null;$("awake").textContent="";keep();draw();if(asked)$("review").scrollIntoView()}
document.addEventListener("visibilitychange",async()=>{if(busy&&!document.hidden)try{lock=await navigator.wakeLock.request("screen")}catch{}});
$("go").onclick=run;$("stop").onclick=()=>{halt=true;say("Stopping after the current step.")};
$("decide").onclick=async()=>{const picks=st.lessons.map((x,i)=>document.querySelector(`input[name=l${i}]:checked`)?.value),by=$("by").value.trim();if(picks.includes(undefined))return say("Choose an answer for every lesson first.",true);if(!by)return say("Put your name in first.",true);
 $("decide").disabled=true;say("Saving to Meko.");try{const lessons=st.lessons.map((x,i)=>({...x,keep:picks[i]==="yes"})),r=await api("decide",{lessons,by});st.decided={by,at:new Date().toISOString(),keep:picks.map(p=>p==="yes"),reply:r};keep();run()}catch(e){say(e.message,true);$("decide").disabled=false}};
$("f").onsubmit=async e=>{e.preventDefault();try{const i=await api("check");$("keys").textContent=`Anthropic key: ${i.anthropic?"found":"missing"}. Meko key: ${i.meko?"found":"missing"}. Model: ${i.model}.`;if(st.model&&st.model!==i.model)throw Error(`This run started on ${st.model}, but Vercel is now set to another model. Change it back first.`);info=i;st.model=i.model;say("Ready. Press Run it.")}catch(x){say(x.message,true)}draw()};
$("save").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(st)],{type:"application/json"}));a.download="gaffer-results-4.json";a.click()};
draw();
