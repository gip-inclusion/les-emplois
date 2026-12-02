from django.urls import reverse
from rest_framework.authtoken.models import Token

from tests.users.factories import DEFAULT_PASSWORD, ProfessionalFactory


def test_token_auth_with_login_password(client):
    """Getting a token via login/password is deprecated since 2026-12-02."""
    user = ProfessionalFactory(with_password=True)
    assert not Token.objects.exists()
    response = client.post(reverse("v1:token-auth"), data={"username": user.email, "password": DEFAULT_PASSWORD})
    assert response.status_code == 400
    assert not Token.objects.exists()


def test_token_auth_with_token(client):
    user = ProfessionalFactory()
    token = Token(user=user)
    assert Token.objects.count() == 0

    url = reverse("v1:token-auth")
    response = client.post(url, data={"username": "__token__", "password": token.key})
    assert response.status_code == 400

    token.save()
    response = client.post(url, data={"username": "__token__", "password": token.key})
    assert response.json() == {"token": token.key}

    # Don't crash on missing field
    response = client.post(url, data={"username": "__token__"})
    assert response.status_code == 400
