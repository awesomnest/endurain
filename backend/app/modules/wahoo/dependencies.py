"""FastAPI dependencies for the Wahoo routes."""

from typing import Annotated

from fastapi import Depends

import core.dependencies as core_dependencies
import modules.wahoo.oauth_state_store as wahoo_oauth_state_store


def get_wahoo_oauth_state_store(
    state: core_dependencies.PlatformState,
) -> wahoo_oauth_state_store.WahooOAuthStateStore:
    """Return the Wahoo OAuth state store over the platform state provider.

    Args:
        state: The platform state provider.

    Returns:
        The OAuth state store.
    """
    return wahoo_oauth_state_store.WahooOAuthStateStore(state)


WahooOAuthStateStoreDep = Annotated[
    wahoo_oauth_state_store.WahooOAuthStateStore,
    Depends(get_wahoo_oauth_state_store),
]
