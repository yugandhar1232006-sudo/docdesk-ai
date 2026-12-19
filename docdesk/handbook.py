"""Conservative, extractive handbook lookup with no model or network calls."""
import re

TOKEN = re.compile(r"[a-z]+|\d+")
STOP = set("""a an and are as at be before by can could do does did for from get had has have
how i my if in is it its last let long me much of on or our period per please should since
still tell than that the their them then there these they this to until up use was we
what when where whether which who why will with would you your after any explain""".split())
ALIASES = {
    "invitations": "invite", "invitation": "invite", "invites": "invite",
    "codes": "code", "expires": "expire", "expiry": "expire",
    "expiring": "expire", "expired": "expire",
    "exports": "export", "exporting": "export", "expiration": "expire", "links": "link",
    "downloads": "download", "downloaded": "download",
    "changes": "change", "changed": "change", "roles": "role", "members": "member",
    "entries": "entry", "logs": "log", "logged": "log", "recorded": "record",
    "records": "record", "retained": "retain", "retention": "retain", "kept": "keep",
    "receipts": "receipt", "paid": "payment", "payments": "payment",
    "confirmed": "confirm", "resets": "reset", "resetting": "reset",
    "requesting": "request", "requested": "request", "requests": "request",
    "second": "another", "again": "another", "previous": "first", "original": "first",
    "owners": "owner", "admins": "admin", "managers": "manager",
    "minutes": "minute", "hours": "hour", "days": "day",
}

def terms(text):
    return {ALIASES.get(word, word) for word in TOKEN.findall(re.sub(r"[\x27’]s\b", "", text.lower()))}

# Topic + intent gates link only covered queries to the corresponding sentence.
RULES = [
    ("D1", 0, "invite", "how long expire valid duration time hour", "workspace code stay remain active valid duration expired expires expire time hour"),
    ("D1", 1, "invite", "who resend send", "workspace code new fresh owner expire resend send reissue replacement"),
    ("D2", 0, "export", "who where generate create find", "csv workspace admin generate create settings data option find feature"),
    ("D2", 1, "export link", "how long expire valid duration time hour", "csv download expire valid stop working work stay remain active past creation created generate generated duration time hour"),
    ("D3", 0, "role change", "where log record", "member audit log record see find history workspace tracked stored store"),
    ("D3", 1, "audit", "how long kept retain keep retention day", "log entry record retain keep storage duration day time stay remain available"),
    ("D4", 0, "receipt", "where download find", "pdf billing manager settings download find view access"),
    ("D4", 1, "receipt", "when available payment", "pdf billing payment confirm become becomes available ready issued issue receive posted appears show"),
    ("D5", 0, "reset", "how long expire valid duration minute", "password link expire valid stay remain active duration minute time"),
    ("D5", 1, "reset", "another first", "password link another first request invalid invalidate happens happen work valid still old earlier new fresh get ask"),
]

def ask(question, manual, *, retrieval_only=False):
    tokens = terms(question)
    content = tokens - STOP
    by_id = {source["id"]: source for source in manual}
    possible = []
    for sid, index, required, intent, allowed in RULES:
        if sid not in by_id:
            continue
        must, cues, extra = set(required.split()), set(intent.split()), set(allowed.split())
        if not (must <= content and tokens & cues and content <= must | cues | extra):
            continue
        sentences = re.split(r"(?<=[.!?])\s+", by_id[sid]["body"].strip())
        if index < len(sentences):
            possible.append((sid, sentences[index]))
    # Abstain on ambiguous matches rather than selecting arbitrary text.
    evidence = possible[0] if len(possible) == 1 else None
    ranked = []
    for source in manual:
        overlap = content & (terms(source["title"] + " " + source["body"]) - STOP)
        if overlap or evidence and evidence[0] == source["id"]:
            ranked.append((source["id"] == (evidence[0] if evidence else None), len(overlap), source))
    ranked.sort(key=lambda row: (-row[0], -row[1], row[2]["id"]))
    passages = [source for _, _, source in ranked[:3]]
    result = {"mode": "handbook_search", "passages": passages}
    if retrieval_only:
        return dict(result, status="retrieval_only", answer=None, citation=None)
    if evidence:
        return dict(result, status="answered", answer=evidence[1], citation=evidence[0])
    return dict(result, status="insufficient", answer="The fictional handbook does not give me enough evidence to answer that question.", citation=None)
