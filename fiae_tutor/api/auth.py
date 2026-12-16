"""Nutzer erkennen. Die Anmeldung selbst übernimmt Cloudflare Access vor der App."""

from collections.abc import Mapping
from dataclasses import dataclass

import jwt

from ..config import Settings
from ..errors import TutorError

EMAIL_HEADER = "Cf-Access-Authenticated-User-Email"
TOKEN_HEADER = "Cf-Access-Jwt-Assertion"


@dataclass(frozen=True)
class User:
    email: str | None
    is_admin: bool

    @property
    def rate_limit_key(self) -> str:
        return self.email or "lokal"


class Authenticator:
    """Kennt zwei Betriebsarten.

    Ohne CF_ACCESS_* gilt der E-Mail-Header. Den kann jeder fälschen, der die App am Tunnel vorbei
    erreicht. Mit CF_ACCESS_* zählt nur das von Cloudflare signierte JWT, und der Header wird ignoriert.
    """

    def __init__(self, settings: Settings, jwks: jwt.PyJWKClient | None = None):
        self.admin_email = settings.admin_email.strip().lower()
        self.audience = settings.cf_access_aud
        self.issuer = f"https://{settings.cf_access_team_domain}"
        # Cloudflare wechselt die Schlüssel regelmäßig. PyJWKClient lädt und cached sie.
        self.jwks = jwks or jwt.PyJWKClient(f"{self.issuer}/cdn-cgi/access/certs", timeout=5)

    def identify(self, headers: Mapping[str, str]) -> User:
        email = self.verified_email(headers.get(TOKEN_HEADER)) if self.audience else headers.get(EMAIL_HEADER)
        email = email.strip().lower() if email else None
        return User(email, is_admin=email is not None and email == self.admin_email)

    def verified_email(self, token: str | None) -> str:
        if not token:
            raise TutorError("Bitte über Cloudflare Access anmelden.", code="unauthorized")
        try:
            key = self.jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "email"]},
            )
        except jwt.PyJWKClientConnectionError as error:
            raise TutorError("Die Anmeldung lässt sich gerade nicht prüfen.", code="auth_offline") from error
        except jwt.PyJWTError as error:
            raise TutorError("Die Anmeldung ist ungültig oder abgelaufen.", code="unauthorized") from error
        return claims["email"]
