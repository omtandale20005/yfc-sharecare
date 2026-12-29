from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import UserProfile, phone_validator

User = get_user_model()


class RegistrationForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        label='Full Name',
        widget=forms.TextInput(attrs={'placeholder': 'e.g., Aarav Deshmukh', 'autocomplete': 'name'}),
    )
    email = forms.EmailField(
        max_length=254,
        label='Email Address',
        widget=forms.EmailInput(attrs={'placeholder': 'you@example.com', 'autocomplete': 'email'}),
    )
    phone_number = forms.CharField(
        max_length=20,
        label='Phone Number',
        validators=[phone_validator],
        widget=forms.TextInput(attrs={'placeholder': 'e.g., +91 98765 43210', 'autocomplete': 'tel'}),
        help_text='Kept private. Used only by Youth For Change Foundation for coordination.',
    )
    city = forms.CharField(
        max_length=100,
        initial='Solapur',
        label='City',
        widget=forms.TextInput(attrs={'placeholder': 'e.g., Solapur', 'autocomplete': 'address-level2'}),
    )
    address = forms.CharField(
        required=False,
        label='Address (Optional)',
        widget=forms.Textarea(
            attrs={'rows': 2, 'placeholder': 'Area, landmark, or street address (never shown publicly)'}
        ),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Create a strong password', 'autocomplete': 'new-password'}),
        help_text='Minimum 8 characters. Avoid common words or numbers only.',
    )
    confirm_password = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Re-enter your password', 'autocomplete': 'new-password'}),
    )

    def clean_full_name(self):
        name = self.cleaned_data['full_name'].strip()
        if len(name) < 2:
            raise ValidationError('Please enter your full name.')
        return name

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            raise ValidationError('An account with this email address already exists. Please log in instead.')
        return email

    def clean_city(self):
        return self.cleaned_data['city'].strip()

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')
        elif password:
            temp_user = User(
                username=cleaned_data.get('email', ''),
                email=cleaned_data.get('email', ''),
                first_name=cleaned_data.get('full_name', ''),
            )
            try:
                validate_password(password, user=temp_user)
            except ValidationError as exc:
                self.add_error('password', exc)
        return cleaned_data


class LoginForm(forms.Form):
    email = forms.CharField(
        max_length=254,
        label='Email Address or Username',
        widget=forms.TextInput(attrs={'placeholder': 'you@example.com', 'autocomplete': 'email'}),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Enter your password', 'autocomplete': 'current-password'}),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = cleaned_data.get('email', '').strip()
        password = cleaned_data.get('password')

        if identifier and password:
            user = authenticate(self.request, username=identifier, password=password)
            if user is None:
                raise ValidationError('Invalid email/username or password. Please try again.')
            if not user.is_active:
                raise ValidationError('This account is inactive. Please contact Youth For Change Foundation.')
            self.user_cache = user
        return cleaned_data

    def get_user(self):
        return self.user_cache


class ProfileUpdateForm(forms.ModelForm):
    email = forms.EmailField(
        label='Email Address',
        disabled=True,
        required=False,
        help_text='Email address is linked to your login and cannot be changed here.',
    )

    class Meta:
        model = UserProfile
        fields = ['full_name', 'phone_number', 'city', 'address']
        widgets = {
            'full_name': forms.TextInput(attrs={'placeholder': 'Full name'}),
            'phone_number': forms.TextInput(attrs={'placeholder': '+91 98765 43210'}),
            'city': forms.TextInput(attrs={'placeholder': 'City'}),
            'address': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Optional address (kept private)'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.user_id:
            self.fields['email'].initial = self.instance.user.email

    def clean_full_name(self):
        name = self.cleaned_data['full_name'].strip()
        if len(name) < 2:
            raise ValidationError('Please enter your full name.')
        return name

    def clean_city(self):
        return self.cleaned_data['city'].strip()
