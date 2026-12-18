"use strict";
const el = id => document.getElementById(id);
const panels = [...document.querySelectorAll(".login-card > section")];
const statusMessage = (message = "") => { el("login-status").textContent = message; };
function show(id) {
  for (const p of panels) p.hidden = p.id !== id;
  statusMessage();
  el(id).querySelector("input")?.focus();
}
for (const b of document.querySelectorAll("[data-panel]")) {
  b.addEventListener("click", () => show(b.dataset.panel));
}
async function post(path, body = {}) {
  const r = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  const value = await r.json();
  if (!r.ok) throw Error(typeof value.detail === "string" ? value.detail : "Check the information you entered.");
  return value;
}
function bind(id, fn) {
  el(id).addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn=e.currentTarget.querySelector('button[type="submit"]');
    btn.disabled=true; statusMessage("Please wait…");
    try { await fn(); } catch(err) { statusMessage(err.message); }
    finally { btn.disabled=false; }
  });
}
const value = id => el(id).value;
bind("login", async () => {
  try { await post("/api/login",{name:value("name"),password:value("password")}); }
  finally { el("password").value=""; }
  location.replace("/");
});
bind("create", async () => {
  const email=value("create-email");
  try { await post("/api/signup",{email,password:value("create-password")}); }
  finally { el("create-password").value=""; }
  el("verify-email").value=email; show("verify-panel");
});
bind("verify", async () => {
  const email=value("verify-email");
  await post("/api/signup/confirm",{email,code:value("verify-code")});
  el("verify-code").value=""; el("name").value=email;
  show("sign-in-panel"); statusMessage("Email verified. You can sign in now.");
});
bind("recover", async () => {
  const email=value("recover-email");
  await post("/api/recover",{email});
  el("code-email").value=email; show("recover-code-panel");
});
bind("recover-code", async () => {
  await post("/api/recover/confirm",{email:value("code-email"),code:value("reset-code")});
  el("reset-code").value="";show("password-panel");
});
bind("new-password", async () => {
  const password=value("reset-password");
  if(password!==value("repeat-password")) throw Error("The passwords do not match.");
  try { await post("/api/recover/password",{password}); }
  finally { el("reset-password").value="";el("repeat-password").value=""; }
  show("sign-in-panel");statusMessage("Password updated. Sign in with your new password.");
});
el("google").addEventListener("click", async () => {
  el("google").disabled=true;
  try { const r=await post("/api/google"); location.assign(r.url); }
  catch(e) { statusMessage(e.message);el("google").disabled=false; }
});
fetch("/api/account-options").then(r=>r.json()).then(x=>{
  if(x.mode==="accounts"){
    el("name-label").textContent="Email";
    el("name").type="email";
    if(x.local_test && !el("sign-in-panel").hidden) statusMessage("Local test: sign-up and reset codes go to the test inbox. Google is not connected.");
  } else {
    el("name-label").textContent="Username";
    if (!el("sign-in-panel").hidden) statusMessage("Mac preview: online accounts are not yet connected.");
  }
}).catch(()=>{});
if(new URLSearchParams(location.search).get("auth")==="google-error"){
  statusMessage("Google sign-in did not finish. Please try again.");
}
