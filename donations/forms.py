from django import forms

from .models import Category, Donation


class DonationForm(forms.ModelForm):
    """Form for donors to submit or edit their own pending donation.

    Security: donor, status, admin_notes, approved_at, and completed_at
    are intentionally excluded so users can never approve their own items.
    """

    class Meta:
        model = Donation
        fields = [
            'title',
            'image',
            'category',
            'description',
            'condition',
            'quantity',
            'city',
            'keywords',
            'additional_info',
            'ai_assisted',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g., Class 10 NCERT Textbook Set'}),
            'description': forms.Textarea(
                attrs={
                    'rows': 4,
                    'placeholder': 'Describe the item clearly — size, age, brand (if relevant), and why it is still useful.',
                }
            ),
            'condition': forms.Select(),
            'quantity': forms.NumberInput(attrs={'min': 1, 'max': 1000}),
            'city': forms.TextInput(attrs={'placeholder': 'e.g., Solapur'}),
            'keywords': forms.TextInput(
                attrs={'placeholder': 'e.g., school books, ncert, science, study material'}
            ),
            'additional_info': forms.Textarea(
                attrs={
                    'rows': 3,
                    'placeholder': 'Optional: preferred pickup hours, accessories included, etc. (Do not include phone number or home address.)',
                }
            ),
            'image': forms.ClearableFileInput(attrs={'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp'}),
            'ai_assisted': forms.HiddenInput(),
        }
        labels = {
            'title': 'Item Title',
            'image': 'Upload Item Image',
            'category': 'Category',
            'description': 'Description',
            'condition': 'Item Condition',
            'quantity': 'Quantity',
            'city': 'City',
            'keywords': 'Search Keywords (Optional)',
            'additional_info': 'Additional Information (Optional)',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.filter(is_active=True)
        self.fields['category'].empty_label = 'Select a category'
        self.fields['quantity'].widget.attrs['min'] = 1
        self.fields['quantity'].widget.attrs['max'] = 1000

    def clean_title(self):
        return self.cleaned_data['title'].strip()

    def clean_city(self):
        return self.cleaned_data['city'].strip()

    def clean_description(self):
        desc = self.cleaned_data['description'].strip()
        if len(desc) < 15:
            raise forms.ValidationError('Please provide a brief description (at least 15 characters) so recipients know what to expect.')
        return desc
