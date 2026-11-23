import random
from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse
from django.utils import timezone
from django.db.models import Count, Q

from .models import (
    Item, ItemCategory, Location, PrivateDetail,
    MatchSuggestion, Claim, VerificationChallenge,
    CustodyRecord, Handover, DisposalRecord, AuditEntry
)
from .forms import ItemReportForm, ClaimForm, HandoverForm, DisposalForm
from .matching import find_and_save_matches_for_item


def is_security_or_admin(user):
    """Permission helper for security and staff functions"""
    return user.is_authenticated and (user.is_staff or user.groups.filter(name='Security').exists())


def board_view(request):
    """
    Public Notice Board:
    Lists Lost and Found items with filters and keyword search.
    STRUCTURAL GUARANTEE: Never fetches or returns PrivateDetail objects.
    """
    items = Item.objects.select_related('category', 'location').exclude(status='DISPOSED')
    
    # Filter by Item Type (Lost vs Found)
    item_type = request.GET.get('type')
    if item_type in ['LOST', 'FOUND']:
        items = items.filter(item_type=item_type)
        
    # Filter by Category
    category_id = request.GET.get('category')
    if category_id:
        items = items.filter(category_id=category_id)
        
    # Filter by Campus Location
    location_id = request.GET.get('location')
    if location_id:
        items = items.filter(location_id=location_id)

    # Search query
    q = request.GET.get('q')
    if q:
        items = items.filter(
            Q(title__icontains=q) |
            Q(description__icontains=q) |
            Q(location__name__icontains=q) |
            Q(location__campus_zone__icontains=q)
        )

    categories = ItemCategory.objects.all()
    locations = Location.objects.all()

    context = {
        'items': items[:50],  # Clean pagination / limit
        'categories': categories,
        'locations': locations,
        'selected_type': item_type,
        'selected_category': category_id,
        'selected_location': location_id,
        'search_query': q or '',
    }
    return render(request, 'items/board.html', context)


def item_detail_view(request, item_id):
    """
    Public Item Detail View:
    Shows public details only. Private identifying details are structurally omitted.
    For found items, displays only the verification challenge question.
    """
    item = get_object_or_404(Item.objects.select_related('category', 'location'), pk=item_id)
    
    # Check if a verification question is configured for found items
    verification_question = None
    if item.item_type == 'FOUND' and hasattr(item, 'private_detail'):
        # Only expose the question, NEVER the secret or answer!
        verification_question = item.private_detail.verification_question

    # Suggested matches (only shown to reporter or staff/security)
    matches = []
    if request.user.is_authenticated and (request.user == item.reporter_user or is_security_or_admin(request.user)):
        if item.item_type == 'LOST':
            matches = item.as_lost_matches.select_related('found_item').filter(status='SUGGESTED')
        else:
            matches = item.as_found_matches.select_related('lost_item').filter(status='SUGGESTED')

    context = {
        'item': item,
        'verification_question': verification_question,
        'matches': matches,
        'can_claim': (item.item_type == 'FOUND' and item.status in ['REPORTED', 'MATCH_SUGGESTED']),
    }
    return render(request, 'items/item_detail.html', context)


def report_item_view(request):
    """
    Mobile-first item reporting flow (completable under 60s).
    Captures item info and creates a secure PrivateDetail entry for found items.
    """
    if request.method == 'POST':
        form = ItemReportForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            if request.user.is_authenticated:
                item.reporter_user = request.user
            item.save()

            # If it's a FOUND item, securely record the private identifying detail
            if item.item_type == 'FOUND':
                secret_detail = form.cleaned_data.get('secret_detail')
                v_question = form.cleaned_data.get('verification_question')
                expected_ans = form.cleaned_data.get('expected_answer')

                if secret_detail or v_question:
                    PrivateDetail.objects.create(
                        item=item,
                        secret_detail=secret_detail or "Confidential markings",
                        verification_question=v_question or "Describe unique identifying marks or contents",
                        expected_answer=expected_ans or secret_detail or ""
                    )

                # Create an initial custody record
                CustodyRecord.objects.create(
                    item=item,
                    custody_location="Campus Security Office Holding",
                    officer_name="Desk Security Officer",
                    action_note="Item reported and registered"
                )

            # Run automated match suggestions
            matches = find_and_save_matches_for_item(item)
            match_msg = f" (We found {len(matches)} potential match!)" if matches else ""

            AuditEntry.objects.create(
                action=f"Reported {item.item_type} item: {item.title}",
                performed_by=request.user if request.user.is_authenticated else None,
                details=f"Item #{item.id} logged at {item.location}."
            )

            messages.success(request, f"Item reported successfully!{match_msg}")
            return redirect('item_detail', item_id=item.id)
    else:
        # Prepopulate reporter name/email if user is logged in
        initial = {}
        if request.user.is_authenticated:
            initial['reporter_name'] = request.user.get_full_name() or request.user.username
            initial['reporter_contact'] = request.user.email
        form = ItemReportForm(initial=initial)

    return render(request, 'items/report_item.html', {'form': form})


def claim_item_view(request, item_id):
    """
    Claim workflow with ownership verification challenge.
    Claimant must answer questions derived from hidden private details.
    """
    item = get_object_or_404(Item, pk=item_id, item_type='FOUND')

    if item.status in ['HANDED_OVER', 'DISPOSED']:
        messages.error(request, "This item has already been resolved or disposed.")
        return redirect('item_detail', item_id=item.id)

    # Fetch private detail to construct verification challenge
    private_detail = getattr(item, 'private_detail', None)
    challenge_question = private_detail.verification_question if private_detail else "Please state exact proof of ownership (serial number, wallpaper, contents):"

    if request.method == 'POST':
        form = ClaimForm(request.POST)
        if form.is_valid():
            claim = form.save(commit=False)
            claim.item = item
            if request.user.is_authenticated:
                claim.claimant_user = request.user
            claim.save()

            challenge_response = form.cleaned_data.get('challenge_response')
            
            # Automated scoring assistance
            is_auto_passed = False
            if private_detail and challenge_response:
                is_auto_passed = private_detail.verify_answer(challenge_response)

            VerificationChallenge.objects.create(
                claim=claim,
                question=challenge_question,
                claimant_response=challenge_response,
                is_passed=is_auto_passed,
                review_notes="Auto-matched keywords" if is_auto_passed else "Pending manual verification"
            )

            # Update item status to indicate pending claim
            item.status = 'CLAIM_PENDING'
            item.save(update_fields=['status'])

            AuditEntry.objects.create(
                action=f"Claim submitted for item #{item.id}",
                performed_by=request.user if request.user.is_authenticated else None,
                details=f"Claim #{claim.id} by {claim.claimant_name}. Verification passed: {is_auto_passed}."
            )

            messages.success(
                request,
                "Your claim has been submitted! Campus Security will verify your answers before releasing the item."
            )
            return redirect('item_detail', item_id=item.id)
    else:
        initial = {}
        if request.user.is_authenticated:
            initial['claimant_name'] = request.user.get_full_name() or request.user.username
            initial['claimant_contact'] = request.user.email
        form = ClaimForm(initial=initial)

    context = {
        'item': item,
        'form': form,
        'challenge_question': challenge_question,
    }
    return render(request, 'items/claim_item.html', context)


@login_required
def my_items_view(request):
    """Dashboard for students and staff to view their reports and claims"""
    my_reports = Item.objects.filter(reporter_user=request.user)
    my_claims = Claim.objects.filter(claimant_user=request.user).select_related('item', 'verification')
    
    return render(request, 'items/my_items.html', {
        'my_reports': my_reports,
        'my_claims': my_claims,
    })


@user_passes_test(is_security_or_admin)
def security_dashboard_view(request):
    """
    Security & Custody Dashboard:
    - Review claims and verification challenges
    - Supervised handover execution
    - Custody chain view
    - Disposal queue for aged items
    """
    pending_claims = Claim.objects.filter(
        status__in=['PENDING_VERIFICATION', 'VERIFIED']
    ).select_related('item', 'verification', 'claimant_user')

    custody_items = Item.objects.filter(
        item_type='FOUND'
    ).exclude(status__in=['HANDED_OVER', 'DISPOSED']).select_related('category', 'location')

    # Unclaimed items that exceeded category retention period
    today = timezone.now().date()
    aged_items = []
    for item in custody_items:
        retention = item.category.retention_days if item.category else 30
        if (today - item.event_date).days >= retention:
            aged_items.append(item)

    context = {
        'pending_claims': pending_claims,
        'custody_items': custody_items,
        'aged_items': aged_items,
        'recent_audits': AuditEntry.objects.all()[:15],
    }
    return render(request, 'items/security_dashboard.html', context)


@user_passes_test(is_security_or_admin)
def evaluate_claim_view(request, claim_id, decision):
    """Security reviews challenge response and marks claim as VERIFIED or REJECTED"""
    claim = get_object_or_404(Claim.objects.select_related('item', 'verification'), pk=claim_id)
    
    if decision == 'approve':
        claim.status = 'VERIFIED'
        if hasattr(claim, 'verification'):
            claim.verification.is_passed = True
            claim.verification.reviewed_by = request.user
            claim.verification.reviewed_at = timezone.now()
            claim.verification.save()
        claim.item.status = 'CLAIM_APPROVED'
        claim.item.save(update_fields=['status'])
        messages.success(request, f"Claim #{claim.id} verified. Ready for supervised handover.")
    elif decision == 'reject':
        claim.status = 'REJECTED'
        if hasattr(claim, 'verification'):
            claim.verification.is_passed = False
            claim.verification.reviewed_by = request.user
            claim.verification.reviewed_at = timezone.now()
            claim.verification.save()
        claim.item.status = 'REPORTED'
        claim.item.save(update_fields=['status'])
        messages.warning(request, f"Claim #{claim.id} rejected.")

    claim.save()
    return redirect('security_dashboard')


@user_passes_test(is_security_or_admin)
def execute_handover_view(request, claim_id):
    """
    Supervised Handover:
    Records OTP or signature and proof of handover.
    Updates item status to HANDED_OVER.
    """
    claim = get_object_or_404(Claim.objects.select_related('item'), pk=claim_id)
    item = claim.item

    # Generate a demo OTP if not provided
    default_otp = f"OTP-{random.randint(100000, 999999)}"

    if request.method == 'POST':
        form = HandoverForm(request.POST, request.FILES)
        if form.is_valid():
            handover = form.save(commit=False)
            handover.claim = claim
            handover.item = item
            handover.security_officer = request.user
            handover.save()

            # Update statuses
            claim.status = 'HANDED_OVER'
            claim.save()
            item.status = 'HANDED_OVER'
            item.save()

            # Record in custody trail
            CustodyRecord.objects.create(
                item=item,
                custody_location="Handed over to owner",
                officer_name=request.user.get_full_name() or request.user.username,
                officer_user=request.user,
                action_note=f"Supervised handover completed to {claim.claimant_name}. Token: {handover.otp_or_signature}"
            )

            AuditEntry.objects.create(
                action=f"Handover executed for Item #{item.id}",
                performed_by=request.user,
                details=f"Item handed over to {claim.claimant_name}. OTP: {handover.otp_or_signature}"
            )

            messages.success(request, f"Supervised handover completed for '{item.title}'!")
            return redirect('security_dashboard')
    else:
        form = HandoverForm(initial={'otp_or_signature': default_otp})

    return render(request, 'items/execute_handover.html', {
        'claim': claim,
        'item': item,
        'form': form,
    })


@user_passes_test(is_security_or_admin)
def dispose_item_view(request, item_id):
    """Disposes or donates an aged unclaimed item"""
    item = get_object_or_404(Item, pk=item_id, item_type='FOUND')

    if request.method == 'POST':
        form = DisposalForm(request.POST)
        if form.is_valid():
            disposal = form.save(commit=False)
            disposal.item = item
            disposal.approved_by = request.user
            disposal.save()

            item.status = 'DISPOSED'
            item.save()

            CustodyRecord.objects.create(
                item=item,
                custody_location="Disposed",
                officer_name=request.user.get_full_name() or request.user.username,
                officer_user=request.user,
                action_note=f"Item disposed via {disposal.get_method_display()}."
            )

            AuditEntry.objects.create(
                action=f"Item #{item.id} disposed",
                performed_by=request.user,
                details=f"Disposal method: {disposal.method}. Reason: {disposal.reason}"
            )

            messages.success(request, f"Item #{item.id} moved to disposal record.")
            return redirect('security_dashboard')
    else:
        form = DisposalForm(initial={'reason': f'Unclaimed past retention period of {item.category.retention_days} days.'})

    return render(request, 'items/dispose_item.html', {'item': item, 'form': form})


def analytics_view(request):
    """
    Campus Lost & Found Analytics:
    - Return rate (recovered vs total reported found)
    - Hotspot locations
    - Category distribution
    - Verification failure rate
    """
    total_found = Item.objects.filter(item_type='FOUND').count()
    total_lost = Item.objects.filter(item_type='LOST').count()
    total_returned = Item.objects.filter(status='HANDED_OVER').count()
    total_disposed = Item.objects.filter(status='DISPOSED').count()

    return_rate = round((total_returned / total_found * 100), 1) if total_found > 0 else 0

    # Hotspot locations
    hotspots = Location.objects.annotate(item_count=Count('items')).order_by('-item_count')[:5]

    # Category breakdown
    category_stats = ItemCategory.objects.annotate(item_count=Count('items')).order_by('-item_count')

    # Verification failure rate
    total_challenges = VerificationChallenge.objects.count()
    failed_challenges = VerificationChallenge.objects.filter(is_passed=False).count()
    failure_rate = round((failed_challenges / total_challenges * 100), 1) if total_challenges > 0 else 0

    context = {
        'total_found': total_found,
        'total_lost': total_lost,
        'total_returned': total_returned,
        'total_disposed': total_disposed,
        'return_rate': return_rate,
        'hotspots': hotspots,
        'category_stats': category_stats,
        'total_challenges': total_challenges,
        'failure_rate': failure_rate,
    }
    return render(request, 'items/analytics.html', context)


# --- REST API Endpoints (Required by Section 8) ---

def api_public_board(request):
    """
    GET /api/board/
    Returns public redacted JSON listings.
    SECURITY AUDIT COMPLIANCE:
    Explicitly serializes only public fields.
    Private details are NEVER included.
    """
    items = Item.objects.exclude(status='DISPOSED')
    data = []
    for item in items:
        data.append({
            'id': item.id,
            'title': item.title,
            'item_type': item.item_type,
            'category': item.category.name if item.category else None,
            'location': str(item.location) if item.location else None,
            'event_date': item.event_date.isoformat(),
            'description': item.description,
            'status': item.status,
            'photo_url': item.photo.url if item.photo else None,
            'created_at': item.created_at.isoformat(),
        })
    return JsonResponse({'items': data, 'count': len(data)})


def api_item_matches(request, item_id):
    """
    GET /api/items/:id/matches/
    Returns suggested matches for an item.
    """
    item = get_object_or_404(Item, pk=item_id)
    if item.item_type == 'LOST':
        matches = item.as_lost_matches.all()
    else:
        matches = item.as_found_matches.all()

    data = [
        {
            'match_id': m.id,
            'lost_item_id': m.lost_item_id,
            'found_item_id': m.found_item_id,
            'score': m.score,
            'reason': m.reason,
            'status': m.status,
        }
        for m in matches
    ]
    return JsonResponse({'matches': data, 'count': len(data)})


# --- Authentication Helpers (Login, Register, Logout) ---

def login_view(request):
    """Simple login view"""
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect('board')
    else:
        form = AuthenticationForm()
    return render(request, 'items/login.html', {'form': form})


def logout_view(request):
    """Logout view"""
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('board')


def register_view(request):
    """Simple user registration for students & staff"""
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created successfully!")
            return redirect('board')
    else:
        form = UserCreationForm()
    return render(request, 'items/register.html', {'form': form})
