import logging

from rest_framework import serializers
from rest_framework.authtoken import views as drf_authtoken_views
from rest_framework.authtoken.models import Token
from rest_framework.response import Response

from itou.api import AUTH_TOKEN_EXPLANATION_TEXT
from itou.utils.auth import LoginNotRequiredMixin
from itou.utils.urls import get_absolute_url


logger = logging.getLogger(__name__)


TOKEN_ID_STR = "__token__"


class ObtainAuthToken(LoginNotRequiredMixin, drf_authtoken_views.ObtainAuthToken):
    """Endpoint for backward compatibility only.

    This endpoint exists solely to support legacy third-party software
    that relies on a login/password pair for API authentication.
    """

    def post(self, request, *args, **kwargs):
        if request.data.get("username") != TOKEN_ID_STR:
            raise serializers.ValidationError(
                "La création de jetons par login/mot de passe n’est plus autorisée. Consultez "
                + get_absolute_url("/api/v1/documentation/employeurs/#tag/token-auth")
                + " pour en savoir plus.",
                code="authorization",
            )
        password = request.data.get("password")
        try:
            token = Token.objects.get(key=password)
            return Response({"token": token.key})
        except Token.DoesNotExist:
            logger.info(
                "Auth with special user '%s' failed: unknown token received (len=%s)",
                TOKEN_ID_STR,
                len(password) if password is not None else None,
            )
            raise serializers.ValidationError("Impossible de se connecter avec le token fourni.", code="authorization")


tag_description = f"""\
**API obsolète**

**Cette API était utilisée avant la mise en place des jetons d’accès.**

La procédure pour se connecter aux APIs est maintenant de :

{AUTH_TOKEN_EXPLANATION_TEXT}
"""
