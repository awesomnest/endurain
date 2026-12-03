"""One-time OAuth state binding a Wahoo callback to the user who initiated it.

The state is held per user in the platform ``StateProvider`` with a short lifetime
and consumed atomically on the first attempt via ``get_and_delete``, so a replayed
or forged callback cannot link an account.
"""

import hmac
import uuid

import jasil.providers as platform_providers

import core.attempt_state as core_attempt_state
import modules.wahoo.constants as wahoo_constants


class WahooOAuthStateStore:
    """Wahoo OAuth state store backed by the platform ``StateProvider``.

    Attributes:
        _state: The platform state provider.
        _ttl_seconds: How long a stored state remains valid.
    """

    def __init__(
        self,
        state: platform_providers.StateProvider,
        ttl_seconds: int = wahoo_constants.OAUTH_STATE_TTL_SECONDS,
    ) -> None:
        """Initialize the OAuth state store.

        Args:
            state: The platform state provider.
            ttl_seconds: How long a stored state stays valid, in seconds.
        """
        self._state = state
        self._ttl_seconds = ttl_seconds

    @staticmethod
    def _key(user_id: uuid.UUID) -> str:
        return core_attempt_state.key("wahoo", "oauth_state", str(user_id))

    def begin(self, user_id: uuid.UUID, state: str) -> None:
        """Store the one-time state a user is about to round-trip through Wahoo.

        Args:
            user_id: The authenticated user.
            state: The opaque state string.

        Raises:
            ServiceUnavailableError: When the state backend is unavailable.
        """
        try:
            self._state.set(self._key(user_id), state.encode(), ttl_seconds=self._ttl_seconds)
        except platform_providers.StateBackendUnavailableError as err:
            core_attempt_state.raise_unavailable("begin wahoo:oauth_state", err)

    def consume(self, user_id: uuid.UUID, state: str) -> bool:
        """Validate a returned OAuth state and consume it atomically.

        The stored state is deleted whether or not it matches so a guessed value
        cannot be retried.

        Args:
            user_id: The authenticated user.
            state: The state returned by Wahoo.

        Returns:
            ``True`` when ``state`` matches the user's unexpired stored state.

        Raises:
            ServiceUnavailableError: When the state backend is unavailable.
        """
        try:
            stored = self._state.get_and_delete(self._key(user_id))
        except platform_providers.StateBackendUnavailableError as err:
            core_attempt_state.raise_unavailable("consume wahoo:oauth_state", err)
        return stored is not None and hmac.compare_digest(stored, state.encode())
