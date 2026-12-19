import {indexSources, search} from "./retrieval.mjs";
import {browserQuestionHistory} from "./question-history.mjs";
const questionHistory = browserQuestionHistory();
const $=id=>document.getElementById(id);
const MAX_FILES=5, MAX_PAGES=100, MAX_BYTES=10*1024*1024, MAX_TEXT=220000;
const app={sources:[],index:indexSources([]),reading:false};
let modulePromise;
let generation=0;
function localPdf(){
  modulePromise ??= import("./pdf/pdf.min.mjs").then(pdf=>{
    pdf.GlobalWorkerOptions.workerSrc = new URL("./pdf/pdf.worker.min.mjs",import.meta.url).href;
    return pdf;
  }).catch(error=>{modulePromise=null; throw error;});
  return modulePromise;
}
const node=(tag,text,cls)=>{const el=document.createElement(tag); if(text)el.textContent=text;if(cls)el.className=cls;return el;};
function update(){
  app.index=indexSources(app.sources);
  $("file-list").replaceChildren();
  for(const source of app.sources){
    const row=node("li"), title=node("span",source.name), del=node("button","Remove","quiet");
    del.type="button"; del.setAttribute("aria-label","Remove "+source.name);
    del.addEventListener("click",()=>{
      app.sources=app.sources.filter(s=>s!==source);
      update(); clearAnswer(); $("file-status").textContent=source.name+" removed."; $("source-files").focus();
    });
    row.append(title,del); $("file-list").append(row);
  }
  $("question").disabled = !app.index.rows.length;
  $("run").disabled = !app.index.rows.length;
  $("clear-all").hidden = !app.sources.length;
  $("source-count").textContent=app.sources.length+" / "+MAX_FILES+" files";
}
function clearAnswer(){
  $("answer-label").textContent="AWAITING QUESTION";
  $("answer").textContent="Your matching excerpt will appear here.";
  $("citation").textContent="";
  $("passages").replaceChildren();
}
async function readFile(file){
  const ext=file.name.split(".").at(-1)?.toLowerCase();
  if(!["pdf","txt","md"].includes(ext))throw Error("Choose a PDF, TXT or Markdown file.");
  if(!file.size || file.size>MAX_BYTES)throw Error("Files must be nonempty and 10 MB or smaller.");
  const sections=[];
  if(ext==="pdf"){
    const {getDocument}=await localPdf();
    const task=getDocument({data:new Uint8Array(await file.arrayBuffer()),isEvalSupported:false,useWasm:false,enableXfa:false,useSystemFonts:false});
    try{
      const pdf=await task.promise;
      if(pdf.numPages>MAX_PAGES)throw Error("PDFs may have up to 100 pages.");
      let chars=0;
      for(let i=1;i<=pdf.numPages;i++){
        const page=await pdf.getPage(i);
        const items=(await page.getTextContent()).items;
        const text=items.map(item=>typeof item.str==="string"?item.str+(item.hasEOL?"\n":" "):"").join("").trim();
        chars+=text.length;
        if(chars>MAX_TEXT)throw Error("This file contains too much text. Split it into smaller files.");
        if(text)sections.push({label:"page "+i,text});
        page.cleanup();
      }
      if(!sections.length)throw Error("No selectable text found. Use a text-based PDF or a TXT copy.");
    }catch(error){
      if(error.name==="PasswordException")throw Error("Password-protected PDFs are not supported.");
      if(error.name==="InvalidPDFException")throw Error("This PDF could not be read.");
      throw error;
    }finally{await task.destroy().catch(()=>{});}
  }else{
    const value=(await file.text()).replace(/\r\n?/g,"\n");
    if(!value.trim() || value.includes("\0"))throw Error("This file does not contain readable text.");
    if(value.length>MAX_TEXT)throw Error("This file contains too much text. Split it into smaller files.");
    let start=1, paragraph=[];
    const lines=value.split("\n");
    function flush(){if(paragraph.length)sections.push({label:"paragraph at line "+start,text:paragraph.join("\n")});paragraph=[];}
    lines.forEach((line,i)=>{
      if(!line.trim()){flush();return;}
      if(!paragraph.length)start=i+1;
      paragraph.push(line);
    });
    flush();
  }
  const source={name:file.name,sections};
  if(!indexSources([source]).rows.length)throw Error("Not enough searchable text was found.");
  return source;
}
$("source-files").addEventListener("change",async event=>{
  if(app.reading)return;
  const files=[...event.target.files]; event.target.value="";
  const available=MAX_FILES-app.sources.length;
  if(!files.length)return;
  const run=++generation;
  app.reading=true; $("source-files").disabled=true; $("clear-all").disabled=true;
  $("file-status").textContent="Reading your files in this browser…";
  const messages=[];
  try{
    for(const file of files.slice(0,available)){
      try{const source=await readFile(file); if(run!==generation)return;app.sources.push(source);messages.push(file.name+" added.");}
      catch(error){messages.push(file.name+": "+(error?.message||"Could not read this document."));}
    }
    if(files.length>available)messages.push("The workspace holds up to five files. Remove a file to add another.");
    update(); clearAnswer();
    $("file-status").textContent=messages.join(" ");
    if(app.sources.length)$("question").focus();
  }finally{
    app.reading=false; $("source-files").disabled=false; $("clear-all").disabled=false;
  }
});
function reset(moveFocus=true){
  generation++; app.sources=[]; $("question").value=""; $("source-files").value=""; update(); clearAnswer();
  $("file-status").textContent=""; if(moveFocus)$("source-files").focus();
}
$("clear-all").addEventListener("click",()=>reset());
window.addEventListener("pagehide",()=>reset(false));
$("ask").addEventListener("submit",event=>{
  event.preventDefault();
  const question=$("question").value.trim();
  if(!question || !app.index.rows.length)return;
  questionHistory.record(question, "Document workspace");
  const result=search(app.index,question);
  $("answer-label").textContent=result.answer?"MATCHING EXCERPT":"NOT ENOUGH EVIDENCE";
  $("answer").textContent=result.answer?.quote ?? "I couldn’t find a passage in your sources with enough evidence to answer that. Try the terms used in the file.";
  $("citation").textContent=result.answer?result.answer.name+" · "+result.answer.label:"";
  $("passages").replaceChildren();
  for(const passage of result.related){
    const card=node("article","","passage");
    card.append(node("strong",passage.name+" · "+passage.label),node("p",passage.quote));
    $("passages").append(card);
  }
  if(!result.related.length)$("passages").append(node("p","No other related passages.","muted"));
});
$("out").addEventListener("click",async ()=>{
  reset(false);
  try{const r=await fetch("/api/logout",{method:"POST"});if(!r.ok)throw Error(); location.replace("/");}
  catch{$("file-status").textContent="Files cleared. Could not sign out; please try again.";}
});
update();
