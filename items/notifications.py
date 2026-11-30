from django.conf import settings
from django.core.mail import send_mail


def get_finder_email(item):
    """
    Return the email address of the user who reported the FOUND item.
    Checks the linked user account email first, then falls back to reporter_contact
    if it contains an email address.
    """
    if item.reporter_user and item.reporter_user.email:
        return item.reporter_user.email.strip()
    contact = (item.reporter_contact or '').strip()
    if '@' in contact and '.' in contact.split('@')[-1]:
        return contact
    return None


def get_lost_reporter_email(lost_item):
    """
    Return the email of the user who reported the LOST item.
    """
    if lost_item.reporter_user and lost_item.reporter_user.email:
        return lost_item.reporter_user.email.strip()
    contact = (lost_item.reporter_contact or '').strip()
    if '@' in contact and '.' in contact.split('@')[-1]:
        return contact
    return None


def send_match_notification_to_lost_reporter(match):
    """
    When a FOUND item matches a LOST report, email the person who
    reported the lost item so they know it may have been found.
    Returns True if email was sent, False otherwise.
    """
    lost_item = match.lost_item
    found_item = match.found_item
    recipient_email = get_lost_reporter_email(lost_item)

    if not recipient_email:
        return False

    subject = f"[LPU Lost & Found] Great News! Your lost item '{lost_item.title}' may have been found!"
    message = (
        f"Hello {lost_item.reporter_name},\n\n"
        f"Good news! A FOUND item has been reported on campus that closely matches your lost item report.\n\n"
        f"Your Lost Item:\n"
        f"  - Title: {lost_item.title} (Report #{lost_item.id})\n\n"
        f"Possible Match Found:\n"
        f"  - Found Item: {found_item.title} (#{found_item.id})\n"
        f"  - Location Found: {found_item.location or 'LPU Campus'}\n"
        f"  - Date Found: {found_item.event_date}\n"
        f"  - Match Confidence: {match.score}%\n\n"
        f"What to do next:\n"
        f"  1. Log in to the portal: http://127.0.0.1:8000/\n"
        f"  2. Go to 'My Items' in your dashboard — the matched found item will be shown there.\n"
        f"  3. Click on it and submit a Claim with proof of ownership.\n"
        f"  4. Campus Security will verify your claim before releasing the item.\n\n"
        f"If this is not your item, please ignore this email.\n\n"
        f"- LPU Campus Lost & Found Portal"
    )

    try:
        sent_count = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
        return sent_count > 0
    except Exception as e:
        print(f"[Warning] Failed to send match notification email to {recipient_email}: {e}")
        return False


def send_claim_notification_to_finder(claim):
    """
    Send an email notification via django.core.mail to the person who
    reported a FOUND item whenever someone submits a claim on that item.
    Returns True if an email was sent, False otherwise.
    """
    item = claim.item
    recipient_email = get_finder_email(item)
    if not recipient_email:
        return False

    subject = f"[LPU Lost & Found] New Claim Submitted for '{item.title}'"
    message = (
        f"Hello {item.reporter_name},\n\n"
        f"Good news! Someone has submitted an ownership claim for the FOUND item you reported:\n\n"
        f"  - Item: {item.title} (#{item.id})\n"
        f"  - Location: {item.location or 'LPU Campus'}\n"
        f"  - Claimant Name: {claim.claimant_name}\n"
        f"  - Claimant Contact: {claim.claimant_contact}\n"
        f"  - Claim Status: {claim.get_status_display()}\n\n"
        f"Campus Security Desk will verify the claimant's answers against your private "
        f"identifying details before approving any handover.\n\n"
        f"Thank you for helping keep LPU Campus honest and safe!\n"
        f"- LPU Campus Lost & Found Portal"
    )

    try:
        sent_count = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
        return sent_count > 0
    except Exception as e:
        print(f"[Warning] Failed to send claim notification email to {recipient_email}: {e}")
        return False

    """
    Send an email notification via django.core.mail to the person who
    reported a FOUND item whenever someone submits a claim on that item.
    Returns True if an email was sent, False otherwise.
    """
    item = claim.item
    recipient_email = get_finder_email(item)
    if not recipient_email:
        return False

    subject = f"[LPU Lost & Found] New Claim Submitted for '{item.title}'"
    message = (
        f"Hello {item.reporter_name},\n\n"
        f"Good news! Someone has submitted an ownership claim for the FOUND item you reported:\n\n"
        f"  - Item: {item.title} (#{item.id})\n"
        f"  - Location: {item.location or 'LPU Campus'}\n"
        f"  - Claimant Name: {claim.claimant_name}\n"
        f"  - Claimant Contact: {claim.claimant_contact}\n"
        f"  - Claim Status: {claim.get_status_display()}\n\n"
        f"Campus Security Desk will verify the claimant's answers against your private "
        f"identifying details before approving any handover.\n\n"
        f"Thank you for helping keep LPU Campus honest and safe!\n"
        f"- LPU Campus Lost & Found Portal"
    )

    try:
        sent_count = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
        return sent_count > 0
    except Exception as e:
        print(f"[Warning] Failed to send claim notification email to {recipient_email}: {e}")
        return False
