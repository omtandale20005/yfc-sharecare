from django import forms

from donations.models import Category
from .models import ItemRequest


class ItemRequestForm(forms.ModelForm):
    """Form for logged-in users to request a donated item or submit a general need.

    Security: requester, donation, status, and admin_notes are excluded from user input.
    """

    class Meta:
        model = ItemRequest
        fields = [
            'requested_item',
            'category',
            'reason',
            'quantity_required',
            'city',
            'additional_info',
        ]
        widgets = {
            'requested_item': forms.TextInput(attrs={'placeholder': 'e.g., School bag, Winter sweater, Study table'}),
            'reason': forms.Textarea(
                attrs={
                    'rows': 4,
                    'placeholder': 'Please share honestly why you or someone you are helping genuinely needs this item.',
                }
            ),
            'quantity_required': forms.NumberInput(attrs={'min': 1, 'max': 500}),
            'city': forms.TextInput(attrs={'placeholder': 'e.g., Solapur'}),
            'additional_info': forms.Textarea(
                attrs={
                    'rows': 3,
                    'placeholder': 'Optional: preferred size, age group, or any helpful context for our volunteers.',
                }
            ),
        }
        labels = {
            'requested_item': 'Requested Item',
            'category': 'Category',
            'reason': 'Reason for Needing the Item',
            'quantity_required': 'Quantity Required',
            'city': 'City',
            'additional_info': 'Additional Information (Optional)',
        }

    def __init__(self, *args, requester=None, linked_donation=None, **kwargs):
        self.requester = requester
        self.linked_donation = linked_donation
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.filter(is_active=True)
        self.fields['category'].empty_label = 'Select a category'
        self.fields['quantity_required'].widget.attrs['min'] = 1
        self.fields['quantity_required'].widget.attrs['max'] = 500

        if linked_donation is not None:
            self.fields['quantity_required'].widget.attrs['max'] = linked_donation.quantity
            self.fields['quantity_required'].help_text = f'Available quantity: {linked_donation.quantity}'

    def clean_requested_item(self):
        return self.cleaned_data['requested_item'].strip()

    def clean_city(self):
        return self.cleaned_data['city'].strip()

    def clean_reason(self):
        reason = self.cleaned_data['reason'].strip()
        if len(reason) < 15:
            raise forms.ValidationError('Please share a brief reason (at least 15 characters) to help us review your request.')
        return reason

    def clean(self):
        cleaned_data = super().clean()
        quantity = cleaned_data.get('quantity_required')
        requested_item = cleaned_data.get('requested_item')
        category = cleaned_data.get('category')
        city = cleaned_data.get('city')

        if self.linked_donation is not None:
            if self.requester and self.linked_donation.donor_id == self.requester.id:
                raise forms.ValidationError('You cannot request your own donated item.')
            if quantity and quantity > self.linked_donation.quantity:
                self.add_error(
                    'quantity_required',
                    f'Only {self.linked_donation.quantity} unit(s) are currently available for this donation.',
                )
            if self.requester and ItemRequest.objects.filter(
                requester=self.requester,
                donation=self.linked_donation,
                status__in=ItemRequest.ACTIVE_STATUSES,
            ).exists():
                raise forms.ValidationError(
                    'You already have an active request for this donation. Please check your dashboard for updates.'
                )
        elif self.requester and requested_item and category and city:
            duplicate_exists = ItemRequest.objects.filter(
                requester=self.requester,
                donation__isnull=True,
                requested_item__iexact=requested_item,
                category=category,
                city__iexact=city,
                status__in=ItemRequest.ACTIVE_STATUSES,
            ).exists()
            if duplicate_exists:
                raise forms.ValidationError(
                    'You already have an active request for this item in the same category and city. '
                    'Please check your dashboard before submitting again.'
                )
        return cleaned_data
