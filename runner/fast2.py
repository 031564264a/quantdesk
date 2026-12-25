"""本番の単位の 2 つ目の組（qd-runner-fast2）の入口。中身は runner.py と同じで、RUNNER_FAST_GROUP=2 で動く。

別のファイルにしてあるのは、組分けのコミットを戻したときのため：このファイルが無くなり、systemd が古い runner.py をこの組として動かすことがない
（古い runner.py は組分けを知らず、本番の単位を全部動かして二重になる）。notes/2026-12-25-runner-fast-split.md
"""
import os
import sys

if os.environ.get("RUNNER_FAST_ONLY") != "1" or os.environ.get("RUNNER_FAST_GROUP") != "2":
    sys.exit("RUNNER_FAST_ONLY=1 と RUNNER_FAST_GROUP=2 が要る")
import runner  # noqa: E402

if not hasattr(runner, "Own"):
    sys.exit("runner.py が組分けを知らない版")
if __name__ == "__main__":
    runner.main()
