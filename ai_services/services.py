"""Provider-agnostic AI Vision & Text service module for YFC ShareCare Phase 2.

Security & reliability guarantees:
- API keys come strictly from environment variables (never hardcoded).
- No personal user data (name, email, phone, address) is sent to AI services.
- All external HTTP requests enforce strict timeouts.
- All AI responses are validated and sanitized before reaching templates/users.
- If no API key is configured or the AI service fails, graceful fallback drafts
  are returned so donating and requesting always work without paid APIs.
"""

import base64
import json
import os
import re
import urllib.error
import urllib.request

from django.conf import settings
from PIL import Image

from donations.models import Category, Donation
from .smart_search import infer_category_slug_from_text, tokenize

SUPPORTED_LANGUAGES = {
    'en': 'English',
    'mr': 'Marathi',
    'hi': 'Hindi',
}

ALLOWED_CONDITIONS = {choice[0] for choice in Donation.Condition.choices}

# Multilingual fallback templates keyed by category slug
MULTILINGUAL_TEMPLATES = {
    'books-education': {
        'en': ('Educational Books & Study Material', 'A collection of clean educational books and study materials available for free donation to support a student in need.'),
        'mr': ('शैक्षणिक पुस्तके आणि अभ्यास साहित्य', 'गरजू विद्यार्थ्यांसाठी मोफत दानासाठी उपलब्ध असलेली स्वच्छ शैक्षणिक पुस्तके आणि अभ्यास साहित्य.'),
        'hi': ('शैक्षणिक किताबें और अध्ययन सामग्री', 'जरूरतमंद छात्र की सहायता के लिए निःशुल्क दान में उपलब्ध साफ-सुथरी शैक्षणिक किताबें और अध्ययन सामग्री।'),
    },
    'clothes-footwear': {
        'en': ('Clean Wearable Clothes / Footwear', 'Gently used, clean clothing or footwear available for free donation. Please review size and condition details before confirming.'),
        'mr': ('स्वच्छ वापरण्यायोग्य कपडे / पादत्राणे', 'मोफत दानासाठी उपलब्ध असलेले स्वच्छ व वापरण्यायोग्य कपडे किंवा पादत्राणे. कृपया आकार आणि स्थितीची माहिती तपासा.'),
        'hi': ('साफ और पहनने योग्य कपड़े / जूते', 'निःशुल्क दान के लिए उपलब्ध साफ और उपयोग योग्य कपड़े या जूते। कृपया आकार और स्थिति की पुष्टि करें।'),
    },
    'toys-games': {
        'en': ('Children Toys & Games', 'Clean and safe toys or games available for free donation to bring joy to children in our community.'),
        'mr': ('मुलांसाठी खेळणी आणि खेळ', 'समुदायातील मुलांसाठी मोफत दानासाठी उपलब्ध असलेली स्वच्छ व सुरक्षित खेळणी आणि खेळ.'),
        'hi': ('बच्चों के खिलौने और खेल', 'समुदाय के बच्चों के लिए निःशुल्क दान में उपलब्ध साफ और सुरक्षित खिलौने और खेल।'),
    },
    'electronics': {
        'en': ('Useful Electronic Item', 'A useful electronic item shared freely for community reuse. Please confirm working status and included accessories before submitting.'),
        'mr': ('उपयुक्त इलेक्ट्रॉनिक वस्तू', 'समुदायाच्या वापरासाठी मोफत दिली जाणारी उपयुक्त इलेक्ट्रॉनिक वस्तू. कृपया ती चालू स्थितीत आहे का ते तपासून नोंदवा.'),
        'hi': ('उपयोगी इलेक्ट्रॉनिक वस्तु', 'समुदाय के उपयोग के लिए निःशुल्क साझा की जा रही उपयोगी इलेक्ट्रॉनिक वस्तु। कृपया कार्यशील स्थिति की पुष्टि करें।'),
    },
    'furniture': {
        'en': ('Sturdy Home / Study Furniture', 'A sturdy, reusable piece of furniture available for free donation. Please confirm approximate dimensions and condition.'),
        'mr': ('मजबूत घरगुती / अभ्यासाचे फर्निचर', 'मोफत दानासाठी उपलब्ध असलेले मजबूत व वापरण्यायोग्य फर्निचर. कृपया माप आणि स्थितीची माहिती तपासा.'),
        'hi': ('मजबूत घरेलू / अध्ययन फर्नीचर', 'निःशुल्क दान के लिए उपलब्ध मजबूत और उपयोगी फर्नीचर। कृपया आकार और स्थिति की पुष्टि करें।'),
    },
    'sports-equipment': {
        'en': ('Sports & Fitness Equipment', 'Usable sports or fitness gear available for free donation to encourage healthy community activities.'),
        'mr': ('क्रीडा आणि व्यायाम साहित्य', 'निरोगी उपक्रमांना प्रोत्साहन देण्यासाठी मोफत दानासाठी उपलब्ध असलेले वापरण्यायोग्य क्रीडा साहित्य.'),
        'hi': ('खेल और फिटनेस उपकरण', 'स्वस्थ गतिविधियों को बढ़ावा देने के लिए निःशुल्क दान में उपलब्ध उपयोगी खेल सामग्री।'),
    },
    'household-items': {
        'en': ('Useful Household Essentials', 'Clean, practical household essentials available for free community sharing.'),
        'mr': ('उपयुक्त घरगुती साहित्य', 'मोफत सामुदायिक दानासाठी उपलब्ध असलेले स्वच्छ व उपयुक्त घरगुती साहित्य.'),
        'hi': ('उपयोगी घरेलू सामग्री', 'निःशुल्क सामुदायिक दान के लिए उपलब्ध साफ और उपयोगी घरेलू सामग्री।'),
    },
    'other': {
        'en': ('Useful Community Donation Item', 'A clean and useful item offered freely through YFC ShareCare. Please review and edit these details before submitting.'),
        'mr': ('उपयुक्त सामुदायिक दान वस्तू', 'YFC ShareCare मार्फत मोफत दानासाठी दिलेली स्वच्छ व उपयुक्त वस्तू. कृपया सबमिट करण्यापूर्वी ही माहिती तपासून दुरुस्त करा.'),
        'hi': ('उपयोगी सामुदायिक दान वस्तु', 'YFC ShareCare के माध्यम से निःशुल्क दी जाने वाली साफ और उपयोगी वस्तु। कृपया सबमिट करने से पहले इस विवरण की जांच करें।'),
    },
}


def get_active_ai_provider():
    """Detect configured AI provider strictly from environment variables."""
    requested = getattr(settings, 'AI_PROVIDER', 'auto').lower().strip()
    gemini_key = getattr(settings, 'GEMINI_API_KEY', '').strip()
    openai_key = getattr(settings, 'OPENAI_API_KEY', '').strip()

    if requested == 'none':
        return None
    if requested == 'gemini' and gemini_key:
        return 'gemini'
    if requested == 'openai' and openai_key:
        return 'openai'
    if requested == 'auto':
        if gemini_key:
            return 'gemini'
        if openai_key:
            return 'openai'
    return None


def _extract_json_object(raw_text):
    """Safely parse a JSON object even if wrapped in markdown code fences."""
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    fence_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r'(\{.*\})', cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1)
    return json.loads(cleaned)


def _post_json(url, payload, headers, timeout):
    body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def call_external_text_ai(system_prompt, user_prompt, expect_json=False):
    """Invoke Gemini or OpenAI REST API for text generation with timeout."""
    provider = get_active_ai_provider()
    timeout = getattr(settings, 'AI_REQUEST_TIMEOUT', 15)

    if provider == 'gemini':
        api_key = settings.GEMINI_API_KEY
        model = getattr(settings, 'GEMINI_MODEL', 'gemini-2.5-flash')
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}'
        payload = {
            'systemInstruction': {'parts': [{'text': system_prompt}]},
            'contents': [{'role': 'user', 'parts': [{'text': user_prompt}]}],
            'generationConfig': {'temperature': 0.3},
        }
        if expect_json:
            payload['generationConfig']['responseMimeType'] = 'application/json'
        data = _post_json(url, payload, {'Content-Type': 'application/json'}, timeout)
        text = data['candidates'][0]['content']['parts'][0]['text']
        return _extract_json_object(text) if expect_json else text

    if provider == 'openai':
        api_key = settings.OPENAI_API_KEY
        model = getattr(settings, 'OPENAI_MODEL', 'gpt-4o-mini')
        url = 'https://api.openai.com/v1/chat/completions'
        payload = {
            'model': model,
            'temperature': 0.3,
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt},
            ],
        }
        if expect_json:
            payload['response_format'] = {'type': 'json_object'}
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}',
        }
        data = _post_json(url, payload, headers, timeout)
        text = data['choices'][0]['message']['content']
        return _extract_json_object(text) if expect_json else text

    return None


def _call_external_vision_ai(image_bytes, mime_type, system_prompt, user_prompt):
    """Invoke Gemini or OpenAI REST API for image recognition with timeout."""
    provider = get_active_ai_provider()
    timeout = getattr(settings, 'AI_REQUEST_TIMEOUT', 15)
    b64_image = base64.b64encode(image_bytes).decode('ascii')

    if provider == 'gemini':
        api_key = settings.GEMINI_API_KEY
        model = getattr(settings, 'GEMINI_MODEL', 'gemini-2.5-flash')
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}'
        payload = {
            'systemInstruction': {'parts': [{'text': system_prompt}]},
            'contents': [{
                'role': 'user',
                'parts': [
                    {'text': user_prompt},
                    {'inlineData': {'mimeType': mime_type, 'data': b64_image}},
                ],
            }],
            'generationConfig': {
                'temperature': 0.2,
                'responseMimeType': 'application/json',
            },
        }
        data = _post_json(url, payload, {'Content-Type': 'application/json'}, timeout)
        text = data['candidates'][0]['content']['parts'][0]['text']
        return _extract_json_object(text)

    if provider == 'openai':
        api_key = settings.OPENAI_API_KEY
        model = getattr(settings, 'OPENAI_MODEL', 'gpt-4o-mini')
        url = 'https://api.openai.com/v1/chat/completions'
        payload = {
            'model': model,
            'temperature': 0.2,
            'response_format': {'type': 'json_object'},
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {
                    'role': 'user',
                    'content': [
                        {'type': 'text', 'text': user_prompt},
                        {
                            'type': 'image_url',
                            'image_url': {'url': f'data:{mime_type};base64,{b64_image}'},
                        },
                    ],
                },
            ],
        }
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}',
        }
        data = _post_json(url, payload, headers, timeout)
        text = data['choices'][0]['message']['content']
        return _extract_json_object(text)

    return None


def _sanitize_keywords(raw_keywords):
    if isinstance(raw_keywords, list):
        items = [str(k).strip().lower() for k in raw_keywords if str(k).strip()]
    elif isinstance(raw_keywords, str):
        items = [k.strip().lower() for k in raw_keywords.split(',') if k.strip()]
    else:
        items = []
    deduped = []
    seen = set()
    for item in items:
        clean = re.sub(r'[^a-z0-9\s\-]', '', item)[:32].strip()
        if clean and clean not in seen:
            seen.add(clean)
            deduped.append(clean)
    return ', '.join(deduped[:10])


def _get_category_map():
    return {cat.slug: cat for cat in Category.objects.filter(is_active=True)}


def _validate_image_analysis_payload(raw, categories_by_slug, language):
    """Strictly validate external AI vision JSON before sending to client."""
    if not isinstance(raw, dict):
        return None

    slug = str(raw.get('category_slug', 'other')).strip().lower()
    if slug not in categories_by_slug:
        # Try matching by category name
        raw_cat_name = str(raw.get('category_name', '')).strip().lower()
        matched_slug = next(
            (s for s, c in categories_by_slug.items() if c.name.lower() == raw_cat_name),
            'other' if 'other' in categories_by_slug else next(iter(categories_by_slug), ''),
        )
        slug = matched_slug

    condition = str(raw.get('suggested_condition', 'good')).strip().lower()
    if condition not in ALLOWED_CONDITIONS:
        condition = 'good'

    try:
        qty = int(raw.get('approximate_quantity', 1))
        qty = max(1, min(100, qty))
    except (TypeError, ValueError):
        qty = 1

    title = str(raw.get('title', '')).strip()[:160]
    description = str(raw.get('description', '')).strip()[:1800]
    item_label = str(raw.get('identified_item', title or 'Community item')).strip()[:120]
    condition_note = str(raw.get('condition_note', 'Visible condition estimate only — donor confirmation required.')).strip()[:240]
    keywords = _sanitize_keywords(raw.get('keywords', []))
    is_relevant = bool(raw.get('is_relevant', True))
    relevance_note = str(raw.get('relevance_note', '')).strip()[:240]

    if not title or not description:
        return None

    cat_obj = categories_by_slug.get(slug)
    return {
        'ok': True,
        'source': 'ai',
        'language': language,
        'identified_item': item_label,
        'title': title,
        'category_slug': cat_obj.slug if cat_obj else 'other',
        'category_id': cat_obj.id if cat_obj else '',
        'category_name': cat_obj.name if cat_obj else 'Other',
        'description': description,
        'suggested_condition': condition,
        'condition_display': dict(Donation.Condition.choices).get(condition, 'Good'),
        'condition_note': f'{condition_note} (Requires donor confirmation.)',
        'approximate_quantity': qty,
        'keywords': keywords,
        'is_relevant': is_relevant,
        'relevance_note': relevance_note or (
            'Photo appears suitable for a donation listing.' if is_relevant
            else 'This image may not clearly show a donatable item. Please verify before submitting.'
        ),
    }


def _fallback_image_analysis(uploaded_file, hint_text='', language='en', reason=''):
    """Honest offline/fallback draft generator when no AI API key is configured or API fails."""
    categories_by_slug = _get_category_map()
    base_name = os.path.splitext(os.path.basename(getattr(uploaded_file, 'name', '') or ''))[0]
    cleaned_filename = re.sub(r'[_\-]+', ' ', base_name)
    combined_hint = f'{hint_text} {cleaned_filename}'.strip()

    slug = infer_category_slug_from_text(combined_hint)
    if slug not in categories_by_slug:
        slug = 'other' if 'other' in categories_by_slug else next(iter(categories_by_slug), '')
    cat_obj = categories_by_slug.get(slug)

    template_group = MULTILINGUAL_TEMPLATES.get(slug, MULTILINGUAL_TEMPLATES['other'])
    title, description = template_group.get(language, template_group['en'])

    # Extract simple visual check metadata with Pillow (never claims AI certainty!)
    width, height = 0, 0
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            width, height = img.size
        uploaded_file.seek(0)
    except Exception:
        pass

    hint_tokens = tokenize(combined_hint)
    keywords = _sanitize_keywords(hint_tokens + [slug.replace('-', ' '), 'donation', 'free'])

    if hint_text.strip():
        identified = hint_text.strip()[:90]
    elif cleaned_filename.strip() and not re.match(r'^(img|photo|image|pic|dsc|whatsapp|screenshot)', cleaned_filename.lower()):
        identified = cleaned_filename.title()[:90]
    else:
        identified = cat_obj.name if cat_obj else 'Uploaded item'

    notice = reason or (
        'AI vision API key is not configured on this server, so we prepared an editable starter draft '
        'based on your photo and text hints. Please review and customize all details before submitting.'
    )

    return {
        'ok': True,
        'source': 'fallback',
        'fallback_notice': notice,
        'language': language,
        'identified_item': identified,
        'title': title,
        'category_slug': cat_obj.slug if cat_obj else 'other',
        'category_id': cat_obj.id if cat_obj else '',
        'category_name': cat_obj.name if cat_obj else 'Other',
        'description': description,
        'suggested_condition': 'good',
        'condition_display': 'Good',
        'condition_note': 'Suggested default only — please inspect your item (donor confirmation required).',
        'approximate_quantity': 1,
        'keywords': keywords,
        'is_relevant': True,
        'relevance_note': (
            f'Valid image verified ({width}x{height} px). Please confirm the photo clearly shows the item you are donating.'
            if width and height
            else 'Valid image uploaded. Please confirm it clearly shows the item you are donating.'
        ),
    }


def analyze_donation_image(uploaded_file, hint_text='', language='en'):
    """Analyze a validated donation photo and return structured editable suggestions."""
    if language not in SUPPORTED_LANGUAGES:
        language = 'en'
    lang_name = SUPPORTED_LANGUAGES[language]

    categories_by_slug = _get_category_map()
    provider = get_active_ai_provider()

    if provider:
        try:
            uploaded_file.seek(0)
            image_bytes = uploaded_file.read()
            uploaded_file.seek(0)
            ext = os.path.splitext(uploaded_file.name)[1].lower()
            mime_map = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
            mime_type = mime_map.get(ext, 'image/jpeg')

            cat_options = ', '.join(f'{c.slug} ({c.name})' for c in categories_by_slug.values())
            system_prompt = (
                "You assist donors on YFC ShareCare (a free community donation platform in Solapur, India). "
                "Analyze the uploaded item photo honestly without inventing facts. Do NOT identify people or faces. "
                f"Write the title and description in simple, clear {lang_name}. "
                f"Choose category_slug ONLY from: {cat_options}. "
                "Choose suggested_condition ONLY from: new, like_new, good, usable. "
                "Return ONLY a JSON object with keys: "
                "identified_item (string), title (string), category_slug (string), "
                "description (string, 1-2 friendly sentences), suggested_condition (string), "
                "condition_note (string, cautious wording based only on visible cues), "
                "approximate_quantity (integer >= 1), keywords (array of 4-8 lowercase English search keywords), "
                "is_relevant (boolean, false if photo is unrelated/inappropriate/blank), "
                "relevance_note (string)."
            )
            user_prompt = (
                f'Donor optional hint (may be empty): "{hint_text[:200]}". '
                f'Respond in {lang_name} for title and description.'
            )
            raw = _call_external_vision_ai(image_bytes, mime_type, system_prompt, user_prompt)
            validated = _validate_image_analysis_payload(raw, categories_by_slug, language)
            if validated:
                return validated
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, json.JSONDecodeError):
            return _fallback_image_analysis(
                uploaded_file,
                hint_text=hint_text,
                language=language,
                reason=(
                    'The AI vision service is temporarily unavailable. '
                    'We generated an editable starter draft instead — please review and update all fields manually.'
                ),
            )

    return _fallback_image_analysis(uploaded_file, hint_text=hint_text, language=language)


def assist_item_request(natural_text):
    """Turn a natural-language item need into a structured title, category, and description.

    Never evaluates eligibility or judges a person's financial situation.
    """
    cleaned = (natural_text or '').strip()
    if len(cleaned) < 8:
        return {
            'ok': False,
            'error': 'Please describe the item you need in at least a short sentence.',
        }
    cleaned = cleaned[:600]

    categories_by_slug = _get_category_map()
    provider = get_active_ai_provider()

    if provider:
        try:
            cat_options = ', '.join(f'{c.slug} ({c.name})' for c in categories_by_slug.values())
            system_prompt = (
                "You are a respectful helper on YFC ShareCare (free community donation platform). "
                "Turn a user's natural-language request into a clearer, dignified request draft. "
                "STRICT RULE: NEVER judge, score, or comment on eligibility or financial condition. "
                f"Choose category_slug ONLY from: {cat_options}. "
                "Return ONLY JSON with keys: "
                "requested_item (concise 3-8 word title), category_slug (string), "
                "reason (respectful 1-2 sentence structured description of the need), "
                "quantity_required (integer >= 1)."
            )
            raw = call_external_text_ai(system_prompt, cleaned, expect_json=True)
            if isinstance(raw, dict):
                slug = str(raw.get('category_slug', 'other')).strip().lower()
                if slug not in categories_by_slug:
                    slug = infer_category_slug_from_text(cleaned)
                cat_obj = categories_by_slug.get(slug)
                title = str(raw.get('requested_item', '')).strip()[:160]
                reason = str(raw.get('reason', '')).strip()[:1200]
                try:
                    qty = max(1, min(100, int(raw.get('quantity_required', 1))))
                except (TypeError, ValueError):
                    qty = 1
                if title and reason:
                    return {
                        'ok': True,
                        'source': 'ai',
                        'requested_item': title,
                        'category_slug': cat_obj.slug if cat_obj else 'other',
                        'category_id': cat_obj.id if cat_obj else '',
                        'category_name': cat_obj.name if cat_obj else 'Other',
                        'reason': reason,
                        'quantity_required': qty,
                        'note': 'Please review and edit these suggestions before submitting. AI never determines eligibility.',
                    }
        except Exception:
            pass

    # Graceful local fallback
    slug = infer_category_slug_from_text(cleaned)
    if slug not in categories_by_slug:
        slug = 'other' if 'other' in categories_by_slug else next(iter(categories_by_slug), '')
    cat_obj = categories_by_slug.get(slug)

    # Extract simple quantity even with optional adjectives (e.g., "2 second-hand textbooks")
    qty_match = re.search(
        r'\b([1-9][0-9]?)\s+(?:[a-z\-]+\s+){0,2}(?:sets?|pairs?|pieces?|books?|textbooks?|notebooks?|chairs?|tables?|clothes?|items?|uniforms?|bags?|sweaters?|jackets?|shoes?)\b',
        cleaned.lower(),
    )
    qty = int(qty_match.group(1)) if qty_match else 1

    # Craft clean title from core words
    tokens = tokenize(cleaned)
    if tokens:
        title = ' '.join(tok.title() for tok in tokens[:5])
    else:
        title = cat_obj.name if cat_obj else 'Community Item Request'

    # Keep user's exact voice cleanly punctuated
    structured_reason = cleaned[0].upper() + cleaned[1:]
    if not structured_reason.endswith(('.', '!', '?')):
        structured_reason += '.'

    return {
        'ok': True,
        'source': 'fallback',
        'requested_item': title[:160],
        'category_slug': cat_obj.slug if cat_obj else 'other',
        'category_id': cat_obj.id if cat_obj else '',
        'category_name': cat_obj.name if cat_obj else 'Other',
        'reason': structured_reason,
        'quantity_required': qty,
        'note': (
            'Prepared an editable starter draft without an external AI key. '
            'Please review and adjust before submitting. AI never determines eligibility.'
        ),
    }
