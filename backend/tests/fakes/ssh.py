"""FakeSSH —— 内存文件系统版 asyncssh 替身。

sync_to_worker / run_on_worker 都在函数内部 `import asyncssh`，
因此测试只需 `monkeypatch.setitem(sys.modules, "asyncssh", fake)` 即可接管，
无需真实 Worker 主机。

记录内容：写入的远端路径、执行的 shell 命令、写入的文件内容。
"""
from __future__ import annotations

import types


class _FakeFile:
    def __init__(self, fs: dict, path: str):
        self._fs, self._path = fs, path
        self._buf = ""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self._fs[self._path] = self._buf
        return False

    async def write(self, content):
        self._buf += content
        return len(content)

    async def read(self):
        return self._fs.get(self._path, "")


class _Open:
    """让 `async with await sftp.open(...)` 可用。"""

    def __init__(self, file: _FakeFile):
        self._file = file

    def __await__(self):
        async def _c():
            return self._file
        return _c().__await__()


class _FakeSFTP:
    def __init__(self, fs: dict):
        self._fs = fs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def open(self, path, mode="w"):
        return _Open(_FakeFile(self._fs, path))


class _RunResult:
    def __init__(self, exit_status=0, stdout="", stderr=""):
        self.exit_status, self.stdout, self.stderr = exit_status, stdout, stderr


class _FakeConnection:
    def __init__(self, fs: dict, commands: list, run_result: _RunResult):
        self._fs, self.commands, self._run_result = fs, commands, run_result

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def start_sftp_client(self):
        return _FakeSFTP(self._fs)

    async def run(self, cmd, check=False, timeout=None, **kw):
        self.commands.append(cmd)
        if check and self._run_result.exit_status != 0:
            raise RuntimeError(f"command failed: {cmd}")
        return self._run_result


class FakeSSH:
    """一个可直接塞进 sys.modules['asyncssh'] 的假模块。"""

    def __init__(self, run_exit_status: int = 0, run_stdout: str = "", run_stderr: str = ""):
        self.fs: dict[str, str] = {}
        self.commands: list[str] = []
        self._result = _RunResult(run_exit_status, run_stdout, run_stderr)
        self.connect_calls: list[dict] = []

    def connect(self, host, **kw):
        self.connect_calls.append({"host": host, **kw})
        return _FakeConnection(self.fs, self.commands, self._result)

    def as_module(self) -> types.ModuleType:
        m = types.ModuleType("asyncssh")
        m.connect = self.connect
        return m
