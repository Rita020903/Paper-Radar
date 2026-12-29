"""Parse explicit publication windows before retrieval. Undated sources don't pass."""
import re

_YEAR = r"(?<![\d.])((?:19|20)\d{2})(?!\d|\.\d)"
_RANGE = re.compile(_YEAR + r"\s*年?\s*(?:[–—~至到-]|\bto\b|\band\b)\s*" + _YEAR + r"\s*年?", re.I)


def split_years(query):
    lower, upper = 0, 9999

    def interval(match):
        nonlocal lower, upper
        lower = max(lower, int(match[1]))
        upper = min(upper, int(match[2]))
        return " "

    def limit(match):
        nonlocal lower, upper
        before, y, after = match.groups()
        before = (before or "").strip().lower()
        after = (after or "").strip().lower()
        year = int(y)
        if before in {"since", "from", ">=", "≥"} or after in {"起","以来","及以后","及之后","or later","及以上"}:
            lower = max(lower, year)
        elif before in {"after", ">", "post-"} or after in {"年后","之后","以后","后"}:
            lower = max(lower, year + 1)
        elif before in {"through", "until", "<=", "≤", "截至"} or after in {"及以前","及之前","or earlier"}:
            upper = min(upper, year)
        elif before in {"before","<","pre-"} or after in {"以前","之前","前"}:
            upper = min(upper, year - 1)
        else:
            lower, upper = max(lower,year), min(upper,year)
        return " "

    query = _RANGE.sub(interval, query)
    pattern = (r"(\b(?:after|before|in|since|through|until|from|post-|pre-)|[<>]=?|≥|≤|截至)?\s*"
               + _YEAR + r"\s*年?\s*(及以后|及之后|及以上|及之前|及以前|以后|之后|之前|以前|以来|起|前|后|or later|or earlier)?")
    return re.sub(pattern, limit, query, flags=re.I).strip(), lower, upper


def eligible(paper, lower, upper):
    if (lower,upper)==(0,9999):
        return True
    year = paper.get("year")
    return bool(year) and lower <= year <= upper
