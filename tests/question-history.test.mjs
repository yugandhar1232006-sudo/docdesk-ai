import test from "node:test";
import assert from "node:assert/strict";
import {makeQuestionHistory} from "../docdesk/static/question-history.mjs";

function storage() {
  const map = new Map();
  return {getItem:k => map.get(k), setItem:(k,v) => map.set(k,v), removeItem:k => map.delete(k)};
}
const id = "a".repeat(64);
const doc = "Document workspace";
const sample = "Sample handbook";

test("history is opt-in and isolated between signed-in accounts", () => {
  const browser = storage();
  const a = makeQuestionHistory(id, browser);
  const b = makeQuestionHistory("b".repeat(64), browser);
  assert.equal(a.record("Do not retain", doc), false);
  assert.deepEqual(a.read(), {enabled:false, entries:[]});
  assert.equal(a.enable(true), true);
  assert.equal(a.record(" hello ", doc, new Date("2026-12-19T02:00Z")), true);
  assert.equal(a.record("another", sample), true);
  assert.deepEqual(a.read().entries.map(e => [e.question, e.source]), [["another", sample], ["hello", doc]]);
  assert.deepEqual(b.read(), {enabled:false, entries:[]});
  assert.equal(a.clear(), true);
  assert.deepEqual(a.read(), {enabled:true, entries:[]});
  a.record("Clear on disable", doc);
  assert.equal(a.enable(false), true);
  assert.deepEqual(a.read(), {enabled:false, entries:[]});
});

test("retains only the latest 20 valid questions", () => {
  const a = makeQuestionHistory(id, storage());
  a.enable(true);
  assert.equal(a.record("a".repeat(501), doc), false);
  assert.equal(a.record("sample", "unexpected source"), false);
  for (let i=0; i<25; i++) a.record(String(i), sample);
  assert.deepEqual(a.read().entries.map(e => e.question), Array.from({length:20}, (_, i) => String(24-i)));
});

test("invalid scopes and browsers with storage blocked fail closed", () => {
  assert.equal(makeQuestionHistory("owner", storage()).read(), null);
  const blocked = makeQuestionHistory(id, {getItem:() => {throw Error("blocked")}});
  assert.equal(blocked.read(), null);
  assert.equal(blocked.enable(true), false);
  assert.equal(blocked.record("nothing", sample), false);
});
