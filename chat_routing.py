"""Choose project reference material and preserve the subject of a web lookup."""

from dataclasses import dataclass
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from web_browser import WebPage


FILLER_WORDS = frozenset("""
    about also an and answer are as at be by can could did do does dumb find for from give had has have help how
    in information internet into is it its just know latest look mean me need now none of okay ok on only please
    search see show should some tell than thanks that the them then there these they this those
    to use using want was web were what when where which who why will with would yeah yes you your
    official specification specifications spec specs technical documentation docs page pages
    available google bing result results website
""".split())
PROJECT_WORDS = frozenset("""
    arduino esp32 flasher gpio lite mcu micropython ota serial simulator sketch upload
""".split())
QUERY_DETAILS = frozenset("documentation latest official spec specs specification specifications technical".split())
SEARCH_REQUEST = re.compile(
    r"^\s*(?:(?:can|could|would) you\s+)?(?:please\s+)?"
    r"(?:search (?:the (?:web|internet)|online)|browse (?:the (?:web|internet)|online)"
    r"|(?:look up|find|check) online|google for)\b", re.IGNORECASE
)
LINK_REQUEST = re.compile(
    r"^\s*(?:(?:can|could|would) you\s+)?(?:please\s+)?(?:open|read|visit|fetch|check|summari[sz]e)"
    r"\s+(?:(?:the )?(?:page|link|article) at\s+)?(?:<|\[[^\]]+\]\()?https?://", re.IGNORECASE
)
OFFLINE_REQUEST = re.compile(
    r"\b(?:offline only|(?:answer|respond|reply) offline|(?:no|without) (?:web (?:browsing|search)|internet)"
    r"|(?:do not|don['’]t) (?:browse|search online|(?:use|search) (?:the )?(?:web|internet)))\b", re.IGNORECASE
)
CASUAL_MESSAGE = re.compile(
    r"\s*(?:(?:hey|hi|hello)(?: there)?|good (?:morning|afternoon|evening)|"
    r"thank(?:s| you)(?: very much)?|ok(?:ay)?|cool|great|nice)[!?.\s]*", re.IGNORECASE
)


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
    domain: str = ""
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
    if not (current | prior) & PROJECT_WORDS:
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
    text = SEARCH_REQUEST.sub(" ", text)
    text = re.sub(r"\b(?:site|inurl):\S+", " ", text, flags=re.IGNORECASE)
    words = re.findall(r"[^\W_][\w.+-]*", text)
    return " ".join(
        word for word in words
        if len(word) > 1 and (word.casefold() not in FILLER_WORDS or word.casefold() in QUERY_DETAILS)
    )[:160].strip()


def choose_route(proposed, candidates, question, research, allow_web, urls=()):
    skill = proposed.get("skill", "")
    if not isinstance(skill, str) or skill not in candidates:
        skill = ""
    if not skill and len(candidates) == 1:
        named = next(iter(candidates))
        if named in question.casefold():
            skill = named
    if not skill and not proposed and candidates and "mcu flasher" in question.casefold():
        skill = next(iter(candidates))
    if not allow_web:
        return Route(skill=skill)

    latest = topic_words(question)
    action = proposed.get("action", "none")
    if action == "open" and urls:
        return Route(skill=skill, action="open", links=tuple(urls))
    if SEARCH_REQUEST.match(question):
        action = "search"
    elif not latest and research.pages and action == "search":
        action = "reuse"
    if action == "reuse":
        if research.pages:
            return Route(skill=skill, action=action, topic=research.topic)
        action = "search" if research.topic else "none"
    if action != "search":
        return Route(skill=skill)

    proposed_topic = proposed.get("topic", "")
    proposed_query = proposed.get("query", "")
    topic = proposed_topic.strip()[:100] if isinstance(proposed_topic, str) else ""
    query = clean_query(proposed_query) if isinstance(proposed_query, str) else ""
    if topic_words(topic) and latest and not topic_words(topic) & (latest | topic_words(research.topic)):
        proposed = {}
        topic = ""
        query = ""
    if research.topic and latest <= topic_words(research.topic):
        if not topic_words(query) & topic_words(research.topic):
            query = research.query
        topic = research.topic
    topic = topic if topic_words(topic) else (clean_query(question) or research.topic)
    query = query or clean_query(topic)
    if not query or not topic_words(topic):
        return Route(skill=skill)

    domain = proposed.get("domain", "")
    domain = domain.strip().lower() if isinstance(domain, str) else ""
    if not re.fullmatch(r"(?:[a-z\d](?:[a-z\d-]*[a-z\d])?\.)+[a-z]{2,24}", domain):
        domain = ""
    suggested = proposed.get("links", [])
    links = tuple(url for url in suggested[:2] if isinstance(url, str) and url.startswith("https://")) if isinstance(suggested, list) else ()
    return Route(skill, action, topic, query, domain, links)
