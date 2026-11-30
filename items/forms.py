from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Item, ItemCategory, Location, Claim, Handover, DisposalRecord


class StudentRegisterForm(UserCreationForm):
    """Registration form with email field so Forgot Password & notifications work."""
    email = forms.EmailField(
        required=True,
        label="Campus / Personal Email",
        help_text="Used for password reset and claim email notifications.",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists. Please use a different email."
            )
        return email


class ItemReportForm(forms.ModelForm):
    """
    Fast, mobile-friendly item reporting form (completable under 60 seconds).
    Includes optional hidden verification detail fields when reporting a FOUND item.
    """
    # Hidden detail fields (used only when item_type == 'FOUND')
    secret_detail = forms.CharField(
        required=False,
        label="Private Identifying Detail (NEVER shown publicly)",
        help_text="e.g. Serial number, specific scratches, engraving, interior content",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Serial ends with 9021, blue star sticker on back'})
    )
    verification_question = forms.CharField(
        required=False,
        label="Verification Question for Claimant",
        help_text="Question the claimant must answer to prove ownership",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. What sticker is on the bottom-right corner?'})
    )
    expected_answer = forms.CharField(
        required=False,
        label="Expected Answer (Kept secret for verification)",
        help_text="Expected answer used to verify the claimant",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Blue star sticker'})
    )

    class Meta:
        model = Item
        fields = [
            'item_type',
            'title',
            'category',
            'location',
            'event_date',
            'description',
            'photo',
            'reporter_name',
            'reporter_contact',
        ]
        widgets = {
            'item_type': forms.Select(attrs={'class': 'form-select', 'id': 'id_item_type'}),
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Silver Dell XPS Laptop'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'location': forms.Select(attrs={'class': 'form-select'}),
            'event_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Public general description (Do NOT write private identifying marks here!)'
            }),
            'photo': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'reporter_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your Full Name'}),
            'reporter_contact': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone or Campus Email'}),
        }


class ClaimForm(forms.ModelForm):
    """Claimant submits contact info along with answer to the verification challenge"""
    challenge_response = forms.CharField(
        label="Your Answer to the Ownership Challenge",
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Provide exact details answering the challenge question to prove this is yours...'
        })
    )

    class Meta:
        model = Claim
        fields = ['claimant_name', 'claimant_contact']
        widgets = {
            'claimant_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your Name'}),
            'claimant_contact': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your Phone / Campus ID'}),
        }


class HandoverForm(forms.ModelForm):
    """Security officer executes supervised handover after verification"""
    class Meta:
        model = Handover
        fields = ['otp_or_signature', 'proof_photo', 'remarks']
        widgets = {
            'otp_or_signature': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter OTP received by claimant or Signature Code'}),
            'proof_photo': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Notes on handover (ID checked, verified, etc.)'}),
        }


class DisposalForm(forms.ModelForm):
    """Admin/Security record disposal of aged unclaimed items"""
    class Meta:
        model = DisposalRecord
        fields = ['method', 'reason']
        widgets = {
            'method': forms.Select(attrs={'class': 'form-select'}),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Unclaimed retention period expired...'}),
        }


# --- Admin CRUD Forms ---

class CategoryForm(forms.ModelForm):
    """Admin form for creating / editing item categories"""
    class Meta:
        model = ItemCategory
        fields = ['name', 'description', 'retention_days']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Laptops & Electronics'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Short description'}),
            'retention_days': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
        }


class LocationForm(forms.ModelForm):
    """Admin form for creating / editing campus locations"""
    class Meta:
        model = Location
        fields = ['name', 'campus_zone']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Central Library 2nd Floor'}),
            'campus_zone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Academic Block, Hostel Zone'}),
        }


class AdminItemEditForm(forms.ModelForm):
    """Admin form for editing any item (status, details, photo)"""
    class Meta:
        model = Item
        fields = [
            'item_type', 'title', 'category', 'location',
            'event_date', 'description', 'photo', 'status',
            'reporter_name', 'reporter_contact',
        ]
        widgets = {
            'item_type': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'location': forms.Select(attrs={'class': 'form-select'}),
            'event_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'photo': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'reporter_name': forms.TextInput(attrs={'class': 'form-control'}),
            'reporter_contact': forms.TextInput(attrs={'class': 'form-control'}),
        }
