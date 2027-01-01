"""Choose project reference material and preserve the subject of a web lookup."""

from dataclasses import dataclass
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from web_browser import WebPage


FILLER_WORDS = frozenset("""
    about also an and answer are as at be browse by can check could did do does dumb find for from give had has have help how
    hey hello hi in information internet into is it its just know latest look mean me need now none of okay ok on only or please
    search see show should some tell than thanks that the them then there these they this those summarize summarise
    to up use using want was web were what when where which who why will with would yeah yes you your
    official specification specifications spec specs technical documentation docs page pages
    available google bing result results website again online compare compared comparison versus vs between diff differences
""".split())
QUERY_DETAILS = frozenset("documentation latest official spec specs specification specifications technical".split())
SEARCH_VERB = r"sear?ch"
ONLINE = (rf"(?:{SEARCH_VERB}|browse|use) (?:the (?:web|internet)|online)|(?:look up|find|check|research) online"
          r"|go online"
          r"|look (?:it|this|that) up|google (?:for|it|this|that)")
SEARCH_REQUEST = re.compile(
    rf"\b(?:{ONLINE}|{SEARCH_VERB} (?:for|it|this|that))\b"
    r"|(?:^\s*|[.!?,;:]\s*|\b(?:please|you|then|and|to|maybe|can|could|should|would|also|first)\s+)"
    rf"(?:{SEARCH_VERB}|look up|google(?!\s+(?:chrome|cloud|docs|drive|maps|play|sheets|pixel|gemini)\b))(?=\s+\S)",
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
    r"\b(?:open|read|visit|fetch|check|summari[sz]e|review)\b"
    r"|\b(?:explain|what(?:['’]s| is) (?:on|at|in)) (?:this|the) (?:page|website|article|link)\b"
    r"|\bwhat does (?:it|this|the (?:page|article)) say\b",
    re.IGNORECASE,
)
OFFLINE_REQUEST = re.compile(
    rf"\b(?:offline only|(?:answer|respond|reply) offline|(?:no|without) (?:web (?:browsing|{SEARCH_VERB})|internet)"
    rf"|(?:do not|don['’]t) (?:browse|google|{SEARCH_VERB} online|(?:use|{SEARCH_VERB}) (?:the )?(?:web|internet)))\b",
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
FOLLOW_UP = re.compile(
    r"(?:(?:sources?|citations?|links?)(?: for (?:it|that|this))?|(?:can you )?cite (?:your |the )?sources|"
    r"more (?:details|sources)|(?:can you )?tell me more(?: about (?:it|that|this))?|"
    r"(?:can you )?elaborate(?: on (?:it|that|this))?|where did you (?:find|get) (?:it|that|this)|"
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
REQUEST_CLAUSE = re.compile(
    rf"[;.!?]\s+|,?\s+\b(?:and|then)\s+(?=(?:please\s+)?(?:{SEARCH_VERB}|google|look up|write|create|implement)\b)",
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


def needs_web(question, research, last_turn_used_web):
    question = web_text(question)
    if OFFLINE_REQUEST.search(question) or WEB_CAPABILITY_QUESTION.fullmatch(question):
        return None
    follow_up = question.strip(" \t\n.!?")
    follow_up = re.sub(r"\s+please$", "", follow_up, flags=re.IGNORECASE)
    if WEB_RETRY.fullmatch(follow_up):
        return "retry" if research.topic and research.query else "explicit"
    coding = CODE_REQUEST.search(question)
    # Test link intent outside the URL so a path like /read can't trigger it.
    outside_url = re.sub(r"https?://\S+", " ", question, flags=re.IGNORECASE)
    if not coding and outside_url != question and LINK_REQUEST.search(outside_url):
        return "link"
    if ONLINE_REQUEST.search(outside_url) or any(
        SEARCH_REQUEST.search(clause) and not CODE_REQUEST.search(clause) for clause in REQUEST_CLAUSE.split(outside_url)
    ):
        return "explicit"
    if not coding and FRESH_REQUEST.search(outside_url):
        return "fresh"
    if FOLLOW_UP.fullmatch(follow_up) or DETAILS_REQUEST.fullmatch(follow_up):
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
    return set(re.findall(r"[^\W_]{2,}", text.casefold())) - FILLER_WORDS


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
    words = re.findall(r"[^\W_][\w.+-]*", text)
    return " ".join(
        word for word in words
        if len(word) > 1 and (word.casefold() not in FILLER_WORDS or word.casefold() in QUERY_DETAILS)
    )[:160].strip()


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
        return Route(skill=skill, action="reuse", topic=research.topic)
    if web_reason == "retry" and research.topic and research.query:
        return Route(skill=skill, action="search", topic=research.topic, query=research.query)
    if web_reason not in ("explicit", "fresh"):
        return Route(skill=skill)

    prompt = web_text(question).strip(" \t\n.!?")
    topic = "" if WEB_RETRY.fullmatch(re.sub(r"\s+please$", "", prompt, flags=re.IGNORECASE)) else clean_query(prompt)
    if web_reason == "explicit" and not topic_words(topic):
        topic = research.topic or clean_query(web_text(previous_question))
    terms = topic_words(topic)
    if not terms:
        return Route(skill=skill)
    proposed_query = proposed.get("query", "")
    query = clean_query(proposed_query) if isinstance(proposed_query, str) else ""
    if len(terms & topic_words(query)) < min(2, len(terms)):
        query = research.query if topic == research.topic and research.query else clean_query(topic)
    return Route(skill=skill, action="search", topic=topic, query=query)
