"""The system tier's `notifications` calls the server answers (definition.SYSTEM; DESIGN.md, "The end", step 5): what
wants the user, settled. The rest of `notify` -- a note in the page, a notification opened, one on the computer and the
leave for it -- is the page's own, answered by the compositor for the frame that asks (`where` "panel").

    notify.settle   POST /api/apps/notices/settle (by "user"): the host's `settle_notice`, the instance's
                    `app_notice_settled`; the home has it gone (app_notices.py)"""

from typing import Any


def settle(c: Any, a: dict) -> None:
    """An instance's open notification (`which`: its id, or its key) dismissed by the user, from the list or a pop-up."""
    c.host.settle_notice(str(a["group"]), str(a["id"]), a["which"], by="user")


CALLS = {
    "notify.settle": settle,
}
