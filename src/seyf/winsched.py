"""One Windows scheduled task that wakes Seyf every half hour, with no administrator rights.

It runs as the signed-in user, because the keys are in that user's Credential Manager.
It also runs while the screen is locked, but not after signing out.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

TASK = "Seyf Backup"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _command() -> tuple[str, str]:
    if getattr(sys, "frozen", False):
        return sys.executable, "run --due"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return str(pythonw if pythonw.exists() else sys.executable), "-m seyf run --due"


def task_xml() -> str:
    program, arguments = _command()
    user = escape(f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Makes the backups that are due in Seyf.</Description></RegistrationInfo>
  <Triggers><TimeTrigger><StartBoundary>2026-01-01T00:00:00</StartBoundary><Enabled>true</Enabled>
    <Repetition><Interval>PT30M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
  </TimeTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{user}</UserId><LogonType>InteractiveToken</LogonType>
    <RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT6H</ExecutionTimeLimit></Settings>
  <Actions Context="Author"><Exec><Command>{escape(program)}</Command><Arguments>{arguments}</Arguments></Exec></Actions>
</Task>"""


def _schtasks(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *args], capture_output=True, text=True, errors="replace", timeout=30, creationflags=NO_WINDOW)


def available() -> bool:
    """Not with SEYF_HOME (demo, tests): the task would run without it and look at the real settings."""
    return sys.platform == "win32" and not os.environ.get("SEYF_HOME")


def installed() -> bool:
    """Whether the task is there and starts this copy of Seyf, not one that was moved or removed."""
    if not available():
        return False
    found = _schtasks("/Query", "/TN", TASK, "/XML")
    return found.returncode == 0 and escape(_command()[0]) in found.stdout


def install() -> None:
    if not available():
        raise RuntimeError("This copy of Seyf cannot use the Windows schedule.")
    fd, name = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        Path(name).write_text(task_xml(), encoding="utf-16")
        result = _schtasks("/Create", "/F", "/TN", TASK, "/XML", name)
    finally:
        os.unlink(name)
    if result.returncode:
        raise RuntimeError(f"Windows did not accept the schedule: {(result.stderr or result.stdout).strip()}")


def remove() -> None:
    if available():
        _schtasks("/Delete", "/F", "/TN", TASK)
