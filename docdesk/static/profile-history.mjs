import {browserQuestionHistory} from "./question-history.mjs";

const history = browserQuestionHistory();
const toggle = document.getElementById("save-questions");
const clear = document.getElementById("clear-questions");
const status = document.getElementById("question-history-status");
const list = document.getElementById("question-history-list");

export function renderQuestionHistory(failed = false) {
  const state = history.read();
  toggle.disabled = !state;
  toggle.checked = Boolean(state?.enabled);
  clear.disabled = !state?.entries.length;
  list.replaceChildren();
  status.textContent = failed ? "Your change could not be saved in this browser." :
    !state ? "Browser storage is unavailable for this account." :
    !state.enabled ? "Search history is off." :
    state.entries.length ? "Showing your latest questions saved in this browser." :
    "Search history is on. No questions have been saved yet.";
  for (const entry of state?.entries ?? []) {
    const row = document.createElement("li");
    const question = document.createElement("strong");
    const details = document.createElement("small");
    const time = document.createElement("time");
    question.textContent = entry.question;
    time.dateTime = entry.at;
    time.textContent = new Date(entry.at).toLocaleString();
    details.append(entry.source + " · ", time);
    row.append(question, details);
    list.append(row);
  }
}

toggle.addEventListener("change", () => renderQuestionHistory(!history.enable(toggle.checked)));
clear.addEventListener("click", () => renderQuestionHistory(!history.clear()));
window.addEventListener("storage", () => renderQuestionHistory());
renderQuestionHistory();
