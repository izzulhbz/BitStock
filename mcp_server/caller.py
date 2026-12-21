"""Who the server acts for. Every tool call runs as one BitStock user, with that user's roles."""
from django.contrib.auth import get_user_model

from common.errors import Forbidden
from common.http import roles_of


class Caller:
    def __init__(self, username: str) -> None:
        self.username = username

    def user(self):
        """Read afresh each time, so deactivating the user or changing their roles applies at once."""
        user = get_user_model().objects.filter(username=self.username, is_active=True).first()
        if user is None:
            raise Forbidden(f"'{self.username}' is not an active BitStock user.")
        return user

    def has_any(self, roles: tuple[str, ...]) -> bool:
        return bool(roles_of(self.user()) & set(roles))

    def require(self, roles: tuple[str, ...]) -> None:
        if not self.has_any(roles):
            raise Forbidden(f"This tool needs the role: {' or '.join(roles)}.")
