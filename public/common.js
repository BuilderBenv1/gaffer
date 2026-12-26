const $=i=>document.getElementById(i),cap=s=>s[0].toUpperCase()+s.slice(1),h=n=>(+n).toLocaleString("en-GB",{maximumFractionDigits:1});
function el(tag,cls,...kids){const e=document.createElement(tag);if(cls)e.className=cls;kids.flat().forEach(k=>k!=null&&e.append(k));return e}
const day=d=>new Date(d+"T12:00").toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric"});
const gap=q=>Math.round(100*(q.hours/q.actual-1)),extra=q=>q.reasons.filter(r=>+r.extra>0);
const verdict=q=>{const g=gap(q);return Math.abs(g)<1?"spot on":`${Math.abs(g)}% ${g<0?"under":"over"}`};
function bar(q,show={std:1,add:1,act:1}){const max=Math.max(q.standard,q.hours,q.actual)*1.06,pc=v=>100*v/max+"%",step=max>60?20:max>30?10:5,b=el("div","bar"),t=el("div","track"),k=el("div","ticks");
 const s=el("div","std",el("span","t",`${h(q.standard)}h standard`));s.style.width=show.std?pc(q.standard):0;t.append(s);
 if(show.add&&q.hours>q.standard){const more=q.hours-q.standard,a=el("div","add",el("span","t",`+${h(more)}h`));a.style.left=pc(q.standard);a.style.width=pc(more);t.append(a)}
 if(show.act){const a=el("div","act",el("b","",`Took ${h(q.actual)}h`));a.style.left=pc(q.actual);t.append(a)}
 for(let v=0;v<=max;v+=step){const i=el("i","",el("em","",v+(v?"":"h")));i.style.left=pc(v);k.append(i)}
 b.append(t,k);b.setAttribute("role","img");b.setAttribute("aria-label",`Standard ${h(q.standard)} hours.${show.add?` Gaffer quoted ${h(q.hours)} hours.`:""}${show.act?` The job took ${h(q.actual)} hours.`:""}`);return b}
function note(n,cls){return el("li",cls,el("b","",`“${n.text}”`),el("small","",`${cap(n.by)}, ${day(n.date)}`+(n.job?`. ${cap(n.type)} ${n.job}, quoted ${h(n.quoted)}h, took ${h(n.took)}h`:""),n.lesson?". Found through its debrief":""))}
function reason(r){const add=+r.extra>0;return el("div","reason"+(add?"":" zero"),el("h3","",add?`Add ${h(r.extra)} hours`:"Considered, nothing added"),el("p","",r.why))}
const story=fetch("/data/story.json").then(r=>{if(!r.ok)throw 0;return r.json()});

const clock=t=>t?new Date(t).toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit",second:"2-digit"}):"";
const STEP={"look up":"Looked everything up","price":"Priced it","check":"Checked by a second agent","second look":"Looked again"};
// One decision, step by step, exactly as it came back from Meko.
function trail(d,stopped){const past=j=>d.jobs[j]?`${j} (${d.jobs[j][0]}, quoted ${h(d.jobs[j][1])}h, took ${h(d.jobs[j][2])}h)`:j;
 const why=x=>x.reasons.length?x.reasons.map(r=>el("div","reason"+(+r.extra_hours>0?"":" zero"),el("strong","",+r.extra_hours>0?`+${h(r.extra_hours)} hours. `:"No extra hours. "),r.why,r.job_ids.length?el("p","small","Past jobs: "+r.job_ids.map(past).join(", ")):null)):el("p","","No reason found to change the standard hours.");
 return el("ol","trail",d.steps.flatMap(x=>{const li=el("li","",el("h4","",STEP[x.step]||x.step),el("p","small",[cap(x.agent),clock(x.at)&&"at "+clock(x.at),x.tokens?`${x.tokens.toLocaleString("en-GB")} tokens`:null].filter(Boolean).join(", ")),el("p","",x.said),x.reasons?why(x):null,
  x.verdict?el("p","",x.verdict):null,x.send_back?el("ul","",x.points.map(p=>el("li","",p))):null,x.details?.length?el("details","",el("summary","","What the checker made of each detail"),el("ul","",x.details.map(i=>el("li","",`“${i.said}” ${i.means}${i.covered_by?` (lesson: ${i.covered_by})`:""}`)))):null);
  return stopped&&x.step==="look up"?[li,el("li","cut",el("h4","","The server was stopped here, on purpose"),el("p","","A new request picked the quote up later. All it was given was the quote's number. It read the step above back from Meko and carried on."))]:[li]}))}
