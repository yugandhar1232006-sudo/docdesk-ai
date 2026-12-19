import {browserQuestionHistory} from "./question-history.mjs";
const questionHistory = browserQuestionHistory();
const $ = (id) => document.getElementById(id);
const examples = ["How long does a CSV export link last?", "Where are role changes recorded?", "Can exports be emailed automatically every Friday?"];
for (const q of examples) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = q;
  b.addEventListener("click", () => { $("question").value = q; $("question").focus(); });
  $("examples").append(b);
}
function render(container, passages, prefix){
  container.replaceChildren();
  for (const p of passages) {
    const el = document.createElement("article"), top = document.createElement("div");
    const name = document.createElement("strong"), body = document.createElement("p");
    el.className = "passage"; el.id = prefix + p.id;
    top.className = "passage-title"; name.textContent = p.id + " · " + p.title;
    top.append(name);
    if (typeof p.similarity === "number") {
      const score = document.createElement("span");
      score.className = "score";
      score.textContent = "Cosine similarity " + p.similarity.toFixed(3);
      top.append(score);
    }
    body.textContent = p.body;
    el.append(top, body); container.append(el);
  }
}
fetch("/api/sources").then(r => { if (!r.ok) throw Error(); return r.json(); })
  .then(data => {
    render($("manual"), data.sources, "manual-");
    if (data.private_handbook_search) {
      $("sample-question-note").hidden = false;
    }
  })
  .catch(() => { $("manual").textContent = "The manual could not be loaded."; });
$("ask").addEventListener("submit", async e => {
  e.preventDefault();
  const q = $("question").value.trim();
  if (!q) { $("status").textContent = "QUESTION REQUIRED"; $("question").focus(); return; }
  questionHistory.record(q, "Sample handbook");
  $("run").disabled = true;
  $("status").textContent = "WORKING";
  $("answer").textContent = "Checking the manual…";
  $("citation").hidden = true;
  $("mode").hidden = true;
  $("passages").replaceChildren();
  try {
    const r = await fetch("/api/ask", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question:q,retrieval_only:$("trace").checked})
    });
    const data=await r.json();
    if (!r.ok) throw Error(typeof data.detail === "string" ? data.detail : "Question could not be processed.");
    if (data.mode) {
      $("mode").textContent = {handbook_search:"Handbook search · no external model",gemini_sample:"Live Gemini sample",local_model:"Local model"}[data.mode] || "";
      $("mode").hidden = !$("mode").textContent;
    }
    $("status").textContent = {answered:"SOURCE FOUND", insufficient:"NOT ENOUGH EVIDENCE", retrieval_only:"RETRIEVAL ONLY"}[data.status] || "DONE";
    $("answer").textContent = data.answer ?? "Generation was skipped. Inspect the ranked passages below.";
    render($("passages"), data.passages, "source-");
    if (data.citation) {
      $("citation").textContent = "View source " + data.citation;
      $("citation").href = "#source-" + encodeURIComponent(data.citation);
      $("citation").hidden = false;
    }
  } catch (err) {
    $("status").textContent = "UNAVAILABLE"; $("answer").textContent = err.message;
  } finally { $("run").disabled = false; }
});

document.getElementById("out").addEventListener("click", async () => {
  try {
    const response = await fetch("/api/logout", {method:"POST"});
    if (!response.ok) throw Error();
    location.replace("/");
  } catch { document.getElementById("status").textContent = "Could not sign out. Try again."; }
});
