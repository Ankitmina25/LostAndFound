import re
from datetime import timedelta
from .models import Item, MatchSuggestion
from .notifications import send_match_notification_to_lost_reporter


def tokenize(text):
    """Simple tokenizer that converts text to lowercase alphanumeric words"""
    if not text:
        return set()
    words = re.findall(r'\b[a-zA-Z0-9]{3,}\b', text.lower())
    # Exclude common stopwords
    stopwords = {'the', 'and', 'with', 'for', 'this', 'that', 'from', 'have', 'near', 'found', 'lost'}
    return {w for w in words if w not in stopwords}


def calculate_match_score(lost_item, found_item):
    """
    Computes a match score (0 to 100) based on:
    - Category match (35 pts)
    - Title & Description keyword overlap (35 pts)
    - Location match or zone proximity (20 pts)
    - Time proximity (10 pts)
    """
    score = 0
    reasons = []

    # 1. Category Match (35 points)
    if lost_item.category_id == found_item.category_id:
        score += 35
        reasons.append(f"Category matched: {lost_item.category.name}")
    else:
        # If categories completely differ, unlikely to be a match
        return 0, ""

    # 2. Text Keyword Overlap in Title and Description (Up to 35 points)
    lost_tokens = tokenize(f"{lost_item.title} {lost_item.description}")
    found_tokens = tokenize(f"{found_item.title} {found_item.description}")
    
    if lost_tokens and found_tokens:
        overlap = lost_tokens.intersection(found_tokens)
        if overlap:
            overlap_ratio = len(overlap) / min(len(lost_tokens), len(found_tokens))
            text_score = int(min(35, overlap_ratio * 35))
            score += text_score
            reasons.append(f"Matching keywords: {', '.join(list(overlap)[:4])}")

    # 3. Location Proximity (Up to 20 points)
    if lost_item.location and found_item.location:
        if lost_item.location_id == found_item.location_id:
            score += 20
            reasons.append("Exact same campus location")
        elif lost_item.location.campus_zone == found_item.location.campus_zone:
            score += 10
            reasons.append(f"Same campus zone ({lost_item.location.campus_zone})")

    # 4. Date Proximity (Up to 10 points)
    date_diff = abs((lost_item.event_date - found_item.event_date).days)
    if date_diff <= 3:
        score += 10
        reasons.append("Reported within 3 days of each other")
    elif date_diff <= 7:
        score += 5
        reasons.append("Reported within 7 days of each other")

    reason_str = "; ".join(reasons) if reasons else "General similarity"
    return score, reason_str


def find_and_save_matches_for_item(item):
    """
    Triggered when an item is created or updated.
    If it's a LOST item, searches active FOUND items.
    If it's a FOUND item, searches active LOST items.
    """
    matches_created = []

    if item.item_type == 'LOST':
        potential_candidates = Item.objects.filter(
            item_type='FOUND',
            status__in=['REPORTED', 'MATCH_SUGGESTED']
        )
        for found in potential_candidates:
            score, reason = calculate_match_score(item, found)
            if score >= 40:
                match, _ = MatchSuggestion.objects.update_or_create(
                    lost_item=item,
                    found_item=found,
                    defaults={'score': score, 'reason': reason, 'status': 'SUGGESTED'}
                )
                matches_created.append(match)
    else:
        # Item is FOUND
        potential_candidates = Item.objects.filter(
            item_type='LOST',
            status__in=['REPORTED', 'MATCH_SUGGESTED']
        )
        for lost in potential_candidates:
            score, reason = calculate_match_score(lost, item)
            if score >= 40:
                match, _ = MatchSuggestion.objects.update_or_create(
                    lost_item=lost,
                    found_item=item,
                    defaults={'score': score, 'reason': reason, 'status': 'SUGGESTED'}
                )
                matches_created.append(match)

    if matches_created:
        item.status = 'MATCH_SUGGESTED'
        item.save(update_fields=['status'])

        # Notify the LOST item reporter by email when a new match is found
        for match in matches_created:
            try:
                send_match_notification_to_lost_reporter(match)
            except Exception:
                pass  # Never block item save due to email failure

    return matches_created
