"""What native Windows does by means of its own: the size of its memory, and job objects, which
bound a child process and end it with all it started (#833;
docs/decisions/2026-12-25-windows-limits.md). Windows has no process groups, no
``/proc`` and no ``resource``; a job object stands in for all three. It is below every layer,
since the bounded child (``ithax.model``) and the run worker (``ithax.runs``) both use it.

- ``contain(pid)``, in the parent just after a start: a job holds the process and whatever it
  starts from then on. ``end(pid)`` ends them all; so does the end of this process, however it
  comes, because the system closes the job with it. ``memory(pid)`` is what they use now.
- ``limit_this_process``, in a child, first: a job of its own with a limit on the memory it
  commits and on its processor time. Memory past the limit is refused, which Python makes a
  ``MemoryError``; processor time past it ends the child with the status ``OUT_OF_TIME``.

Elsewhere ``contain`` and ``end`` do nothing and ``memory`` knows nothing: process groups do the
work there. The functions that call Windows run in CI's ``windows`` job alone.
"""

from __future__ import annotations

import ctypes
import os
import threading
from ctypes import wintypes
from typing import Any

__all__ = ["OUT_OF_TIME", "contain", "end", "limit_this_process", "memory", "physical_memory"]

#: The status of a process ended at its processor time: STATUS_QUOTA_EXCEEDED, as seen on
#: Windows Server in CI (``test_processor_time_past_the_limit_ends_the_child``).
OUT_OF_TIME = 0xC0000044

_WINDOWS = os.name == "nt"

# Win32 constants, by their names there.
_KILL_ON_JOB_CLOSE = 0x2000
_LIMIT_JOB_MEMORY = 0x200
_LIMIT_JOB_TIME = 0x4
_BASIC_PROCESS_ID_LIST = 3
_EXTENDED_LIMIT_INFORMATION = 9
_PROCESS_TERMINATE_AND_SET_QUOTA = 0x0001 | 0x0100
#: ``OpenProcess``'s error for a process that has ended (ERROR_INVALID_PARAMETER).
_NO_SUCH_PROCESS = 87
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
#: Processor time is counted in units of 100 ns.
_TICKS_PER_SECOND = 10_000_000
#: The most processes of one job whose memory is read; past it the reading is not known.
_MOST_PROCESSES = 1024


class _BasicLimits(ctypes.Structure):
    """``JOBOBJECT_BASIC_LIMIT_INFORMATION``."""

    _fields_ = (
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    )


class _ExtendedLimits(ctypes.Structure):
    """``JOBOBJECT_EXTENDED_LIMIT_INFORMATION``; ``IoInfo`` is six counters."""

    _fields_ = (
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    )


class _ProcessIds(ctypes.Structure):
    """``JOBOBJECT_BASIC_PROCESS_ID_LIST``, with room for ``_MOST_PROCESSES``."""

    _fields_ = (
        ("NumberOfAssignedProcesses", wintypes.DWORD),
        ("NumberOfProcessIdsInList", wintypes.DWORD),
        ("ProcessIdList", ctypes.c_size_t * _MOST_PROCESSES),
    )


class _MemoryCounters(ctypes.Structure):
    """``PROCESS_MEMORY_COUNTERS``."""

    _fields_ = (
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    )


class _MemoryStatus(ctypes.Structure):
    """Windows ``MEMORYSTATUSEX``."""

    _fields_ = (
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    )


#: The jobs of the children this process contains, by the child's process id. A job keeps
#: no id from being used again: whoever contains a child holds its handle until ``end``.
_jobs: dict[int, int] = {}
_lock = threading.Lock()


def physical_memory() -> int | None:
    """The machine's physical memory in bytes (``GlobalMemoryStatusEx``); ``None`` when the call
    fails, or elsewhere than on Windows."""
    status = _MemoryStatus()
    status.dwLength = ctypes.sizeof(_MemoryStatus)
    try:
        # ctypes.windll exists only on Windows; read by name, so that the module is typed anywhere.
        kernel32: Any = getattr(ctypes, "windll").kernel32  # noqa: B009
        if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
    except (AttributeError, OSError):
        return None
    return int(status.ullTotalPhys) or None


def _kernel32() -> Any:  # noqa: ANN401  # pragma: no cover - Windows
    """The system's library, with the types of the functions used here: a handle is as wide as
    a pointer, which ctypes does not assume."""
    library = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)  # noqa: B009
    handle, flag = wintypes.HANDLE, wintypes.BOOL
    for name, result, arguments in (
        ("CreateJobObjectW", handle, (ctypes.c_void_p, wintypes.LPCWSTR)),
        ("SetInformationJobObject", flag, (handle, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)),
        (
            "QueryInformationJobObject",
            flag,
            (handle, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p),
        ),
        ("AssignProcessToJobObject", flag, (handle, handle)),
        ("TerminateJobObject", flag, (handle, wintypes.UINT)),
        ("GetCurrentProcess", handle, ()),
        ("OpenProcess", handle, (wintypes.DWORD, flag, wintypes.DWORD)),
        ("CloseHandle", flag, (handle,)),
        ("K32GetProcessMemoryInfo", flag, (handle, ctypes.c_void_p, wintypes.DWORD)),
    ):
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
    return library


def _failed() -> OSError:  # pragma: no cover - Windows
    """The error of the call that just failed."""
    error: OSError = getattr(ctypes, "WinError")(getattr(ctypes, "get_last_error")())  # noqa: B009
    return error


def _new_job(  # pragma: no cover - Windows
    system: Any,  # noqa: ANN401
    memory_bytes: int | None = None,
    cpu_seconds: int | None = None,
) -> int:
    """A job that ends its processes when its last handle closes, with the limits given."""
    limits = _ExtendedLimits()
    basic = limits.BasicLimitInformation
    basic.LimitFlags = _KILL_ON_JOB_CLOSE
    if memory_bytes is not None:
        basic.LimitFlags |= _LIMIT_JOB_MEMORY
        limits.JobMemoryLimit = memory_bytes
    if cpu_seconds is not None:
        basic.LimitFlags |= _LIMIT_JOB_TIME
        basic.PerJobUserTimeLimit = cpu_seconds * _TICKS_PER_SECOND
    job: int | None = system.CreateJobObjectW(None, None)
    if job is None:
        raise _failed()
    size = ctypes.sizeof(limits)
    if not system.SetInformationJobObject(
        job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), size
    ):
        failed = _failed()
        system.CloseHandle(job)
        raise failed
    return job


def limit_this_process(memory_bytes: int, cpu_seconds: int) -> None:  # pragma: no cover - Windows
    """In a child, first: at most ``memory_bytes`` committed and ``cpu_seconds`` of processor
    time, for it and whatever it starts. The job's handle stays open for the child's life.
    ``OSError`` when the system refuses, so that a child never goes on without its limits."""
    system = _kernel32()
    job = _new_job(system, memory_bytes, cpu_seconds)
    if not system.AssignProcessToJobObject(job, system.GetCurrentProcess()):
        raise _failed()


def contain(pid: int) -> None:
    """In the parent, just after starting ``pid``: it and what it starts end by ``end(pid)``,
    or with this process. One that has ended already, or that the system does not let into a
    job, is not contained, and its memory is not known."""
    if _WINDOWS:  # pragma: no cover - Windows
        system = _kernel32()
        process = system.OpenProcess(_PROCESS_TERMINATE_AND_SET_QUOTA, False, pid)
        if process is None:
            return
        try:
            job = _new_job(system)
            if not system.AssignProcessToJobObject(job, process):
                system.CloseHandle(job)
                return
        except OSError:
            return
        finally:
            system.CloseHandle(process)
        with _lock:
            _jobs[pid] = job


def end(pid: int) -> None:
    """Ends ``pid``, where it is contained, and everything it started; again does nothing."""
    with _lock:
        job = _jobs.pop(pid, None)
    if job is not None:  # pragma: no cover - Windows
        system = _kernel32()
        system.TerminateJobObject(job, 1)
        system.CloseHandle(job)


def memory(pid: int) -> int | None:
    """The resident memory in bytes of the contained ``pid`` and everything it started;
    ``None`` where it is not contained or cannot be read."""
    with _lock:
        job = _jobs.get(pid)
        if job is None:
            return None
        return _job_memory(_kernel32(), job)  # pragma: no cover - Windows


def _job_memory(system: Any, job: int) -> int | None:  # noqa: ANN401  # pragma: no cover - Windows
    found = _ProcessIds()
    size = ctypes.sizeof(found)
    if not system.QueryInformationJobObject(
        job, _BASIC_PROCESS_ID_LIST, ctypes.byref(found), size, None
    ):
        return None  # as for more than ``_MOST_PROCESSES``
    total = 0
    for pid in found.ProcessIdList[: found.NumberOfProcessIdsInList]:
        process = system.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if process is None:
            if getattr(ctypes, "get_last_error")() == _NO_SUCH_PROCESS:  # noqa: B009
                continue  # it has ended
            return None
        counters = _MemoryCounters(cb=ctypes.sizeof(_MemoryCounters))
        read = system.K32GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb)
        system.CloseHandle(process)
        if not read:
            return None  # never a total that leaves one out
        total += counters.WorkingSetSize
    return total
