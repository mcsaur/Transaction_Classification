"""The program's own folder, which other users of the computer cannot read (Security, section 4)."""

import sys
from pathlib import Path

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes


def create_private_folder(folder: Path) -> None:
    """Create the folder, or correct its permissions if it exists. Raise OSError if that fails."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    # On Windows, Python gives exactly this mode a meaning: the folder does not take over the
    # permissions of its parent, which other users of the computer can have.
    folder.mkdir(mode=0o700, exist_ok=True)
    _protect(folder)


if sys.platform != "win32":

    def _protect(folder: Path) -> None:
        folder.chmod(0o700)

else:
    # Python cannot change these permissions, and the tool icacls would have to open the folder
    # for a moment before it can close it. This replaces them in one step, also for the files in it.
    _TOKEN_QUERY = 0x0008
    _TOKEN_USER = 1
    _SDDL_VERSION = 1
    _FOLDER_OR_FILE = 1
    _PERMISSIONS = 0x00000004
    _NOT_FROM_THE_PARENT = 0x80000000

    def _protect(folder: Path) -> None:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        # Full access for the system (SY), administrators (BA) and this user. Nobody else.
        allowed = "".join(f"(A;OICI;FA;;;{who})" for who in ("SY", "BA", _user_id(advapi32)))
        descriptor = ctypes.c_void_p()
        _check(
            advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                f"D:P{allowed}", _SDDL_VERSION, ctypes.byref(descriptor), None
            )
        )
        try:
            present, defaulted = wintypes.BOOL(), wintypes.BOOL()
            permissions = ctypes.c_void_p()
            _check(
                advapi32.GetSecurityDescriptorDacl(
                    descriptor,
                    ctypes.byref(present),
                    ctypes.byref(permissions),
                    ctypes.byref(defaulted),
                )
            )
            error = advapi32.SetNamedSecurityInfoW(
                ctypes.c_wchar_p(str(folder)),
                _FOLDER_OR_FILE,
                wintypes.DWORD(_PERMISSIONS | _NOT_FROM_THE_PARENT),
                None,
                None,
                permissions,
                None,
            )
            if error:
                raise ctypes.WinError(error)
        finally:
            _free(descriptor)

    def _user_id(advapi32: ctypes.WinDLL) -> str:
        """Return the Windows ID of the user who runs the program."""
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        token = wintypes.HANDLE()
        process = wintypes.HANDLE(kernel32.GetCurrentProcess())
        _check(advapi32.OpenProcessToken(process, _TOKEN_QUERY, ctypes.byref(token)))
        try:
            size = wintypes.DWORD()
            # The first call only asks how much space the answer needs.
            advapi32.GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(size))
            answer = ctypes.create_string_buffer(size.value)
            _check(
                advapi32.GetTokenInformation(token, _TOKEN_USER, answer, size, ctypes.byref(size))
            )
            user = ctypes.c_void_p.from_buffer(answer)  # the answer starts with this pointer
            text = wintypes.LPWSTR()
            _check(advapi32.ConvertSidToStringSidW(user, ctypes.byref(text)))
            try:
                return str(text.value)
            finally:
                _free(text)
        finally:
            kernel32.CloseHandle(token)

    def _free(memory: ctypes.c_void_p | wintypes.LPWSTR) -> None:
        ctypes.WinDLL("kernel32").LocalFree(ctypes.cast(memory, ctypes.c_void_p))

    def _check(worked: int) -> None:
        if not worked:
            raise ctypes.WinError(ctypes.get_last_error())
