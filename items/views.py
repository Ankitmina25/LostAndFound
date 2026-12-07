import base64
import json
import random
from datetime import timedelta
from django.conf import settings
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.contrib.auth.hashers import make_password
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse
from django.utils import timezone
from django.db.models import Count, Q

from .models import (
    Item, ItemCategory, Location, PrivateDetail,
    MatchSuggestion, Claim, VerificationChallenge,
    CustodyRecord, AuditEntry, StudentRegistrationRequest
)
from .forms import (
    ItemReportForm, ClaimForm, HandoverForm, DisposalForm,
    CategoryForm, LocationForm, AdminItemEditForm, StudentRegisterForm
)
from .matching import find_and_save_matches_for_item
from .notifications import send_claim_notification_to_finder
from .firebase_auth import verify_firebase_id_token, get_or_create_user_from_firebase


def invalidate_board_cache():
    """Clear cached notice board data in Redis/cache after item, category, or location changes."""
    cache.delete_many(['board_items_default', 'board_categories', 'board_locations'])


def _attach_uploaded_photo(item, request):
    """
    Attach an uploaded photo from either multipart request.FILES['photo']
    or the base64 fallback field (for drag-and-drop / clipboard paste).
    """
    uploaded_file = request.FILES.get('photo')
    if uploaded_file:
        item.photo = uploaded_file
        return

    b64_data = (request.POST.get('photo_base64') or '').strip()
    if b64_data and ';base64,' in b64_data:
        try:
            header, encoded = b64_data.split(';base64,', 1)
            ext = header.split('/')[-1].split(';')[0].lower().replace('jpeg', 'jpg')
            if ext not in ('jpg', 'png', 'webp', 'gif'):
                ext = 'jpg'
            filename = f"upload_{int(timezone.now().timestamp())}.{ext}"
            item.photo = ContentFile(base64.b64decode(encoded), name=filename)
        except Exception as e:
            print(f"[Warning] Base64 photo decode failed: {e}")


def is_admin(user):
    """Permission helper: only HeadOffice (Admin) users (superuser/staff) can access admin & custody routes."""
    return user.is_authenticated and (user.is_superuser or user.is_staff)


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

    categories = cache.get('board_categories')
    if categories is None:
        categories = list(ItemCategory.objects.all())
        cache.set('board_categories', categories, 300)

    locations = cache.get('board_locations')
    if locations is None:
        locations = list(Location.objects.all())
        cache.set('board_locations', locations, 300)

    if not any([item_type, category_id, location_id, q]):
        board_items = cache.get('board_items_default')
        if board_items is None:
            board_items = list(items[:50])
            cache.set('board_items_default', board_items, 60)
    else:
        board_items = items[:50]

    context = {
        'items': board_items,  # Clean pagination / limit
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
    if request.user.is_authenticated and (request.user == item.reporter_user or is_admin(request.user)):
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


@login_required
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
            _attach_uploaded_photo(item, request)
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
            invalidate_board_cache()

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
            invalidate_board_cache()

            # Send email notification to the finder who reported this FOUND item
            email_sent = send_claim_notification_to_finder(claim)

            AuditEntry.objects.create(
                action=f"Claim submitted for item #{item.id}",
                performed_by=request.user if request.user.is_authenticated else None,
                details=f"Claim #{claim.id} by {claim.claimant_name}. Verification passed: {is_auto_passed}. Finder email notified: {email_sent}."
            )

            notify_msg = " The finder has been notified via email." if email_sent else ""
            messages.success(
                request,
                f"Your claim has been submitted!{notify_msg} Campus Security will verify your answers before releasing the item."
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
    """Dashboard for students and staff to view their reports and claims.
    Also shows matched FOUND items for any LOST reports the user has submitted,
    so they can directly see and claim their recovered item.
    """
    my_reports = Item.objects.filter(reporter_user=request.user)
    my_claims = Claim.objects.filter(claimant_user=request.user).select_related('item', 'verification')

    # For each LOST item the user reported, show any matched FOUND items
    from .models import MatchSuggestion
    lost_reports = my_reports.filter(item_type='LOST')
    my_matches = MatchSuggestion.objects.filter(
        lost_item__in=lost_reports,
        status='SUGGESTED'
    ).select_related('lost_item', 'found_item', 'found_item__location', 'found_item__category').order_by('-score')

    return render(request, 'items/my_items.html', {
        'my_reports': my_reports,
        'my_claims': my_claims,
        'my_matches': my_matches,  # Matched found items for user's lost reports
    })


@user_passes_test(is_admin)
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


@user_passes_test(is_admin)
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

        # Generate a secure pickup OTP and email it to the claimant
        pickup_otp = f"OTP-{random.randint(100000, 999999)}"
        claim.pickup_otp = pickup_otp

        # Send OTP to claimant's email
        claimant_email = None
        if claim.claimant_user and claim.claimant_user.email:
            claimant_email = claim.claimant_user.email
        elif '@' in claim.claimant_contact:
            claimant_email = claim.claimant_contact

        if claimant_email:
            try:
                send_mail(
                    subject=f"[Campus Lost & Found] Your Pickup OTP for '{claim.item.title}'",
                    message=(
                        f"Hello {claim.claimant_name},\n\n"
                        f"Your claim for '{claim.item.title}' has been APPROVED!\n\n"
                        f"Your Pickup OTP: {pickup_otp}\n\n"
                        f"Please visit the HeadOffice with this OTP to collect your item.\n"
                        f"Show this OTP to the Admin at the time of collection.\n\n"
                        f"— Campus Lost & Found System"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[claimant_email],
                    fail_silently=True,
                )
                messages.success(request, f"Claim #{claim.id} verified. Pickup OTP sent to {claimant_email}.")
            except Exception:
                messages.success(request, f"Claim #{claim.id} verified. Pickup OTP: {pickup_otp} (email could not be sent — share manually).")
        else:
            messages.success(request, f"Claim #{claim.id} verified. Pickup OTP: {pickup_otp} (no email on file — share manually).")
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
    invalidate_board_cache()
    return redirect('security_dashboard')


@user_passes_test(is_admin)
def execute_handover_view(request, claim_id):
    """
    Supervised Handover:
    Admin enters the OTP that was emailed to the claimant on approval.
    System verifies it matches claim.pickup_otp before completing handover.
    """
    claim = get_object_or_404(Claim.objects.select_related('item'), pk=claim_id)
    item = claim.item

    if request.method == 'POST':
        form = HandoverForm(request.POST, request.FILES)
        if form.is_valid():
            entered_otp = form.cleaned_data.get('otp_or_signature', '').strip()

            # Verify OTP matches what was sent to the claimant
            if claim.pickup_otp and entered_otp != claim.pickup_otp:
                messages.error(request, f"❌ Incorrect OTP! The OTP entered does not match the one sent to the claimant's email. Handover cancelled.")
                return render(request, 'items/execute_handover.html', {
                    'claim': claim,
                    'item': item,
                    'form': form,
                    'otp_mismatch': True,
                })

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
            invalidate_board_cache()

            # Record in custody trail
            CustodyRecord.objects.create(
                item=item,
                custody_location="Handed over to owner",
                officer_name=request.user.get_full_name() or request.user.username,
                officer_user=request.user,
                action_note=f"Supervised handover completed to {claim.claimant_name}. OTP verified: {handover.otp_or_signature}"
            )

            AuditEntry.objects.create(
                action=f"Handover executed for Item #{item.id}",
                performed_by=request.user,
                details=f"Item handed over to {claim.claimant_name}. OTP verified: {handover.otp_or_signature}"
            )

            messages.success(request, f"✅ OTP verified! Supervised handover completed for '{item.title}'!")
            return redirect('security_dashboard')
    else:
        form = HandoverForm(initial={'otp_or_signature': ''})

    return render(request, 'items/execute_handover.html', {
        'claim': claim,
        'item': item,
        'form': form,
    })


@user_passes_test(is_admin)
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
            invalidate_board_cache()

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

def _get_firebase_context():
    """Return Firebase web config and enabled flag for login/register templates."""
    fb_cfg = getattr(settings, 'FIREBASE_CONFIG', {})
    enabled = bool(fb_cfg.get('apiKey') and fb_cfg.get('projectId'))
    return {
        'firebase_config_json': json.dumps(fb_cfg),
        'firebase_enabled': enabled,
    }


def login_view(request):
    """Login view supporting both Email and Username, plus Google OAuth"""
    selected_role = 'student'
    if request.method == 'POST':
        identifier = (request.POST.get('username') or '').strip()
        password = request.POST.get('password') or ''
        selected_role = (request.POST.get('login_role') or 'student').strip()

        user = authenticate(request, username=identifier, password=password)
        if user is None and '@' in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(request, username=matched_user.username, password=password)

        if user is not None:
            if selected_role == 'admin' and not is_admin(user):
                messages.error(
                    request,
                    "Access denied: This account is a Student account, not a HeadOffice (Admin) account."
                )
            elif selected_role == 'student' and is_admin(user):
                messages.error(
                    request,
                    "Access denied: This account is a HeadOffice (Admin) account. Please select 'HeadOffice (Admin)' to log in."
                )
            else:
                login(request, user)
                messages.success(request, f"Welcome back, {user.username}!")
                return redirect('board')
        else:
            candidate = User.objects.filter(
                Q(username=identifier) | Q(email__iexact=identifier)
            ).first()
            if candidate and not candidate.is_active and candidate.check_password(password):
                req_obj = getattr(candidate, 'student_request', None)
                if req_obj and req_obj.status == 'REJECTED':
                    reason_text = req_obj.rejection_reason or "No reason provided."
                    messages.error(request, f"Your registration request was disapproved by Admin. Reason: {reason_text}")
                else:
                    messages.warning(request, "Your account is pending HeadOffice Admin approval. You will receive an email once approved.")
            else:
                messages.error(request, "Invalid email/username or password.")
    context = {
        **_get_firebase_context(),
        'selected_role': selected_role,
    }
    return render(request, 'items/login.html', context)


def logout_view(request):
    """Logout view"""
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('board')


@login_required
def delete_account_view(request):
    """Allow students to permanently delete their own account after confirmation."""
    if is_admin(request.user):
        messages.warning(request, "Admin accounts cannot be self-deleted from this page.")
        return redirect('admin_dashboard')

    if request.method == 'POST':
        user = request.user
        username = user.username
        email = user.email
        AuditEntry.objects.create(
            action=f"Student account deleted: {username}",
            performed_by=None,
            details=f"User {username} ({email}) permanently deleted their account and associated items/claims."
        )
        Claim.objects.filter(claimant_user=user).delete()
        Item.objects.filter(reporter_user=user).delete()
        invalidate_board_cache()
        logout(request)
        user.delete()
        messages.info(request, "Your account has been permanently deleted.")
        return redirect('board')

    return render(request, 'items/delete_account.html')


def _student_reg_status(user_obj):
    """Return 'PENDING', 'APPROVED', 'REJECTED', 'ACTIVE', or None for a User."""
    if not user_obj:
        return None
    req_obj = getattr(user_obj, 'student_request', None)
    if req_obj:
        return req_obj.status
    return 'ACTIVE' if user_obj.is_active else None


def register_view(request):
    """
    Step 1 of Student Registration:
    - Blocks duplicate submission if a PENDING request already exists for the username/email.
    - Allows a previously DISAPPROVED (REJECTED) student to re-apply with the same email/username.
    - Sends a 6-digit OTP to the student's email and opens an OTP verification popup.
    - User & StudentRegistrationRequest are ONLY created after the OTP is verified.
    """
    show_otp_modal = bool(request.GET.get('verify') and request.session.get('pending_student_reg'))

    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        email = (request.POST.get('email') or '').strip().lower()

        by_user = User.objects.filter(username__iexact=username).select_related('student_request').first() if username else None
        by_email = User.objects.filter(email__iexact=email).select_related('student_request').first() if email else None

        user_status = _student_reg_status(by_user)
        email_status = _student_reg_status(by_email)

        if user_status == 'PENDING' or email_status == 'PENDING':
            form = StudentRegisterForm(request.POST)
            form.add_error(
                None,
                "A registration request for this username or email is already pending Admin approval. Please wait for the result."
            )
        else:
            rejected_instance = None
            if by_user and by_email:
                if by_user.pk == by_email.pk and user_status == 'REJECTED':
                    rejected_instance = by_user
            elif by_user and not by_email and user_status == 'REJECTED':
                rejected_instance = by_user
            elif by_email and not by_user and email_status == 'REJECTED':
                rejected_instance = by_email

            form = StudentRegisterForm(request.POST, instance=rejected_instance)
            if form.is_valid():
                clean_username = form.cleaned_data['username']
                clean_email = form.cleaned_data['email']
                password_hash = make_password(form.cleaned_data['password1'])
                otp = f"{random.randint(100000, 999999)}"

                request.session['pending_student_reg'] = {
                    'username': clean_username,
                    'email': clean_email,
                    'password_hash': password_hash,
                    'rejected_user_id': rejected_instance.pk if rejected_instance else None,
                    'otp': otp,
                    'expires_at': (timezone.now() + timedelta(minutes=10)).timestamp(),
                    'attempts': 0,
                }

                try:
                    send_mail(
                        subject=f"[LPU Lost & Found] Student Email Verification OTP: {otp}",
                        message=(
                            f"Hello {clean_username},\n\n"
                            f"Your 6-digit OTP to verify your email for Student Registration is:\n\n"
                            f"  OTP: {otp}\n\n"
                            f"(Valid for 10 minutes. Enter this OTP in the popup to send your request to HeadOffice Admin.)\n\n"
                            f"- LPU Campus Lost & Found Portal"
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[clean_email],
                        fail_silently=False,
                    )
                    messages.info(request, f"A 6-digit OTP has been sent to {clean_email}. Enter it in the popup to complete your registration request.")
                    return redirect(f"{reverse('register')}?verify=1")
                except Exception as e:
                    request.session.pop('pending_student_reg', None)
                    form.add_error(None, f"Could not send OTP email to {clean_email}: {e}")
    else:
        if request.GET.get('cancel'):
            request.session.pop('pending_student_reg', None)
            show_otp_modal = False
        form = StudentRegisterForm()

    pending = request.session.get('pending_student_reg') if show_otp_modal else None
    context = {
        'form': form,
        'show_otp_modal': show_otp_modal,
        'pending_email': pending.get('email') if pending else '',
        **_get_firebase_context(),
    }
    return render(request, 'items/register.html', context)


def student_register_verify_view(request):
    """
    Step 2 of Student Registration:
    Verifies the 6-digit OTP emailed to the student.
    Only creates/updates the inactive User + StudentRegistrationRequest (PENDING) on valid OTP.
    """
    pending = request.session.get('pending_student_reg')
    if not pending:
        messages.warning(request, "No pending Student registration found. Please fill the form first.")
        return redirect('register')

    if timezone.now().timestamp() > pending.get('expires_at', 0):
        request.session.pop('pending_student_reg', None)
        messages.error(request, "Verification OTP has expired. Please register again.")
        return redirect('register')

    if request.method == 'POST':
        entered_otp = (request.POST.get('otp') or '').strip()
        if entered_otp == pending.get('otp'):
            rejected_id = pending.get('rejected_user_id')
            if rejected_id:
                user = User.objects.filter(pk=rejected_id).first()
                if user is None:
                    user = User(username=pending['username'], email=pending['email'])
                else:
                    user.username = pending['username']
                    user.email = pending['email']
                user.password = pending['password_hash']
            else:
                if User.objects.filter(username__iexact=pending['username']).exists() or User.objects.filter(email__iexact=pending['email']).exists():
                    request.session.pop('pending_student_reg', None)
                    messages.error(request, "This username or email is already registered.")
                    return redirect('register')
                user = User(
                    username=pending['username'],
                    email=pending['email'],
                    password=pending['password_hash'],
                )

            user.is_active = False
            user.save()
            request.session.pop('pending_student_reg', None)

            StudentRegistrationRequest.objects.update_or_create(
                user=user,
                defaults={
                    'status': 'PENDING',
                    'rejection_reason': '',
                    'reviewed_by': None,
                    'reviewed_at': None,
                }
            )
            AuditEntry.objects.create(
                action=f"Student registration requested (OTP verified): {user.username}",
                performed_by=None,
                details=f"Email verified: {user.email}. Awaiting HeadOffice Admin approval.",
            )
            messages.success(
                request,
                "Email verified! Your Student registration request has been sent to HeadOffice Admin for approval."
            )
            return redirect('login')

        pending['attempts'] = pending.get('attempts', 0) + 1
        if pending['attempts'] >= 5:
            request.session.pop('pending_student_reg', None)
            messages.error(request, "Too many incorrect OTP attempts. Registration request was NOT submitted.")
            return redirect('register')

        request.session['pending_student_reg'] = pending
        messages.error(request, f"Invalid OTP! Please try again. ({5 - pending['attempts']} attempts left)")
        return redirect(f"{reverse('register')}?verify=1")

    return redirect(f"{reverse('register')}?verify=1")


def admin_register_view(request):
    """
    Step 1 of HeadOffice (Admin) Registration:
    Collects new admin details and emails a 6-digit approval OTP to ADMIN_APPROVAL_EMAIL
    (ankitmina2512@gmail.com). Account is NOT created until OTP is verified.
    """
    approval_email = getattr(settings, 'ADMIN_APPROVAL_EMAIL', 'ankitmina2512@gmail.com')

    if request.method == 'POST':
        form = StudentRegisterForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            email = form.cleaned_data['email']
            password_hash = make_password(form.cleaned_data['password1'])
            otp = f"{random.randint(100000, 999999)}"

            request.session['pending_admin_reg'] = {
                'username': username,
                'email': email,
                'password_hash': password_hash,
                'otp': otp,
                'expires_at': (timezone.now() + timedelta(minutes=10)).timestamp(),
                'attempts': 0,
            }

            try:
                send_mail(
                    subject=f"[LPU Lost & Found] Admin Account Approval OTP: {otp}",
                    message=(
                        f"Hello HeadOffice Owner,\n\n"
                        f"Someone is requesting to create a new HeadOffice (Admin) account:\n\n"
                        f"  - Requested Username: {username}\n"
                        f"  - Applicant Email: {email}\n\n"
                        f"Your 6-digit Approval OTP is: {otp}\n"
                        f"(Valid for 10 minutes. Share this OTP only if you approve this Admin account.)\n\n"
                        f"- LPU Campus Lost & Found Portal"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[approval_email],
                    fail_silently=False,
                )
                messages.info(request, f"An approval OTP has been sent to {approval_email}. Enter it below to create the Admin account.")
                return redirect('admin_register_verify')
            except Exception as e:
                request.session.pop('pending_admin_reg', None)
                messages.error(request, f"Could not send approval OTP email: {e}")
    else:
        form = StudentRegisterForm()

    return render(request, 'items/admin_register.html', {
        'form': form,
        'approval_email': approval_email,
    })


def admin_register_verify_view(request):
    """
    Step 2 of HeadOffice (Admin) Registration:
    Verifies the 6-digit OTP sent to ADMIN_APPROVAL_EMAIL. Only creates the Admin user
    if the OTP matches and has not expired.
    """
    pending = request.session.get('pending_admin_reg')
    approval_email = getattr(settings, 'ADMIN_APPROVAL_EMAIL', 'ankitmina2512@gmail.com')

    if not pending:
        messages.warning(request, "No pending Admin registration found. Please fill the registration form first.")
        return redirect('admin_register')

    if timezone.now().timestamp() > pending.get('expires_at', 0):
        request.session.pop('pending_admin_reg', None)
        messages.error(request, "Approval OTP has expired. Please submit the Admin registration form again.")
        return redirect('admin_register')

    if request.method == 'POST':
        entered_otp = (request.POST.get('otp') or '').strip()
        if entered_otp == pending.get('otp'):
            if User.objects.filter(username=pending['username']).exists():
                request.session.pop('pending_admin_reg', None)
                messages.error(request, "This username was already taken. Please try another username.")
                return redirect('admin_register')

            if User.objects.filter(email__iexact=pending['email']).exists():
                request.session.pop('pending_admin_reg', None)
                messages.error(request, "An account with this email already exists. Please use a different email.")
                return redirect('admin_register')

            user = User(
                username=pending['username'],
                email=pending['email'],
                password=pending['password_hash'],
                is_staff=True,
                is_superuser=True,
            )
            user.save()
            request.session.pop('pending_admin_reg', None)

            AuditEntry.objects.create(
                action=f"New Admin account created via OTP: {user.username}",
                performed_by=user,
                details=f"Approved via OTP sent to {approval_email}.",
            )

            login(request, user)
            messages.success(request, f"HeadOffice (Admin) account '{user.username}' created and verified!")
            return redirect('admin_dashboard')

        pending['attempts'] = pending.get('attempts', 0) + 1
        if pending['attempts'] >= 5:
            request.session.pop('pending_admin_reg', None)
            messages.error(request, "Too many incorrect OTP attempts. Admin account was NOT created.")
            return redirect('admin_register')

        request.session['pending_admin_reg'] = pending
        messages.error(request, f"Invalid OTP! Admin account was NOT created. ({5 - pending['attempts']} attempts left)")

    return render(request, 'items/admin_register_verify.html', {
        'pending_username': pending.get('username'),
        'pending_email': pending.get('email'),
        'approval_email': approval_email,
    })


def firebase_login_view(request):
    """
    Verify Firebase OAuth ID token from frontend and log in (or register) the user in Django.
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST request required.'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8'))
        id_token = payload.get('id_token', '')
        decoded = verify_firebase_id_token(id_token)
        user, created = get_or_create_user_from_firebase(decoded)
        if created:
            StudentRegistrationRequest.objects.create(user=user, status='PENDING')
            AuditEntry.objects.create(
                action=f"Student registration requested via Google: {user.username}",
                performed_by=None,
                details=f"Email: {user.email}. Awaiting HeadOffice Admin approval.",
            )
            return JsonResponse({
                'success': False,
                'pending_approval': True,
                'error': 'Registration request submitted via Google! You can log in once HeadOffice Admin approves your account (you will receive an email).',
            }, status=403)
        if is_admin(user):
            return JsonResponse({
                'success': False,
                'error': 'This email is registered as a HeadOffice (Admin) account. Please log in using Admin username & password.',
            }, status=403)
        if not user.is_active:
            req_obj = getattr(user, 'student_request', None)
            if req_obj and req_obj.status == 'REJECTED':
                err_msg = f"Your registration request was disapproved by Admin. Reason: {req_obj.rejection_reason or 'No reason provided.'}"
            else:
                err_msg = "Your account is pending HeadOffice Admin approval. You can log in once approved."
            return JsonResponse({'success': False, 'error': err_msg}, status=403)
        login(request, user)
        display_name = user.get_full_name() or user.username
        messages.success(request, f"Welcome, {display_name}!")
        return JsonResponse({'success': True, 'redirect_url': '/'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


# =============================================================================
# ADMIN CRUD OPERATIONS (Categories, Locations, Items)
# =============================================================================

@user_passes_test(is_admin)
def admin_dashboard_view(request):
    """Central admin dashboard with counts and quick links"""
    context = {
        'total_items': Item.objects.count(),
        'total_categories': ItemCategory.objects.count(),
        'total_locations': Location.objects.count(),
        'total_claims': Claim.objects.count(),
        'total_users': User.objects.count(),
        'pending_claims': Claim.objects.filter(status='PENDING_VERIFICATION').count(),
        'pending_student_requests': StudentRegistrationRequest.objects.filter(status='PENDING').count(),
        'recent_items': Item.objects.all()[:5],
        'recent_audits': AuditEntry.objects.all()[:10],
    }
    return render(request, 'items/admin/dashboard.html', context)


# --- Student Registration Approval (Admin) ---

@user_passes_test(is_admin)
def student_request_list_view(request):
    """Admin view listing pending and reviewed student registration requests."""
    pending_requests = StudentRegistrationRequest.objects.filter(status='PENDING').select_related('user')
    reviewed_requests = StudentRegistrationRequest.objects.exclude(status='PENDING').select_related('user', 'reviewed_by')[:20]
    return render(request, 'items/admin/student_request_list.html', {
        'pending_requests': pending_requests,
        'reviewed_requests': reviewed_requests,
    })


@user_passes_test(is_admin)
def student_request_approve_view(request, pk):
    """Approve a student registration request, activate account, and email the student."""
    reg_req = get_object_or_404(StudentRegistrationRequest.objects.select_related('user'), pk=pk)
    if request.method == 'POST':
        student = reg_req.user
        student.is_active = True
        student.save(update_fields=['is_active'])

        reg_req.status = 'APPROVED'
        reg_req.rejection_reason = ''
        reg_req.reviewed_by = request.user
        reg_req.reviewed_at = timezone.now()
        reg_req.save()

        AuditEntry.objects.create(
            action=f"Approved student registration: {student.username}",
            performed_by=request.user,
            details=f"Activated account for {student.username} ({student.email}).",
        )

        if student.email:
            try:
                send_mail(
                    subject="[LPU Lost & Found] Your Account is Approved — You Can Now Login!",
                    message=(
                        f"Hello {student.username},\n\n"
                        f"Good news! Your Student account has been approved by HeadOffice Admin.\n"
                        f"You can now log in to the LPU Lost & Found portal using your username/email and password.\n\n"
                        f"- LPU Campus Lost & Found Portal"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[student.email],
                    fail_silently=True,
                )
            except Exception:
                pass

        messages.success(request, f"Student '{student.username}' approved and notified via email!")
    return redirect('admin_student_request_list')


@user_passes_test(is_admin)
def student_request_reject_view(request, pk):
    """Disapprove a student registration request with a reason and email the student."""
    reg_req = get_object_or_404(StudentRegistrationRequest.objects.select_related('user'), pk=pk)
    if request.method == 'POST':
        reason = (request.POST.get('rejection_reason') or '').strip()
        if not reason:
            messages.error(request, "Please provide a rejection reason message.")
            return redirect('admin_student_request_list')

        student = reg_req.user
        student.is_active = False
        student.save(update_fields=['is_active'])

        reg_req.status = 'REJECTED'
        reg_req.rejection_reason = reason
        reg_req.reviewed_by = request.user
        reg_req.reviewed_at = timezone.now()
        reg_req.save()

        AuditEntry.objects.create(
            action=f"Disapproved student registration: {student.username}",
            performed_by=request.user,
            details=f"Rejected {student.username} ({student.email}). Reason: {reason}",
        )

        if student.email:
            try:
                send_mail(
                    subject="[LPU Lost & Found] Student Registration Request Disapproved",
                    message=(
                        f"Hello {student.username},\n\n"
                        f"Your Student registration request was disapproved by HeadOffice Admin.\n\n"
                        f"Reason: {reason}\n\n"
                        f"Please register again with valid details if needed.\n\n"
                        f"- LPU Campus Lost & Found Portal"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[student.email],
                    fail_silently=True,
                )
            except Exception:
                pass

        messages.warning(request, f"Student '{student.username}' disapproved and notified via email.")
    return redirect('admin_student_request_list')


# --- Category CRUD ---

@user_passes_test(is_admin)
def category_list_view(request):
    categories = ItemCategory.objects.annotate(item_count=Count('items')).order_by('name')
    return render(request, 'items/admin/category_list.html', {'categories': categories})


@user_passes_test(is_admin)
def category_create_view(request):
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, f"Category '{form.cleaned_data['name']}' created successfully!")
            return redirect('admin_category_list')
    else:
        form = CategoryForm()
    return render(request, 'items/admin/category_form.html', {'form': form, 'action': 'Create'})


@user_passes_test(is_admin)
def category_edit_view(request, pk):
    category = get_object_or_404(ItemCategory, pk=pk)
    if request.method == 'POST':
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            messages.success(request, f"Category '{category.name}' updated!")
            return redirect('admin_category_list')
    else:
        form = CategoryForm(instance=category)
    return render(request, 'items/admin/category_form.html', {'form': form, 'action': 'Edit', 'obj': category})


@user_passes_test(is_admin)
def category_delete_view(request, pk):
    category = get_object_or_404(ItemCategory, pk=pk)
    if request.method == 'POST':
        name = category.name
        category.delete()
        messages.warning(request, f"Category '{name}' deleted.")
        return redirect('admin_category_list')
    return render(request, 'items/admin/confirm_delete.html', {
        'obj': category, 'obj_type': 'Category', 'back_url': 'admin_category_list'
    })


# --- Location CRUD ---

@user_passes_test(is_admin)
def location_list_view(request):
    locations = Location.objects.annotate(item_count=Count('items')).order_by('campus_zone', 'name')
    return render(request, 'items/admin/location_list.html', {'locations': locations})


@user_passes_test(is_admin)
def location_create_view(request):
    if request.method == 'POST':
        form = LocationForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, f"Location '{form.cleaned_data['name']}' created!")
            return redirect('admin_location_list')
    else:
        form = LocationForm()
    return render(request, 'items/admin/location_form.html', {'form': form, 'action': 'Create'})


@user_passes_test(is_admin)
def location_edit_view(request, pk):
    location = get_object_or_404(Location, pk=pk)
    if request.method == 'POST':
        form = LocationForm(request.POST, instance=location)
        if form.is_valid():
            form.save()
            messages.success(request, f"Location '{location.name}' updated!")
            return redirect('admin_location_list')
    else:
        form = LocationForm(instance=location)
    return render(request, 'items/admin/location_form.html', {'form': form, 'action': 'Edit', 'obj': location})


@user_passes_test(is_admin)
def location_delete_view(request, pk):
    location = get_object_or_404(Location, pk=pk)
    if request.method == 'POST':
        name = location.name
        location.delete()
        messages.warning(request, f"Location '{name}' deleted.")
        return redirect('admin_location_list')
    return render(request, 'items/admin/confirm_delete.html', {
        'obj': location, 'obj_type': 'Location', 'back_url': 'admin_location_list'
    })


# --- Item CRUD (Admin can edit/delete any item) ---

@user_passes_test(is_admin)
def admin_item_list_view(request):
    items = Item.objects.select_related('category', 'location').all()

    # Filters
    item_type = request.GET.get('type')
    if item_type in ['LOST', 'FOUND']:
        items = items.filter(item_type=item_type)
    status = request.GET.get('status')
    if status:
        items = items.filter(status=status)
    q = request.GET.get('q')
    if q:
        items = items.filter(Q(title__icontains=q) | Q(description__icontains=q))

    return render(request, 'items/admin/item_list.html', {
        'items': items,
        'selected_type': item_type,
        'selected_status': status,
        'search_query': q or '',
    })


@user_passes_test(is_admin)
def admin_item_edit_view(request, pk):
    """Admin-only (HeadOffice) item edit view"""
    item = get_object_or_404(Item, pk=pk)
    if request.method == 'POST':
        form = AdminItemEditForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            edited_item = form.save(commit=False)
            _attach_uploaded_photo(edited_item, request)
            edited_item.save()
            invalidate_board_cache()
            messages.success(request, f"Item #{item.id} '{item.title}' updated!")
            return redirect('admin_item_list')
    else:
        form = AdminItemEditForm(instance=item)
    return render(request, 'items/admin/item_edit.html', {'form': form, 'item': item})


@user_passes_test(is_admin)
def admin_item_delete_view(request, pk):
    item = get_object_or_404(Item, pk=pk)
    if request.method == 'POST':
        title = item.title
        item.delete()
        invalidate_board_cache()
        messages.warning(request, f"Item '{title}' deleted.")
        return redirect('admin_item_list')
    return render(request, 'items/admin/confirm_delete.html', {
        'obj': item, 'obj_type': 'Item', 'back_url': 'admin_item_list'
    })
