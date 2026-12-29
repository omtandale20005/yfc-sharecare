from django.core.management.base import BaseCommand
from django.utils.text import slugify

from donations.models import Category

DEFAULT_CATEGORIES = [
    {
        'name': 'Books & Education',
        'icon_key': 'book',
        'description': 'Textbooks, notebooks, study guides, stationery, and learning materials.',
        'display_order': 1,
    },
    {
        'name': 'Clothes & Footwear',
        'icon_key': 'shirt',
        'description': 'Clean, wearable clothing, uniforms, winter wear, and footwear for all ages.',
        'display_order': 2,
    },
    {
        'name': 'Toys & Games',
        'icon_key': 'toy',
        'description': 'Board games, puzzles, soft toys, and safe play items for children.',
        'display_order': 3,
    },
    {
        'name': 'Electronics',
        'icon_key': 'cpu',
        'description': 'Working phones, study lamps, calculators, chargers, and small appliances.',
        'display_order': 4,
    },
    {
        'name': 'Furniture',
        'icon_key': 'sofa',
        'description': 'Study tables, chairs, shelves, cots, and sturdy home furniture.',
        'display_order': 5,
    },
    {
        'name': 'Sports Equipment',
        'icon_key': 'trophy',
        'description': 'Cricket kits, footballs, badminton rackets, bicycles, and fitness gear.',
        'display_order': 6,
    },
    {
        'name': 'Household Items',
        'icon_key': 'home',
        'description': 'Utensils, bags, curtains, bedsheets, storage containers, and daily essentials.',
        'display_order': 7,
    },
    {
        'name': 'Other',
        'icon_key': 'box',
        'description': 'Other clean, useful items that can support a neighbor or family in need.',
        'display_order': 8,
    },
]


class Command(BaseCommand):
    help = 'Seed the default YFC ShareCare donation categories (idempotent).'

    def handle(self, *args, **options):
        created_count = 0
        for item in DEFAULT_CATEGORIES:
            slug = slugify(item['name'])
            _, created = Category.objects.update_or_create(
                slug=slug,
                defaults={
                    'name': item['name'],
                    'icon_key': item['icon_key'],
                    'description': item['description'],
                    'display_order': item['display_order'],
                    'is_active': True,
                },
            )
            if created:
                created_count += 1
        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded categories successfully ({created_count} newly created, {len(DEFAULT_CATEGORIES)} total active).'
            )
        )
