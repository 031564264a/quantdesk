"""Windows の PC でもテストを動かすための準備（12-22）。サーバー（Linux）では何もしない。
fcntl（二重起動を防ぐ鍵）は Linux にしか無い。Windows のテストの間だけ、何もしない代わりを入れる。本番のコードは変えない。"""
import sys
import types

try:
    import fcntl  # noqa: F401
except ImportError:
    m = types.ModuleType("fcntl")
    m.LOCK_SH, m.LOCK_EX, m.LOCK_NB, m.LOCK_UN = 1, 2, 4, 8
    m.flock = lambda fd, op: None
    sys.modules["fcntl"] = m
