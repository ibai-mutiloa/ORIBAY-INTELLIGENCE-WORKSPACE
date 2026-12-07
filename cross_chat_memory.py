"""Retrieve a user's previous data-agent work when they explicitly refer to another chat."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


CROSS_CHAT = re.compile(
    r"\b(?:otro\s+chat|otra\s+conversaci[oó]n|chat\s+anterior|"
    r"conversaci[oó]n\s+anterior|(?:an[aá]lisis|consulta|lo\s+que\s+vimos|"
    r"lo\s+que\s+hablamos)\s+de\s+ayer|vimos\s+ayer|hablamos\s+ayer)\b",
    re.IGNORECASE,
)
IDENTIFIER = re.compile(r"\b(?:[A-Z]{1,6}[-\w]*\d[-\w]*|\d{2,4}(?:-[A-Z0-9]+)?)\b", re.IGNORECASE)
STOP = {"otro", "otra", "chat", "conversacion", "conversación", "anterior", "analisis",
        "análisis", "ayer", "vimos", "hablamos", "sobre", "hacer", "haz", "genera",
        "prepara", "recupera", "busca", "del", "los", "las", "con", "para", "esta", "este", "ese", "esa",
        "aquel", "aquella", "datos", "resultado", "consulta", "informe", "pdf"}


def wants_previous_chat(question):
    return bool(CROSS_CHAT.search(question))


def _terms(text):
    return {word for word in re.findall(r"[\wáéíóúñ-]+", text.casefold())
            if len(word) > 2 and word not in STOP and not re.fullmatch(r"20\d{2}", word)}


def choose_source(question, conversations, allowed_agents, current_id="", today=None):
    """Return (source, ambiguity). Candidates are owner-filtered by the caller."""
    identifiers = {item.casefold() for item in IDENTIFIER.findall(question)
                   if not re.fullmatch(r"20\d{2}", item)}
    terms = _terms(question)
    yesterday = ((today or datetime.now(ZoneInfo("Europe/Madrid")).date()) - timedelta(days=1)
                 if re.search(r"\bayer\b", question, re.IGNORECASE) else None)
    matches = []
    for chat in conversations:
        if chat.get("id") == current_id or chat.get("deleted"):
            continue
        for turn in reversed(chat.get("turns", [])):
            if yesterday:
                try:
                    created = datetime.fromisoformat(str(turn.get("created_at", "")).replace("Z", "+00:00"))
                    if created.astimezone(ZoneInfo("Europe/Madrid")).date() != yesterday:
                        continue
                except ValueError:
                    continue
            agent = turn.get("data_agent") or turn.get("route")
            if agent not in allowed_agents:
                continue
            haystack = " ".join((str(turn.get("question", "")),
                                 str(turn.get("answer", ""))[:1200])).casefold()
            if identifiers and not all(re.search(r"(?<!\w)" + re.escape(identifier) + r"(?!\w)", haystack)
                                       for identifier in identifiers):
                continue
            score = 10 * len(identifiers) + len(terms & _terms(haystack))
            if identifiers or score >= 2 or not terms:
                matches.append((score, chat, turn))
    matches.sort(key=lambda item: (item[0], item[1].get("updated_at", "")), reverse=True)
    if not matches:
        return None, False
    best = matches[0]
    # A generic reference to yesterday or another chat cannot safely select one
    # of several prior analyses simply because it happened to be the newest.
    if len(matches) > 1 and matches[1][0] >= best[0] and matches[1][1]["id"] != best[1]["id"]:
        return None, True
    chat, turn = best[1:]
    return {"conversation_id": chat["id"], "title": chat.get("title", "Conversación anterior"),
            "route": turn.get("data_agent") or turn.get("route"),
            "question": str(turn.get("question", ""))[:1200],
            "answer": str(turn.get("answer", ""))[:5000],
            "context": turn.get("context") or {}}, False
