"""File activity (apps/file_activity/): which files agents' calls read and changed, found on disk as they ran, and the
change notices before each model call -- a first party app with no panel, its context source run by the agent layer
(galaxia_app.context_source).

    source.py     FileActivity: the context source (its `before_call`: files_changed; its `watched`: activity)
    activity.py   each call's files found on disk and recorded (`file_touched`), as the agents' calls are stored
    changed.py    files_changed: the files a conversation names changed since its last call (`environment_update`)
"""
