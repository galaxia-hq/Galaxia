"""The stub's stand-in for a harness (stub/__init__.py): what runs where GALAXIA_STUB_HARNESS=1, given

    stand_in.py --gatherer <group> [--channel <channel>] <harness> <its arguments>

It starts nothing and reaches nothing: it says what it was given -- a JSON line {argv, cwd, harness, at} on
$GALAXIA_STUB_LOG, if set, then each message or what is typed -- and behaves as its harness enough for the platform:

    in a terminal   it says it stands in, then draws its harness's message box, empty, the cursor in it (Claude Code's
                    rules above and below, codex's and agy's prompt), so a message is typed into it as into the
                    harness's; what is typed is echoed under it ("[got ...]"), the box drawn again; resized, it clears
                    its screen and says its size. Ctrl-D, or its terminal closed, ends it
    headless        each line on its input a message (Claude Code's stream-json, or codex exec's text), answered after
                    $GALAXIA_STUB_DELAY seconds (none by default) as its harness ends a turn: Claude Code's assistant
                    and result lines; codex's thread.started, its answer, turn.completed. It ends with its input

Standard library only, on any Python: it is run as a script."""

import json
import os
import sys
import time
import uuid


def main(argv):
    args, group, channel = list(argv), None, None
    while args and args[0] in ("--gatherer", "--channel", "--quiet"):
        flag = args.pop(0)
        if flag == "--quiet":
            continue
        value = args.pop(0) if args else None
        group, channel = (value, channel) if flag == "--gatherer" else (group, value)
    harness = args.pop(0) if args else "claude"
    log_path = os.environ.get("GALAXIA_STUB_LOG")
    log = open(log_path, "a", encoding="utf-8") if log_path else None

    def say(**what):
        if log is not None:
            log.write(json.dumps(what) + "\n")
            log.flush()

    say(argv=list(argv), harness=harness, group=group, channel=channel, cwd=os.getcwd(), at=time.time())
    delay = float(os.environ.get("GALAXIA_STUB_DELAY") or 0)
    headless = "-p" in args or (harness == "codex" and "exec" in args)
    if not headless and os.isatty(0):
        return terminal(harness, say)
    if harness == "codex":
        thread = next((args[i + 1] for i, a in enumerate(args[:-1]) if a == "resume"), None) or str(uuid.uuid4())
        text = sys.stdin.read()
        say(message=text)
        time.sleep(delay)
        for event in ({"type": "thread.started", "thread_id": thread},
                      {"type": "item.completed", "item": {"type": "agent_message", "text": "ok"}},
                      {"type": "turn.completed", "usage": {}}):
            print(json.dumps(event), flush=True)
        return 0
    for line in sys.stdin:
        try:
            message = json.loads(line)["message"]["content"]
        except (ValueError, KeyError, TypeError):
            message = line.rstrip("\n")
        say(message=message)
        time.sleep(delay)
        print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}}), flush=True)
        print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "ok"}), flush=True)
    return 0


def terminal(harness, say):
    import signal
    import termios
    import tty
    tty.setraw(0, termios.TCSANOW)           # what was typed before it ran kept, not flushed
    if harness == "claude":
        box = ("\x1b[2K" + "─" * 30 + "\r\n\x1b[2K❯ \r\n\x1b[2K" + "─" * 30 + "\x1b[1A\x1b[3G").encode()
    else:
        box = "\x1b[2K› \r\n\x1b[2K\r\n\x1b[2K  status\x1b[2A\x1b[3G".encode()

    def size():
        return "%dx%d" % tuple(os.get_terminal_size(0))

    signal.signal(signal.SIGWINCH, lambda *_: os.write(1, ("\x1b[2J[resized %s]\r\n" % size()).encode() + box))
    os.write(1, ("the stub, standing in for %s (%s)\r\n" % (harness, size())).encode() + box)
    while True:
        try:
            got = os.read(0, 1024)
        except InterruptedError:
            continue
        if not got or got == b"\x04":
            return 0
        say(typed=got.decode("utf-8", "replace"))
        os.write(1, b"[got " + got.replace(b"\x1b", b"ESC") + b"]\r\n" + box)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
