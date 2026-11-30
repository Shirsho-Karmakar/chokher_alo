from django.conf import settings
from django.test import Client


def force_admin_login(client, user):
    """Set an isolated admin cookie without replacing this client's customer."""
    admin_client = Client()
    admin_client.force_login(user)
    client.cookies[settings.ADMIN_SESSION_COOKIE_NAME] = admin_client.cookies[settings.SESSION_COOKIE_NAME].value


def force_customer_login(client, user, *, mode="retail"):
    client.force_login(user)
    session = client.session
    session["account_mode"] = mode
    session.save()
