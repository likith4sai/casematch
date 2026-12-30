"""Local mention preview. Offset units are Unicode code points, end exclusive.

Never use these descriptive rules as provider queries or eligibility decisions.
Unrecognized text is omitted. Missing modifiers are unknown.
"""
import re
from . import context as ctx

ADDITIONAL = {
    "cough": r"cough(?:ing)?", "headache": r"headaches?", "fatigue": r"fatigue",
    "nausea": r"nausea", "tinnitus": r"tinnitus", "palpitations": r"palpitations?",
    "imbalance": r"imbalance", "dizziness": r"dizziness", "rash": r"rash",
    "chest tightness": r"chest tightness", "seizure": r"seizures?",
    "photophobia": r"photophobia|light sensitivity|sensitivity to light",
    "asthma": r"asthma", "diabetes": r"diabetes(?: mellitus)?",
    "hypertension": r"hypertension|high blood pressure", "migraine": r"migraines?",
    "pneumonia": r"pneumonia", "infarction": r"infarction",
    "pneumothorax": r"pneumothorax", "ascites": r"ascites",
}
CONDITIONS = {"aortic stenosis", "vertebral artery dissection", "pulmonary embolism",
              "asthma", "diabetes", "hypertension", "migraine", "pneumonia",
              "pneumothorax", "infarction"}
TESTS = {
    "ct": r"(?:(?:chest|head|abdominal) )?(?:ct(?: scan)?|computed tomography)",
    "ct angiography": r"ct angiogra(?:phy|m)|cta",
    "mri": r"(?:(?:brain|spinal|cardiac) )?(?:mri|magnetic resonance imaging)",
    "ecg": r"ecg|ekg|electrocardiogram", "echocardiogram": r"echocardiogra(?:m|phy)",
    "chest x-ray": r"chest (?:x ray|radiograph)|cxr", "ultrasound": r"ultrasound",
    "biopsy": r"(?:lung |skin )?biopsy", "blood culture": r"blood cultures?",
    "blood count": r"complete blood count|cbc", "audiometry": r"audiometry|audiogram",
}
PATTERNS = {**ctx.PATTERNS, **{k: re.compile(r"\b(?:" + v + r")\b")
                              for k, v in {**ADDITIONAL, **TESTS}.items()}}
ONSET = r"sudden(?:ly)?|abrupt(?:ly)?|acute|gradual(?:ly)?|progressive(?:ly)?|new(?: onset)?|insidious"
SIDE = r"(?:left|right)(?: sided| ear| eye)?|bilateral|unilateral|one sided"
DURATION = (r"(?:[0-9]{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
            r" (?:seconds?|minutes?|hours?|days?|weeks?|months?|years?|hrs?|mins?)")
MOD = re.compile(r"\b(?:(?P<onset>" + ONSET + ")|(?P<side>" + SIDE +
                 ")|(?P<duration>" + DURATION + r"))\b")
HISTORY = re.compile(r"\b(?:remote (?:episode|history) of|past medical history|pmh|history of|prior|previous(?:ly)?|used to)\b")
NEG_HISTORY = re.compile(r"\b(?:no|denies|denied|without) (?:a )?(?:previous |prior |past )?(?:history of|prior|previous)\b")
UNCERTAIN = re.compile(r"\b(?:cannot exclude|cannot rule out|could not rule out|possible|suspected|rule out|concern for)\b")
NEG = re.compile(r"\b(?:neither|nor|denies|denied|without|negative for|no(?: evidence of)?|absent)\b")

# Additional resets only for the preview. The retrieval context remains unchanged.
BOUNDARY = re.compile(ctx.BOUNDARY.pattern +
    r"|,\s*(?=(?:patient|denies|denied|no|without|possible|suspected|family history)\b)"
    r"|\band\s+(?=(?:patient|denies|denied|the mother|mother|father|family history)\b)")
POST_CUE = re.compile(r"^\s*(?:(?:was|were|is|are) )?(?:could not be ruled out|cannot be ruled out|"
                      r"cannot be excluded|could not be excluded|not excluded|not ruled out|"
                      r"absent|not observed|ruled out|denied|resolved|suspected|possible)\b")


def duration_value(surface):
    number, unit = ctx.normalize(surface).split()
    words = "one two three four five six seven eight nine ten eleven twelve".split()
    amount = int(number) if number.isdigit() else words.index(number)+1
    unit = unit.removesuffix("s")
    return {"value":amount, "unit":{"min":"minute", "hr":"hour"}.get(unit, unit)}


def projection(text):
    # Preserve original offsets even for Unicode lower-case expansion and runs of spaces.
    chars, indices = [], []
    for i, char in enumerate(text):
        for normalized in ctx.normalize(char):
            if normalized.isspace() and normalized != "\n":
                normalized = " "
                if chars and chars[-1] == " ":
                    continue
            chars.append(normalized)
            indices.append(i)
    return "".join(chars), indices


def spans(clause):
    matches = [(m.start(), m.end(), name) for name, pattern in PATTERNS.items()
               for m in pattern.finditer(clause)]
    kept = []
    for a, b, name in sorted(matches, key=lambda x: (x[0]-x[1], x[0], x[2])):
        if not any(a < end and b > start for start, end, _ in kept):
            kept.append((a, b, name))
    return sorted(kept)


def investigation(before, after):
    # Distinguish a negative result from a test which never took place.
    stop = re.match(r" *(?:(?:was|is|has been) )?(?:not (?:performed|done|obtained)|deferred|cancelled|declined)", after)
    if stop or (re.search(r"\bno $", before) and re.match(r" *(?:was )?(?:performed|done|obtained)\b", after)):
        return "not_performed"
    if (re.search(r"\b(?:pending|planned|requested|ordered|awaiting|scheduled for|recommended|consider) $", before)
            or re.match(r" *(?:(?:was|is|has been) )?(?:pending|planned|requested|ordered|scheduled|recommended|to be performed)", after)):
        return "planned"
    if (re.search(r"\b(?:on|underwent|following|performed|obtained|seen on) $", before)
            or re.match(r" *(?:(?:was|is|has been) )?(?:normal|abnormal|positive|negative|performed|done|obtained|showed|revealed|demonstrated|confirmed)\b", after)):
        return "performed"
    return "mentioned"


def classify(clause, a, b):
    before, after = clause[:a], clause[b:]
    state = ctx.assertion(clause, a, b)
    if state in ("other", "undocumented"):
        return state
    history = NEG_HISTORY.search(before)
    if history and not ctx.RESET.search(before[history.end():]):
        return "historical_absent"
    # A finite history of a symptom can describe an ongoing episode.
    if re.search(r"\b" + DURATION + r" history of $", before) and not re.search(r"\b(?:past|prior|previous|remote)\b", before):
        return ctx.assertion(clause.replace("history of", " " * 10), a, b)
    if HISTORY.search(before) or re.match(r" +(?:has |had )?(?:resolved|subsided)\b", after):
        return "historical"
    if state == "present" and re.search(r"\b(?:neither|nor)\b", before):
        return "absent"
    return state


def extract(text):
    normalized, offsets = projection(text)
    def span(a, b):
        start, end = offsets[a], offsets[b-1]+1
        return {"start": start, "end": end, "text": text[start:end]}

    features = []
    base = 0
    for boundary in [*BOUNDARY.finditer(normalized), None]:
        clause = normalized[base:boundary.start() if boundary else len(normalized)]
        mentions = spans(clause)
        for i, (a, b, name) in enumerate(mentions):
            left = mentions[i-1][1] if i else 0
            right = mentions[i+1][0] if i+1 < len(mentions) else len(clause)
            prefix, suffix = clause[left:a], clause[b:right]
            kind = "investigation" if name in TESTS else "condition" if name in CONDITIONS else "finding"
            state = classify(clause, a, b)
            if kind == "investigation" and state not in ("other", "historical", "historical_absent", "uncertain", "undocumented"):
                state = investigation(prefix, suffix)
            row = {"concept":name, "kind":kind, "state":state, "span":span(base+a, base+b)}
            # Short adjacent modifiers only. Never distribute a duration across a list.
            if kind != "investigation":
                for m in MOD.finditer(prefix):
                    rest = MOD.sub("", prefix[m.end():]).strip()
                    if rest in ("", "of", "history of", "onset", "onset of"):
                        row[m.lastgroup] = span(base+left+m.start(), base+left+m.end())
                for m in MOD.finditer(suffix):
                    lead = suffix[:m.start()].strip()
                    if ((m.lastgroup == "duration" and lead in ("for", "over", "lasting", "lasting for"))
                        or (m.lastgroup == "side" and lead in ("in the", "on the", "in", "on"))):
                        row[m.lastgroup] = span(base+b+m.start(), base+b+m.end())
            if "duration" in row:
                row["duration"].update(duration_value(row["duration"]["text"]))
            # Explain by pointing to local cue text, without exporting surrounding prose.
            cues = {"other":ctx.OTHER, "historical":HISTORY, "historical_absent":NEG_HISTORY,
                    "absent":NEG, "uncertain":UNCERTAIN, "undocumented":ctx.DOC_BEFORE}
            if state in cues:
                matches = list(cues[state].finditer(clause[:a]))
                if matches:
                    cue = matches[-1]
                    row["cue"] = span(base+cue.start(), base+cue.end())
                elif post := (ctx.DOC_AFTER.match(suffix) if state=="undocumented" else (ctx.HIST_AFTER.match(suffix) if state=="historical" else POST_CUE.match(suffix))):
                    row["cue"] = span(base+b+len(post[0])-len(post[0].lstrip()), base+b+post.end())
            features.append(row)
        if boundary:
            base = boundary.end()
    return features
