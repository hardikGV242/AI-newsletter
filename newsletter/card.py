"""Builds the Teams message (an Adaptive Card) in the "SF & AI Daily Pulse" layout.

Per story: [TAG] headline, a 1-2 sentence summary, a Client Impact line and a
"Read on <source>" button. Friday adds a quiz poll with a Submit button; Saturday posts the answers.
"""

import re

LETTERS = "ABCD"
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
# A bullet the AI may have written itself: "- ", "* ", "• ", "▪ ", "1. ", "2) "
_MARKER = re.compile(r"^(?:\s*(?:[-*•▪◦‣⁃]|\d+[.)])\s+)+")


def _bullets(text):
    """Turn the story text into a Markdown bullet list, one sentence per bullet.

    Works whether the AI sent a paragraph or its own list: existing bullet
    markers are removed first so Teams never shows a bullet inside a bullet.
    """
    parts = []
    for line in str(text).splitlines():
        line = _MARKER.sub("", line).strip()
        parts += [p.strip() for p in _SENTENCE_END.split(line) if p.strip()]
    return "\n".join(f"- {p}" for p in parts)


def _tb(text, **extra):
    block = {"type": "TextBlock", "text": text, "wrap": True}
    block.update(extra)
    return block


def _container(items, **extra):
    block = {"type": "Container", "separator": True, "spacing": "Medium", "items": items}
    block.update(extra)
    return block


def _story(story, sheet):
    tag = (story.get("tag") or ("AI RADAR" if sheet["category"] == "ai" else "SALESFORCE")).upper()
    color = "Good" if sheet["category"] == "ai" else "Accent"
    return _container([
        _tb(f"[{tag}] {story['title']}", weight="Bolder", color=color),
        _tb(_bullets(story["text"]), spacing="Small"),
        _tb(f"**Client Impact:** {story['why_it_matters']}", spacing="Small", isSubtle=True),
        {"type": "ActionSet", "spacing": "Small", "actions": [
            {"type": "Action.OpenUrl", "title": f"Read on {sheet['source']}", "url": sheet["url"]},
        ]},
    ])


def _quiz(quiz, quiz_date):
    """Friday poll: one radio group per question and a Submit button.

    Answers are NOT shown. The hidden `answer_key` lets the Power Automate flow
    score each person's submission, and it is not displayed in the card.
    """
    items = [_tb("🎯 Friday 60-Second Knowledge Check", weight="Bolder", color="Attention"),
             _tb("Pick one answer per question, then press Submit. "
                 "Answers and your score come out Saturday morning.", isSubtle=True, spacing="Small")]
    for i, item in enumerate(quiz, 1):
        items.append(_tb(f"**Q{i}. {item['q']}**", spacing="Medium"))
        items.append({
            "type": "Input.ChoiceSet", "id": f"q{i}", "style": "expanded", "isRequired": True,
            "errorMessage": "Please pick an answer",
            "choices": [{"title": f"{letter}) {opt}", "value": str(n)}
                        for n, (letter, opt) in enumerate(zip(LETTERS, item["options"]))],
        })
    items.append({"type": "ActionSet", "actions": [{
        "type": "Action.Submit", "title": "Submit my answers",
        "data": {"action": "quiz_submit", "quiz_date": quiz_date,
                 "answer_key": ",".join(str(item["answer"]) for item in quiz)},
    }]})
    return _container(items)


def build_reveal(cfg, quiz, quiz_date, date_label):
    """Saturday card: the correct answers and a link to each person's score."""
    items = [_tb(f"🎯 Quiz answers (quiz of {quiz_date})", weight="Bolder", color="Good")]
    for i, item in enumerate(quiz, 1):
        correct = f"{LETTERS[item['answer']]}) {item['options'][item['answer']]}"
        items.append(_tb(f"**Q{i}. {item['q']}**\n\nAnswer: **{correct}**", spacing="Small"))
    items.append(_tb("Your score is in the Teams message from the quiz bot, "
                     "or check the results list below.", isSubtle=True, spacing="Small"))
    if cfg.get("quiz_results_link"):
        items.append({"type": "ActionSet", "actions": [{
            "type": "Action.OpenUrl", "title": "See my score / leaderboard",
            "url": cfg["quiz_results_link"]}]})
    body = [
        _tb(cfg.get("newsletter_name", "⚡ SF & AI Daily Pulse"), size="Large", weight="Bolder"),
        _tb(f"{date_label} • Quiz answers", isSubtle=True, spacing="None"),
        _container(items),
    ]
    return _wrap(body)


def _wrap(body):
    return {
        "type": "message",
        "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive",
            "contentUrl": None,
            "content": {
                "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                "type": "AdaptiveCard",
                "version": "1.4",
                "body": body,
            },
        }],
    }


def build(cfg, theme, outcome, reveal, date_label, date_label_iso=""):
    # theme and reveal are kept for compatibility. Quiz answers are posted
    # separately on Saturday morning (see build_reveal).
    body = [
        _tb(cfg.get("newsletter_name", "⚡ SF & AI Daily Pulse"), size="Large", weight="Bolder"),
        _tb(f"{date_label} • {cfg.get('subtitle', 'Curated by Gemini for our Salesforce Team')}",
            isSubtle=True, spacing="None"),
    ]

    if outcome["kind"] == "story":
        post = outcome["post"]
        sheets = {s["id"]: s for s in outcome["sheets"]}
        for story in post["stories"]:
            body.append(_story(story, sheets[story["story_id"]]))
        if post.get("quiz"):
            body.append(_quiz(post["quiz"], date_label_iso))
        question = post["question"]
    else:
        backup = outcome["backup"]
        body.append(_container([
            _tb(f"[{backup['label'].upper()}] {backup['headline']}", weight="Bolder", color="Accent"),
            _tb(backup["body"], spacing="Small"),
        ]))
        question = backup["question"]

    body.append(_container([_tb(f"\U0001f4ac {question}", weight="Bolder")], style="emphasis"))

    if cfg.get("feedback_link"):
        body.append({"type": "ActionSet", "actions": [{
            "type": "Action.OpenUrl", "title": "Submit Team Tip / POC Feedback",
            "url": cfg["feedback_link"]}]})

    return _wrap(body)
