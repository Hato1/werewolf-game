"""Serializable definitions of interactions between the player and room objects.

Definitions only contain plain data so they can be stored in room data files and
written back to Python source by the room editor. Runtime behaviour lives in
`my_game.werewolf.interactions.executor`.
"""

from dataclasses import dataclass
from enum import StrEnum, auto

from my_game.werewolf.assets import DialogueFile, Sounds


class Verb(StrEnum):
    """Action that triggers an interaction."""

    # Mouse click on an object
    INTERACT = auto()
    COMBINE = auto()

    # Player enters a region
    ENTER = auto()
    EXIT = auto()


class ObjectKind(StrEnum):
    """Kind of room object an interaction is attached to."""

    PROP = auto()
    CHARACTER = auto()
    REGION = auto()
    POINT = auto()


class WalkDirection(StrEnum):
    """Screen direction for a walk that leaves the visible room."""

    LEFT = auto()
    RIGHT = auto()
    UP = auto()
    DOWN = auto()


@dataclass(frozen=True)
class ObjectRef:
    """Stable reference to a room object, independent of its display name."""

    kind: ObjectKind
    id: str


class Condition:
    """Marker base class for conditions stored in interaction definitions."""


@dataclass(frozen=True)
class FlagIs(Condition):
    """Pass when a named runtime flag has the expected value."""

    flag: str
    value: bool = True


@dataclass(frozen=True)
class SelectedItemIs(Condition):
    """Pass when the selected inventory item has the given ID."""

    item_id: str


@dataclass(frozen=True)
class HasItem(Condition):
    """Pass when the player's inventory contains an item with the given ID."""

    item_id: str


@dataclass(frozen=True)
class Not(Condition):
    """Pass when the wrapped condition does not."""

    condition: Condition


@dataclass(frozen=True)
class AllOf(Condition):
    """Pass when every wrapped condition passes."""

    conditions: tuple[Condition, ...]


@dataclass(frozen=True)
class AnyOf(Condition):
    """Pass when at least one wrapped condition passes."""

    conditions: tuple[Condition, ...]


class Effect:
    """Marker base class for effects stored in interaction definitions."""


@dataclass(frozen=True)
class Describe(Effect):
    """Show the target's description, or explicit text when provided."""

    text: str | None = None


@dataclass(frozen=True)
class FailedCombine(Effect):
    """Combine the selected inventory object with the target object."""

    # No fields: the target is the object the interaction was dispatched on.


@dataclass(frozen=True)
class WalkTo(Effect):
    """Walk the player before applying later effects."""

    # NamedPointData.id in the current room. When omitted, walk to the target.
    point_id: str | None = None
    # When false, directional input does not interrupt the walk.
    can_cancel_walk: bool = True
    # Walk straight in this direction until the player is no longer visible.
    # Takes precedence over `point_id`.
    direction: WalkDirection | None = None


@dataclass(frozen=True)
class PickUp(Effect):
    """Add the target prop to the player's inventory and remove it from the room."""

    # No fields: the target is the prop the interaction was dispatched on.


@dataclass(frozen=True)
class RemoveItem(Effect):
    """Remove an item from the player's inventory."""

    item_id: str


@dataclass(frozen=True)
class HideObject(Effect):
    """Hide a prop or character.

    When ``object_id`` is omitted, hide the object whose interaction ran.
    """

    object_id: str | None = None


@dataclass(frozen=True)
class ShowProp(Effect):
    """Show a prop or character.

    When ``object_id`` is omitted, show the object whose interaction ran.
    """

    object_id: str | None = None


@dataclass(frozen=True)
class MakeWalkable(Effect):
    """Make a region walkable.

    When ``region_id`` is omitted, make the targeted region walkable.
    """

    region_id: str | None = None


@dataclass(frozen=True)
class ChangeRoom(Effect):
    """Move the player to the room with the given ID."""

    room_id: str
    # NamedPointData.id in the destination room.
    entry_point: str | None = None


@dataclass(frozen=True)
class EnterDialogue(Effect):
    """Enter a dialogue with the given ID."""

    dialogue: DialogueFile
    dialogue_entry_point: str | None = None


@dataclass(frozen=True)
class EnterCutscene(Effect):
    """Enter the cutscene state."""

    # No fields: the cutscene state owns its sequence.


@dataclass(frozen=True)
class PlaySound(Effect):
    """Play a sound effect from the sound catalog."""

    sound: Sounds
    # Multiplier on top of the user's sound-effects volume. 1.0 is full volume.
    volume: float = 1.0


@dataclass(frozen=True)
class SetFlag(Effect):
    """Set a named runtime flag to the given value."""

    flag: str
    value: bool = True


@dataclass(frozen=True)
class InteractionData:
    """A verb and its effects, attached to a room object definition."""

    verb: Verb
    effects: tuple[Effect, ...]
    # Higher priority interactions are checked first.
    priority: int = 0
    # Every condition must pass for the interaction to be eligible.
    conditions: tuple[Condition, ...] = ()
    # When true, the interaction is consumed after its first dispatch.
    once: bool = False
