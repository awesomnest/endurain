"""FastAPI parameter type aliases for the Immich integration routes."""

from typing import Annotated

from fastapi import Path

#: Validated Immich asset identifier path parameter (prevents path traversal).
ImmichAssetId = Annotated[
    str,
    Path(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Immich asset identifier",
    ),
]
