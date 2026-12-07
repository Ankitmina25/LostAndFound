from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from .utils import strip_exif_and_resize


class ItemCategory(models.Model):
    """Category of lost/found item (e.g. Electronics, Bags, Wallets, IDs)"""
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    retention_days = models.PositiveIntegerField(
        default=30,
        help_text="Days after which an unclaimed found item moves to disposal queue"
    )

    class Meta:
        verbose_name_plural = "Item Categories"
        ordering = ['name']

    def __str__(self):
        return self.name


class Location(models.Model):
    """Campus location where item was lost or found"""
    name = models.CharField(max_length=120, help_text="e.g. Central Library 2nd Floor")
    campus_zone = models.CharField(
        max_length=100,
        help_text="e.g. Academic Block, Sports Complex, Cafeteria, Hostel Area"
    )

    class Meta:
        ordering = ['campus_zone', 'name']

    def __str__(self):
        return f"{self.campus_zone} - {self.name}"


class Item(models.Model):
    """
    Publicly safe representation of a Lost or Found item.
    NOTE: Private identifying details are deliberately NEVER stored in this model
    to structurally prevent data leaks on public board.
    """
    ITEM_TYPE_CHOICES = (
        ('LOST', 'Lost Item (Reported Lost)'),
        ('FOUND', 'Found Item (Reported Found)'),
    )

    STATUS_CHOICES = (
        ('REPORTED', 'Reported'),
        ('MATCH_SUGGESTED', 'Match Suggested'),
        ('CLAIM_PENDING', 'Claim Under Verification'),
        ('CLAIM_APPROVED', 'Claim Approved (Awaiting Handover)'),
        ('HANDED_OVER', 'Handed Over to Owner'),
        ('DISPOSED', 'Disposed / Donated'),
    )

    item_type = models.CharField(max_length=10, choices=ITEM_TYPE_CHOICES)
    title = models.CharField(max_length=150, help_text="Short title e.g. 'Blue Titan Quartz Watch'")
    description = models.TextField(
        help_text="General description. Do NOT include secret identifying markings here."
    )
    category = models.ForeignKey(ItemCategory, on_delete=models.CASCADE, related_name='items')
    location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, related_name='items')
    event_date = models.DateField(default=timezone.now, help_text="Date lost or found")
    
    photo = models.ImageField(upload_to='item_photos/', blank=True, null=True)
    
    reporter_name = models.CharField(max_length=100)
    reporter_contact = models.CharField(max_length=50)
    reporter_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reported_items')
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='REPORTED')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_item_type_display()}] {self.title} - {self.status}"

    def save(self, *args, **kwargs):
        # Auto-strip EXIF metadata from newly uploaded photo to protect GPS privacy
        if self.photo:
            is_new_upload = hasattr(self.photo, 'file') and not getattr(self.photo, '_committed', False)
            if is_new_upload:
                try:
                    cleaned = strip_exif_and_resize(self.photo)
                    if cleaned:
                        self.photo = cleaned
                except Exception as e:
                    print(f"[Warning] EXIF strip failed, saving original: {e}")
        super().save(*args, **kwargs)

    @property
    def is_aged_unclaimed(self):
        """Check if an unclaimed found item has exceeded its category retention period"""
        if self.item_type != 'FOUND' or self.status in ['HANDED_OVER', 'DISPOSED']:
            return False
        retention = self.category.retention_days if self.category else 30
        age = (timezone.now().date() - self.event_date).days
        return age >= retention


class PrivateDetail(models.Model):
    """
    CRITICAL SECURITY DESIGN:
    Hidden identifying details for found items that are NEVER shown on the public board.
    Claimants must answer verification questions derived from these details.
    """
    item = models.OneToOneField(Item, on_delete=models.CASCADE, related_name='private_detail')
    secret_detail = models.CharField(
        max_length=255,
        help_text="Hidden characteristic e.g. 'Serial number ends in 4492', 'Cat sticker on bottom'"
    )
    verification_question = models.CharField(
        max_length=255,
        help_text="Question asked to claimant e.g. 'What sticker is on the laptop?'"
    )
    expected_answer = models.CharField(
        max_length=255,
        help_text="Expected answer for verification challenge"
    )

    def __str__(self):
        return f"Private details for Item #{self.item.id}: {self.item.title}"

    def verify_answer(self, user_answer):
        """Simple case-insensitive keyword match for verification scoring"""
        if not user_answer:
            return False
        clean_user = user_answer.strip().lower()
        clean_expected = self.expected_answer.strip().lower()
        return clean_expected in clean_user or clean_user in clean_expected


class MatchSuggestion(models.Model):
    """Automated match suggestions between Lost and Found items"""
    STATUS_CHOICES = (
        ('SUGGESTED', 'Suggested'),
        ('CONFIRMED', 'Confirmed by Security/User'),
        ('REJECTED', 'Dismissed'),
    )

    lost_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='as_lost_matches')
    found_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='as_found_matches')
    score = models.PositiveIntegerField(help_text="Match confidence score (0-100%)")
    reason = models.CharField(max_length=255, help_text="Why this was matched")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SUGGESTED')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('lost_item', 'found_item')
        ordering = ['-score', '-created_at']

    def __str__(self):
        return f"Match: '{self.lost_item.title}' <=> '{self.found_item.title}' ({self.score}%)"


class Claim(models.Model):
    """Ownership claim submitted for a Found item"""
    STATUS_CHOICES = (
        ('PENDING_VERIFICATION', 'Verification Pending'),
        ('VERIFIED', 'Verification Passed'),
        ('REJECTED', 'Claim Rejected'),
        ('HANDED_OVER', 'Handed Over'),
    )

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='claims')
    claimant_name = models.CharField(max_length=100)
    claimant_contact = models.CharField(max_length=50)
    claimant_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='claims')
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default='PENDING_VERIFICATION')
    pickup_otp = models.CharField(max_length=20, blank=True, default='', help_text="OTP sent to claimant's email on approval; admin verifies this at handover")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Claim #{self.id} on '{self.item.title}' by {self.claimant_name}"


class VerificationChallenge(models.Model):
    """The claimant's response to the hidden private detail question"""
    claim = models.OneToOneField(Claim, on_delete=models.CASCADE, related_name='verification')
    question = models.CharField(max_length=255)
    claimant_response = models.TextField(help_text="Claimant's answer to the challenge question")
    is_passed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_verifications')
    review_notes = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Verification for Claim #{self.claim.id} (Passed: {self.is_passed})"


class CustodyRecord(models.Model):
    """Auditable custody trail: where the found item is held physically"""
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='custody_records')
    custody_location = models.CharField(max_length=150, help_text="e.g. Security Post Room 102 Locker B")
    officer_name = models.CharField(max_length=100)
    officer_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    action_note = models.CharField(max_length=255, default="Received into campus security custody")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']

    def __str__(self):
        return f"Custody of #{self.item.id} at {self.custody_location}"


class Handover(models.Model):
    """Supervised handover record with OTP or signature and proof"""
    claim = models.OneToOneField(Claim, on_delete=models.CASCADE, related_name='handover')
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='handovers')
    security_officer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    handover_date = models.DateTimeField(default=timezone.now)
    otp_or_signature = models.CharField(max_length=50, help_text="Verification OTP or digital signature token")
    proof_photo = models.ImageField(upload_to='handover_proofs/', blank=True, null=True)
    remarks = models.TextField(blank=True)

    def __str__(self):
        return f"Handover for Item '{self.item.title}' to {self.claim.claimant_name}"


class DisposalRecord(models.Model):
    """Record of disposal or donation for aged unclaimed items"""
    DISPOSAL_METHODS = (
        ('DONATED', 'Donated to Charity/NGO'),
        ('RECYCLED', 'E-Waste / Recycled'),
        ('DESTROYED', 'Safely Destroyed'),
        ('AUCTIONED', 'Campus Auction'),
    )

    item = models.OneToOneField(Item, on_delete=models.CASCADE, related_name='disposal_record')
    disposal_date = models.DateTimeField(default=timezone.now)
    method = models.CharField(max_length=20, choices=DISPOSAL_METHODS, default='DONATED')
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    reason = models.TextField(help_text="Reason for disposal (e.g. Unclaimed for >30 days)")

    def __str__(self):
        return f"Disposal of '{self.item.title}' via {self.get_method_display()}"


class AuditEntry(models.Model):
    """System-wide audit trail of critical actions"""
    action = models.CharField(max_length=150)
    performed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    details = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Audit Entries"
        ordering = ['-timestamp']

    def __str__(self):
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M')}] {self.action}"


class StudentRegistrationRequest(models.Model):
    """Tracks Student sign-up requests awaiting HeadOffice Admin approval."""
    STATUS_CHOICES = (
        ('PENDING', 'Pending Approval'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    )

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_request')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    rejection_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_student_requests'
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Student Request: {self.user.username} ({self.status})"
