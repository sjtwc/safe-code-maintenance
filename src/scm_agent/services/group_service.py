from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.domain.errors import ConflictError, NotFoundError, PolicyError
from scm_agent.domain.models import utc_now
from scm_agent.domain.scheduling import GroupMember, RepositoryGroup
from scm_agent.services.automation_audit_service import AutomationAuditService


class GroupService:
    def __init__(self, store: SchedulingStore, audit: AutomationAuditService) -> None:
        self._store = store
        self._audit = audit

    def create(
        self,
        name: str,
        repository_ids: list[str],
        *,
        created_by: str = "cli",
        description: str | None = None,
    ) -> RepositoryGroup:
        if self._store.find_group_by_name(name) is not None:
            raise ConflictError(f"Group {name!r} already exists")
        unique_ids = list(dict.fromkeys(repository_ids))
        if not unique_ids:
            raise PolicyError("A group requires at least one repository")
        for repository_id in unique_ids:
            self._validate_repository(repository_id)
        now = utc_now()
        group = RepositoryGroup(
            id=str(uuid.uuid4()),
            name=name,
            description=description,
            created_by=created_by,
            created_at=now,
            updated_at=now,
        )
        self._store.add_group(group)
        for repository_id in unique_ids:
            self._store.add_member(
                GroupMember(
                    id=str(uuid.uuid4()),
                    group_id=group.id,
                    repository_id=repository_id,
                    created_at=now,
                )
            )
        self._audit.record(
            "group.created",
            actor_type="human",
            actor_id=created_by,
            details={"group_id": group.id, "repositories": unique_ids},
        )
        return group

    def list_groups(self) -> list[RepositoryGroup]:
        return self._store.list_groups()

    def get(self, name_or_id: str) -> RepositoryGroup:
        group = self._store.find_group_by_name(name_or_id) or self._store.get_group(name_or_id)
        if group is None:
            raise NotFoundError(f"Group {name_or_id!r} was not found")
        return group

    def members(self, group_id: str) -> list[str]:
        return self._store.list_group_repository_ids(group_id)

    def update(
        self,
        name_or_id: str,
        *,
        add_repository_ids: list[str] | None = None,
        remove_repository_ids: list[str] | None = None,
        description: str | None = None,
    ) -> RepositoryGroup:
        group = self.get(name_or_id)
        for repository_id in add_repository_ids or []:
            self._validate_repository(repository_id)
            if repository_id not in self.members(group.id):
                self._store.add_member(
                    GroupMember(
                        id=str(uuid.uuid4()),
                        group_id=group.id,
                        repository_id=repository_id,
                        created_at=utc_now(),
                    )
                )
        for repository_id in remove_repository_ids or []:
            self._store.remove_member(group.id, repository_id)
        fields: dict[str, object] = {}
        if description is not None:
            fields["description"] = description
        updated = self._store.update_group(group.id, **fields) if fields else group
        self._audit.record(
            "group.updated",
            actor_type="human",
            actor_id="cli",
            details={
                "group_id": group.id,
                "added": add_repository_ids or [],
                "removed": remove_repository_ids or [],
            },
        )
        return updated or group

    def delete(self, name_or_id: str) -> None:
        group = self.get(name_or_id)
        if self._store.count_schedules_for_group(group.id) > 0:
            raise ConflictError(f"Group {group.name!r} is referenced by one or more schedules")
        self._store.delete_group(group.id)
        self._audit.record(
            "group.deleted",
            actor_type="human",
            actor_id="cli",
            details={"group_id": group.id},
        )

    def _validate_repository(self, repository_id: str) -> None:
        repository = self._store.get_repository(repository_id)
        if repository is None:
            raise NotFoundError(f"Repository {repository_id} is not registered")
        if not repository.is_active:
            raise PolicyError(f"Repository {repository.full_name} is inactive")
