from django import forms
from django.contrib.auth.forms import UserCreationForm, PasswordResetForm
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

    def clean_username(self):
        username = self.cleaned_data.get("username")
        if username:
            qs = self._meta.model.objects.filter(username__iexact=username)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(
                    self.instance.unique_error_message(self._meta.model, ["username"])
                )
        return username

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(
                "An account with this email already exists. Please use a different email."
            )
        return email


class CampusPasswordResetForm(PasswordResetForm):
    """
    Custom password reset form:
    - Shows an error if no matching user exists (instead of failing silently).
    - Allows Google OAuth users (who have unusable passwords) to set/reset a password too.
    """
    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip()
        users = User.objects.filter(email__iexact=email)
        if not users.exists():
            raise forms.ValidationError("No account found with this email address.")
        if not users.filter(is_active=True).exists():
            raise forms.ValidationError("This account is not active yet (pending Admin approval or disapproved).")
        return email

    def get_users(self, email):
        return User.objects.filter(email__iexact=email, is_active=True)


class ItemReportForm(forms.ModelForm):
    """
    Fast, mobile-friendly item reporting form (completable under 60 seconds).
    Includes optional hidden verification detail fields when reporting a FOUND item.
    """
    # Hidden detail fields (mandatory when item_type == 'FOUND')
    secret_detail = forms.CharField(
        required=False,
        label="Private Identifying Detail (NEVER shown publicly)",
        help_text="e.g. Serial number, specific scratches, engraving, interior content",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Serial ends with 9021, blue star sticker on back'})
    )
    verification_question = forms.CharField(
        required=False,
        label="Verification Question for Claimant",
        help_text="Question the claimant must answer to prove ownership",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. What sticker is on the bottom-right corner?'})
    )
    expected_answer = forms.CharField(
        required=False,
        label="Expected Answer (Kept secret for verification)",
        help_text="Expected answer used to verify the claimant",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Blue star sticker'})
    )

    reporter_contact = forms.EmailField(
        label="Contact Email",
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Enter your Email (e.g. name@lpu.in)'}),
    )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('item_type') == 'FOUND':
            for field_name, msg in (
                ('secret_detail', 'Private Identifying Detail is required for Found items.'),
                ('verification_question', 'Verification Question is required for Found items.'),
                ('expected_answer', 'Expected Answer is required for Found items.'),
            ):
                if not (cleaned_data.get(field_name) or '').strip():
                    self.add_error(field_name, msg)
        return cleaned_data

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
        }


class ClaimForm(forms.ModelForm):
    """Claimant submits email contact along with answer to the verification challenge"""
    claimant_contact = forms.EmailField(
        label="Contact Email",
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Enter your Email (e.g. name@lpu.in)'}),
    )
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
    reporter_contact = forms.EmailField(
        label="Contact Email",
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Enter your Email (e.g. name@lpu.in)'}),
    )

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
            'reporter_contact': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Contact Email'}),
        }
