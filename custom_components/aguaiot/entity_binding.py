"""Add entities at setup, and later those whose enable register was unread."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, Protocol

from homeassistant.core import callback


class Binder(Protocol):
    """Returns the descriptions of a device that can be bound now."""

    @property
    def pending(self) -> bool: ...

    def bind(self) -> list: ...


def setup_bound_entities(
    config_entry,
    coordinator,
    async_add_entities,
    binders: Iterable[tuple[Binder, Callable[[Any], Any]]],
    entities: Iterable = (),
) -> None:
    """Add the entities of the binders, and keep adding them after updates.

    Each binder comes with the factory that creates an entity from one of
    its descriptions. The entities that can be bound now are added together
    with the given entities. While a binder has pending descriptions, it is
    tried again after each coordinator update, and the entities it binds
    then are added as well.
    """
    binders = list(binders)
    entities = list(entities)
    for binder, create in binders:
        entities.extend(create(description) for description in binder.bind())
    async_add_entities(entities, True)

    pending = [(binder, create) for binder, create in binders if binder.pending]
    if not pending:
        return

    remove_listener = None

    @callback
    def _bind_pending() -> None:
        nonlocal remove_listener
        new_entities = []
        for binder, create in pending:
            new_entities.extend(create(description) for description in binder.bind())
        pending[:] = [item for item in pending if item[0].pending]
        if new_entities:
            async_add_entities(new_entities, True)
        if not pending and remove_listener is not None:
            remove_listener()
            remove_listener = None

    @callback
    def _unload() -> None:
        nonlocal remove_listener
        if remove_listener is not None:
            remove_listener()
            remove_listener = None

    remove_listener = coordinator.async_add_listener(_bind_pending)
    config_entry.async_on_unload(_unload)
