"""Exercise the packaged Win32 browser and its native Save As dialog in Actions."""
import ctypes as ct
from ctypes import wintypes as wt
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
from page_directory import page_directory
from threading import Thread
from time import monotonic, sleep
import webapp
import viewport

if sys.platform != 'win32' or os.getenv('GITHUB_ACTIONS') != 'true':
    raise SystemExit('Requires a disposable Windows Actions runner')

user = ct.WinDLL('user32', use_last_error=True)
kernel = ct.WinDLL('kernel32', use_last_error=True)
kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel.OpenProcess.restype = wt.HANDLE
kernel.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
kernel.CloseHandle.argtypes = [wt.HANDLE]
kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD)]
enum_proc = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user.EnumWindows.argtypes = [enum_proc, wt.LPARAM]
user.EnumChildWindows.argtypes = [wt.HWND, enum_proc, wt.LPARAM]
user.GetWindowThreadProcessId.argtypes = [wt.HWND, ct.POINTER(wt.DWORD)]
user.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ct.c_int]
user.GetClientRect.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
user.GetDlgItem.argtypes = [wt.HWND, ct.c_int]
user.GetDlgItem.restype = wt.HWND
user.GetDlgCtrlID.argtypes = [wt.HWND]
user.IsWindowVisible.argtypes = [wt.HWND]
user.IsWindowEnabled.argtypes = [wt.HWND]
user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
                                     wt.UINT, wt.UINT, ct.POINTER(ct.c_size_t)]
user.SendMessageTimeoutW.restype = wt.LPARAM
WM_SETTEXT, WM_GETTEXT, WM_CLOSE, WM_KEYDOWN, WM_CHAR, BM_CLICK = 12, 13, 16, 256, 258, 245
IDOK, IDCANCEL, IDYES = 1, 2, 6
payload = bytes(range(256)) * 512


def send(hwnd, msg, wparam, buffer):
    result = ct.c_size_t()
    if not user.SendMessageTimeoutW(hwnd, msg, wparam, ct.addressof(buffer), 2, 3000, ct.byref(result)):
        raise ct.WinError(ct.get_last_error())
    return result.value


def text(hwnd):
    buf = ct.create_unicode_buffer(1024)
    send(hwnd, WM_GETTEXT, len(buf), buf)
    return buf.value


def post(hwnd, msg, key=0):
    if not hwnd or not user.PostMessageW(hwnd, msg, key, 0):
        raise ct.WinError(ct.get_last_error())


def windows(parent, kind):
    found = []

    @enum_proc
    def collect(hwnd, _):
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        if pid.value == app.pid and user.IsWindowVisible(hwnd):
            name = ct.create_unicode_buffer(128)
            user.GetClassNameW(hwnd, name, len(name))
            if name.value == kind:
                found.append(hwnd)
        return True

    if parent:
        user.EnumChildWindows(parent, collect, 0)
    else:
        user.EnumWindows(collect, 0)
    return found


def wait(label, condition, timeout=25):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if app.poll() is not None:
            raise RuntimeError((label, 'Browser exited', app.returncode))
        result = condition()
        if result:
            return result
        sleep(0.15)
    raise TimeoutError((label, [text(h) for h in windows(None, '#32770')]))


def find(parent, kind, label):
    return wait(label, lambda: next((h for h in windows(parent, kind) if label in text(h)), None))


def visible_page():
    owners = set()

    @enum_proc
    def collect(hwnd, _):
        pid = wt.DWORD()
        if user.IsWindowVisible(hwnd) and user.GetWindowThreadProcessId(hwnd, ct.byref(pid)):
            if pid.value != app.pid:
                owners.add(pid.value)
        return True

    user.EnumChildWindows(main, collect, 0)
    return next(iter(owners)) if len(owners) == 1 else None


def security_entries(path, label=False):
    # Inspect only runner-owned fixtures. Never print discretionary entries,
    # which may contain account identifiers.
    api = ct.WinDLL("advapi32", use_last_error=True)
    ptr = ct.c_void_p
    api.GetNamedSecurityInfoW.argtypes = [wt.LPWSTR, wt.DWORD, wt.DWORD, ptr, ptr, ptr,
                                         ct.POINTER(ptr), ct.POINTER(ptr)]
    api.GetAce.argtypes = [ptr, wt.DWORD, ct.POINTER(ptr)]
    api.IsWellKnownSid.argtypes = [ptr, wt.DWORD]
    kernel.LocalFree.argtypes = [ptr]
    kernel.LocalFree.restype = ptr
    acl, descriptor = ptr(), ptr()
    error = api.GetNamedSecurityInfoW(str(path), 1, 16 if label else 4, None, None,
                                      None if label else ct.byref(acl),
                                      ct.byref(acl) if label else None, ct.byref(descriptor))
    if error:
        raise ct.WinError(error)
    try:
        if not acl.value:
            return ()
        entries = []
        # ACL.AceCount follows the revision, reserved byte and size.
        for i in range(wt.WORD.from_address(acl.value+4).value):
            entry = ptr()
            assert api.GetAce(acl, i, ct.byref(entry))
            if label:
                if ct.c_ubyte.from_address(entry.value).value == 17:  # SYSTEM_MANDATORY_LABEL_ACE
                    entries.append(bool(api.IsWellKnownSid(entry.value+8, 66)))
            else:
                entries.append(ct.string_at(entry, wt.WORD.from_address(entry.value+2).value))
        return tuple(entries)
    finally:
        kernel.LocalFree(descriptor)


def low_label(path):
    return security_entries(path, label=True) == (True,)


def file_dacl(path):
    # Snapshot the file's DACL independently of the named ACL query. Compare
    # the complete descriptor in memory, never log its account identifiers.
    read = ct.WinDLL('advapi32', use_last_error=True).GetFileSecurityW
    read.argtypes = [wt.LPCWSTR, wt.DWORD, wt.LPVOID, wt.DWORD, ct.POINTER(wt.DWORD)]
    size = wt.DWORD()
    if read(str(path), 4, None, 0, ct.byref(size)) or ct.get_last_error() != 122:
        raise ct.WinError(ct.get_last_error())
    data = ct.create_string_buffer(size.value)
    if not read(str(path), 4, data, len(data), ct.byref(size)):
        raise ct.WinError(ct.get_last_error())
    return data.raw[:size.value]


def check_retained_file(path, before, *, alias=False):
    inode, descriptor, label, entries = before
    assert os.path.samestat(inode, path.stat()), path.name
    assert descriptor == file_dacl(path), path.name
    assert label == security_entries(path, label=True) and not low_label(path), path.name
    current = security_entries(path)
    if current == entries:
        return
    # When only one parent receives a new inheritable grant, the named query
    # can report a different INHERITED_ACE bit through the second hard link.
    # The file DACL above and the view through its original name must match
    # byte-for-byte. Keep every other flag, mask, SID and the entry order.
    def without_inherited(ace):
        return ace[:1] + bytes([ace[1] & ~0x10]) + ace[2:]
    assert alias and list(map(without_inherited, current)) == list(map(without_inherited, entries)), path.name
    print('Only INHERITED_ACE changed in the alias view, file DACL unchanged', flush=True)


def website_grants(path):
    # ACCESS_ALLOWED_ACE, null authority and MMB storage tag, format 1.
    return sum(item[0] == 0 and item[10:20] == bytes(6)+b'\x01BMM'
               for item in security_entries(path))


def simulate_earlier_install(*paths):
    # Remove both new permissions on actual browser-generated samples.
    # Reset the directory before resetting files that inherit from it.
    assert paths[0].is_dir() and paths[0].name == 'LocalStorage'
    assert all(low_label(path) and website_grants(path) == (2 if path.is_dir() else 1) for path in paths)
    for path in paths:
        subprocess.run(['icacls', str(path), '/reset'], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(['icacls', str(path), '/setintegritylevel', 'M'],
                       check=True, stdout=subprocess.DEVNULL)
        assert not low_label(path) and not website_grants(path)


def reject_invalid_lock(name, linked):
    with page_directory(seed_profile=True) as temp:
        root = Path(temp) / 'MyMiniBrowser' / 'LocalStorage'
        root.mkdir(parents=True)
        lock = root / name
        sample = root.parent / 'sample' if linked else lock
        contents = b'' if linked else b'unrelated data'
        sample.write_bytes(contents)
        if linked:
            os.link(sample, lock)
        assert not low_label(sample) and not low_label(root)
        run = subprocess.run([str(Path(sys.argv[1]).resolve()), '--check'], cwd=temp,
                             env=dict(os.environ, LOCALAPPDATA=temp), timeout=30)
        log = (Path(temp) / 'gui-check.log').read_bytes()
        assert run.returncode == 16 and b'Cannot prepare page storage' in log
        assert b'Started renderer' not in log and b'Shared browser data' not in log
        assert lock.samefile(sample) and lock.read_bytes() == contents
        assert not low_label(sample) and not low_label(root)
        print('Win32 rejected invalid storage lock before page launch', name, flush=True)


def check_page_rights(handle, pid):
    # Inspect the actual packaged renderer as well as the launcher fixture.
    # Do not print account names, SIDs or token contents.
    class Group(ct.Structure):
        _fields_ = [("sid", wt.LPVOID), ("attributes", wt.DWORD)]

    class Luid(ct.Structure):
        _fields_ = [("low", wt.DWORD), ("high", wt.LONG)]

    class Privilege(ct.Structure):
        _fields_ = [("luid", Luid), ("attributes", wt.DWORD)]

    api = ct.WinDLL("advapi32", use_last_error=True)
    api.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ct.POINTER(wt.HANDLE)]
    api.GetTokenInformation.argtypes = [wt.HANDLE, wt.DWORD, wt.LPVOID, wt.DWORD, ct.POINTER(wt.DWORD)]
    api.LookupPrivilegeValueW.argtypes = [wt.LPCWSTR, wt.LPCWSTR, ct.POINTER(Luid)]
    api.IsWellKnownSid.argtypes = [wt.LPVOID, wt.DWORD]
    token = wt.HANDLE()
    assert api.OpenProcessToken(handle, 8, ct.byref(token))  # TOKEN_QUERY only

    def entries(kind, item):
        class List(ct.Structure):
            _fields_ = [("count", wt.DWORD), ("items", item * 1)]

        size = wt.DWORD()
        assert not api.GetTokenInformation(token, kind, None, 0, ct.byref(size))
        assert ct.get_last_error() == 122 and size.value >= ct.sizeof(wt.DWORD)
        data = ct.create_string_buffer(size.value)
        assert api.GetTokenInformation(token, kind, data, len(data), ct.byref(size))
        count = wt.DWORD.from_buffer(data).value
        if count:
            assert List.items.offset + count*ct.sizeof(item) <= size.value
            yield from (item * count).from_buffer(data, List.items.offset)

    try:
        api.EqualSid.argtypes = [wt.LPVOID, wt.LPVOID]
        length = wt.DWORD()
        api.GetTokenInformation(token, 1, None, 0, ct.byref(length))  # TokenUser
        raw = ct.create_string_buffer(length.value)
        assert api.GetTokenInformation(token, 1, raw, len(raw), ct.byref(length))
        account = Group.from_buffer(raw).sid
        restricted = 0
        for group in entries(11, Group):  # TokenRestrictedSids
            assert not api.EqualSid(account, group.sid)
            restricted += 1
        assert restricted >= 5, 'Missing restricted SID list'
        for group in entries(2, Group):  # TokenGroups, WinBuiltinAdministratorsSid
            if api.IsWellKnownSid(group.sid, 26):
                assert group.attributes & 0x10 and not group.attributes & 4  # deny-only
        # TOKEN_MANDATORY_LABEL starts with SID_AND_ATTRIBUTES. Keep its
        # backing buffer alive while checking the mandatory SID.
        length = wt.DWORD()
        api.GetTokenInformation(token, 25, None, 0, ct.byref(length))  # TokenIntegrityLevel
        assert length.value >= ct.sizeof(Group)
        raw = ct.create_string_buffer(length.value)
        assert api.GetTokenInformation(token, 25, raw, len(raw), ct.byref(length))
        assert api.IsWellKnownSid(Group.from_buffer(raw).sid, 66), 'Expected WinLowLabelSid'
        traverse = Luid()
        assert api.LookupPrivilegeValueW(None, "SeChangeNotifyPrivilege", ct.byref(traverse))
        for priv in entries(3, Privilege):  # TokenPrivileges
            if priv.attributes & 2:
                assert (priv.luid.low, priv.luid.high) == (traverse.low, traverse.high)
        print("Packaged renderer restricted SIDs exclude user, low integrity verified", pid, flush=True)
    finally:
        kernel.CloseHandle(token)


def page_handle(handles, pid, terminate=False):
    # Keep handles open across process death to rule out PID reuse. Only the
    # visible web control in our own ephemeral browser may be stopped.
    assert pid and pid != app.pid and visible_page() == pid
    handle = kernel.OpenProcess(0x100000 | 0x1000 | int(terminate), False, pid)
    if not handle:
        raise ct.WinError(ct.get_last_error())
    handles.callback(kernel.CloseHandle, handle)
    image = ct.create_unicode_buffer(32768)
    size = wt.DWORD(len(image))
    assert kernel.QueryFullProcessImageNameW(handle, 0, image, ct.byref(size))
    assert Path(image.value).samefile(sys.argv[1])
    check_page_rights(handle, pid)
    return handle


def recover_page(handles, first, basket, original):
    post(user.GetDlgItem(main, 111), BM_CLICK)
    wait('new tab', lambda: '新标签页' in text(main))
    second = wait('second renderer', visible_page)
    assert first != second
    worker = page_handle(handles, second, terminate=True)
    address = f'http://127.0.0.1:{server.server_port}/recover'
    assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(address))
    post(field, WM_KEYDOWN, 13)
    wait('second document', lambda: 'Visit-1' in text(main) and text(field) == address)
    assert kernel.TerminateProcess(worker, 71)
    assert kernel.WaitForSingleObject(worker, 5000) == 0
    retry = wait('crash panel', lambda: '页面已退出' in text(main) and
                 text(field) == address and find(main, 'Button', '重新访问'))
    assert visible_page() is None
    post(main, 0x111, 113)  # Same cycle command as Ctrl+Tab.
    wait('first page retained', lambda: visible_page() == first and text(field) == basket and
         webapp.title in text(main))
    back = user.GetDlgItem(main, 100)
    assert back and user.IsWindowEnabled(back)
    post(back, BM_CLICK)
    wait('surviving popstate handler', lambda: 'Items-back' in text(main) and text(field) == original)
    print('Win32 same-document history verified Items-back', original, flush=True)
    post(main, 0x111, 113)
    wait('failed tab retained', lambda: user.IsWindowVisible(retry) and text(field) == address)
    post(retry, BM_CLICK)
    wait('recovered document', lambda: 'Visit-2' in text(main) and text(field) == address)
    replacement = wait('replacement renderer', visible_page)
    assert replacement not in (first, second)
    recovered = page_handle(handles, replacement)
    post(user.GetDlgItem(main, 112), BM_CLICK)
    wait('replacement closed', lambda: visible_page() == first and 'Items-back' in text(main))
    assert kernel.WaitForSingleObject(recovered, 6000) == 0
    assert server.requests.count('/recover') == 2
    print('Win32 isolation verified, host, retained, stopped, restarted:', app.pid, first, second,
          replacement, flush=True)


def filename_control(dialog):
    # The Explorer dialog can hide known extensions. Its classic file-name
    # combo has id cmb13 (0x47c), or the edit control itself has id edt1.
    edits = windows(dialog, 'Edit')
    if not edits:
        return None
    for combo in windows(dialog, 'ComboBox'):
        if user.GetDlgCtrlID(combo) == 0x47c:
            children = windows(combo, 'Edit')
            if len(children) == 1:
                return children[0]
    return next((edit for edit in edits if user.GetDlgCtrlID(edit) == 0x480 or
                 text(edit).casefold() in ('download', 'download.bin')), None)


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/recover':
            self.server.requests.append(self.path)
            number = self.server.requests.count(self.path)
            body = f"<!doctype html><script>document.title='Visit-'+{number}</script>".encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path not in ('/cancel', '/save'):
            return self.send_error(404)
        self.server.requests.append(self.path)
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Disposition', 'attachment; filename="from-server.bin"')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if sys.argv[2:] == ['todomvc']:
    import todomvc
    with page_directory() as temp:
        todomvc.windows(sys.modules[__name__], Path(sys.argv[1]).resolve(), temp)
    sys.exit(0)


if sys.argv[2:] == ['keyboard']:
    from threading import Event
    from windows_keyboard import Editor, Keyboard, named_keys
    with page_directory() as temp, ThreadingHTTPServer(('127.0.0.1', 0), Editor) as server, ExitStack() as handles:
        server.visits = []
        server.started, server.resume = Event(), Event()
        Thread(target=server.serve_forever, daemon=True).start()
        app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                               env=dict(os.environ, LOCALAPPDATA=temp))
        try:
            main = find(None, 'MiniBrowserHost', '新标签页')
            field = find(main, 'Edit', '')
            keyboard = Keyboard(user, main)

            def current():
                containers = windows(main, 'Static')
                if len(containers) != 1:
                    return None
                child = user.GetWindow(containers[0], 5)  # GW_CHILD
                pid = wt.DWORD()
                if (child and user.IsWindowVisible(child) and user.GetWindowThreadProcessId(child, ct.byref(pid))
                        and pid.value != app.pid and pid.value == visible_page()):
                    return child

            def focused(target, label):
                try:
                    wait(label, lambda: keyboard.focus() == target)
                except TimeoutError:
                    focus = keyboard.focus()
                    print('Win32 focus at', label, 'foreground', user.GetForegroundWindow() == main,
                          'address', focus == field, 'page', focus == current(), 'host', focus == main,
                          'title', ascii(text(main)), flush=True)
                    raise

            def menu_owner(control):
                # The engine preloads one hidden menu owner per renderer.
                # Observe that exact window, not a fixed three-second delay.
                pid = wt.DWORD()
                assert user.GetWindowThreadProcessId(control, ct.byref(pid))
                owners = []
                @enum_proc
                def collect(hwnd, _):
                    owner = wt.DWORD()
                    user.GetWindowThreadProcessId(hwnd, ct.byref(owner))
                    if owner.value == pid.value:
                        name = ct.create_unicode_buffer(80)
                        user.GetClassNameW(hwnd, name, len(name))
                        if name.value == '_ContextMenu_':
                            owners.append(hwnd)
                    return True
                def ready():
                    owners.clear()
                    user.EnumWindows(collect, 0)
                    assert keyboard.focus() == control, 'Lost focus while preparing menu'
                    return next(iter(owners), None)
                owner = wait('menu initialization', ready)
                assert not user.IsWindowVisible(owner) and not keyboard.menu_open(owner)
                print('Win32 focus retained through hidden menu creation', flush=True)
                return owner

            def restore(target, label):
                user.ShowWindowAsync.argtypes = [wt.HWND, ct.c_int]
                user.IsIconic.argtypes = [wt.HWND]
                assert user.ShowWindowAsync(main, 6)
                wait('minimize '+label, lambda: user.IsIconic(main))
                assert user.ShowWindowAsync(main, 9)
                wait('restore '+label, lambda: not user.IsIconic(main))
                focused(target, label+' on restore')
                print('Win32 focus restored to', label, flush=True)

            def context_menu(control, owner, previous):
                # Open and cancel the renderer's own popup, with the initial
                # focus either inside the editor or in the host address field.
                focused(previous, 'before context click')
                point = (16 << 16) | 32
                assert user.PostMessageW(control, 0x204, 2, point)  # WM_RBUTTONDOWN
                assert user.PostMessageW(control, 0x205, 0, point)  # WM_RBUTTONUP
                wait('menu shown', lambda: keyboard.menu_open(owner))
                post(owner, 0x1f)  # WM_CANCELMODE
                wait('menu dismissed', lambda: not keyboard.menu_open(owner))
                focused(control, 'web editor after menu')
                print('Win32 editor context menu displayed and dismissed', flush=True)

            def enter_address(name):
                url = f'http://127.0.0.1:{server.server_port}/{name}'
                keyboard.type_text(field, url)
                wait('typed address '+name, lambda: text(field) == url)
                keyboard.press(field, 13)
                return url

            def navigate(control, name):
                url = enter_address(name)
                wait('load '+name, lambda: 'Editor-'+name+'-[]' in text(main) and text(field) == url)
                focused(control, 'web editor '+name)
                wait('visible '+name, lambda: keyboard.painted(control, name))

            def type_in(control, name, key, expected):
                started = monotonic()
                observations = []
                def snapshot():
                    focus = keyboard.focus()
                    title = text(main)
                    state = (user.GetForegroundWindow() == main, focus == control,
                             focus == field, focus == main, title)
                    if not observations or state != observations[-1]:
                        print('Win32 editor state ms', round(1000*(monotonic()-started)),
                              'foreground/page/address/host', state[:4], ascii(title), flush=True)
                        observations.append(state)
                    return f'Editor-{name}-[{expected}]' in title
                snapshot()
                keyboard.press(control, key)
                wait('page input '+expected, snapshot)

            first = wait('first page', current)
            first_process = page_handle(handles, visible_page())
            focused(first, 'initial web page')
            keyboard.press(first, 'L', ctrl=True)
            focused(field, 'address after Ctrl+L')
            navigate(first, 'one')
            context_menu(first, menu_owner(first), first)
            type_in(first, 'one', 'A', 'a')
            keyboard.type_text(first, '中文')
            wait('Unicode page input', lambda: 'Editor-one-[a中文]' in text(main))
            type_in(first, 'one', 8, 'a中')
            keyboard.press(first, 'T', ctrl=True)
            second = wait('second page', lambda: current() if '新标签页' in text(main) else None)
            assert second != first
            second_process = page_handle(handles, visible_page())
            focused(field, 'address on new tab')
            navigate(second, 'two')
            owner = menu_owner(second)
            type_in(second, 'two', 'B', 'b')
            keyboard.press(second, 9, ctrl=True)
            wait('first draft', lambda: current() == first and 'Editor-one-[a中]' in text(main))
            focused(first, 'first editor after Ctrl+Tab')
            type_in(first, 'one', 'C', 'a中c')
            keyboard.press(first, 37, shift=True)  # Shift+Left
            type_in(first, 'one', 'X', 'a中x')
            # Check selection in a ready web editor independently of the
            # asynchronous switch from a TodoMVC label to its edit field.
            keyboard.press(first, 'A', ctrl=True)
            type_in(first, 'one', 'Z', 'z')
            focused(first, 'web editor after replacing the selection')
            keyboard.press(first, 'W', ctrl=True)
            wait('second draft', lambda: current() == second and 'Editor-two-[b]' in text(main))
            focused(second, 'second editor after Ctrl+W')
            assert kernel.WaitForSingleObject(first_process, 5000) == 0
            restore(second, 'editor')
            keyboard.press(second, 'A', ctrl=True)  # Cancelled by the second page.
            type_in(second, 'two', 'D', 'bd')
            print('Win32 selection, modifier release and page cancellation verified', flush=True)
            keyboard.press(second, 'L', ctrl=True)
            focused(field, 'selected URL')
            assert send(field, 0xB0, 0, wt.DWORD()) == len(text(field)) << 16  # EM_GETSEL
            enter_address('slow')
            assert server.started.wait(8)
            focused(main, 'host while loading')
            keyboard.press(main, 'L', ctrl=True)
            focused(field, 'address while loading')
            keyboard.press(field, 'Q')
            wait('address draft', lambda: text(field) == 'q')
            server.resume.set()
            wait('delayed editor', lambda: 'Editor-slow-[]' in text(main) and current() == second)
            wait('visible slow editor', lambda: keyboard.painted(second, 'slow'))
            keyboard.press(field, 'R')
            wait('draft after commit', lambda: text(field) == 'qr')
            restore(field, 'address')
            keyboard.press(field, 'S')
            wait('draft after restore', lambda: text(field) == 'qrs')
            assert server.visits == ['/one', '/two', '/slow']
            print('Win32 delayed navigation retained address focus and draft', flush=True)
            context_menu(second, owner, field)
            type_in(second, 'slow', 'E', 'e')
            named_keys(keyboard, second, lambda: text(main), wait)
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0 and kernel.WaitForSingleObject(second_process, 5000) == 0
            print('Win32 foreground keyboard, four shortcuts and two retained editors verified', flush=True)
        finally:
            server.resume.set()
            if app.poll() is None:
                app.kill()
                app.wait(timeout=10)
            server.shutdown()
    sys.exit(0)


if sys.argv[2:] in (['formhistory'], ['frameforms'], ['uploads'], ['picker']):
    if sys.argv[2] == 'picker':
        from file_picker import exercise, fixtures, oversize
    elif sys.argv[2] == 'uploads':
        from uploads import exercise
    elif sys.argv[2] == 'frameforms':
        from frame_forms import exercise
    else:
        from form_history import exercise
    from windows_startup import running
    with page_directory() as temp, running(Path(sys.argv[1]).resolve(), temp, temp) as app:
        main = find(None, 'MiniBrowserHost', '新标签页')
        field = find(main, 'Edit', '')
        first = wait('first renderer', visible_page)

        def visit_form(url):
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)

        def action(name):
            button = user.GetDlgItem(main, {'back': 100, 'forward': 101, 'refresh': 102}[name])
            wait(name, lambda: user.IsWindowEnabled(button))
            post(button, BM_CLICK)

        def choose(accept, before_answer=None):
            dialog = find(None, '#32770', '重新提交表单')
            buttons = {text(h): h for h in windows(dialog, 'Button')}
            assert {'取消', '重新提交'} <= buttons.keys(), ascii(buttons)
            if before_answer:
                before_answer()
                assert dialog == find(None, '#32770', '重新提交表单')
            post(buttons['重新提交' if accept else '取消'], BM_CLICK)
            wait('form dialog dismissed', lambda: user.IsWindowEnabled(main) and not windows(None, '#32770'))

        def check_form(title, url):
            try:
                wait(title, lambda: title in text(main) and text(field) == url and visible_page() == first)
            finally:
                print('Windows form', ascii(text(main)), text(field), flush=True)

        if sys.argv[2] == 'picker':
            from windows_keyboard import Input, Keyboard, Mouse, Payload
            keyboard = Keyboard(user, main)
            user.ClientToScreen.argtypes = [wt.HWND, ct.POINTER(wt.POINT)]
            user.WindowFromPoint.argtypes = [wt.POINT]
            user.WindowFromPoint.restype = wt.HWND
            for name, data in fixtures.items():
                (Path(temp)/name).write_bytes(data)

            def select(site, names, detached, navigate=None):
                assert user.IsWindowEnabled(main) and not windows(None, '#32770')
                container, = windows(main, 'Static')
                control = user.GetWindow(container, 5)  # GW_CHILD
                pid = wt.DWORD()
                assert control and user.GetWindowThreadProcessId(control, ct.byref(pid)) and pid.value == first
                point = wt.POINT(120, 120)
                assert user.ClientToScreen(control, ct.byref(point)) and user.SetCursorPos(point.x, point.y)
                wait('cursor over the renderer', lambda: user.WindowFromPoint(point) == control)
                # Explorer can return without a focused child. Mouse input is
                # routed by hit testing, so verify the actual target at delivery.
                clicks = (Input * 2)(*[Input(0, Payload(mouse=Mouse(flags=f))) for f in (2, 4)])
                previous = text(main)
                # An activation click can be consumed by the desktop. Never
                # send another click once the page or its dialog responded.
                for attempt in range(3):
                    if text(main) != previous or not user.IsWindowEnabled(main):
                        break
                    assert visible_page() == first and user.WindowFromPoint(point) == control
                    assert user.SendInput(2, clicks, ct.sizeof(Input)) == 2
                    end = monotonic()+1.5
                    while monotonic() < end and text(main) == previous and user.IsWindowEnabled(main):
                        sleep(.05)
                    print('Win32 mouse attempt', attempt+1, 'foreground', user.GetForegroundWindow() == main,
                          'focused', keyboard.focus() == control, ascii(text(main)), flush=True)
                try:
                    dialog = find(None, '#32770', '选择文件上传到 '+site)
                finally:
                    print('Win32 picker activation', ascii(text(main)), 'renderer', visible_page(),
                          'enabled', user.IsWindowEnabled(main), flush=True)
                if detached:
                    assert detached.wait(12), 'Input was not replaced during selection'
                if navigate:
                    navigate()
                    wait('new page behind dialog', lambda: text(field) == site+'/moved')
                if names:
                    edit = wait('filename', lambda: filename_control(dialog))
                    paths = [str(Path(temp)/name) for name in names]
                    value = paths[0] if len(paths) == 1 else ' '.join('"'+p+'"' for p in paths)
                    assert send(edit, WM_SETTEXT, 0, ct.create_unicode_buffer(''))
                    for char in value:
                        post(edit, WM_CHAR, ord(char))
                    wait('typed filenames', lambda: text(edit) == value)
                post(user.GetDlgItem(dialog, IDOK if names else IDCANCEL), BM_CLICK)
                if names == [oversize] or navigate:
                    warning = find(None, '#32770', 'My Mini Browser')
                    find(warning, 'Static', '未发送文件' if navigate else '16 MiB')
                    post(warning, WM_CLOSE)
                wait('file dialog dismissed', lambda: user.IsWindowEnabled(main) and not windows(None, '#32770'))

            exercise(visit_form, select, check_form)
            import upload_reads
            with upload_reads.scenario(Path(temp)) as (site, received):
                def blocked_read(name='blocked.bin'):
                    select(site, [name], None)
                    cancel = find(main, 'Button', '取消读取')
                    assert user.IsWindowEnabled(cancel) and '正在读取文件' in text(main)
                    assert visible_page() == first and text(field).startswith(site+'/')
                    print('Win32 responsive while file locked', name, received, flush=True)
                    return cancel

                start = site+'/start'
                visit_form(start)
                check_form('Read-ready', start)
                with upload_reads.locked(Path(temp)/'slow.bin'):
                    cancel = blocked_read('slow.bin')
                    assert received == []
                check_form('Read-sent-slow.bin', start)
                assert not user.IsWindowVisible(cancel) and received == ['/slow.bin']

                with upload_reads.locked(Path(temp)/'blocked.bin'):
                    post(blocked_read(), BM_CLICK)
                    check_form('Read-cancel-1', start)
                    assert not user.IsWindowVisible(cancel)
                    blocked_read()
                    post(user.GetDlgItem(main, 111), BM_CLICK)
                    wait('second tab while locked', lambda: '新标签页' in text(main)
                         and visible_page() not in (None, first) and not user.IsWindowVisible(cancel))
                    post(user.GetDlgItem(main, 112), BM_CLICK)
                    check_form('Read-cancel-2', start)
                    print('Explicit cancel and tab switch preserved the previous selection', flush=True)

                    blocked_read()
                    began = monotonic()
                    warning = wait('file read timeout', lambda: next((h for h in windows(None, '#32770')
                                   if text(h) == 'My Mini Browser'), None), timeout=45)
                    elapsed = monotonic()-began
                    find(warning, 'Static', '读取文件超时')
                    assert 27 < elapsed < 43, elapsed
                    post(warning, WM_CLOSE)
                    wait('timeout dismissed', lambda: user.IsWindowEnabled(main))
                    check_form('Read-cancel-3', start)
                    print('Locked file timed out and retained the old file after', elapsed, flush=True)

                    blocked_read()
                    visit_form(site+'/fresh')
                    check_form('Read-ready', site+'/fresh')
                    assert not user.IsWindowVisible(cancel) and received == ['/slow.bin']
                select(site, ['retry.bin'], None)
                check_form('Read-sent-retry.bin', site+'/fresh')
                assert received == ['/slow.bin', '/retry.bin'], received
                with upload_reads.locked(Path(temp)/'blocked.bin'):
                    blocked_read()
                    post(main, WM_CLOSE)
                    assert app.wait(timeout=10) == 0
                    assert received == ['/slow.bin', '/retry.bin'], received
                print('Navigation revoked the old read, a fresh selection succeeded and exit released the file',
                      flush=True)
        else:
            exercise(visit_form, action, choose, check_form)
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] == ['cookiehistory']:
    from cookie_history import scenario
    from windows_startup import running
    with page_directory() as temp, scenario() as (steps, seen), ExitStack() as handles, \
            running(Path(sys.argv[1]).resolve(), temp, temp) as app:
        main = find(None, 'MiniBrowserHost', '新标签页')
        field = find(main, 'Edit', '')
        first = wait('first renderer', visible_page)
        for action, url, title, final, count in steps:
            if action == 'visit':
                assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                post(field, WM_KEYDOWN, 13)
            elif action == 'recover':
                worker = page_handle(handles, first, terminate=True)
                assert kernel.TerminateProcess(worker, 71)
                assert kernel.WaitForSingleObject(worker, 5000) == 0
                wait('exited page', lambda: '页面已退出' in text(main))
                retry = find(main, 'Button', '重新访问')
                assert text(field) == final and len(seen) == count-1 and not visible_page()
                post(retry, BM_CLICK)
            else:
                control = user.GetDlgItem(main, {'back': 100, 'forward': 101, 'refresh': 102}[action])
                wait(action, lambda: control and user.IsWindowEnabled(control))
                post(control, BM_CLICK)
            try:
                wait(title, lambda: (title in text(main) and text(field) == final) or 'Read-error-' in text(main))
            finally:
                print('Windows history', action, ascii(text(main)), text(field), len(seen), flush=True)
            assert title in text(main) and text(field) == final and len(seen) == count
            renderer = wait('visible document', visible_page)
            assert (renderer != first) == (action == 'recover')
        post(main, WM_CLOSE)
        assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] in (['cookiecontext'], ['samesite']):
    if sys.argv[2] == 'samesite':
        from cookie_navigation import scenario
        stop = 'Policy-error-'
    else:
        from cookie_context import scenario
        stop = 'Context-error-'
    from windows_startup import running
    with page_directory() as temp, scenario() as rounds:
        for steps in rounds:
            with running(Path(sys.argv[1]).resolve(), temp, temp) as app:
                main = find(None, 'MiniBrowserHost', '新标签页')
                field = find(main, 'Edit', '')
                first = wait('first renderer', visible_page)
                for url, expected, *destination in steps:
                    assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                    post(field, WM_KEYDOWN, 13)
                    wait(expected, lambda: expected in text(main) or stop in text(main))
                    print('Windows cookie context', url, ascii(text(main)), flush=True)
                    assert expected in text(main) and visible_page() == first
                    assert text(field) == (destination[0] if destination else url), text(field)
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
    sys.exit(0)

if sys.argv[2:] == ['preferences']:
    import preferences
    import preference_profile
    with page_directory() as temp, preferences.site() as server:
        app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                               env=dict(os.environ, LOCALAPPDATA=temp))
        try:
            main = find(None, 'MiniBrowserHost', '新标签页')
            field = find(main, 'Edit', '')
            wait('first renderer', visible_page)
            url = f'http://127.0.0.1:{server.server_port}/reader/start'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
            wait('reader preferences', lambda: 'Prefs-' in text(main))
            assert 'Prefs-OK' in text(main) and text(field) == url, ascii(text(main))
            root = f'http://127.0.0.1:{server.server_port}/reader/'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(root+'book'))
            post(field, WM_KEYDOWN, 13)
            wait('next chapter', lambda: 'Chapter-' in text(main))
            assert 'Chapter-OK' in text(main) and text(field) == root+'next', ascii(text(main))
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0
        finally:
            if app.poll() is None:
                app.kill()
                app.wait(timeout=10)
    with page_directory() as temp, preference_profile.site() as server:
        root = Path(temp)/'MyMiniBrowser'/'LocalStorage'
        for steps in preference_profile.launches:
            app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                                   env=dict(os.environ, LOCALAPPDATA=temp))
            try:
                main = find(None, 'MiniBrowserHost', '新标签页')
                field = find(main, 'Edit', '')
                first = wait('first renderer', visible_page)
                if 'reopen' in steps:
                    assert all(low_label(item) and website_grants(item) == (2 if item.is_dir() else 1)
                               for item in legacy)
                    assert original.samefile(linked) and original.stat().st_nlink == 2
                    assert file_dacl(original) == file_dacl(linked)
                    for item, before in previous.items():
                        check_retained_file(item, before, alias=item == linked)
                    print('Earlier cookie file and locks upgraded, unrelated ACLs and labels unchanged', flush=True)
                for step in steps:
                    if step == 'new':
                        post(user.GetDlgItem(main, 111), BM_CLICK)
                        wait('new tab', lambda: '新标签页' in text(main))
                        assert wait('second renderer', visible_page) != first
                    elif step in ('cancel', 'confirm', 'scope-cancel', 'scope-confirm'):
                        post(main, 0x111, 250)
                        dialog = find(None, '#32770', '网站数据 · 本机存储')
                        if step.startswith('scope-'):
                            post(find(dialog, 'Button', '查看持久 Cookie'), BM_CLICK)
                            assert find(None, '#32770', '网站数据 · 持久 Cookie') == dialog
                            box = find(dialog, 'ListBox', '')
                            def scopes():
                                buf = ct.create_unicode_buffer(1024)
                                count = send(box, 0x18B, 0, buf)
                                assert count <= 2
                                labels = []
                                for i in range(count):
                                    assert 0 < send(box, 0x189, i, buf) < len(buf)
                                    labels.append(buf.value)
                                return labels
                            expected = ['127.0.0.1  ·  2 条（仅此主机）', 'localhost  ·  1 条（仅此主机）']
                            assert scopes() == expected
                            post(find(dialog, 'Button', '清除所选'), BM_CLICK)
                            prompt = find(None, '#32770', '清除所选范围的持久 Cookie')
                            find(prompt, 'Static', '127.0.0.1（仅此主机）')
                        else:
                            post(find(dialog, 'Button', '清除全部持久 Cookie'), BM_CLICK)
                            prompt = find(None, '#32770', '清除所有网站的持久 Cookie')
                        post(user.GetDlgItem(prompt, 7 if step.endswith('cancel') else IDYES), BM_CLICK)
                        wait('answer', lambda: user.IsWindowEnabled(dialog))
                        if step.startswith('scope-'):
                            wait('scope list refresh', lambda: scopes() == (expected if step.endswith('cancel') else expected[1:]))
                            jar = root/'persistent.cookies'
                            assert low_label(jar) and website_grants(jar) == 1
                            print('Cookie selection and restricted file permissions verified', step, flush=True)
                        post(user.GetDlgItem(dialog, IDCANCEL), BM_CLICK)
                        wait('manager closed', lambda: user.IsWindowEnabled(main))
                    else:
                        url = f'http://{preference_profile.host(step)}:{server.server_port}/layout/{step}'
                        assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                        post(field, WM_KEYDOWN, 13)
                        wait('layout '+step, lambda: 'Layout-'+step in text(main) or 'Layout-error-' in text(main))
                        assert 'Layout-'+step in text(main) and text(field) == url, ascii(text(main))
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
                if 'new' in steps:
                    legacy = [root, root/'persistent.cookies', root/'.mmb-data.lock', root/'.mmb-cookies.lock']
                    simulate_earlier_install(*legacy)
                    other = root/'local_https_other.example_443_42.localsto'
                    other.write_bytes(b'not website data')
                    linked = root/'local_https_other.example_443_43.localsto'
                    original = root.parent/'linked-sample'
                    original.write_bytes(b'\xffMMBLS1\n')
                    os.link(original, linked)
                    retained = [root.parent, other, original, linked]
                    assert all(not low_label(item) for item in retained)
                    previous = {item: (item.stat(), file_dacl(item), security_entries(item, label=True),
                                       security_entries(item)) for item in retained}
                    assert original.samefile(linked) and original.stat().st_nlink == 2
                    assert file_dacl(original) == file_dacl(linked)
            finally:
                if app.poll() is None:
                    app.kill()
                    app.wait(timeout=10)
    sys.exit(0)


if sys.argv[2:] == ['stop']:
    import windows_stop
    from windows_startup import running
    with page_directory() as temp, running(Path(sys.argv[1]).resolve(), temp, temp) as app:
        main = find(None, 'MiniBrowserHost', '新标签页')
        windows_stop.exercise(sys.modules[__name__])
        post(main, WM_CLOSE)
        assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] == ['links']:
    import tab_links
    from windows_keyboard import Input, Keyboard, Mouse, Payload
    from windows_startup import running
    with page_directory() as temp, tab_links.site() as server, running(
            str(Path(sys.argv[1]).resolve()), temp, temp) as app:
        main = find(None, 'MiniBrowserHost', '新标签页')
        field = find(main, 'Edit', '')
        first = wait('initial renderer', visible_page)
        keyboard = Keyboard(user, main)
        user.ClientToScreen.argtypes = [wt.HWND, ct.POINTER(wt.POINT)]
        user.WindowFromPoint.argtypes = [wt.POINT]
        user.WindowFromPoint.restype = wt.HWND

        def visit_link(url):
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)

        def expect_link(label, url, new):
            try:
                wait(label, lambda: label in text(main) or 'Link-error-' in text(main))
                assert label in text(main)
                wait('link address', lambda: text(field) == url)
                pid = wait('visible renderer', visible_page)
                assert (pid != first) == new
                assert bool(user.IsWindowEnabled(user.GetDlgItem(main, 112))) == new
            finally:
                print('Windows tab link', ascii(text(main)), text(field), first, visible_page(), flush=True)

        def click_link():
            container, = windows(main, 'Static')
            control = user.GetWindow(container, 5)
            point = wt.POINT(120, 120)
            assert user.ClientToScreen(control, ct.byref(point)) and user.SetCursorPos(point.x, point.y)
            wait('link under cursor', lambda: user.WindowFromPoint(point) == control)
            clicks = (Input * 2)(*[Input(0, Payload(mouse=Mouse(flags=f))) for f in (2, 4)])
            original = text(main)
            for attempt in range(3):
                if text(main) != original:
                    return
                assert visible_page() == first and user.WindowFromPoint(point) == control
                assert user.SendInput(2, clicks, ct.sizeof(Input)) == 2
                sleep(1)

        tab_links.check(server, visit_link, expect_link, click_link,
                        lambda: post(user.GetDlgItem(main, 112), BM_CLICK),
                        lambda: post(user.GetDlgItem(main, 102), BM_CLICK))
        post(main, WM_CLOSE)
        assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] == ['visibility']:
    import visibility
    user.ShowWindowAsync.argtypes = [wt.HWND, ct.c_int]
    with page_directory() as temp, visibility.site() as server:
        app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                               env=dict(os.environ, LOCALAPPDATA=temp))
        try:
            main = find(None, 'MiniBrowserHost', '新标签页')
            field = find(main, 'Edit', '')
            first = wait('first renderer', visible_page)
            url = f'http://127.0.0.1:{server.server_port}/page'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
            wait('running animation', lambda: 'Foreground-0' in text(main))
            post(user.GetDlgItem(main, 111), BM_CLICK)
            wait('other tab', lambda: '新标签页' in text(main) and visible_page() not in (None, first))
            visibility.transition(server, lambda: post(main, 0x111, 113))
            wait('retained tab', lambda: 'Foreground-1' in text(main) and visible_page() == first)
            assert user.ShowWindowAsync(main, 6)  # SW_MINIMIZE
            visibility.transition(server, lambda: user.ShowWindowAsync(main, 9))  # SW_RESTORE
            wait('restored window', lambda: 'Foreground-2' in text(main) and visible_page() == first)
            assert text(field) == url
            print('Win32 retained document and animation resume verified', flush=True)
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0
        finally:
            if app.poll() is None:
                app.kill()
                app.wait(timeout=10)
    sys.exit(0)


if sys.argv[2:] == ['storage-burst']:
    from storage_burst import COUNT, LIVE_LIMIT, OVERFLOW_COUNT, scenario
    from windows_startup import running

    def burst_heading(role, state):
        expected_count = COUNT if role == 'prime' else count
        expected = f'Burst-{role}-{state}-{expected_count}'
        try:
            wait(expected, lambda: expected in text(main) or 'Burst-'+role+'-error' in text(main), 50)
        finally:
            print('Windows embedded storage', mode, expected, ascii(text(main)), flush=True)
        assert expected in text(main)

    def burst_load(role, state, base=None):
        field = find(main, 'Edit', '')
        url = (base or home)+'/'+role
        assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
        post(field, WM_KEYDOWN, 13)
        burst_heading(role, state)
        assert text(field) == url

    for count, mode in ((COUNT, 'tabs'), (COUNT, 'windows'),
                        (OVERFLOW_COUNT, 'tabs'), (OVERFLOW_COUNT, 'windows'),
                        (OVERFLOW_COUNT, 'navigate'), (OVERFLOW_COUNT, 'return'), (LIVE_LIMIT, 'rotate')):
        separate = mode == 'windows'
        with page_directory() as temp, scenario(count=count, revisit=mode == 'return', rotate=mode == 'rotate') as home:
            def launch(stack):
                global app
                app = stack.enter_context(running(Path(sys.argv[1]).resolve(), temp, temp))
                return app, find(None, 'MiniBrowserHost', '新标签页')
            with ExitStack() as stack:
                app, main = launch(stack)
                hosts = [(app, main)]
                reader = wait('first renderer', visible_page)
                if mode == 'return':
                    # Cache these areas before visiting an unrelated document.
                    burst_load('warm', 'ready')
                if mode in ('navigate', 'return'):
                    # The same renderer leaves 40 origins and loads a new or
                    # previously cached set without restarting the process.
                    burst_load('prime', 'ready', stack.enter_context(scenario(prime=True)))
                burst_load('reader', 'ready')
                assert visible_page() == reader
                if separate:
                    app, main = launch(stack)
                    hosts.append((app, main))
                else:
                    post(user.GetDlgItem(main, 111), BM_CLICK)
                    wait('new tab', lambda: '新标签页' in text(main))
                assert wait('second renderer', visible_page) != reader
                burst_load('writer', 'done')
                app, main = hosts[0]
                if not separate:
                    post(main, 0x111, 113)
                wait('original reader', lambda: visible_page() == reader)
                burst_heading('reader', 'done')
                for app, main in hosts:
                    post(main, WM_CLOSE)
                    assert app.wait(timeout=15) == 0
            with ExitStack() as stack:
                app, main = launch(stack)
                wait('new session', visible_page)
                burst_load('reopen', 'done')
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
    # Make real committed files visible to an already loaded reader without
    # publishing their URLs. Only the missed-journal path can discover them.
    count = COUNT
    mode = 'journal'
    with page_directory() as temp, scenario(overrun=True) as home:
        profile = Path(temp)/'MyMiniBrowser'
        folder = profile/'LocalStorage'
        with ExitStack() as stack:
            app, main = launch(stack)
            wait('seed page', visible_page)
            burst_load('seed', 'done')
            wait('all notes committed', lambda: len(list(folder.glob('*.localsto'))) == COUNT)
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0
        records = list(folder.glob('*.localsto'))
        assert len(records) == COUNT
        for record in records:
            record.rename(Path(temp)/record.name)
        with ExitStack() as stack:
            app, main = launch(stack)
            reader = wait('live reader', visible_page)
            burst_load('recover', 'ready')
            for record in records:
                (Path(temp)/record.name).rename(record)
            assert f'Burst-recover-ready-{COUNT}' in text(main)
            subprocess.run([Path('journal.exe').resolve(), profile], check=True, timeout=10)
            burst_heading('recover', 'done')
            assert visible_page() == reader
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0
        with ExitStack() as stack:
            app, main = launch(stack)
            wait('recover readback', visible_page)
            burst_load('reopen', 'done')
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] == ['embeds']:
    from storage_embeds import scenario
    from windows_startup import running
    for separate in (False, True):
        with page_directory() as temp, scenario() as (initial, reopened):
            def launch(stack):
                global app
                app = stack.enter_context(running(Path(sys.argv[1]).resolve(), temp, temp))
                hwnd = find(None, 'MiniBrowserHost', '新标签页')
                return app, hwnd, find(hwnd, 'Edit', '')

            def heading(expected):
                try:
                    wait(expected, lambda: 'Embed-'+expected in text(main) or 'Embed-error-' in text(main))
                finally:
                    print('Windows embedded storage', separate, expected, ascii(text(main)), flush=True)
                assert 'Embed-'+expected in text(main)

            def load(url, expected):
                assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                post(field, WM_KEYDOWN, 13)
                heading(expected)
                assert text(field) == url

            with ExitStack() as stack:
                hosts = [launch(stack)]
                processes = {}
                for index, (role, url) in enumerate(initial.items()):
                    if separate and role == 'writer':
                        hosts.append(launch(stack))
                    elif index:
                        post(user.GetDlgItem(main, 111), BM_CLICK)
                        wait('new tab', lambda: '新标签页' in text(main))
                    app, main, field = hosts[-1]
                    processes[role] = wait('new renderer', visible_page)
                    load(url, ('done' if role == 'writer' else 'ready')+'-'+role)
                assert len(set(processes.values())) == 4, processes
                app, main, field = hosts[0]
                for role in ('reader', 'direct', 'other'):
                    post(main, 0x111, 113)
                    wait('cycle', lambda: visible_page() == processes[role])
                    heading(('done' if role == 'reader' else 'ready')+'-'+role)
                for app, main, field in hosts:
                    post(main, WM_CLOSE)
                    assert app.wait(timeout=15) == 0
            with ExitStack() as stack:
                app, main, field = launch(stack)
                wait('restart', visible_page)
                for role, url in reopened.items():
                    load(url, 'read-'+role)
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] == ['partitions']:
    from storage_partitions import scenario
    from windows_startup import running
    with page_directory() as temp, scenario() as (target, kept, rounds):
        folder = Path(temp)/'MyMiniBrowser'/'LocalStorage'
        for index, steps in enumerate(rounds):
            with running(Path(sys.argv[1]).resolve(), temp, temp) as app:
                main = find(None, 'MiniBrowserHost', '新标签页')
                field = find(main, 'Edit', '')
                first = wait('first renderer', visible_page)
                for url, expected in steps:
                    assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                    post(field, WM_KEYDOWN, 13)
                    wait(expected, lambda: expected in text(main) or 'Part-error-' in text(main))
                    print('Windows partition', url, ascii(text(main)), flush=True)
                    assert expected in text(main) and text(field) == url and visible_page() == first
                if index == 1:
                    records = list(folder.glob('*.localsto'))
                    assert len(records) == 5 and all(website_grants(path) == 1 for path in records)
                    post(main, 0x111, 250)
                    dialog = find(None, '#32770', '网站数据 · 本机存储')
                    box = find(dialog, 'ListBox', '')
                    buf = ct.create_unicode_buffer(1024)
                    assert send(box, 0x18B, 0, buf) == 2
                    for i, value in enumerate(sorted([target, kept])):
                        assert 0 < send(box, 0x189, i, buf) < len(buf)
                        assert buf.value.startswith(value+'  ·  ')
                        if value == target:
                            post(box, 0x186, i)
                    post(find(dialog, 'Button', '清除所选'), BM_CLICK)
                    prompt = find(None, '#32770', '清除此网站的本地存储')
                    find(prompt, 'Static', target)
                    post(user.GetDlgItem(prompt, IDYES), BM_CLICK)
                    wait('partitions removed', lambda: len(list(folder.glob('*.localsto'))) == 1)
                    post(user.GetDlgItem(dialog, IDCANCEL), BM_CLICK)
                    wait('manager closed', lambda: user.IsWindowEnabled(main))
                    wait('embedded clear event', lambda: 'Part-removed' in text(main) or 'Part-error-' in text(main))
                    assert 'Part-removed' in text(main), ascii(text(main))
                    print('Windows embedded clear event and retained session verified', flush=True)
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] == ['contention']:
    import storage_contention
    from storage_limits import warning
    from windows_startup import running
    with page_directory() as temp, storage_contention.site() as store:
        def heading(label):
            wait(label, lambda: label in text(main) or 'Race-error-' in text(main))
            caption = text(main)
            print('Win32 quota race', ascii(caption), flush=True)
            assert label in caption, ascii(caption)
            return caption

        def visit_tab(stage, expected):
            url = f'http://127.0.0.1:{store.server_port}/{stage}'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
            caption = heading(expected)
            assert text(field) == url
            return caption

        def add_tab():
            post(user.GetDlgItem(main, 111), BM_CLICK)
            wait('new tab', lambda: '新标签页' in text(main))
            return wait('new page process', visible_page)

        def cycle(process, expected, unsaved=False):
            post(main, 0x111, 113)
            wait('tab switch', lambda: visible_page() == process)
            assert (warning in heading(expected)) == unsaved

        for first_visit in (True, False):
            with running(Path(sys.argv[1]).resolve(), temp, temp) as app:
                main = find(None, 'MiniBrowserHost', '新标签页')
                field = find(main, 'Edit', '')
                first = wait('first page process', visible_page)
                if first_visit:
                    visit_tab('left', 'Armed-left')
                    second = add_tab()
                    visit_tab('right', 'Claim-right')
                    assert all(event.wait(10) for event in store.claims.values())
                    third = add_tab()
                    assert len({first, second, third}) == 3
                    title = visit_tab('inspect', 'Saved-')
                    winner = title.split('Saved-')[-1]
                    assert winner in store.claims and warning not in title
                    path, = (Path(temp)/'MyMiniBrowser'/'LocalStorage').glob('*.localsto')
                    assert path.stat().st_size == 10*1024**2+32
                    cycle(first, 'Claim-left', winner != 'left')
                    cycle(second, 'Claim-right', winner != 'right')
                    print('Win32 quota race saved', winner, 'only the other tab warned', flush=True)
                    store.winner = winner
                    store.release.set()
                    wait('merged without warning', lambda: 'Merged-right' in text(main) and warning not in text(main))
                    cycle(third, 'Saved-'+winner)
                    cycle(first, 'Merged-left')
                    assert path.stat().st_size == 10*1024**2+30
                else:
                    assert warning not in visit_tab('restart', 'Verified-restart')
                    print('Win32 automatic quota retry, storage events and restart verified', flush=True)
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
    sys.exit(0)


if sys.argv[2:] in (['closeguard'], ['diskfull'], ['navguard']):
    import msvcrt
    import storage_limits
    from windows_startup import running
    volume = None
    if sys.argv[2] == 'diskfull':
        volume = Path(os.environ['MMB_TEST_VOLUME'])
        assert volume.is_absolute() and volume.name == 'volume' and os.path.ismount(str(volume))
        assert 64*1024**2 < shutil.disk_usage(volume).total <= 128*1024**2
    with page_directory(volume) as temp, storage_limits.site() as store:
        folder = Path(temp)/'MyMiniBrowser'/'LocalStorage'

        def heading(stage, warning=''):
            last = None

            def ready():
                nonlocal last
                caption = text(main)
                if last != caption:
                    print('Win32 guard', stage, ascii(caption), flush=True)
                    last = caption
                assert 'Limit-error-' not in caption, ascii(caption)
                return ('Limit-'+stage in caption and warning in caption
                        and bool(warning) == (storage_limits.warning in caption))
            try:
                wait(stage, ready)
            except TimeoutError:
                print('Win32 guard timeout', stage, ascii(text(main)), ascii(text(field)),
                      'renderer', visible_page(), 'available', shutil.disk_usage(temp).free,
                      'storage files', [(p.suffix, p.stat().st_size) for p in folder.iterdir()], flush=True)
                raise

        def visit_guard(stage, warning=''):
            url = f'http://127.0.0.1:{store.server_port}/{stage}'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
            heading(stage, warning)

        def add_page():
            post(user.GetDlgItem(main, 111), BM_CLICK)
            wait('second tab', lambda: '新标签页' in text(main))
            return wait('new page process', visible_page)

        def prompt_buttons(label, count=1):
            dialog = find(None, '#32770', f'{count} 个标签页有未保存的网站数据')
            buttons = {text(h): h for h in windows(dialog, 'Button')}
            assert {'取消', '重试保存', label} <= buttons.keys(), ascii(buttons)
            return buttons

        def close_prompt(exit_all=False, count=1):
            if exit_all:
                post(main, WM_CLOSE)
            else:
                post(user.GetDlgItem(main, 112), BM_CLICK)
            return prompt_buttons('仍然退出' if exit_all else '仍然关闭', count)

        def choose(buttons, label):
            if label in ('仍然访问', '仍然刷新'):
                # The loopback gate sees the renderer's request before the
                # next host timer necessarily observes its history change.
                heading('moved' if label == '仍然访问' else 'roundtrip', storage_limits.warning)
            post(buttons[label], BM_CLICK)
            wait('dialog dismissed', lambda: user.IsWindowEnabled(main) and not windows(None, '#32770'))

        pending = storage_limits.warning
        if sys.argv[2] == 'navguard':
            from contextlib import contextmanager

            @contextmanager
            def blocked():
                path, = folder.glob('*.localsto')
                before = path.read_bytes()
                with (folder/'.mmb-data.lock').open('r+b') as lock:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    yield
                    assert path.read_bytes() == before

            def navigation_prompt(action):
                print('Win32 navigation prompt', ascii(action), ascii(text(main)), flush=True)
                if action == '访问':
                    url = f'http://127.0.0.1:{store.server_port}/read-route'
                    assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                    post(field, WM_KEYDOWN, 13)
                else:
                    button = user.GetDlgItem(main, {'后退':100, '前进':101, '刷新':102, '主页':103}[action])
                    assert user.IsWindowEnabled(button)
                    post(button, BM_CLICK)
                return prompt_buttons('仍然'+('回主页' if action == '主页' else action))

            for cold in (False, True):
                with running(Path(sys.argv[1]).resolve(), temp, temp) as app:
                    main = find(None, 'MiniBrowserHost', '新标签页')
                    field = find(main, 'Edit', '')
                    first = wait('first renderer', visible_page)
                    if cold:
                        visit_guard('read-route')
                    else:
                        storage_limits.guard_navigation(store, visit_guard, heading, blocked,
                                                        navigation_prompt, choose)
                        assert visible_page() == first
                    post(main, WM_CLOSE)
                    assert app.wait(timeout=15) == 0
            assert store.visits == ['seed', 'route', 'read-route', 'read-route']
            print('Win32 navigation guard and cold readback verified', flush=True)
            sys.exit(0)
        if volume:
            def preflight(directory):
                site = Path(directory)/'MyMiniBrowser'/'LocalStorage'
                lock = site/'.mmb-data.lock'
                print('NTFS lock and directory labels and grants',
                      [(low_label(p), website_grants(p)) for p in (lock, site)], flush=True)
                subprocess.run([Path('volume-check.exe').resolve()], cwd=directory,
                               env=dict(os.environ, LOCALAPPDATA=directory), check=True, timeout=20)

            with page_directory() as control:
                print('Checking the regular profile first', flush=True)
                with running(Path(sys.argv[1]).resolve(), control, control) as app:
                    main = find(None, 'MiniBrowserHost', '新标签页')
                    wait('control renderer', visible_page)
                    preflight(control)
                    post(main, WM_CLOSE)
                    assert app.wait(timeout=15) == 0
            print('Temporary NTFS volume', shutil.disk_usage(temp), flush=True)
            for stage in ('seed', 'large', 'read-large'):
                with running(Path(sys.argv[1]).resolve(), temp, temp) as app:
                    main = find(None, 'MiniBrowserHost', '新标签页')
                    field = find(main, 'Edit', '')
                    first = wait('first renderer', visible_page)
                    if stage == 'seed':
                        preflight(temp)
                    if stage == 'large':
                        path, = folder.glob('*.localsto')
                        before, files = path.read_bytes(), set(folder.iterdir())
                        assert 0 < len(before) < 1024
                        reserve = Path(temp)/'reserved'
                        block = os.urandom(1024**2)
                        with reserve.open('xb') as stream:
                            amount = shutil.disk_usage(temp).free//len(block) - 3
                            assert 8 < amount < 128
                            for _ in range(amount):
                                stream.write(block)
                            stream.flush()
                            os.fsync(stream.fileno())
                        free = shutil.disk_usage(temp).free
                        print('Win32 NTFS free bytes before 6 MiB replacement', free, flush=True)
                        assert 0 < free < 4*1024**2
                        visit_guard(stage, pending)
                        assert path.read_bytes() == before and set(folder.iterdir()) == files
                        choose(close_prompt(True), '重试保存')
                        heading(stage, pending+'，重试失败')
                        assert path.read_bytes() == before and set(folder.iterdir()) == files
                        reserve.unlink()
                        choose(close_prompt(True), '重试保存')
                        heading(stage)
                        assert visible_page() == first and set(folder.iterdir()) == files
                        assert path.stat().st_size == 6*1024**2+20
                    else:
                        visit_guard(stage)
                    post(main, WM_CLOSE)
                    assert app.wait(timeout=15) == 0
            assert store.visits == ['seed', 'large', 'read-large']
            print('Win32 NTFS old file, temporary cleanup, same-page retry and restart verified', flush=True)
            sys.exit(0)
        for trial in range(3):
            with running(Path(sys.argv[1]).resolve(), temp, temp) as app:
                main = find(None, 'MiniBrowserHost', '新标签页')
                field = find(main, 'Edit', '')
                first = wait('first renderer', visible_page)
                visit_guard('guard' if trial == 0 else 'guard-read')
                if trial == 0:
                    assert store.waiting.wait(10)
                    second = add_page()
                    assert second != first
                    path, = folder.glob('*.localsto')
                    before = path.read_bytes()
                    with (folder/'.mmb-data.lock').open('r+b') as lock:
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                        visit_guard('draft', pending)
                        choose(close_prompt(), '取消')
                        assert visible_page() == second
                        choose(close_prompt(), '重试保存')
                        heading('draft', pending+'，重试失败')
                        post(main, 0x111, 113)
                        heading('guard')
                        assert visible_page() == first
                        choose(close_prompt(True), '取消')
                        dialog = close_prompt(True)
                        store.resume.set()
                        heading('late', pending)
                        choose(dialog, '仍然退出')
                        assert visible_page() == first and path.read_bytes() == before
                        print('Win32 stale exit ignored after a second tab failed to save', flush=True)
                    choose(close_prompt(True, 2), '重试保存')
                    heading('late')
                    post(main, 0x111, 113)
                    heading('draft')
                    assert visible_page() == second and path.read_bytes() != before
                    post(user.GetDlgItem(main, 112), BM_CLICK)
                    wait('saved tab closed', lambda: visible_page() == first)
                elif trial == 1:
                    add_page()
                    with (folder/'.mmb-data.lock').open('r+b') as lock:
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                        visit_guard('discard', pending)
                        choose(close_prompt(), '仍然关闭')
                        wait('discard tab closed', lambda: visible_page() == first)
                        visit_guard('quit', pending)
                        post(close_prompt(True)['仍然退出'], BM_CLICK)
                        assert app.wait(timeout=15) == 0
                        continue
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
        assert store.visits == ['guard', 'draft', 'guard-read', 'discard', 'quit', 'guard-read']
        print('Win32 cancel, retry, merged restart and explicit discard verified', flush=True)
    sys.exit(0)


if sys.argv[2:] == ['limits']:
    import msvcrt
    import storage_limits
    from windows_keyboard import Input, Keyboard, Mouse, Payload
    from windows_startup import running
    with page_directory() as temp, storage_limits.paired() as (store, frame):
        def show(stage):
            url = f'http://127.0.0.1:{store.server_port}/{stage}'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
            wait(stage, lambda: 'Limit-error-' in text(main) or 'Limit-'+stage in text(main))
            print('Win32 storage limit', stage, ascii(text(main)), flush=True)
            assert 'Limit-'+stage in text(main) and text(field) == url
            if stage not in ('blocked', 'idle'):
                assert storage_limits.warning not in text(main)

        def retry(available=True):
            keyboard = Keyboard(user, main)
            post(user.GetDlgItem(main, 105), BM_CLICK)
            wait('storage menu', lambda: keyboard.menu_open(main))
            popup = wait('visible menu', lambda: next(iter(windows(None, '#32768')), None))
            handle = ct.c_size_t()
            assert user.SendMessageTimeoutW(popup, 0x01E1, 0, 0, 2, 3000, ct.byref(handle))  # MN_GETHMENU
            assert handle.value
            user.GetMenuStringW.argtypes = [wt.HMENU, wt.UINT, wt.LPWSTR, ct.c_int, wt.UINT]
            label = ct.create_unicode_buffer(128)
            assert user.GetMenuStringW(handle.value, 0, label, len(label), 0x400)  # MF_BYPOSITION
            print('Win32 first menu action', ascii(label.value), flush=True)
            assert (label.value == '重试保存网站数据') == available
            if available:
                user.GetMenuItemRect.argtypes = [wt.HWND, wt.HMENU, wt.UINT, ct.POINTER(wt.RECT)]
                user.WindowFromPoint.argtypes = [wt.POINT]
                user.WindowFromPoint.restype = wt.HWND
                bounds = wt.RECT()
                assert user.GetMenuItemRect(None, handle.value, 0, ct.byref(bounds))
                x, y = (bounds.left+bounds.right)//2, (bounds.top+bounds.bottom)//2
                assert user.SetCursorPos(x, y)
                wait('cursor over the popup', lambda: user.WindowFromPoint(wt.POINT(x, y)) == popup)
                keyboard.send(keyboard.focus(), [Input(0, Payload(mouse=Mouse(flags=flag)))
                                                  for flag in (2, 4)])  # Left button down, up.
            else:
                keyboard.press(keyboard.focus(), 27)
            wait('storage menu dismissed', lambda: not keyboard.menu_open(main))
            print('Win32 storage menu dismissed', ascii(text(main)), flush=True)

        for stage in ('fill', 'shrink', 'blocked', 'verified', 'idle-read'):
            with running(Path(sys.argv[1]).resolve(), temp, temp) as app:
                main = find(None, 'MiniBrowserHost', '新标签页')
                field = find(main, 'Edit', '')
                wait('page renderer', visible_page)
                if stage == 'blocked':
                    folder = Path(temp)/'MyMiniBrowser'/'LocalStorage'
                    path, = folder.glob('*.localsto')
                    old = path.read_bytes()
                    with (folder/'.mmb-data.lock').open('r+b') as lock:
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                        show(stage)
                        assert store.waiting.wait(10) and path.read_bytes() == old
                        sleep(.5)
                        warned = storage_limits.warning in text(main)
                    store.resume.set()
                    wait('parent committed', lambda: 'Limit-partial' in text(main) and path.read_bytes() != old)
                    assert storage_limits.warning in text(main)
                    assert list(folder.glob('*.localsto')) == [path]
                    print('Win32 warning retained while only the frame was unsaved', flush=True)
                    store.finish.set()
                    wait('retried', lambda: 'Limit-retried' in text(main) and
                         storage_limits.warning not in text(main) and len(list(folder.glob('*.localsto'))) == 2)
                    print('Win32 locked commit, warning, same-page retry', warned, flush=True)
                else:
                    show(stage)
                if stage == 'verified':
                    original = visible_page()
                    contents = {p: p.read_bytes() for p in folder.glob('*.localsto')}
                    assert len(contents) == 2 and original
                    with (folder/'.mmb-data.lock').open('r+b') as lock:
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                        show('idle')
                        wait('pending retry', lambda: storage_limits.warning in text(main))
                        retry()
                        try:
                            wait('failed retry', lambda: '网站数据未保存，重试失败' in text(main))
                        finally:
                            print('Win32 retry result', ascii(text(main)), flush=True)
                        assert all(p.read_bytes() == before for p, before in contents.items())
                    retry()
                    wait('manual retry complete', lambda: 'Limit-idle' in text(main) and
                         storage_limits.warning not in text(main))
                    assert visible_page() == original
                    assert all(p.read_bytes() != before for p, before in contents.items())
                    retry(False)
                    print('Win32 manual retry failed then saved both idle frames without a page edit', flush=True)
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
        assert store.visits == ['fill', 'shrink', 'blocked', 'verified', 'idle', 'idle-read']
        assert warned, 'No visible warning when the storage commit failed'
    sys.exit(0)


if sys.argv[2:] in (['storage'], ['storage-long']):
    endurance = sys.argv[2] == 'storage-long'
    turns = 4096 if endurance else 40
    reject_invalid_lock('.mmb-cookies.lock', linked=False)
    reject_invalid_lock('.mmb-data.lock', linked=True)
    import site_data
    with page_directory() as temp, site_data.site() as store, site_data.site() as kept:
        def storage(stage, port=store.server_port):
            url = f'http://127.0.0.1:{port}/'+('write' if stage == 'reload' else stage)
            if stage == 'reload':
                post(user.GetDlgItem(main, 102), BM_CLICK)
            else:
                assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                post(field, WM_KEYDOWN, 13)
            wait('storage '+stage, lambda: 'Storage-error-' in text(main) or
                 ('Storage-'+stage in text(main) and text(field) == url))
            title = text(main)
            print('Win32 Web Storage', stage, ascii(title), flush=True)
            assert 'Storage-'+stage in title and text(field) == url

        def switch_and_check(pid, expected):
            post(main, 0x111, 113)
            try:
                wait(expected, lambda: visible_page() == pid and (
                    'Storage-'+expected in text(main) or 'Storage-error-' in text(main)))
            finally:
                print('Win32 live storage', expected, ascii(text(main)), flush=True)
            assert 'Storage-'+expected in text(main)

        def manage_sites():
            target = f'http://127.0.0.1:{store.server_port}'
            other = f'http://127.0.0.1:{kept.server_port}'
            root = Path(temp) / 'MyMiniBrowser' / 'LocalStorage'
            prefix = f'local_http_127.0.0.1_{store.server_port}_'
            # Directory and ordinary file with valid-looking storage names.
            folder = root / (prefix + '2147483647.localsto')
            unrelated = root / (prefix + '-2147483648.localsto')
            folder.mkdir()
            with unrelated.open('xb') as out:
                out.write(b'unrelated')
            post(main, 0x111, 250)  # The native website data menu command.
            dialog = find(None, '#32770', '网站数据 · 本机存储')
            box = find(dialog, 'ListBox', '')
            clear = find(dialog, 'Button', '清除所选')
            def entries():
                buf = ct.create_unicode_buffer(1024)
                count = send(box, 0x18B, 0, buf)  # LB_GETCOUNT
                assert count <= 2
                result = []
                for index in range(count):
                    assert 0 < send(box, 0x189, index, buf) < len(buf)  # LB_GETTEXT
                    origin, amount = buf.value.split('  ·  ')
                    assert amount.endswith(' 字节') and int(amount.split()[0]) > 0
                    result.append(origin)
                return result
            expected = sorted([target, other])
            for answer in (7, IDYES):  # IDNO, then explicit confirmation
                assert entries() == expected
                post(box, 0x186, expected.index(target))  # LB_SETCURSEL
                post(clear, BM_CLICK)
                prompt = find(None, '#32770', '清除此网站的本地存储')
                find(prompt, 'Static', target)
                post(user.GetDlgItem(prompt, answer), BM_CLICK)
                wait('confirmation closed', lambda: user.IsWindowEnabled(dialog))
            wait('other port retained', lambda: entries() == [other])
            assert folder.is_dir() and unrelated.read_bytes() == b'unrelated'
            print('Win32 retained unrelated file and directory with storage names', flush=True)
            post(user.GetDlgItem(dialog, IDCANCEL), BM_CLICK)
            wait('manager closed', lambda: user.IsWindowEnabled(main))
            wait('current tab cleared', lambda: 'Storage-clean-observe' in text(main))
            assert visible_page() == second
            switch_and_check(first, 'clean-manage')
            print('Win32 site manager cancel, clear, two live tabs and distinct port verified', flush=True)

        for step in ('write', 'resume', 'empty', 'manage', 'restart'):
            app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                                   env=dict(os.environ, LOCALAPPDATA=temp))
            try:
                main = find(None, 'MiniBrowserHost', '新标签页')
                field = find(main, 'Edit', '')
                first = wait('first renderer', visible_page)
                if step == 'resume':
                    assert low_label(draft) and website_grants(draft) == 1
                    print('Earlier local storage file opened with restricted SID and low integrity', flush=True)
                if step == 'manage':
                    storage('write', kept.server_port)
                storage('empty' if step == 'restart' else step)
                if step == 'write':
                    storage('reload')
                if step in ('write', 'resume', 'manage'):
                    post(user.GetDlgItem(main, 111), BM_CLICK)
                    wait('new tab', lambda: '新标签页' in text(main))
                    second = wait('second renderer', visible_page)
                    assert second != first
                if step == 'write':
                    storage('second')
                    switch_and_check(first, 'changed')
                    storage('merge')
                    switch_and_check(second, 'synced')
                    storage('remove')
                    switch_and_check(first, 'removed')
                elif step == 'resume':
                    with site_data.site() as foreign:
                        storage('empty', foreign.server_port)
                        assert foreign.visits == ['empty']
                    storage('clear')
                    switch_and_check(first, 'erased')
                elif step == 'manage':
                    storage('observe')
                    manage_sites()
                elif step == 'restart':
                    storage('read', kept.server_port)
                post(main, WM_CLOSE)
                assert app.wait(timeout=15) == 0
                if step == 'write':
                    draft, = (Path(temp)/'MyMiniBrowser'/'LocalStorage').glob('*.localsto')
                    simulate_earlier_install(draft.parent, draft)
            finally:
                if app.poll() is None:
                    app.kill()
                    app.wait(timeout=10)
        assert store.visits == ['write', 'reload', 'second', 'merge', 'remove', 'resume', 'clear', 'empty',
                                'manage', 'observe', 'empty']
        assert kept.visits == ['write', 'read']
        assert (Path(temp)/'MyMiniBrowser'/'LocalStorage'/'.mmb-data.lock').is_file()

    from windows_startup import check_startup, running
    executable = Path(sys.argv[1]).resolve()
    with page_directory() as temp:
        check_startup(executable, temp)

    # Keep both documents open. A read after a process restart alone cannot
    # show whether a cached StorageArea received the other window's event.
    with page_directory() as temp, site_data.site(turns=turns) as store, ExitStack() as hosts:
        def open_host():
            global app, main, field
            app = hosts.enter_context(running(executable, temp, temp))
            main = find(None, 'MiniBrowserHost', '新标签页')
            field = find(main, 'Edit', '')
            return app, main, field, wait('window renderer', visible_page)

        def use_host(host, stage=None, *, event=None):
            global app, main, field
            app, main, field, renderer = host
            assert visible_page() == renderer
            if stage:
                storage(stage, store.server_port)
            if event:
                url = text(field)
                try:
                    wait('cross-window '+event, lambda: 'Storage-'+event in text(main) or
                         'Storage-error-' in text(main))
                finally:
                    print('Win32 live window', event, ascii(text(main)), flush=True)
                assert 'Storage-'+event in text(main)
                assert text(field) == url and visible_page() == renderer

        def fresh_tab(host):
            use_host(host)
            post(user.GetDlgItem(main, 111), BM_CLICK)
            wait('new storage tab', lambda: '新标签页' in text(main) and visible_page() not in (None, host[3]))
            return app, main, field, visible_page()

        a = open_host()
        b = open_host()
        assert a[0].pid != b[0].pid and a[3] != b[3]
        use_host(a, 'write')
        use_host(a, 'reload')
        use_host(b, 'second')
        use_host(a, event='changed')
        use_host(a, 'merge')
        use_host(b, event='synced')
        use_host(b, 'remove')
        use_host(a, event='removed')
        a, b = fresh_tab(a), fresh_tab(b)
        use_host(a, 'resume')
        use_host(b, 'clear')
        use_host(a, event='erased')
        # Closing the first host must not break delivery to a later joiner.
        post(a[1], WM_CLOSE)
        assert a[0].wait(timeout=15) == 0
        c = open_host()
        use_host(b, 'manage')
        use_host(c, 'observe')
        post(main, 0x111, 250)
        dialog = find(None, '#32770', '网站数据 · 本机存储')
        post(find(dialog, 'Button', '清除所选'), BM_CLICK)
        prompt = find(None, '#32770', '清除此网站的本地存储')
        find(prompt, 'Static', f'http://127.0.0.1:{store.server_port}')
        post(user.GetDlgItem(prompt, IDYES), BM_CLICK)
        wait('site manager cleared', lambda: not user.IsWindowEnabled(user.GetDlgItem(dialog, 302)))
        post(user.GetDlgItem(dialog, IDCANCEL), BM_CLICK)
        use_host(c, event='clean-observe')
        use_host(b, event='clean-manage')
        # Retire the clear-only observer before the other host starts writing.
        use_host(c, 'empty')
        use_host(b, 'turn-a')
        if endurance:
            from windows_storage import observe
            pages = []
            for host in (b, c):
                use_host(host)
                pages.append(page_handle(hosts, host[3]))
        use_host(c, 'turn-b')
        if endurance:
            observe((b, c), turns, text, use_host, Path(temp)/'MyMiniBrowser'/'LocalStorage', store.server_port)
            assert all(kernel.WaitForSingleObject(handle, 0) == 258 for handle in pages)  # WAIT_TIMEOUT
        use_host(b, event='turn-a-done')
        use_host(c, event='turn-b-done')
        print('Win32', turns, 'alternating events verified with exact old and new values', flush=True)
        reader = open_host()
        use_host(reader, 'checkpoint', event='checkpoint-'+str(turns))
        post(reader[1], WM_CLOSE)
        assert reader[0].wait(timeout=15) == 0
        print('A fresh browser read the committed value', turns, 'with empty session storage', flush=True)
        for host, writer in ((b, 'a'), (c, 'b')):
            use_host(host)
            url = f'http://127.0.0.1:{store.server_port}/race-{writer}'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
        def agreed():
            values = [text(host[1]) for host in (b, c)]
            assert not any('Storage-error-' in value for value in values), values
            return next((winner for winner in 'ab' if all(
                value.endswith('Storage-result-'+winner) for value in values)), None)
        try:
            winner = wait('same-key convergence', agreed)
        finally:
            print('Win32 same-key results', [ascii(text(host[1])) for host in (b,c)], flush=True)
        for host in (b, c):
            use_host(host, event='result-'+winner)
        for process, hwnd, *_ in (b, c):
            post(hwnd, WM_CLOSE)
            assert process.wait(timeout=15) == 0
        restart = open_host()
        use_host(restart, 'winner', event='winner-'+winner)
        post(main, WM_CLOSE)
        assert app.wait(timeout=15) == 0
        assert store.visits[:12] == ['write', 'reload', 'second', 'merge', 'remove', 'resume', 'clear',
                                    'manage', 'observe', 'empty', 'turn-a', 'turn-b']
        assert store.visits[12] == 'checkpoint'
        assert sorted(store.visits[13:15]) == ['race-a', 'race-b'] and store.visits[15:] == ['winner']
        print('Win32 independent same-key edits converged and survived restart', flush=True)
        print('Win32 cross-window write, update, delete, clear and replacement host verified without reload', flush=True)

    # Two distinct host processes share one profile. Dispatch both navigations
    # before waiting for either title: /left and /right deliberately rendezvous
    # at the HTTP server after reading the same initial document.
    with page_directory() as temp, site_data.site() as store:
        root = Path(temp)/'MyMiniBrowser'/'LocalStorage'

        for stages in (('empty', 'empty'), ('seed',), ('left', 'right'), ('both',), ('special',)):
            with ExitStack() as handles:
                hosts = [(handles.enter_context(running(executable, temp, temp)), stage) for stage in stages]
                pending = []
                for app, stage in hosts:
                    try:
                        main = find(None, 'MiniBrowserHost', '新标签页')
                    except TimeoutError:
                        for app, name in hosts:
                            captions = [ascii(text(h)) for h in windows(None, 'MiniBrowserHost')]
                            dialogs = [ascii(text(s)) for h in windows(None, '#32770')
                                       for s in windows(h, 'Static')]
                            print('Win32 shared startup', name, app.pid, app.poll(), captions, dialogs, flush=True)
                        raise
                    field = find(main, 'Edit', '')
                    renderer = wait('shared profile renderer', visible_page)
                    page_handle(handles, renderer)
                    url = f'http://127.0.0.1:{store.server_port}/{stage}'
                    pending.append((app, main, field, renderer, url, stage))
                assert len({entry[3] for entry in pending}) == len(stages)
                for app, main, field, renderer, url, stage in pending:
                    assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                    post(field, WM_KEYDOWN, 13)
                for app, main, field, renderer, url, stage in pending:
                    expected = 'Storage-' + ('write' if stage == 'seed' else stage)
                    wait(stage, lambda: 'Storage-error-' in text(main) or
                         (expected in text(main) and text(field) == url))
                    assert expected in text(main) and visible_page() == renderer, ascii(text(main))
                    print('Win32 shared profile', app.pid, renderer, stage, flush=True)
                for app, main, *_ in pending:
                    post(main, WM_CLOSE)
                for app, stage in hosts:
                    assert app.wait(timeout=15) == 0, stage
            assert low_label(root) and website_grants(root) == 2
            locks = [root/'.mmb-cookies.lock', root/'.mmb-data.lock']
            assert all(low_label(item) and website_grants(item) == 1 for item in locks)
            if stages != ('empty', 'empty'):
                draft, = root.glob('*.localsto')
                assert low_label(draft) and website_grants(draft) == 1
                if stages == ('seed',):
                    simulate_earlier_install(root, draft, *locks)
        assert store.visits[:3] == ['empty', 'empty', 'write']
        assert sorted(store.visits[3:5]) == ['left', 'right'] and store.visits[5:] == ['both', 'special']
        print('Win32 two hosts verified fresh profile, migration, merged writes and UTF-16 restart', flush=True)
    sys.exit(0)


with page_directory() as temp:
    # A portable browser must also start from a directory that is not
    # readable through the shared system groups. Do not grant the EXE access.
    program = Path(temp) / '便携浏览器.exe'
    shutil.copyfile(Path(sys.argv[1]).resolve(), program)
    before = security_entries(program)
    env = dict(os.environ, LOCALAPPDATA=temp)
    env.pop('MMB_CA_FILE', None)
    result = subprocess.run([program, '--check'], env=env, cwd=temp, timeout=60)
    log = (program.parent/'gui-check.log').read_text(errors='replace')
    assert result.returncode == 0 and 'Live Win32 tab survived close' in log, (result.returncode, log)
    assert security_entries(program) == before
    print('Win32 portable private executable retained its permissions', flush=True)
    for size in (None, 0, 16*1024*1024+1):
        ca = program.parent / 'invalid-bundle.pem'
        if size is not None:
            with ca.open('wb') as out:
                out.truncate(size)
        result = subprocess.run([program, '--check'], env=dict(env, MMB_CA_FILE=str(ca)), cwd=temp, timeout=30)
        log = (program.parent/'gui-check.log').read_bytes()
        assert result.returncode == 10 and b'Cannot load MMB_CA_FILE' in log and b'Started renderer' not in log
    ca.write_bytes(b'-----BEGIN CERTIFICATE-----\nYWJj\n-----END CERTIFICATE-----\n')
    app = subprocess.Popen([program], env=dict(env, MMB_CA_FILE=str(ca)), cwd=temp)
    try:
        dialog = find(None, '#32770', 'My Mini Browser')
        find(dialog, 'Static', 'MMB_CA_FILE')
        assert not windows(None, 'MiniBrowserHost')
        # Unlike the file chooser, the single-button message box can expose
        # a different button ID. Scope the lookup to this process and dialog.
        button, = wait('certificate error button', lambda: windows(dialog, 'Button'))
        assert user.IsWindowEnabled(button) and text(button)
        print('Win32 certificate error button ID', user.GetDlgCtrlID(button), flush=True)
        post(button, BM_CLICK)
        assert app.wait(timeout=10) == 10
    finally:
        if app.poll() is None:
            app.kill()
            app.wait(timeout=5)
    print('Win32 missing, empty, oversized and malformed CA bundles rejected before launch', flush=True)

with page_directory(seed_profile=True) as temp:
    # A grant may initially affect only new files. Show the ordinary user
    # the affected location before even creating a website subdirectory.
    program = Path(sys.argv[1]).resolve()
    profile = Path(temp)/'MyMiniBrowser'
    profile.mkdir()
    env = dict(os.environ, LOCALAPPDATA=temp)
    env.pop('MMB_CA_FILE', None)
    subprocess.run(['icacls', profile, '/grant', '*S-1-1-0:(OI)(IO)R'], check=True,
                   stdout=subprocess.DEVNULL)
    assert any(ace[0] == 0 and ace[1] & 9 == 9 for ace in security_entries(profile))
    old = file_dacl(profile)
    app = subprocess.Popen([program], cwd=temp, env=env)
    try:
        dialog = find(None, '#32770', 'My Mini Browser')
        message = text(find(dialog, 'Static', 'MyMiniBrowser 配置目录'))
        assert '备份' in message and '所有者' in message and '安全' in message
        assert not windows(None, 'MiniBrowserHost')
        button, = wait('private profile error button', lambda: windows(dialog, 'Button'))
        post(button, BM_CLICK)
        assert app.wait(timeout=10) == 16
        assert file_dacl(profile) == old and not list(profile.iterdir())
        print('Win32 showed the affected location and retained the inherit-only grant unchanged', flush=True)
    finally:
        if app.poll() is None:
            app.kill()
            app.wait(timeout=10)
    # Grant only attribute inspection. Do not require a specific ACL layout
    # when unrelated principals have no data or mutation rights.
    subprocess.run(['icacls', profile, '/remove:g', '*S-1-1-0'], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['icacls', profile, '/grant', '*S-1-1-0:(RA)'], check=True, stdout=subprocess.DEVNULL)
    old = file_dacl(profile)
    check = subprocess.run([program, '--check'], env=env, cwd=temp, timeout=60)
    if check.returncode:
        print('Win32 corrected profile startup', check.returncode,
              ascii((Path(temp)/'gui-check.log').read_text(errors='replace')[-400:]), flush=True)
        # Only report permission categories on the disposable fixture.
        subprocess.run(['pwsh', '-NoProfile', '-Command', r"""
            $sid = [Security.Principal.SecurityIdentifier]
            $user = [Security.Principal.WindowsIdentity]::GetCurrent().User
            function Get-Role($who) {
                if ($who -eq $user) { return 'self' }
                if ($who.Value -eq 'S-1-3-4') { return 'owner rights' }
                foreach ($role in 'LocalSystemSid','BuiltinAdministratorsSid','WorldSid','BuiltinUsersSid',
                                  'AuthenticatedUserSid','CreatorOwnerSid','BuiltinGuestsSid') {
                    if ($who.IsWellKnown($role)) { return $role }
                }
                return 'other'
            }
            $acl = Get-Acl -LiteralPath .\MyMiniBrowser
            Write-Host 'Profile owner' (Get-Role $acl.GetOwner($sid))
            foreach ($ace in $acl.GetAccessRules($true,$true,$sid)) {
                Write-Host 'Profile rule' (Get-Role $ace.IdentityReference) $ace.AccessControlType $ace.IsInherited $ace.PropagationFlags $ace.FileSystemRights
            }
        """], cwd=temp, check=True)
        raise AssertionError('Corrected profile did not open')
    assert file_dacl(profile) == old and (profile/'LocalStorage').is_dir()
    print('Win32 resumed after correction and kept the attributes-only grant', flush=True)

with page_directory(seed_profile=True) as temp, viewport.site() as url:
    profile = Path(temp)/'MyMiniBrowser'/'settings.mmb'
    profile.parent.mkdir()
    original = None
    for percent in viewport.levels:
        profile.write_bytes(f'MMB/1\nhome={url}\nzoom={percent}\n'.encode())
        app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                               env=dict(os.environ, LOCALAPPDATA=temp))
        try:
            main = find(None, 'MiniBrowserHost', 'Viewport-')
            size = viewport.dimensions(text(main))
            container, = windows(main, 'Static')
            client = wt.RECT()
            assert user.GetClientRect(container, ct.byref(client))
            # Check the first reported dimensions against the native page,
            # even if every zoom level were to use the same stale baseline.
            viewport.check_zoom((client.right, client.bottom), size, percent)
            if original is None:
                original = size
            viewport.check_zoom(original, size, percent)
            post(main, WM_CLOSE)
            assert app.wait(timeout=15) == 0
        finally:
            if app.poll() is None:
                app.kill()
                app.wait(timeout=10)


with page_directory() as temp, ThreadingHTTPServer(('127.0.0.1', 0), Page) as server, ExitStack() as handles:
    server.requests = []
    Thread(target=server.serve_forever, daemon=True).start()
    target = Path(temp) / '用户指定的文件.bin'
    app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                           env=dict(os.environ, LOCALAPPDATA=temp))
    try:
        main = find(None, 'MiniBrowserHost', '新标签页')
        field = find(main, 'Edit', '')
        first = wait('first renderer', visible_page)
        survivor = page_handle(handles, first)
        for path in ('/cancel', '/save'):
            url = f'http://127.0.0.1:{server.server_port}{path}'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            assert text(field) == url
            post(field, WM_KEYDOWN, 13)
            prompt = find(None, '#32770', 'My Mini Browser')
            find(prompt, 'Static', '131072')
            post(user.GetDlgItem(prompt, IDYES), BM_CLICK)
            dialog = find(None, '#32770', '保存附件')
            try:
                name = wait('file name control', lambda: filename_control(dialog))
            except TimeoutError:
                for kind in ('Edit', 'ComboBox', 'ComboBoxEx32', 'Button', 'DirectUIHWND'):
                    print(kind, [(user.GetDlgCtrlID(h), ascii(text(h))) for h in windows(dialog, kind)])
                raise
            print('File name control', user.GetDlgCtrlID(name), ascii(text(name)), flush=True)
            # Let the shell combo receive edit notifications for the chosen
            # path. Setting just the nested edit's text can leave the combo
            # pointing at its original selection.
            assert send(name, WM_SETTEXT, 0, ct.create_unicode_buffer(''))
            for char in str(target):
                post(name, WM_CHAR, ord(char))
            wait('typed Unicode path', lambda: text(name) == str(target))
            post(user.GetDlgItem(dialog, IDCANCEL if path == '/cancel' else IDOK), BM_CLICK)
            wait('return to browser', lambda: user.IsWindowEnabled(main) and not windows(None, '#32770'))
            if path == '/cancel':
                assert not target.exists()
            else:
                try:
                    wait('attachment on disk', target.is_file)
                except TimeoutError:
                    print('Files in test directory', [ascii(p.name) for p in Path(temp).iterdir()])
                    raise
                assert target.read_bytes() == payload
        assert server.requests == ['/cancel', '/save'], server.requests
        assert not (Path(temp) / 'from-server.bin').exists()
        with webapp.site() as port:
            url = f'http://127.0.0.1:{port}/app'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
            wait('application title', lambda: webapp.title in text(main))
            basket = f'http://127.0.0.1:{port}/basket/42'
            wait('pushState address', lambda: text(field) == basket)
            recover_page(handles, first, basket, url)
            forward = user.GetDlgItem(main, 101)
            assert forward and user.IsWindowEnabled(forward)
            post(forward, BM_CLICK)
            wait('forward', lambda: 'Basket-forward' in text(main) and text(field) == basket)
            print('Win32 same-document history verified Basket-forward', basket, flush=True)
        for fragment, expected in webapp.routes:
            with webapp.site() as port:
                url = f'http://127.0.0.1:{port}/app{fragment}'
                assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                post(field, WM_KEYDOWN, 13)
                target_path = '/branch' if fragment == '#limit' else '/basket/42'
                target_url = f'http://127.0.0.1:{port}{target_path}'
                wait(expected, lambda: expected in text(main) and text(field) == target_url)
                print('Win32 scripted history verified', expected, target_path, flush=True)
        post(main, WM_CLOSE)
        assert app.wait(timeout=15) == 0
        assert kernel.WaitForSingleObject(survivor, 3000) == 0
        print('Win32 address bar, cancel, Save As, Unicode path, 131072 bytes and clean exit verified')
        app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                               env=dict(os.environ, LOCALAPPDATA=temp))
        main = find(None, 'MiniBrowserHost', '新标签页')
        orphan = page_handle(handles, wait('page before host termination', visible_page))
        app.kill()
        app.wait(timeout=10)
        assert kernel.WaitForSingleObject(orphan, 5000) == 0
        print('Win32 job cleaned up the live web control after host termination', flush=True)
    finally:
        if app.poll() is None:
            app.kill()
            app.wait(timeout=10)
        server.shutdown()
