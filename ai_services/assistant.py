"""Foundation-grounded ShareCare Assistant knowledge base."""

import json

from django.conf import settings
from django.utils.text import slugify

from donations.models import Category
from .services import call_external_text_ai, get_active_ai_provider

FAQ_ENTRIES = [
    {
        'keywords': {'donate', 'donation', 'give', 'submit', 'list', 'upload', 'share'},
        'answer': (
            "To donate an item on YFC ShareCare:\n"
            "1. Create a free account or log in.\n"
            "2. Click 'Donate an Item' in the navigation bar.\n"
            "3. Upload a clear photo (JPG, PNG, or WEBP, max 5 MB). You can optionally click "
            "'Generate Description with AI' for editable title/description suggestions in English, Marathi, or Hindi.\n"
            "4. Review every field and submit. Your listing starts as 'Pending Approval' until Youth For Change verifies it.\n"
            "All donations are strictly free — no buying, selling, or payments."
        ),
    },
    {
        'keywords': {'request', 'need', 'ask', 'apply', 'receive', 'claim', 'find', 'want'},
        'answer': (
            "To request an item:\n"
            "1. Browse 'Explore Donations' to see currently approved items, or open 'Request an Item' directly.\n"
            "2. You can use the AI Request Assistant to turn a simple sentence into a clearer title, category, and description.\n"
            "3. Submit your request honestly. It will be marked 'Pending Review' in your dashboard.\n"
            "Please note: submitting a request does not reserve an item or guarantee delivery — Youth For Change reviews every request fairly."
        ),
    },
    {
        'keywords': {'category', 'categories', 'type', 'types', 'accept', 'allowed', 'what'},
        'answer': None,  # Built dynamically from live Category table
    },
    {
        'keywords': {'distribution', 'deliver', 'delivery', 'pickup', 'coordinate', 'process', 'work', 'works', 'how'},
        'answer': (
            "How distribution works:\n"
            "1. Donors submit clean, usable items.\n"
            "2. Youth For Change Foundation volunteers verify each donation before it goes live.\n"
            "3. Community members request what they genuinely need.\n"
            "4. Our foundation team reviews potential matches and coordinates distribution privately.\n"
            "For privacy, personal phone numbers and home addresses are never shown publicly. We cannot promise delivery dates automatically."
        ),
    },
    {
        'keywords': {'contact', 'reach', 'support', 'help', 'phone', 'email', 'office', 'solapur', 'address'},
        'answer': (
            "You can reach Youth For Change Foundation, Solapur, Maharashtra, India by visiting our Contact Us page "
            "and submitting the contact form. Messages are saved directly for our administrators to review."
        ),
    },
    {
        'keywords': {'free', 'cost', 'price', 'money', 'pay', 'payment', 'buy', 'sell', 'marketplace'},
        'answer': (
            "YFC ShareCare is NOT a buying-and-selling marketplace. Every item shared on this platform is strictly free. "
            "There are no prices, fees, commissions, or payment gateways."
        ),
    },
    {
        'keywords': {'privacy', 'safe', 'safety', 'number', 'personal', 'data', 'ai'},
        'answer': (
            "Your privacy matters:\n"
            "• Donor phone numbers, emails, and addresses are never shown on public pages.\n"
            "• AI tools only help draft titles, descriptions, or request details — they never approve donations, judge eligibility, or reserve items.\n"
            "• Only administrators can review and approve donations and requests."
        ),
    },
    {
        'keywords': {'status', 'pending', 'approve', 'approved', 'edit', 'withdraw', 'cancel', 'dashboard'},
        'answer': (
            "You can track everything from your User Dashboard:\n"
            "• Pending donations can be edited or withdrawn by you anytime before review.\n"
            "• Approved donations appear publicly on Explore Donations.\n"
            "• Pending requests can be cancelled by you anytime from your dashboard.\n"
            "• Potential matching donations for your active requests also appear in your dashboard."
        ),
    },
]

ASSISTANT_DISCLAIMER = (
    "Note: ShareCare Assistant provides general platform guidance only. "
    "It cannot confirm live item stock or promise delivery."
)


def _dynamic_categories_answer():
    cats = list(Category.objects.filter(is_active=True).values_list('name', flat=True))
    if not cats:
        return "Donation categories are currently being configured by the foundation."
    return (
        "YFC ShareCare currently accepts clean, useful items across these categories:\n• "
        + "\n• ".join(cats)
        + "\nPlease upload only safe, usable, or working items."
    )


def _fallback_chat_reply(message):
    tokens = {tok.strip('?!.,;:()[]"\'').lower() for tok in message.split()}
    best_entry = None
    best_hits = 0

    for entry in FAQ_ENTRIES:
        hits = len(tokens & entry['keywords'])
        if hits > best_hits:
            best_hits = hits
            best_entry = entry

    if best_entry and best_hits > 0:
        if best_entry['answer'] is None:
            return _dynamic_categories_answer()
        return best_entry['answer']

    return (
        "I'm ShareCare Assistant for Youth For Change Foundation, Solapur. I can help with:\n"
        "• How to donate an item\n"
        "• How to request an item\n"
        "• Accepted donation categories\n"
        "• How verification & distribution work\n"
        "• How to contact Youth For Change\n\n"
        "Try asking one of those questions or visit our Contact Us page for specific assistance."
    )


def answer_assistant_question(question):
    """Answer a user question grounded strictly in YFC ShareCare facts."""
    cleaned_q = (question or '').strip()
    if len(cleaned_q) < 2:
        return {
            'ok': False,
            'error': 'Please enter a short question so ShareCare Assistant can help.',
        }

    if len(cleaned_q) > 500:
        cleaned_q = cleaned_q[:500]

    provider = get_active_ai_provider()
    cats_text = ', '.join(Category.objects.filter(is_active=True).values_list('name', flat=True)) or (
        'Books & Education, Clothes & Footwear, Toys & Games, Electronics, Furniture, Sports Equipment, Household Items, Other'
    )

    if provider:
        system_prompt = (
            "You are ShareCare Assistant, a concise, kind help bot for YFC ShareCare "
            "(an initiative by Youth For Change Foundation, Solapur, Maharashtra, India). "
            "Tagline: \"Give What You Don't Need. Get What You Truly Need.\" "
            "All donations are strictly free; there is no buying, selling, or payment gateway. "
            f"Active donation categories: {cats_text}. "
            "Donation workflow: donor uploads item with photo -> Pending Approval -> YFC admin reviews -> Approved & public -> "
            "community members request -> YFC coordinates distribution privately. "
            "Privacy: phone numbers, emails, and addresses are never public. "
            "Strict rules: NEVER invent current item availability/stock, NEVER promise delivery, "
            "NEVER judge eligibility or approve donations/requests, NEVER invent certifications or phone numbers. "
            "Direct specific inquiries to the Contact Us page. Keep replies under 120 words, plain and friendly."
        )
        try:
            ai_text = call_external_text_ai(
                system_prompt=system_prompt,
                user_prompt=cleaned_q,
                expect_json=False,
            )
            if ai_text and isinstance(ai_text, str):
                return {
                    'ok': True,
                    'source': 'ai',
                    'reply': ai_text.strip()[:1200],
                    'disclaimer': ASSISTANT_DISCLAIMER,
                }
        except Exception:
            pass

    return {
        'ok': True,
        'source': 'fallback',
        'reply': _fallback_chat_reply(cleaned_q),
        'disclaimer': ASSISTANT_DISCLAIMER,
    }
