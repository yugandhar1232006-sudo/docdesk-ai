import {renderQuestionHistory} from "./profile-history.mjs";

const byId = id => document.getElementById(id);
const open = byId("profile-open");
const dialog = byId("profile-dialog");
const close = byId("profile-close");
const fields = byId("profile-fields");
const status = byId("profile-dialog-status");
let loading;

function dateText(value) {
  const time = typeof value === "string" ? new Date(value) : null;
  return time && Number.isFinite(+time)
    ? new Intl.DateTimeFormat(undefined, {dateStyle:"medium", timeStyle:"short", timeZone:"UTC"}).format(time) + " UTC"
    : "Not available";
}

function showProfile(profile) {
  byId("profile-name").textContent = profile.name || "Not provided by your sign-in provider";
  byId("profile-email").textContent = profile.email || "Not provided by your sign-in provider";
  byId("profile-created").textContent = dateText(profile.created_at);
  byId("profile-last-sign-in").textContent = dateText(profile.last_sign_in_at);
  const signIns = byId("profile-sign-ins");
  signIns.replaceChildren();
  if (Array.isArray(profile.sign_ins) && profile.sign_ins.length) {
    const list = document.createElement("ol");
    list.className = "profile-history";
    for (const stamp of profile.sign_ins) {
      const row = document.createElement("li");
      const time = document.createElement("time");
      time.dateTime = stamp;
      time.textContent = dateText(stamp);
      row.append(time);
      list.append(row);
    }
    signIns.append(list);
  }
  if (!profile.history_available || !signIns.childElementCount) {
    const note = document.createElement("p");
    note.className = "muted";
    note.textContent = profile.history_available ? "No sign-ins have been recorded yet." :
      signIns.childElementCount ? "Older sign-in history is unavailable right now." : "Sign-in history is unavailable right now.";
    signIns.append(note);
  }
  renderQuestionHistory();
  fields.hidden = false;
}

open.addEventListener("click", async event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || typeof dialog.showModal !== "function") return;
  event.preventDefault();
  if (dialog.open) return;
  fields.hidden = true;
  status.textContent = "Loading your profile…";
  dialog.showModal();
  close.focus();
  if (!document.body.dataset.historyScope) {
    status.textContent = "This offline owner preview does not have a managed account or sign-in history.";
    return;
  }
  const request = new AbortController();
  loading = request;
  try {
    const response = await fetch("/api/profile", {cache:"no-store", credentials:"same-origin", signal:request.signal});
    if (request.signal.aborted || !dialog.open) return;
    if (response.status === 401) {
      status.textContent = "Your session has ended. Sign in again to view your profile.";
      return;
    }
    if (!response.ok) throw Error("profile unavailable");
    const profile = await response.json();
    if (request.signal.aborted || !dialog.open) return;
    if (profile.history_scope !== document.body.dataset.historyScope) {
      status.textContent = "Your account changed. Reload the workspace to view the new profile.";
      return;
    }
    showProfile(profile);
    status.textContent = "";
  } catch {
    if (!request.signal.aborted && dialog.open) status.textContent = "Your profile could not be loaded. Close it and try again.";
  }
});
close.addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => {
  loading?.abort();
  loading = undefined;
  fields.hidden = true;
  open.focus();
});
