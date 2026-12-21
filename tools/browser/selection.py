"""Conservative relevance checks shared by both browser backends."""
import re
from difflib import SequenceMatcher

_STOP = {"the", "a", "an", "and", "to", "on", "in", "by", "from", "song", "video", "official", "music", "play"}


def words(text):
    return [w for w in re.findall(r"[^\W_]+", text.casefold()) if w not in _STOP]


def relevance(query, title):
    # A track name must match; an artist alone must not select an unrelated song.
    primary = re.split(r"\s+(?:by|from)\s+", query, maxsplit=1, flags=re.I)[0]
    tokens, available = words(primary), words(title)
    if not tokens or not available:
        return 0.0
    def match(token):
        if token in available:
            return 1.0
        if len(token) < 4:
            return 0.0
        best = max(SequenceMatcher(None, token, word).ratio() for word in available)
        return best if best >= 0.82 else 0.0
    return sum(match(token) for token in tokens) / len(tokens)


def choose_result(query, candidates):
    artist = re.search(r"\s+by\s+(.+?)(?:\s+from\s+|$)", query, flags=re.I)
    ranked = []
    for i, item in enumerate(candidates):
        title = item.get("title", "")
        score = relevance(query, title)
        if artist:
            artist_score = relevance(artist.group(1), title + " " + item.get("channel", ""))
            if artist_score < 0.5:
                continue
            score = 0.8 * score + 0.2 * artist_score if score >= 0.65 else 0.0
        ranked.append((score, i, item))
    if not ranked:
        return None
    score, _, candidate = max(ranked, key=lambda item: (item[0], -item[1]))
    return candidate if score >= 0.65 else None
