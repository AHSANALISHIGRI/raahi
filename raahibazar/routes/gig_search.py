import re


_STOP_WORDS = {
    'a', 'an', 'and', 'are', 'at', 'by', 'can', 'find', 'for', 'i', 'in',
    'is', 'looking', 'me', 'near', 'of', 'or', 'please', 'search', 'show',
    'the', 'to', 'want', 'with',
}

_SYNONYM_GROUPS = (
    frozenset({
        'auto', 'automobile', 'bus', 'cab', 'car', 'cars', 'chauffeur',
        'drive', 'driver', 'drivers', 'driving', 'minibus', 'rent', 'rental', 'ride',
        'rideshare', 'taxi', 'transport', 'transportation', 'vehicle',
        'vehicles',
    }),
    frozenset({
        'excursion', 'excursions', 'guide', 'guided', 'guides', 'sightseeing',
        'tour', 'tours', 'tourism',
    }),
    frozenset({
        'accommodation', 'hotel', 'hotels', 'homestay', 'homestays', 'inn',
        'lodging', 'resort', 'resorts', 'stay', 'stays',
    }),
    frozenset({
        'catering', 'chef', 'cooking', 'food', 'meal', 'meals', 'restaurant',
        'restaurants',
    }),
    frozenset({
        'cleaner', 'cleaning', 'housekeeping', 'maid', 'maids',
    }),
    frozenset({
        'photo', 'photographer', 'photographers', 'photography', 'photos',
    }),
)

_SYNONYMS_BY_TERM = {
    term: group
    for group in _SYNONYM_GROUPS
    for term in group
}


def _normalize_text(value):
    return re.sub(r'\s+', ' ', str(value or '').strip().lower())


def tokenize_query(query):
    normalized = _normalize_text(query)
    if not normalized:
        return []

    tokens = list(dict.fromkeys(re.findall(r'[a-z0-9]+', normalized)))
    meaningful_tokens = [token for token in tokens if token not in _STOP_WORDS]
    return meaningful_tokens or tokens


def _token_set(value):
    return set(re.findall(r'[a-z0-9]+', _normalize_text(value)))


def _keyword_values(raw_keywords):
    if isinstance(raw_keywords, list):
        return raw_keywords
    return re.split(r'[,\n;|]+', str(raw_keywords or ''))


def relevance_score(gig, query_tokens):
    if not query_tokens:
        return 0

    title = _normalize_text(gig.get('title'))
    field_tokens = {
        'title': _token_set(title),
        'category': _token_set(gig.get('category')),
        'description': _token_set(gig.get('description')),
        'city': _token_set(gig.get('city')),
        'province': _token_set(gig.get('province')),
        'area': _token_set(gig.get('area')),
        'country': _token_set(gig.get('country')),
        'keywords': _token_set(' '.join(
            str(keyword or '') for keyword in _keyword_values(gig.get('keywords'))
        )),
    }
    weights = {
        'title': 42,
        'keywords': 38,
        'category': 34,
        'city': 72,
        'country': 72,
        'description': 14,
    }

    score = 0.0
    matched_tokens = 0
    for token in query_tokens:
        terms = _SYNONYMS_BY_TERM.get(token, {token})
        token_score = 0.0
        for term in terms:
            synonym_factor = 1.0 if term == token else 0.65
            for field, field_weight in weights.items():
                if term in field_tokens[field]:
                    token_score = max(token_score, field_weight * synonym_factor)
        if token_score:
            matched_tokens += 1
            score += token_score

    if not matched_tokens:
        return 0

    score += 12 * matched_tokens / len(query_tokens)
    full_query = ' '.join(query_tokens)
    if full_query and title == full_query:
        score += 35
    elif full_query and title.startswith(full_query):
        score += 20

    score += float(gig.get('rating') or 0) * 2.2
    score += min(float(gig.get('review_count') or 0), 300) * 0.03
    score += min(float(gig.get('total_orders') or 0), 500) * 0.02
    if gig.get('is_verified'):
        score += 2.0

    return round(score, 3)
