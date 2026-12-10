"""Dictionary contracts shared by the VK parser and the production reconciler."""

from __future__ import annotations
from typing import Literal, TypedDict


class SlotAssignment(TypedDict):
    date: str
    pairs: list[int]


class ScopedOperation(TypedDict):
    type: str
    text: str
    groups: list[str]
    flags: list[str]
    teachers: list[str]
    rooms: list[str]
    source_date: str | None
    destination_date: str | None
    source_pairs: list[int]
    destination_pairs: list[int]
    source_times: list[str]
    destination_times: list[str]


class Operation(ScopedOperation, total=False):
    subgroup: str | None
    kind: str | None
    intent: str
    all_day: bool
    source_dates: list[str]
    destination_dates: list[str]
    source_assignments: list[SlotAssignment]
    destination_assignments: list[SlotAssignment]
    source_time_interval: list[str]
    teacher_with_initials: bool
    verified_single_slot_required: bool
    subject_evidence: list[str]
    field: str
    replacement_room: str
    old_value: str
    new_value: str
    allocation_detail: str
    explicit_group_transfer: bool


class ParsedPost(TypedDict):
    post_id: int | None
    operations: list[Operation]
    unparsed: list[dict]
    status: Literal['recognized', 'review']
    requires_review: bool


class OptionalOperationResult(TypedDict, total=False):
    affected: int


class OperationReport(OptionalOperationResult):
    type: str
    status: Literal['applicable', 'confirmed', 'review']
    reason: str


class OptionalPostReason(TypedDict, total=False):
    reason: str


class PostReport(OptionalPostReason):
    status: Literal['applicable', 'confirmed', 'review', 'irrelevant']
    operations: list[OperationReport]
