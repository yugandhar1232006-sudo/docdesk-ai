const STOP = new Set(`a an and any are as at be been before but by can could did do does each for from
  get had has have how i if in into is it its let many may me much my of on or our please
  should so than that the their them there these they this those to us was we were what when where
  which who whom why will with would you your tell about long explain according within after`.split(/\s+/));
const ALIASES = { lasts:"last", expired:"expire", expires:"expire", expiration:"expire", expiry:"expire",
  deadline:"due", closes:"due", closing:"due", submit:"submission", submitted:"submission",
  submitting:"submission", submitter:"submission", reimbursements:"reimbursement", receipts:"receipt",
  cost:"price", costs:"price", prices:"price", pricing:"price", has:"have",
  location:"place", locations:"place", venue:"place", venues:"place",
  days:"day", hours:"hour", minutes:"minute", weeks:"week", months:"month", years:"year",
  last:"last", valid:"valid", validity:"valid", effective:"effective",
  children:"child", roles:"role", deadlines:"due"};
const SHORT = new Set(["id","it","ai","hr","cs","uk","us","eu"]);
function words(value) {
  return (value.normalize("NFKC").toLowerCase().match(/[\p{L}\p{N}]+/gu) || [])
    .filter(w => !STOP.has(w) && (w.length > 2 || SHORT.has(w) || /\d/.test(w)))
    .map(w => ALIASES[w] || w.replace(/(?:ies)$/, "y").replace(/(?<=\w{3})s$/, ""));
}

const INTENTS = new Set(["expire","valid","last","due","place","day","hour","minute","week","month","year"]);
const MEASURE = /\b\d+(?:\.\d+)?\s*(?:days?|hours?|minutes?|weeks?|months?|years?|seconds?|percent)\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|thirty)\s+(?:days?|hours?|minutes?|weeks?|months?|years?|seconds?)\b|\d\s*%/i;
const NUM = /\d/;

export function indexSources(sources) {
  const rows = [];
  const df = new Map();
  for (const source of sources) {
    for (const section of source.sections) {
      for (const segment of section.text.split(/\n{2,}|(?<=[.!?])\s+|\n(?=[\w#*•-])/u)) {
        const text = segment.replace(/\s+/g," ").trim();
        if (!text) continue;
        for (const quote of text.match(/.{1,500}(?:\s|$)|.{1,500}/gu) || []) {
          const trimmed = quote.trim();
          if (trimmed.length < 14) continue;
          const tokens = new Set(words(trimmed));
          if (tokens.size < 2) continue;
          rows.push({name: source.name, label: section.label, quote: trimmed, tokens});
          for (const term of tokens) df.set(term, (df.get(term) || 0) + 1);
        }
      }
    }
  }
  return {rows, df};
}

export function search(index, query) {
  const input = query.trim();
  const terms = [...new Set(words(input))];
  const core = terms.filter(t => !INTENTS.has(t));
  if (!input || input.length > 500 || !core.length) return {answer:null, related:[]};
  const weight = term => 1 + Math.log((index.rows.length + 1) / ((index.df.get(term) || 0) + 1));
  const ranked = index.rows.map(row => {
    const present = core.filter(term => row.tokens.has(term));
    const possible = core.reduce((sum, term) => sum + weight(term), 0);
    const score = present.reduce((sum, term) => sum + weight(term), 0) / possible;
    const bonus = terms.filter(t => INTENTS.has(t) && row.tokens.has(t)).length;
    return {row, hit:present.length, score, bonus};
  }).filter(p => p.hit > 0).sort((a,b)=>b.score-a.score || b.bonus-a.bonus || a.row.quote.length-b.row.quote.length);
  const wantsDuration = /\bhow long\b|\bhow many (?:days?|hours?|minutes?|weeks?|months?|years?)\b/i.test(input);
  const wantsFigure = /\bhow (?:many|much)\b|\bwhat percentage\b/i.test(input);
  const wantsDeadline = /\bwhen\b|\bdeadline\b|\bdue date\b/i.test(input);
  const evidence = ranked.find(p => p.hit >= Math.min(2,core.length) &&
    (p.hit === core.length || (core.length >= 5 && p.score >= 0.78 && p.hit >= core.length-1)) &&
    (!wantsDuration || MEASURE.test(p.row.quote)) && (!wantsFigure || NUM.test(p.row.quote) || wantsDuration && MEASURE.test(p.row.quote)) &&
    (!wantsDeadline || NUM.test(p.row.quote) || /\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|daily|weekly|before|after)\b/i.test(p.row.quote)));
  const safe = ({name,label,quote}) => ({name,label,quote});
  return {answer:evidence ? safe(evidence.row) : null, related:ranked.filter(p=>p.row!==evidence?.row).slice(0,3).map(p=>safe(p.row))};
}
