"""A notification area (tray) icon with a menu, using the Win32 API directly."""

import ctypes
import threading
from ctypes import wintypes as w

import log

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WINDOW_CLASS = "DCS-Discord-Tray"
WM_DESTROY, WM_CLOSE, WM_NULL = 0x0002, 0x0010, 0x0000
WM_LBUTTONUP, WM_RBUTTONUP, WM_APP = 0x0202, 0x0205, 0x8000
WM_TRAY = WM_APP + 1  # mouse events on the icon
WM_SHOW = WM_APP + 2  # sent by a second copy of the app
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
MF_STRING, MF_CHECKED = 0x0, 0x8
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x2, 0x80, 0x100
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
SM_CXSMICON, SM_CYSMICON = 49, 50

WNDPROC = ctypes.WINFUNCTYPE(w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                ("lpszClassName", w.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT),
                ("uCallbackMessage", w.UINT), ("hIcon", w.HICON), ("szTip", w.WCHAR * 128),
                ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256),
                ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", w.HICON)]


def _declare(dll, name, restype, *argtypes):
    function = getattr(dll, name)
    function.restype, function.argtypes = restype, argtypes


_declare(kernel32, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
_declare(user32, "RegisterClassW", w.ATOM, ctypes.POINTER(WNDCLASSW))
_declare(user32, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int,
         ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
_declare(user32, "DefWindowProcW", w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_declare(user32, "DestroyWindow", w.BOOL, w.HWND)
_declare(user32, "PostQuitMessage", None, ctypes.c_int)
_declare(user32, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_declare(user32, "FindWindowW", w.HWND, w.LPCWSTR, w.LPCWSTR)
_declare(user32, "GetMessageW", w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
_declare(user32, "TranslateMessage", w.BOOL, ctypes.POINTER(w.MSG))
_declare(user32, "DispatchMessageW", w.LPARAM, ctypes.POINTER(w.MSG))
_declare(user32, "RegisterWindowMessageW", w.UINT, w.LPCWSTR)
_declare(user32, "LoadImageW", w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT)
_declare(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
_declare(user32, "CreatePopupMenu", w.HMENU)
_declare(user32, "AppendMenuW", w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR)
_declare(user32, "DestroyMenu", w.BOOL, w.HMENU)
_declare(user32, "GetCursorPos", w.BOOL, ctypes.POINTER(w.POINT))
_declare(user32, "SetForegroundWindow", w.BOOL, w.HWND)
_declare(user32, "TrackPopupMenu", w.BOOL, w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
         w.HWND, w.LPVOID)
_declare(shell32, "Shell_NotifyIconW", w.BOOL, w.DWORD, ctypes.POINTER(NOTIFYICONDATAW))


def show_running_copy():
    """Ask an already running app to open its window."""
    window = user32.FindWindowW(WINDOW_CLASS, None)
    if window:
        user32.PostMessageW(window, WM_SHOW, 0, 0)


class TrayIcon:
    """Runs on its own thread.

    menu() returns [(label, callback)], with True as a third part for a ticked item. on_click is a left click on the icon; on_show is a second
    copy of the app asking for the window.
    """

    def __init__(self, icon_path, menu, on_click, on_show):
        self.icon_path = str(icon_path)
        self.menu = menu
        self.on_click = on_click
        self.on_show = on_show
        self.tooltip = "DCS-Discord"
        self.window = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        self._ready.wait(5)

    def stop(self):
        if self.window:
            user32.PostMessageW(self.window, WM_CLOSE, 0, 0)
        self._thread.join(2)

    def set_tooltip(self, text):
        self.tooltip = text[:127]
        if self.window:
            self._notify(NIM_MODIFY)

    def _notify(self, action):
        data = NOTIFYICONDATAW(cbSize=ctypes.sizeof(NOTIFYICONDATAW), hWnd=self.window, uID=1,
                               uFlags=NIF_MESSAGE | NIF_ICON | NIF_TIP, uCallbackMessage=WM_TRAY,
                               hIcon=self._icon, szTip=self.tooltip)
        return shell32.Shell_NotifyIconW(action, ctypes.byref(data))

    def _open_menu(self):
        menu = user32.CreatePopupMenu()
        callbacks = {}
        for number, (label, callback, *ticked) in enumerate(self.menu(), start=1):
            user32.AppendMenuW(menu, MF_CHECKED if any(ticked) else MF_STRING, number, label)
            callbacks[number] = callback
        point = w.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(self.window)  # otherwise the menu does not close on an outside click
        chosen = user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD,
                                       point.x, point.y, 0, self.window, None)
        user32.PostMessageW(self.window, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)
        if callbacks.get(chosen):
            try:
                callbacks[chosen]()
            except Exception as error:  # there is no console for the traceback to go to
                log.show(f"That menu action failed: {error!r}")
                self.on_show()

    def _handle(self, window, message, wparam, lparam):
        if message == WM_TRAY:
            if lparam == WM_LBUTTONUP:
                self.on_click()
            elif lparam == WM_RBUTTONUP:
                self._open_menu()
        elif message == WM_SHOW:
            self.on_show()
        elif message == self._taskbar_created:  # Explorer restarted and forgot the icon
            self._notify(NIM_ADD)
        elif message == WM_CLOSE:
            self._notify(NIM_DELETE)
            user32.DestroyWindow(window)
        elif message == WM_DESTROY:
            user32.PostQuitMessage(0)
        else:
            return user32.DefWindowProcW(window, message, wparam, lparam)
        return 0

    def _run(self):
        instance = kernel32.GetModuleHandleW(None)
        self._proc = WNDPROC(self._handle)  # kept alive as long as the window
        window_class = WNDCLASSW(lpfnWndProc=self._proc, hInstance=instance, lpszClassName=WINDOW_CLASS)
        user32.RegisterClassW(ctypes.byref(window_class))
        self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        # the size made for the notification area, rather than a larger one scaled down
        self._icon = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, user32.GetSystemMetrics(SM_CXSMICON),
                                       user32.GetSystemMetrics(SM_CYSMICON), LR_LOADFROMFILE)
        self.window = user32.CreateWindowExW(0, WINDOW_CLASS, "DCS-Discord", 0, 0, 0, 0, 0,
                                             None, None, instance, None)
        self.added = bool(self._notify(NIM_ADD))
        self._ready.set()

        message = w.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
        self.window = None
