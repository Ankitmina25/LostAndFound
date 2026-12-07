import os
import firebase_admin
from firebase_admin import auth as firebase_auth, credentials
from django.conf import settings
from django.contrib.auth.models import User


_firebase_app = None


def _get_firebase_app():
    """Initialize Firebase Admin SDK once if credentials or project ID are configured."""
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app

    if firebase_admin._apps:
        _firebase_app = firebase_admin.get_app()
        return _firebase_app

    cred_path = getattr(settings, 'FIREBASE_CREDENTIALS_PATH', '')
    project_id = getattr(settings, 'FIREBASE_CONFIG', {}).get('projectId', '')

    if cred_path and os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)
        _firebase_app = firebase_admin.initialize_app(cred)
        return _firebase_app
    if project_id:
        _firebase_app = firebase_admin.initialize_app(options={'projectId': project_id})
        return _firebase_app
    return None


def verify_firebase_id_token(id_token):
    """
    Verify a Firebase ID token sent from the browser and return decoded claims
    (including 'email', 'name', 'uid'). Raises ValueError on invalid/unconfigured setup.
    """
    if not id_token:
        raise ValueError("Missing Firebase ID token.")

    app = _get_firebase_app()
    if app is not None:
        return firebase_auth.verify_id_token(id_token, app=app)

    # Fallback: verify using google-auth public certs if projectId is set
    project_id = getattr(settings, 'FIREBASE_CONFIG', {}).get('projectId', '')
    if project_id:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests
        return google_id_token.verify_firebase_token(
            id_token, google_requests.Request(), audience=project_id
        )

    raise ValueError("Firebase is not configured. Add FIREBASE_PROJECT_ID or FIREBASE_CREDENTIALS_PATH in .env.")


def get_or_create_user_from_firebase(decoded_token):
    """
    Find an existing Django user by email/username or create a new student user
    from verified Firebase OAuth claims.
    """
    email = (decoded_token.get('email') or '').strip().lower()
    uid = decoded_token.get('uid') or decoded_token.get('sub') or ''
    full_name = (decoded_token.get('name') or '').strip()

    if not email and not uid:
        raise ValueError("Firebase token does not contain an email or user ID.")

    user = None
    created = False
    if email:
        user = User.objects.filter(email__iexact=email).first()

    if user is None:
        base_username = email.split('@')[0] if email else f"fb_{uid[:12]}"
        username = base_username
        counter = 1
        while User.objects.filter(username=username).exists():
            username = f"{base_username}_{counter}"
            counter += 1

        user = User.objects.create_user(
            username=username,
            email=email,
            is_active=False,  # Requires Admin approval just like manual registration
        )
        user.set_unusable_password()
        created = True

    # Sync Google profile full name onto the user so UI shows their real Google name
    if full_name:
        parts = full_name.split(None, 1)
        user.first_name = parts[0][:30]
        user.last_name = parts[1][:150] if len(parts) > 1 else ''
        user.save()
    elif user.pk is None or created:
        user.save()

    return user, created
