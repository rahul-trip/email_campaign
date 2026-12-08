"""Which module holds a job seeker's prompts, by their track (``domain.track``).

The corporate module has the same names as the engineer ones, so a caller takes the module and
reads the name it would have read anyway. Sellers never come here.
"""

from __future__ import annotations

from types import ModuleType

from outbound.domain.enums import Track
from outbound.prompts import proof, seeker, seeker_corporate, setup


def seeker_for(track: Track) -> ModuleType:
    """The note, research, discovery, brief and campaign prompts."""
    return seeker_corporate if track is Track.CORPORATE else seeker


def proof_for(track: Track) -> ModuleType:
    return seeker_corporate if track is Track.CORPORATE else proof


def profile_for(track: Track) -> ModuleType:
    """The profile draft's prompts."""
    return seeker_corporate if track is Track.CORPORATE else setup
