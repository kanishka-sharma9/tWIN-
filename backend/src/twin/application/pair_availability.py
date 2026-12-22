from collections import Counter
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from twin.application.ports.file_repository import FileRepository
from twin.domain.files import FileConflict, Pair


@dataclass(frozen=True)
class Availability:
    available: bool
    reason: Literal["pair_taken", "duplicate_in_request"] | None
    conflict: FileConflict | None


def check_availability(
    files: FileRepository, vault_id: UUID, pairs: list[Pair]
) -> list[Availability]:
    """Advisory only. The live-pair index still decides concurrent writes."""
    counts = Counter(pairs)
    singles = [pair for pair, count in counts.items() if count == 1]
    conflicts = files.find_conflicts(vault_id, singles)
    results = []
    for pair in pairs:
        if counts[pair] > 1:
            results.append(Availability(False, "duplicate_in_request", None))
        elif conflict := conflicts.get(pair):
            results.append(Availability(False, "pair_taken", conflict))
        else:
            results.append(Availability(True, None, None))
    return results
