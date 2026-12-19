// Optional, browser-only history. No network calls, documents or answers.
const LIMIT = 20;
const SOURCES = new Set(["Document workspace", "Sample handbook"]);
const OFF = () => ({enabled:false, entries:[]});
const valid = entry => typeof entry?.question === "string" && entry.question.length > 0 &&
  entry.question.length <= 500 && SOURCES.has(entry.source) &&
  typeof entry.at === "string" && Number.isFinite(Date.parse(entry.at));

export function makeQuestionHistory(scope, storage) {
  const key = /^[0-9a-f]{64}$/.test(scope || "") && storage ? "docdesk.question-history.v1." + scope : null;
  function read() {
    if (!key) return null;
    try {
      const raw = storage.getItem(key);
      if (!raw) return OFF();
      let data;
      try { data = JSON.parse(raw); } catch { return OFF(); }
      const entries = Array.isArray(data?.entries) ? data.entries.filter(valid).slice(0, LIMIT) : [];
      return data?.enabled === true ? {enabled:true, entries} : OFF();
    } catch { return null; }
  }
  function save(entries) {
    if (!key) return false;
    try { storage.setItem(key, JSON.stringify({enabled:true, entries})); return true; }
    catch { return false; }
  }
  return {
    read,
    enable(on) {
      if (!key) return false;
      if (on) {
        const state = read();
        return state ? state.enabled || save([]) : false;
      }
      try { storage.removeItem(key); return true; } catch { return false; }
    },
    clear() { return read()?.enabled ? save([]) : false; },
    record(question, source, date = new Date()) {
      const state = read();
      if (!state?.enabled || typeof question !== "string" ||
          !(date instanceof Date) || !Number.isFinite(+date)) return false;
      const entry = {question:question.trim(), source, at:date.toISOString()};
      return valid(entry) && save([entry, ...state.entries].slice(0, LIMIT));
    }
  };
}

export function browserQuestionHistory() {
  let storage;
  try { storage = window.localStorage; } catch {}
  return makeQuestionHistory(document.body.dataset.historyScope, storage);
}
