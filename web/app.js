"use strict";
const byId = id => document.getElementById(id);
const standalone = typeof bundled !== "undefined";
const token = standalone ? "" : location.hash.slice(1);
if (token) history.replaceState(null,"","/");
let data = {rows:[],sources:[]}, files, tab = "agenda", visible = [], version = 0;
const day = row => row.at.slice(0,10);
const time = row => row.at.slice(11);
const dateLabel = date => new Date(date+"T00:00:00Z").toLocaleDateString("en-GB",
  {timeZone:"UTC",day:"2-digit",month:"short",year:"numeric"});
function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function groupBy(rows, field) {
  const result = new Map();
  for (const row of rows) {
    const key = field(row);
    if (!result.has(key)) result.set(key,[]);
    result.get(key).push(row);
  }
  return result;
}
function options(id, title, groups, label) {
  const node = byId(id);
  node.replaceChildren(new Option(title,""));
  for (const [key,rows] of groups) node.add(new Option(label(key,rows),key));
}
function render() {
  const query = byId("query").value.trim().toLowerCase();
  const role = byId("roles").value, date = byId("dates").value;
  visible = data.rows.filter(r => (!role || r.group===role) && (!date || day(r)===date)
    && (r.name+" "+r.role).toLowerCase().includes(query));
  const roles = groupBy(visible,r=>r.group);
  const times = groupBy(data.rows,r=>r.at);
  const review = data.sources.filter(s=>s.status==="Review").length;
  byId("stats").textContent = [visible.length+" of "+data.rows.length+(data.rows.length===1?" interview":" interviews"),roles.size+(roles.size===1?" position":" positions"),
    data.engine,review?review+" to review":"",data.duplicates?data.duplicates+" duplicates removed":""].filter(Boolean).join("  ·  ");
  const list=byId("list"), messages=byId("messages");
  list.replaceChildren();
  messages.replaceChildren();
  byId("agenda").setAttribute("aria-pressed",tab==="agenda");
  byId("inbox").setAttribute("aria-pressed",tab==="inbox");
  byId("inbox").textContent=token?"Monitor status":"Source emails ("+data.sources.length+")";
  for(const id of ["csv","ics"]) byId(id).disabled=!visible.length;
  if(tab==="agenda") {
    for(const [stamp,rows] of groupBy(visible,day)) {
      const section=element("section"), heading=element("div",undefined,"heading");
      heading.append(element("h2",dateLabel(stamp)), element("span",rows.length===1?"1 interview":rows.length+" interviews"));
      section.append(heading);
      for(const r of rows) {
        const row=element("div",undefined,"row"), info=element("div");
        const initials=r.name.split(/\s+/).slice(0,2).map(n=>n[0]).join("").toUpperCase();
        const tone=[...roles.keys()].indexOf(r.group)%3;
        info.append(element("b",r.name),element("small",r.role));
        row.append(element("time",time(r)),element("span",initials,"avatar tone"+tone),info);
        if(times.get(r.at).length>1) row.append(element("span","Same start time","pill warn"));
        section.append(row);
      }
      list.append(section);
    }
  } else {
    const section=element("section");
    for(const [i,source] of data.sources.entries()) {
      if ((role||date||query) && !visible.some(r=>r.sources.includes(i))) continue;
      const row=element("div",undefined,"row"), info=element("div");
      info.append(element("b",source.subject||"Missing subject"),element("small",source.file+" · "+source.reason));
      row.append(info,element("span",source.status,source.status==="Review"?"pill warn":"pill"));
      section.append(row);
    }
    if(section.children.length) list.append(section);
  }
  for (const rows of roles.values()) {
    const lines=["Interview schedule • "+rows[0].role,"Bangkok time (UTC+7)"];
    for (const [stamp,entries] of groupBy(rows,day)) {
      lines.push("",dateLabel(stamp),...entries.map(r=>time(r)+"  "+r.name));
    }
    messages.append(element("pre",lines.join("\n")));
  }
  if(!visible.length) {
    messages.append(element("p","No interviews to preview."));
    if(!list.children.length) list.append(element("p","No matches. Clear filters or check the source emails.","empty"));
  }
}
function showError(text) {
  byId("alert").hidden=!text;
  byId("alert").textContent=text;
}
async function load(nextFiles, keep=false) {
  const current=++version;
  showError("");
  const engine=byId("engine");
  try {
    const body=token?{token}:{files:nextFiles,semantic:engine.value==="semantic"};
    const response=standalone ? null : await fetch(token?"/live":"/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const result=standalone ? bundled[byId("case").value] : await response.json();
    if(current!==version) return;
    if(response && !response.ok) throw new Error(result.error||"Cannot read the schedule.");
    files=nextFiles;
    data=result;
    const previous=[byId("roles").value,byId("dates").value];
    options("roles","All positions",groupBy(data.rows,r=>r.group),(_,rows)=>rows[0].role);
    options("dates","All dates",groupBy(data.rows,day),dateLabel);
    if(keep) {
      ["roles","dates"].forEach((id,i)=>{ if([...byId(id).options].some(o=>o.value===previous[i])) byId(id).value=previous[i]; });
    } else {
      byId("query").value="";
      tab="agenda";
    }
    byId("mode").textContent=token?"Private schedule":files?"Imported emails":"Sample inbox";
    render();
  } catch(error) {
    if(current!==version) return;
    showError(error.message+" The last successful view is unchanged.");
    engine.value=data.engine?.startsWith("Ollama")?"semantic":"offline";
  }
}
async function importFiles(input) {
  if(token || standalone || !input.length) return;
  const selected=[...input];
  if(selected.length>30 || selected.reduce((s,f)=>s+f.size,0)>10*1024*1024 ||
      selected.some(f=>!f.name.toLowerCase().endsWith(".eml")||!f.size||f.size>3*1024*1024))
    return showError("Choose up to 30 .eml files, 3 MB each and 10 MB total.");
  try {
    const encoded=await Promise.all(selected.map(file=>new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve({name:file.name,data:reader.result.split(",")[1]});
      reader.onerror=reject;
      reader.readAsDataURL(file);
    })));
    await load(encoded);
  } catch {showError("Unable to read these files.");}
}
function download(name,type,content) {
  const a=element("a");
  a.href=URL.createObjectURL(new Blob([content],{type}));
  a.download="interviews."+name;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
function csvCell(value) {
  const safe=/^[\s]*[=+@-]/.test(value)?"'"+value:value;
  return '"'+safe.replaceAll('"','""')+'"';
}
byId("csv").onclick=()=>{
  const rows=visible.map(r=>[day(r),time(r),r.name,r.role].map(csvCell).join(","));
  download("csv","text/csv;charset=utf-8","\ufeffDate,Bangkok time,Candidate,Position\r\n"+rows.join("\r\n")+"\r\n");
};
const escapeICS=s=>s.replaceAll("\\","\\\\").replace(/[,;]/g,"\\$&").replace(/[\r\n]+/g,"\\n");
const utc=d=>d.toISOString().slice(0,19).replace(/[-:]/g,"")+"Z";
function fold(line) {
  const encoder=new TextEncoder();
  let part="", output="";
  for(const ch of line) {
    if(encoder.encode(part+ch).length>75) {output+=part+"\r\n ";part=" ";}
    part+=ch;
  }
  return output+part;
}
byId("ics").onclick=async()=>{
  const rows=visible;
  const lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Interview Desk//Schedule//EN"];
  for(const r of rows) {
    const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify([r.at,r.group,r.name])));
    const uid=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,"0")).join("");
    lines.push("BEGIN:VEVENT","UID:"+uid+"@interview-desk.local","DTSTAMP:"+utc(new Date()),
      "DTSTART:"+utc(new Date(r.at+":00+07:00")),"CLASS:PRIVATE","SUMMARY:"+escapeICS(r.role+" — "+r.name),"END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  download("ics","text/calendar",lines.map(fold).join("\r\n")+"\r\n");
};
for(const id of ["query","roles","dates"]) byId(id).oninput=render;
for(const id of ["agenda","inbox"]) byId(id).onclick=()=>{tab=id;render();};
byId("clear").onclick=()=>{for(const id of ["query","roles","dates"]) byId(id).value="";render();};
byId("reset").onclick=()=>load(undefined);
byId("upload").onclick=()=>byId("files").click();
byId("files").onchange=e=>{importFiles(e.target.files);e.target.value="";};
byId("engine").onchange=()=>load(files);
document.ondragover=e=>{e.preventDefault();if(!token) document.body.classList.add("drop");};
document.ondragleave=()=>document.body.classList.remove("drop");
document.ondrop=e=>{e.preventDefault();document.body.classList.remove("drop");importFiles(e.dataTransfer.files);};
if(standalone) {
  byId("scenario").hidden=false;
  byId("engineLabel").hidden=byId("upload").hidden=true;
  byId("hint").textContent="Offline demo · fictional data · use python3 dashboard.py to import emails or run local AI";
  const notes={
    samples:"Three emails become two role summaries. Try the arrival sequence or review cases.",
    step1:"The first email schedules Mali Chan on 31 July.",
    step2:"Sales gets its own message. The engineering schedule stays unchanged.",
    step3:"The last email adds two earlier interviews. Engineering now starts on 30 July.",
    examples:"Two interviews share a start time. Open Source emails to see a position mismatch."
  };
  byId("case").onchange=()=>{byId("note").textContent=notes[byId("case").value];load();};
  byId("note").textContent=notes.samples;
  byId("reset").onclick=()=>{byId("case").value="samples";byId("case").onchange();};
}
if(token) {
  byId("engineLabel").hidden=byId("upload").hidden=true;
  byId("reset").textContent="Refresh";
  byId("hint").textContent="Read-only local schedule · refreshes every minute · exports contain personal data";
  setInterval(()=>load(undefined,true),60000);
}
load(undefined);
