"""Smart keyword and synonym expansion for Explore Donations & Matching."""

import re

STOP_WORDS = {
    'a', 'an', 'the', 'and', 'or', 'for', 'to', 'of', 'in', 'on', 'with',
    'by', 'is', 'are', 'am', 'i', 'we', 'my', 'our', 'need', 'needs',
    'want', 'looking', 'item', 'items', 'please', 'help', 'very', 'some',
    'that', 'this', 'from', 'used', 'second', 'hand', 'secondhand',
    'old', 'spare', 'unused', 'free', 'available', 'give', 'get',
    'good', 'usable', 'new', 'like', 'donation', 'donate', 'request',
    'have', 'has', 'me', 'us', 'any', 'student', 'family', 'home',
}

# Domain synonym clusters (English + common transliterated Marathi/Hindi terms)
SYNONYM_GROUPS = [
    {
        'book', 'books', 'textbook', 'textbooks', 'notebook', 'notebooks',
        'study', 'material', 'school', 'education', 'educational', 'guide',
        'stationery', 'pen', 'pencil', 'bag', 'schoolbag', 'backpack', 'notes',
        'syllabus', 'ncert', 'exam', 'college', 'library', 'dictionary',
        'reading', 'novel', 'workbook', 'pustak', 'kitab', 'vahi',
    },
    {
        'clothes', 'clothing', 'cloth', 'dress', 'shirt', 'tshirt', 'pant',
        'pants', 'jeans', 'trouser', 'saree', 'kurta', 'uniform', 'jacket',
        'sweater', 'hoodie', 'coat', 'winter', 'wear', 'shoes', 'shoe',
        'footwear', 'sandals', 'slippers', 'chappal', 'boots', 'apparel', 'kapde',
    },
    {
        'toy', 'toys', 'game', 'games', 'puzzle', 'puzzles', 'doll', 'car',
        'board', 'lego', 'blocks', 'plush', 'play', 'children', 'kids', 'baby',
        'khelne', 'khilona',
    },
    {
        'electronics', 'electronic', 'laptop', 'computer', 'desktop', 'tablet',
        'phone', 'mobile', 'smartphone', 'charger', 'cable', 'lamp', 'calculator',
        'fan', 'appliance', 'radio', 'speaker', 'headphones', 'monitor', 'keyboard',
    },
    {
        'furniture', 'chair', 'chairs', 'table', 'tables', 'desk', 'study',
        'shelf', 'bookshelf', 'bed', 'cot', 'mattress', 'almirah', 'cupboard',
        'wardrobe', 'sofa', 'stool', 'bench', 'rack', 'wooden',
    },
    {
        'sports', 'sport', 'cricket', 'bat', 'ball', 'football', 'badminton',
        'racket', 'cycle', 'bicycle', 'bike', 'skipping', 'rope', 'chess',
        'carrom', 'fitness', 'yoga', 'mat', 'jersey', 'equipment', 'gear',
    },
    {
        'household', 'utensil', 'utensils', 'kitchen', 'vessel', 'plate', 'bowl',
        'glass', 'bottle', 'lunchbox', 'tiffin', 'pressure', 'cooker', 'stove',
        'curtain', 'curtains', 'bedsheet', 'bedsheets', 'blanket', 'towel',
        'bucket', 'storage', 'container', 'box', 'clock', 'mirror', 'iron',
    },
]

# Category slug -> indicative keywords for classification / fallback hints
CATEGORY_KEYWORDS = {
    'books-education': [
        'book', 'textbook', 'notebook', 'study', 'school', 'ncert', 'guide',
        'stationery', 'pen', 'pencil', 'bag', 'backpack', 'calculator', 'notes',
        'college', 'exam', 'dictionary', 'reading', 'pustak', 'kitab', 'vahi',
    ],
    'clothes-footwear': [
        'shirt', 'tshirt', 'pant', 'jeans', 'dress', 'saree', 'kurta', 'uniform',
        'jacket', 'sweater', 'coat', 'winter', 'clothes', 'clothing', 'shoe',
        'shoes', 'footwear', 'sandal', 'slipper', 'chappal', 'kapde',
    ],
    'toys-games': [
        'toy', 'toys', 'game', 'games', 'puzzle', 'doll', 'board', 'blocks',
        'teddy', 'play', 'kids', 'khelne', 'khilona',
    ],
    'electronics': [
        'laptop', 'phone', 'mobile', 'tablet', 'computer', 'lamp', 'charger',
        'fan', 'radio', 'speaker', 'headphone', 'keyboard', 'monitor', 'electronics',
    ],
    'furniture': [
        'chair', 'table', 'desk', 'shelf', 'bookshelf', 'bed', 'cot', 'mattress',
        'sofa', 'cupboard', 'almirah', 'stool', 'bench', 'wardrobe', 'furniture',
    ],
    'sports-equipment': [
        'cricket', 'bat', 'ball', 'football', 'badminton', 'racket', 'bicycle',
        'cycle', 'chess', 'carrom', 'yoga', 'sports', 'fitness', 'helmet',
    ],
    'household-items': [
        'utensil', 'kitchen', 'vessel', 'plate', 'tiffin', 'lunchbox', 'bottle',
        'bedsheet', 'blanket', 'curtain', 'towel', 'cooker', 'iron', 'bucket',
        'storage', 'container', 'household', 'clock', 'mirror',
    ],
}


def tokenize(text):
    """Extract normalized alphanumeric tokens minus stopwords."""
    if not text:
        return []
    raw_tokens = re.findall(r'[a-zA-Z0-9]+', text.lower())
    result = []
    seen = set()
    for tok in raw_tokens:
        if len(tok) < 2 or tok in STOP_WORDS:
            continue
        if tok not in seen:
            seen.add(tok)
            result.append(tok)
        # Light singular normalization (books -> book)
        if tok.endswith('es') and len(tok) > 4:
            stem = tok[:-2]
            if stem not in seen and stem not in STOP_WORDS:
                seen.add(stem)
                result.append(stem)
        elif tok.endswith('s') and len(tok) > 3:
            stem = tok[:-1]
            if stem not in seen and stem not in STOP_WORDS:
                seen.add(stem)
                result.append(stem)
    return result


def expand_query_terms(query):
    """Return (core_tokens, expanded_synonyms) for intelligent keyword search."""
    core_tokens = tokenize(query)
    if not core_tokens:
        return [], []

    expanded = []
    core_set = set(core_tokens)
    seen = set(core_set)

    for tok in core_tokens:
        for group in SYNONYM_GROUPS:
            if tok in group:
                for syn in sorted(group):
                    if syn not in seen:
                        seen.add(syn)
                        expanded.append(syn)

    # Cap expansion so queries stay fast and relevant
    return core_tokens, expanded[:18]


def infer_category_slug_from_text(text):
    """Guess the closest seeded category slug from text keywords."""
    tokens = set(tokenize(text))
    if not tokens:
        return 'other'

    best_slug = 'other'
    best_score = 0
    for slug, kw_list in CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in kw_list if kw in tokens)
        if score > best_score:
            best_score = score
            best_slug = slug
    return best_slug
