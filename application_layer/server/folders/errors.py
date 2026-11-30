"""What the platform's folders refuse (folders/): a FolderError, its text saying why."""


class FolderError(ValueError):
    """A folder that cannot be made, named, moved or found as asked: its text says why."""


class PartlyDone(FolderError):
    """A change of groups the agent layer made whose folders the list could not then file (its records not taken): the
    agents moved, the folders not -- said as a refusal is, the scopes set and the list rung all the same."""
