"use strict";
document.getElementById("login").addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = document.getElementById("name").value;
  const input = document.getElementById("password");
  const status = document.getElementById("login-status");
  const button = document.getElementById("submit");
  button.disabled = true; status.textContent = "Signing in…";
  try {
    const res = await fetch("/api/login", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({name,password:input.value})});
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check your entry.");
    location.replace("/");
  } catch (error) {
    input.value = ""; status.textContent = error.message || "Unable to sign in.";
    button.disabled = false; input.focus();
  }
});
