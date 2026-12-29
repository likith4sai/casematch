"""Small, conservative assertion-aware matching heuristic (not clinical NLP validation).

Concept patterns and scope cues are original, inspired by NegEx/ConText. No external
model, terminology download or patient-specific inference. Uncertain/other/history
mentions are never used as present/absent support. Missing mentions are unknown.
"""
import re
from dataclasses import dataclass

# Deliberately small aliases, not a clinical ontology or equivalence guarantee.
ALIASES = {
    "hearing loss": r"hearing (?:loss|impairment|deficit)|deafness",
    "vertigo": r"vertigo|spinning sensation",
    "vertebral artery dissection": r"vertebral arter(?:y|ial) dissections?",
    "dyspnea": r"dyspn(?:ea|oea)|shortness of breath|breathless(?:ness)?|difficulty breathing",
    "presyncope": r"presyncope|pre syncope|near syncope|near fainting",
    "syncope": r"(?<!pre )(?<!near )syncope|syncopal episodes?|(?<!near )faint(?:ing|ed)",
    "vomiting": r"vomit(?:ing|ed)?|emesis",
    "diplopia": r"diplopia|double vision",
    "dysphagia": r"dysphagia|difficulty swallowing|swallowing difficulty",
    "chest pain": r"chest pain|chest discomfort|pain in the chest",
    "abdominal pain": r"abdominal pain|belly pain",
    "abdominal distension": r"abdominal distension|abdominal swelling|abdominal bloating",
    "dry cough": r"dry cough|nonproductive cough|non productive cough",
    "productive cough": r"productive cough|sputum producing cough|cough with phlegm",
    "aortic stenosis": r"aortic stenosis",
    "pleural effusion": r"pleural effusions?|pleural fluid",
    "pulmonary embolism": r"pulmonary emboli(?:sm)?|pulmonary arterial clots?",
    "ground glass": r"ground glass(?: opacit(?:y|ies)| changes)?",
    "facial paralysis": r"facial paralysis|facial palsy",
    "tongue deviation": r"tongue deviation|deviation of the (?:protruded )?tongue",
    "arm weakness": r"arm weakness|upper limb weakness|upper extremity weakness",
    "gait disturbance": r"gait disturbance|walking difficulty|difficulty walking|abnormal gait",
    "wheezing": r"wheez(?:e|ing|ed)",
    "fever": r"fever|febrile illness",
}
PATTERNS = {name: re.compile(r"\b(?:" + pattern + r")\b") for name, pattern in ALIASES.items()}
IGNORE = frozenset(("a an the in on with of and or to for is was were be has have had over at from by as this that adult fictional invented scenario describes reports "
    "ct mri imaging scan scans radiograph radiography lesion lesions finding findings test tests normal abnormal acute sudden initial subsequent patient case report reported shows showed "
    "no not without absent absence denied denies denying negative never history prior previous previously past family mother father sibling possible possibly suspected suspect uncertain cannot exclude ruled out rule including instead but however "
    "symptoms symptom clinical presents presented presentation experienced developed during after before recent onset persistent progressive recurrent further evidence described confirmed documented observed observed findings noted demonstrated revealed found appears appeared "
    "he she they his her their it there who which when how what same both left right sided unilateral bilateral only also").split())
# A boundary terminates a cue's scope. Commas remain inside a list except
# where a clear subject/affirmation starts a new clause. Semicolons preserve
# explicitly separated live query groups.
BOUNDARY = re.compile(r"[.;!?\n]+|\b(?:but|however|yet|whereas|although|while|except|subsequently|later|now|then)\b|,\s*(?=(?:he|she|the patient|there|with|presented|reported|developed|experienced)\b)|\band\s+(?=(?:he|she|the patient|reported|developed|experienced|presented|complained)\b)")
# Documentation silence is not an explicit negative observation.
DOC_BEFORE = re.compile(r"\b(?:no (?:mention|record|documentation|information|note|details?) (?:of|about|regarding|on)|"
                        r"(?:did not|does not|do not|never) (?:mention|document|record|describe|address)|"
                        r"(?:not asked|not assessed|not evaluated) (?:about|for))\b")
DOC_AFTER = re.compile(r"^\s*(?:(?:was|were|is|are|had been|has been)\s+)?"
                       r"(?:not (?:mentioned|documented|recorded|reported|noted|described|assessed|evaluated|addressed)|"
                       r"undocumented|unrecorded|not available|unknown)\b")
DOC_REPORT = re.compile(r"^\s*(?:(?:was|were|is|are|had been|has been)\s+)?"
                        r"(?:mentioned|documented|recorded|reported|noted|described)\b")
HIST_AFTER = re.compile(r"^\s*(?:(?:was|were|is|are|had been|has been)\s+)?(?:a\s+)?"
                        r"(?:(?:remote|past|prior|previous|old) (?:medical )?(?:history|episode|finding|symptom)|"
                        r"(?:in the|in his|in her|part of (?:the|his|her)) (?:remote |past |prior |previous )?(?:past|history)|"
                        r"(?:has |had )?(?:resolved|subsided)|previously|years? ago)\b")
PSEUDO = re.compile(r"\b(?:not only|no less than|without delay|no change in|not changed|no improvement in)\b")
OTHER = re.compile(r"\b(?:family history|mother|father|siblings?|brother|sister|relatives?|parents?|grandparents?|spouse|husband|wife|son|daughter)\b")
HISTORY = re.compile(r"\b(?:history of|past history|previous(?:ly)?|prior|in the past|years? ago|remote history|used to)\b")
UNCERTAIN = re.compile(r"\b(?:possible|possibly|probable|probably|suspected|suspect|may have|might have|could have|cannot exclude|could not exclude|cannot rule out|could not rule out|unable to rule out|not ruled out|not excluded|not without|not negative for|denied absence of|no lack of|rule out|question of|uncertain|concern for|suggestive of|differential(?: diagnosis)? of)\b")
PRE_NEG = re.compile(r"\b(?:no|not|without|den(?:ied|ies|ying)|negative for|negative findings for|absence of|absent|free of|lack of|lacked|ruled out|did not (?:have|show|demonstrate|report)|(?:was|were) not)\b")
POST_NEG = re.compile(r"^\s*(?:(?:was|were|is|are|had been)\s+)?(?:(?:specifically|explicitly|completely)\s+)?(?:absent|negative|not (?:present|reported|seen|detected|observed|found|demonstrated|documented|identified|evident|elicited|noted)|ruled out|excluded|denied|resolved|gone)\b")
# A positive predicate closes forward scope; do not let 'no fever and cough
# was reported' count as affirmed merely because a post predicate exists.
RESET = re.compile(r"\b(?:presented with|reported|developed|experienced|complained of|showed|demonstrated|revealed|had|has)\b")


def normalize(text):
    return re.sub(r"[^\w\s.,;!?']|_", " ", text.lower().replace("’", "'").replace("–", "-").replace("—", "-"))


def clauses(text):
    return [c.strip() for c in BOUNDARY.split(normalize(text)) if c.strip()]


def assertion(clause, start, end):
    """Scope based on bounded local clause, conservative for conflicting cues."""
    before, after = clause[:start], clause[end:]
    # Only bounded preceding cue window, unless experiencer is explicit anywhere.
    before = " ".join(before.split()[-12:])
    before = PSEUDO.sub("", before)
    if OTHER.search(clause):
        return "other"
    # A prior-history cue does not establish present absence. Even 'no history'
    # stays historical, not an affirmed or currently negated feature.
    no_cues = list(re.finditer(r"\bno\b",before))
    no_report = bool(no_cues) and not RESET.search(before[no_cues[-1].end():])
    if DOC_BEFORE.search(before) or DOC_AFTER.search(after) or (no_report and DOC_REPORT.search(after)):
        return "undocumented"
    if HISTORY.search(before) or HIST_AFTER.search(after):
        return "historical"
    if UNCERTAIN.search(before) or re.match(r"^\s*(?:was|were|is|are)?\s*(?:possible|suspected|not ruled out|not excluded|cannot be ruled out|could not be ruled out|cannot be excluded|could not be excluded|may be present)\b", after):
        return "uncertain"
    if POST_NEG.search(after):
        return "absent"
    # Backward negation in a short coordinated list (e.g., "fever and cough
    # were absent"). Avoid extending across an independent affirmative verb.
    if re.match(r"^\s*(?:,|and\b|or\b)", after):
        for boundary in re.finditer(r"\s+",after[:160]):
            end=boundary.end()
            prefix=after[:end]
            if len(prefix.split())>8 or RESET.search(prefix):
                break
            if re.search(r"\b(?:and|or)\b|,",prefix):
                if DOC_AFTER.search(after[end:]) or (no_report and DOC_REPORT.search(after[end:])):
                    return "undocumented"
                if HIST_AFTER.search(after[end:]):
                    return "historical"
                if POST_NEG.search(after[end:]):
                    return "absent"
    cue = list(PRE_NEG.finditer(before))
    if cue:
        # A new affirmative predicate after a cue might end scope; don't guess.
        tail = before[cue[-1].end():]
        # 'did not show' etc are captured as negation; no special reset inside these.
        if RESET.search(tail):
            return "uncertain"
        return "absent"
    return "present"


@dataclass(frozen=True)
class Feature:
    name: str
    pattern: re.Pattern
    state: str
    specific: bool


@dataclass(frozen=True)
class QueryContext:
    features: tuple[Feature, ...]


@dataclass(frozen=True)
class Match:
    matched: tuple[str, ...]
    conflicts: tuple[str, ...]
    blocked: tuple[str, ...]
    # Internal counts allow rank and passage selection to share the same gate.
    specific: int
    weight: int


def query_context(text, groups=None):
    # When supplied, comma-separated live input is explicitly grouped, rather
    # than interpreted as a natural-language negated list.
    pieces = [clause for g in groups for clause in clauses(g)] if groups is not None else clauses(text)
    observed = {}
    for clause in pieces:
        covered = set()
        spans = []
        for name, pattern in PATTERNS.items():
            for m in pattern.finditer(clause):
                spans.append((m.start(), m.end(), name, pattern))
        # Longest span wins; do not reduce 'hearing loss' to 'loss'.
        for start, end, name, pattern in sorted(spans, key=lambda v: (-(v[1]-v[0]), v[0], v[2])):
            if any(i in covered for i in range(start,end)):
                continue
            covered.update(range(start,end))
            f = Feature(name,pattern,assertion(clause,start,end),True)
            observed.setdefault(name,[]).append(f)
        # Preserve unknown phrases in a live keyword group (e.g. target lesions)
        # instead of letting a single word in the wrong context count.
        remaining = [m for m in re.finditer(r"\b[a-z]+\b",clause)
                     if m.group() not in IGNORE and not any(i in covered for i in range(m.start(),m.end()))]
        if groups is not None and not covered and remaining:
            start,end=remaining[0].start(),len(clause)
            phrase=clause[start:end].strip()
            if re.fullmatch(r"[a-z]+(?:\s+[a-z]+)+",phrase) and not (PRE_NEG.search(phrase) or HISTORY.search(phrase) or UNCERTAIN.search(phrase)):
                name=" ".join(phrase.split())
                pattern=re.compile(r"\b" + r"\s+".join(map(re.escape,name.split())) + r"\b")
                observed.setdefault(name,[]).append(Feature(name,pattern,assertion(clause,start,end),True))
                continue
        for m in remaining:
            name=m.group()
            observed.setdefault(name,[]).append(Feature(name,re.compile(r"\b"+re.escape(name)+r"\b"),assertion(clause,m.start(),m.end()),False))
    features=[]
    for name, rows in observed.items():
        states={r.state for r in rows}
        # Ambiguous or non-current query concept is unknown, not a positive target.
        if len(states)==1 and rows[0].state in ("present","absent"):
            features.append(rows[0])
    return QueryContext(tuple(features))


def inspect(profile, texts):
    if isinstance(texts,str):
        texts=(texts,)
    parts=[clause for text in texts for clause in clauses(text)]
    matched=[]; conflicts=[]; blocked=[]; specific=weight=0
    for feature in profile.features:
        states={assertion(clause,m.start(),m.end()) for clause in parts for m in feature.pattern.finditer(clause)}
        opposite="absent" if feature.state=="present" else "present"
        label=("no " if feature.state=="absent" else "")+feature.name
        if opposite in states:
            conflicts.append(label)  # Even combined affirmative and opposite is ambiguous.
        elif feature.state in states:
            matched.append(label)
            specific += int(feature.specific)
            weight += max(1,len(feature.name.split()))
        elif states:
            blocked.append(label)
    return Match(tuple(matched),tuple(conflicts),tuple(blocked),specific,weight)


def rerank(profile, ranked, documents):
    """Conservative hybrid-only adjustment. Scores remain internal, not probabilities."""
    if not profile.features:
        return ranked
    rows=[]
    for order,(i,score) in enumerate(ranked):
        match=inspect(profile,documents[i])
        # Explicit polarity conflicts demoted, phrase-level coverage gets bounded
        # boost. Don't penalize missing words (titles can omit observations).
        n=max(1,len(profile.features))
        adjusted=score*(1 + .10*match.specific/n - .25*len(match.conflicts)/n)
        # A pure explicit contradiction must not outrank a compatible mention
        # merely because the original lexical and dense ranks both liked it.
        tier = int(bool(match.conflicts) and not match.matched)
        rows.append((i,adjusted,order,tier))
    rows.sort(key=lambda row:(row[3],-row[1],row[2]))
    return [(i,score) for i,score,_,_ in rows]
