import {test} from "node:test";
import assert from "node:assert/strict";
import {indexSources,search} from "../docdesk/static/retrieval.mjs";
const sources=[
  {name:"Travel guide.pdf",sections:[
    {label:"page 1",text:"The travel reimbursement deadline is 14 days after returning.\n\nReceipts are required for hotel expenses."},
    {label:"page 2",text:"All requests must include the employee name and the department code."}
  ]},
  {name:"Workshop.txt",sections:[{label:"line 1",text:"The workshop begins at 10 AM on Wednesday. Seating is limited to 50 people."}]}
];
test("retrieves a verbatim PDF answer and page",()=>{
  assert.deepEqual(search(indexSources(sources),"How many days is the travel reimbursement deadline?").answer,{
    name:"Travel guide.pdf",label:"page 1",quote:"The travel reimbursement deadline is 14 days after returning."
  });
});
test("search retrieves details from a different source",()=>{
  assert.deepEqual(search(indexSources(sources),"When does the workshop begin?").answer,{
    name:"Workshop.txt",label:"line 1",quote:"The workshop begins at 10 AM on Wednesday."
  });
});
test("no answer for unsupported overlap or no loaded files",()=>{
  assert.equal(search(indexSources(sources),"How much does the workshop cost?").answer,null);
  assert.equal(search(indexSources(sources),"What is the hotel cancellation policy?").answer,null);
  assert.equal(search(indexSources([]),"When does the workshop begin?").answer,null);
});
test("replacement files change the answer",()=>{
  const updated=[{name:"New policy.md",sections:[{label:"line 1",text:"The travel reimbursement deadline is 30 days after returning."}]}];
  assert.equal(search(indexSources(updated),"How many days is the travel reimbursement deadline?").answer?.quote.includes("30 days"),true);
});
