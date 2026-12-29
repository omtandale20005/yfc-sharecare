from django import forms

from .models import VolunteerProfile, VolunteerTask


class VolunteerRegistrationForm(forms.ModelForm):
    class Meta:
        model = VolunteerProfile
        fields = ['full_name', 'phone_number', 'city', 'role', 'availability_notes', 'skills_notes']
        widgets = {
            'full_name': forms.TextInput(attrs={'placeholder': 'Your full name'}),
            'phone_number': forms.TextInput(attrs={'placeholder': 'Contact number (kept private)'}),
            'city': forms.TextInput(attrs={'placeholder': 'e.g., Solapur'}),
            'availability_notes': forms.Textarea(
                attrs={'rows': 3, 'placeholder': 'e.g., Weekends 10 AM – 4 PM'}
            ),
            'skills_notes': forms.Textarea(
                attrs={'rows': 2, 'placeholder': 'Optional: two-wheeler available, languages spoken, etc.'}
            ),
        }
        labels = {
            'full_name': 'Full Name',
            'phone_number': 'Phone Number',
            'city': 'City',
            'role': 'Preferred Volunteer Role',
            'availability_notes': 'Availability',
            'skills_notes': 'Skills / Support Notes (Optional)',
        }


class VolunteerTaskUpdateForm(forms.ModelForm):
    class Meta:
        model = VolunteerTask
        fields = ['status', 'completion_notes']
        widgets = {
            'completion_notes': forms.Textarea(
                attrs={'rows': 2, 'placeholder': 'Share a brief handover or completion note.'}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Volunteers can mark Assigned -> In Progress -> Completed (not Cancelled)
        self.fields['status'].choices = [
            (VolunteerTask.Status.ASSIGNED, 'Assigned'),
            (VolunteerTask.Status.IN_PROGRESS, 'In Progress'),
            (VolunteerTask.Status.COMPLETED, 'Completed'),
        ]
