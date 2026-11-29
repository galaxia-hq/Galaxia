"""The platform's writes of events (DESIGN.md, "Steps 16-21", 3.3 and 3.5, "App events"): an app's events and the
host's records of its instances, once the host has checked the app may write them (app_host.py), go to the home's log
service -- not through the agent layer -- by core's writes by group (galaxia/core/log/writes.py: the types declared
first, an event's own type and properties declared on the way). A group with no log yet is NoLog, and its writes are
held; one the service could not be reached for says LOG_DOWN, and the host holds it and tries again.

    EventsLog(home)          .insert(group, events, properties, types)   (NoLog, NotWritten)
                             .has_log(group), .one_log()
"""

from galaxia.core.log.writes import LOG_DOWN, NO_LOG, NoLog, NotWritten, Writes, plain_type  # noqa: F401

EventsLog = Writes
_plain_type = plain_type          # (application_layer/testing's)
