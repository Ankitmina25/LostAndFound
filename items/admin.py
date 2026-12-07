from django.contrib import admin
from .models import (
    ItemCategory, Location, Item, PrivateDetail,
    MatchSuggestion, Claim, VerificationChallenge,
    CustodyRecord, Handover, DisposalRecord, AuditEntry,
    StudentRegistrationRequest
)


class PrivateDetailInline(admin.StackedInline):
    model = PrivateDetail
    extra = 0
    can_delete = False


@admin.register(ItemCategory)
class ItemCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'retention_days', 'description')
    search_fields = ('name',)


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ('name', 'campus_zone')
    list_filter = ('campus_zone',)
    search_fields = ('name', 'campus_zone')


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'item_type', 'category', 'location', 'event_date', 'status', 'created_at')
    list_filter = ('item_type', 'status', 'category', 'location__campus_zone')
    search_fields = ('title', 'description', 'reporter_name')
    inlines = [PrivateDetailInline]


@admin.register(PrivateDetail)
class PrivateDetailAdmin(admin.ModelAdmin):
    list_display = ('id', 'item', 'verification_question')
    search_fields = ('verification_question', 'secret_detail', 'expected_answer')


@admin.register(MatchSuggestion)
class MatchSuggestionAdmin(admin.ModelAdmin):
    list_display = ('id', 'lost_item', 'found_item', 'score', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ('id', 'item', 'claimant_name', 'claimant_contact', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('claimant_name', 'claimant_contact')


@admin.register(VerificationChallenge)
class VerificationChallengeAdmin(admin.ModelAdmin):
    list_display = ('id', 'claim', 'is_passed', 'reviewed_by', 'reviewed_at')
    list_filter = ('is_passed',)


@admin.register(CustodyRecord)
class CustodyRecordAdmin(admin.ModelAdmin):
    list_display = ('id', 'item', 'custody_location', 'officer_name', 'recorded_at')
    search_fields = ('custody_location', 'officer_name')


@admin.register(Handover)
class HandoverAdmin(admin.ModelAdmin):
    list_display = ('id', 'item', 'claim', 'security_officer', 'handover_date', 'otp_or_signature')


@admin.register(DisposalRecord)
class DisposalRecordAdmin(admin.ModelAdmin):
    list_display = ('id', 'item', 'method', 'disposal_date', 'approved_by')
    list_filter = ('method',)


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'action', 'performed_by')
    search_fields = ('action', 'details')
    readonly_fields = ('timestamp', 'action', 'performed_by', 'details')


@admin.register(StudentRegistrationRequest)
class StudentRegistrationRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'status', 'reviewed_by', 'created_at')
    list_filter = ('status',)
    search_fields = ('user__username', 'user__email', 'rejection_reason')
