"""Choose project reference material and preserve the subject of a web lookup."""

from dataclasses import dataclass
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from web_browser import WebPage


FILLER_WORDS = frozenset("""
    about also an and answer any are as at be browse by can check could did do does dumb find for from give had has have help how
    hey hello hi in information internet into is it its just know latest look mean me need now none of okay ok on only or please
    search see show should some tell than thanks that the them then there these they this those summarize summarise
    to up use using want was web were what when where which who why will with would yeah yes you your pls their
    official specification specifications spec specs technical documentation docs page pages
    available google bing result results website again online compare compared comparison versus vs between diff differences
""".split())
QUERY_DETAILS = frozenset("documentation latest official spec specs specification specifications technical".split())
SEARCH_DETAILS = frozenset("""
    full current stable release releases date version versions price prices forecast weather rain today tomorrow
    details news update updates links sources
""".split())
SEARCH_VERB = r"(?:sear?ch|serach)"
ONLINE = (rf"(?:{SEARCH_VERB}|browse|use|look up|find|check|research) online"
          rf"|(?:{SEARCH_VERB}|browse|check|look) (?:on )?(?:the )?(?:internet|web|google|bing)"
          r"|use the (?:internet|web)|browse for|(?:find|check|look)\b(?=[^.!?\n]{1,100}\bonline\b)"
          r"|go online"
          r"|look (?:it|this|that) up|google (?:for|it|this|that)")
SEARCH_REQUEST = re.compile(
    rf"\b(?:{ONLINE}|{SEARCH_VERB} (?:for|it|this|that))\b"
    r"|(?:^\s*|[.!?,;:]\s*|\b(?:please|pls|you|u|hey|then|and|to|maybe|can|could|should|would|also|first)\s+)"
    rf"(?:(?:(?:web|internet) )?{SEARCH_VERB}|look ?up|research(?!\s+(?:paper|project|methods?)\b)"
    r"|look(?= [^.!?\n]{1,80} up\b)|google(?!\s+(?:chrome|cloud|docs|drive|maps|play|sheets|pixel|gemini)\b)"
    r"|find(?=\s+(?:me |the )*(?:official|sources?|links?|documentation|docs|articles?)\b))(?=\s|:|[?!.]?$)",
    re.IGNORECASE,
)
ONLINE_REQUEST = re.compile(rf"\b(?:{ONLINE})\b", re.IGNORECASE)
WEB_CAPABILITY_QUESTION = re.compile(
    r"^\s*(?:(?:(?:can|could) you|I (?:think|thought?) you (?:can|could)) (?:actually |really |still )?"
    rf"(?:browse|{SEARCH_VERB}|access|use) (?:the )?(?:web|internet)|"
    r"do you have (?:web|internet) access|(?:can|could) you go online)"
    r"(?: (?:now|yet))?\s*(?:[?.!]+\s*|$)",
    re.IGNORECASE,
)
LINK_REQUEST = re.compile(
    r"\b(?:open|read|visit|fetch|check|summari[sz]e|review|search|browse)\b"
    r"|\b(?:explain|what(?:['’]s| is) (?:on|at|in)) (?:this|the) (?:page|website|article|link)\b"
    r"|\bwhat does (?:it|this|the (?:page|article)) say\b",
    re.IGNORECASE,
)
OFFLINE_REQUEST = re.compile(
    r"\b(?:offline only|(?:answer|respond|reply|stay|work) offline"
    rf"|(?:no|without) (?:using )?(?:the )?(?:web|internet|online|browsing|{SEARCH_VERB}(?:ing)?)"
    rf"|(?:do not|don['’]?t|never) (?:browse|google|{SEARCH_VERB}|look (?:it )?up|go online|use (?:the )?(?:web|internet|online|search)))\b",
    re.IGNORECASE,
)
LOCAL_REQUEST = re.compile(
    r"\b(?:my|this|our|the|your|local|attached|uploaded|current) (?:local )?"
    r"(?:workspace|repo(?:sitory)?|project|codebase|code|files?|folders?|directory|attachments?|documents?|chat|history)\b"
    r"|(?:^|\s)(?:[a-z]:|~|\.{0,2})[/\\]\S+"
    r"|\b(?:workspace|codebase|repo(?:sitory)?|project files|source files)\b"
    r"|\b(?:in|inside|within|search|read|edit|run)\s+(?:[\w.-]+[/\\])*[\w.-]+\.(?:py|js|ts|rs|c|cpp|ino|md|json|txt|sh)\b"
    r"|\b(?:password|api[_ -]?key|token|secret)\s*[:=]",
    re.IGNORECASE,
)
FRESH_REQUEST = re.compile(
    r"\b(?:latest|today|tomorrow|news|price[sd]?|weather|forecast|release date|right now|"
    r"current (?:[a-z0-9.+-]+ ){0,2}(?:version|release|time|price|status)|(?:this|next) (?:week|month|year))\b",
    re.IGNORECASE,
)
CODE_REQUEST = re.compile(
    r"\b(?:current (?:working )?directory|(?:my|this|the) (?:code|script|function|repository)|"
    r"(?:write|create|build|generate|implement|debug|fix|refactor|show)\b[^\n]{0,90}\b"
    r"(?:code|script|program|function|class|query|implementation|snippet|hello world)|"
    r"(?:write|generate|implement) (?:(?:me|a|an|some) )*(?:bash|python|javascript|typescript|kotlin|java|rust|sql)|"
    r"(?:how (?:do|can) (?:I|we)|how to|get|print|read|format|calculate)\b[^\n]{0,90}\b"
    r"(?:in|using) (?:bash|python|javascript|typescript|kotlin|java|rust|sql))\b", re.IGNORECASE,
)
SOURCE_REQUEST = re.compile(
    r"\s*(?:please )?(?:(?:can|could) you )?(?:(?:cite|give me|show me|list|provide) (?:your |the )?)?"
    r"(?:(?:sources?|citations?|links?)(?: for (?:it|that|this))?|where did you (?:find|get) (?:it|that|this))"
    r"(?: please)?[.!?\s]*", re.IGNORECASE,
)
FOLLOW_UP = re.compile(
    r"(?:more details|(?:can you )?tell me more(?: about (?:it|that|this))?|"
    r"(?:can you )?elaborate(?: on (?:it|that|this))?|"
    r"what about (?:it|that|this)|is that (?:right|correct|still true))", re.IGNORECASE,
)
DETAILS_REQUEST = re.compile(
    r"(?:(?:can|could|would) you )?(?:give|provide|show)(?: me)? (?:the )?(?:full |detailed )?"
    r"(?:specs|specifications|details|comparison)(?: side[- ](?:by|to)[- ]side(?: comparison)?)?"
    r"|(?:can you )?compare (?:them|those)(?: side[- ]by[- ]side)?",
    re.IGNORECASE,
)
WEB_RETRY = re.compile(r"(?:online|(?:on|from) (?:the )?(?:web|internet)|(?:use|using|with) playwright)",
                       re.IGNORECASE)
REPEAT_SEARCH = re.compile(r"(?:(?:try|search|look it up) again|(?:find )?more sources)", re.IGNORECASE)
REQUEST_CLAUSE = re.compile(
    rf"[;.!?]\s+|,?\s+\b(?:and|then)\s+(?=(?:please\s+)?(?:{SEARCH_VERB}|google|look up|write|create|implement|"
    r"give|list|tell|show|summari[sz]e|answer|respond|explain)\b)",
    re.IGNORECASE,
)
CASUAL_MESSAGE = re.compile(
    r"\s*(?:(?:hey+|hi+|hello|yo+)(?: (?:there|claude|qwen|chatgpt|assistant))?|"
    r"good (?:morning|afternoon|evening)|how are you|kumusta|"
    r"(?:ok(?:ay)?[ ,]+)?thank(?:s| you)(?: very much| then)?|ok(?:ay)?|cool|great|nice)[!?.\s]*", re.IGNORECASE
)
CODE_BLOCK = re.compile(r"(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*(?:\n.*?(?:^ {0,3}\1[`~]*[ \t]*$|\Z)|\Z)")
INLINE_CODE = re.compile(r"(`+)[^\n]*?\1")


def web_text(question):
    return INLINE_CODE.sub(" ", CODE_BLOCK.sub(" ", question))


def search_clauses(question):
    for clause in REQUEST_CLAUSE.split(question):
        if LOCAL_REQUEST.search(clause):
            continue
        request = SEARCH_REQUEST.search(clause)
        if request and (not CODE_REQUEST.search(clause) or ONLINE_REQUEST.search(clause) or request.start() == 0):
            yield clause


def needs_web(question, research, last_turn_used_web):
    question = web_text(question)
    if OFFLINE_REQUEST.search(question) or WEB_CAPABILITY_QUESTION.fullmatch(question):
        return None
    follow_up = question.strip(" \t\n.!?")
    follow_up = re.sub(r"\s+please$", "", follow_up, flags=re.IGNORECASE)
    if WEB_RETRY.fullmatch(follow_up) or (research.query and REPEAT_SEARCH.fullmatch(follow_up)):
        return "retry" if research.topic and research.query else "explicit"
    coding = CODE_REQUEST.search(question) or LOCAL_REQUEST.search(question)
    # Test link intent outside the URL so a path like /read can't trigger it.
    outside_url = re.sub(r"https?://\S+", " ", question, flags=re.IGNORECASE)
    if not coding and outside_url != question and LINK_REQUEST.search(outside_url):
        return "link"
    if any(search_clauses(outside_url)):
        return "explicit"
    if not coding and FRESH_REQUEST.search(outside_url):
        return "fresh"
    if SOURCE_REQUEST.fullmatch(question) or FOLLOW_UP.fullmatch(follow_up) or DETAILS_REQUEST.fullmatch(follow_up):
        if last_turn_used_web and research.pages:
            return "follow_up"
        if research.topic and research.query and not research.pages:
            return "retry"
    return None


@dataclass(frozen=True)
class Research:
    topic: str = ""
    query: str = ""
    pages: tuple["WebPage", ...] = ()


@dataclass(frozen=True)
class Route:
    skill: str = ""
    action: str = "none"
    topic: str = ""
    query: str = ""
    links: tuple[str, ...] = ()


def topic_words(text):
    return set(re.findall(r"\b[a-z](?:\+\+|#)|[^\W_]{2,}|\b\d\b", text.casefold())) - FILLER_WORDS


def skill_descriptions(skills):
    descriptions = {}
    for name, path in skills.items():
        try:
            with path.open(encoding="utf-8") as source:
                header = source.read(2048)
        except (OSError, UnicodeError):
            continue
        description = re.search(r"(?m)^description:\s*([^\n]+)", header)
        descriptions[name] = description[1].strip("\x22\x27 ")[:220] if description else name.replace("-", " ")
    return descriptions


def candidate_skills(descriptions, question, turns):
    named = {name: description for name, description in descriptions.items() if name in question.casefold()}
    if named:
        return named
    current = topic_words(question)
    prior = topic_words(turns[-1][0]) if turns else set()
    if not current:
        return {}
    ranked = []
    for name, description in descriptions.items():
        terms = topic_words(f"{name} {description}")
        score = 3 * len(current & topic_words(name)) + 2 * len(current & terms) + len(prior & terms)
        if score >= 2:
            ranked.append((score, name, description))
    ranked.sort(key=lambda candidate: (-candidate[0], candidate[1]))
    return {name: description for _, name, description in ranked[:7]}


def clean_query(text):
    text = WEB_CAPABILITY_QUESTION.sub("", text)
    text = SEARCH_REQUEST.sub(" ", text)
    text = re.sub(r"\b(?:site|inurl):\S+", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\bESP32[ _-]?([SCH]\d+)\b", r"ESP32-\1", text, flags=re.I)
    text = re.sub(r"\b(\d+)[ -]?pins?\b", r"\1 pin", text, flags=re.I)
    words = re.findall(r"[^\W_][\w.+#-]*", text)
    return " ".join(
        word for word in (token.rstrip(".") for token in words)
        if (len(word) > 1 or word.isdigit()) and (word.casefold() not in FILLER_WORDS or word.casefold() in QUERY_DETAILS)
    )[:160].strip()


def lookup_prompt(question, web_reason):
    text = CODE_BLOCK.sub(" ", question)
    # Allow a quoted identifier as the search target, never as the trigger.
    text = INLINE_CODE.sub(lambda m: m[0].strip("`") if re.fullmatch(r"`[\w.+# -]{1,64}`", m[0]) else " ", text)
    text = re.sub(r"https?://\S+", " ", text, flags=re.I)
    text = re.sub(r"\bin (?:\d+|one|two|three) (?:bullet points?|sentences?|lines?|words?)\b", " ", text, flags=re.I)
    if web_reason == "fresh":
        first = REQUEST_CLAUSE.split(text, maxsplit=1)[0]
        if FRESH_REQUEST.search(first) and topic_words(clean_query(first)):
            return first
    else:
        request = " ".join(search_clauses(text))
        if topic_words(clean_query(request)) or LOCAL_REQUEST.search(text) or CODE_REQUEST.search(text):
            return request
    return text


def choose_route(proposed, candidates, question, research, web_reason, urls=(), previous_question=""):
    skill = proposed.get("skill", "")
    if not isinstance(skill, str) or skill not in candidates:
        skill = ""
    if not skill and len(candidates) == 1:
        named = next(iter(candidates))
        if named in question.casefold():
            skill = named
    if web_reason == "link" and urls:
        return Route(skill=skill, action="open", links=tuple(urls))
    if web_reason == "follow_up" and research.pages:
        if not all(page.text for page in research.pages):
            return Route(skill=skill, action="open", topic=research.topic, query=research.query,
                         links=tuple(page.url for page in research.pages))
        return Route(skill=skill, action="reuse", topic=research.topic)
    if web_reason == "retry" and research.topic and research.query:
        return Route(skill=skill, action="search", topic=clean_query(research.topic), query=clean_query(research.query))
    if web_reason not in ("explicit", "fresh"):
        return Route(skill=skill)

    prompt = lookup_prompt(question, web_reason).strip(" \t\n.!?")
    topic = "" if WEB_RETRY.fullmatch(re.sub(r"\s+please$", "", prompt, flags=re.IGNORECASE)) else clean_query(prompt)
    subject = re.split(r"\b(?:its|their)\b", prompt, maxsplit=1, flags=re.I)[0]
    if not topic_words(topic) and "`" in question:
        return Route(skill=skill)
    if not topic_words(topic) or (subject != prompt and not topic_words(subject)):
        prior = clean_query(research.topic)
        if not prior and web_reason == "explicit" and not (LOCAL_REQUEST.search(previous_question)
                or CODE_REQUEST.search(previous_question) or CASUAL_MESSAGE.fullmatch(previous_question)):
            prior = clean_query(lookup_prompt(web_text(previous_question), "explicit"))
        if prior:
            topic = f"{prior} {topic}".strip()[:160]
    terms = topic_words(topic)
    if not terms:
        return Route(skill=skill)
    if web_reason == "explicit":
        query = research.query if topic == research.topic and research.query else topic
        return Route(skill=skill, action="search", topic=topic, query=query)
    proposed_query = proposed.get("query", "")
    query = clean_query(proposed_query) if isinstance(proposed_query, str) else ""
    proposed_terms = topic_words(query)
    if len(terms & proposed_terms) < min(2, len(terms)) or (terms ^ proposed_terms) - SEARCH_DETAILS:
        query = topic
    return Route(skill=skill, action="search", topic=topic, query=query)
