# A stand-in harness for terminal_speed.py: in a terminal, echoes what is typed at once ("[got <it>]"), and on "F<n>"
# prints n bytes of text in 64 KiB writes, then "[done <n>]". Elsewhere (`ag home ...`, `ag new ...`) as the sessions'
# tests' fake ag.
import json, os, sys
if sys.argv[1:3] == ["home", "insert"]:
    print("{}"); sys.exit(0)
if sys.argv[1:2] == ["home"]:
    sys.exit(0)
if sys.argv[1:2] == ["new"]:
    os.makedirs(os.path.join(os.environ["AG_HOME"], "gatherers", sys.argv[2]), exist_ok=True)
    open(os.path.join(os.environ["AG_HOME"], "gatherers", sys.argv[2], "gatherer.toml"), "w").write('policy = "p"\n')
    sys.exit(0)
if "-p" not in sys.argv:
    import tty
    tty.setraw(0)
    os.write(1, b"fake terminal ready\r\n")
    line = (b"x" * 78) + b"\r\n"
    while True:
        got = os.read(0, 1024)
        if not got or got == b"\x04":
            sys.exit(0)
        if got.startswith(b"F"):
            n = int(got[1:].decode() or "1000000")
            block = line * (65536 // len(line))
            sent = 0
            while sent < n:
                os.write(1, block)
                sent += len(block)
            os.write(1, b"[done %d]\r\n" % n)
        else:
            os.write(1, b"[got " + got + b"]\r\n")
for line in sys.stdin:
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "ok"}), flush=True)
