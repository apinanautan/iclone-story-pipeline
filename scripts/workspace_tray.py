"""One visible Windows notification-area icon for the existing Studio Hub.

No service, elevation or new worker for production. All Tk operations run on
its existing UI thread; tray callbacks only enqueue local UI commands.
"""
from __future__ import annotations

import ctypes
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from ctypes import wintypes

APP_NAME="Studio Hub"
INSTANCE_NAME=r"Local\StudioHub.AIProduction"
ERROR_ALREADY_EXISTS=183
ICON_NAME="studio_byte.ico"


class Instance:
    """Session-local single-instance handle and ordinary show-window signal."""
    def __init__(self,name=INSTANCE_NAME):
        api=ctypes.WinDLL("kernel32",use_last_error=True)
        api.CreateEventW.argtypes=[wintypes.LPVOID,wintypes.BOOL,wintypes.BOOL,wintypes.LPCWSTR]
        api.CreateEventW.restype=wintypes.HANDLE
        api.CreateMutexW.argtypes=[wintypes.LPVOID,wintypes.BOOL,wintypes.LPCWSTR]
        api.CreateMutexW.restype=wintypes.HANDLE
        api.SetEvent.argtypes=[wintypes.HANDLE];api.SetEvent.restype=wintypes.BOOL
        api.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        api.WaitForSingleObject.restype=wintypes.DWORD
        api.CloseHandle.argtypes=[wintypes.HANDLE];api.CloseHandle.restype=wintypes.BOOL
        self.api=api
        self.event=api.CreateEventW(None,False,False,name+".Show")
        if not self.event:raise ctypes.WinError(ctypes.get_last_error())
        self.mutex=api.CreateMutexW(None,False,name)
        error=ctypes.get_last_error()
        if not self.mutex:
            api.CloseHandle(self.event);self.event=None
            raise ctypes.WinError(error)
        self.primary=error!=ERROR_ALREADY_EXISTS

    def signal(self):
        if not self.api.SetEvent(self.event):raise ctypes.WinError(ctypes.get_last_error())

    def show_requested(self):
        return self.api.WaitForSingleObject(self.event,0)==0

    def close(self):
        for key in ("mutex","event"):
            handle=getattr(self,key,None)
            if handle:self.api.CloseHandle(handle);setattr(self,key,None)


def pythonw():
    executable=Path(sys.executable)
    candidate=executable.with_name("pythonw.exe")
    return candidate if candidate.is_file() else executable


def canonical_command(root):
    local=Path(os.environ["LOCALAPPDATA"])
    launcher=local/"Ai-iClone Live Code"/"launch_live_code.pyw"
    if not launcher.is_file():raise FileNotFoundError("Studio Hub launcher is missing")
    return [str(pythonw()),str(launcher),"--tray"]


def startup_folder():
    from win32com.shell import shell,shellcon
    return Path(shell.SHGetFolderPath(0,shellcon.CSIDL_STARTUP,0,0))


class StartupShortcut:
    """A normal, reversible per-user Startup shortcut, never a service/task."""
    def __init__(self,root,folder=None,command=None):
        self.root=Path(root).resolve()
        self.folder=Path(folder) if folder is not None else startup_folder()
        self.path=self.folder/"Studio Hub.lnk"
        self.command=list(command) if command is not None else canonical_command(self.root)
        self.icon=self.root/"scripts"/ICON_NAME

    @property
    def arguments(self):
        return subprocess.list2cmdline(self.command[1:])

    def _open(self):
        import win32com.client
        return win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(self.path))

    def owned(self):
        if not self.path.is_file():return False
        link=self._open()
        norm=lambda x:os.path.normcase(os.path.normpath(x))
        return (norm(link.TargetPath)==norm(self.command[0]) and
                link.Arguments==self.arguments and
                norm(link.WorkingDirectory)==norm(str(self.root)))

    def enabled(self):
        return self.owned()

    def enable(self):
        if not self.icon.is_file():raise FileNotFoundError("Studio Hub icon is missing")
        if self.path.exists() and not self.owned():
            raise RuntimeError("Startup shortcut name already belongs to a different app")
        self.folder.mkdir(parents=True,exist_ok=True)
        link=self._open()
        link.TargetPath=self.command[0]
        link.Arguments=self.arguments
        link.WorkingDirectory=str(self.root)
        link.IconLocation=str(self.icon)+",0"
        link.Description="Studio Hub AI Production (notification area)"
        link.Save()
        if not self.owned():raise RuntimeError("Startup shortcut readback failed")

    def disable(self):
        if self.path.exists():
            if not self.owned():raise RuntimeError("Not our startup shortcut")
            self.path.unlink()


class Controller:
    """The app's single tray icon. Exit/restart use existing close guards."""
    def __init__(self,app,instance,icon_path,*,startup=None,hidden=False,icon_factory=None):
        self.app=app;self.instance=instance;self.startup=startup
        self.hidden=hidden;self.ready=threading.Event();self.failed=threading.Event()
        self.events=queue.SimpleQueue();self.restart=False;self.stopped=False
        self._startup_checked=bool(startup and startup.enabled())
        self._initial_hidden=hidden
        self._poll_job=None;self._ready_job=None;self._hide_job=None
        self.app.tray_controller=self
        import pystray
        from PIL import Image
        with Image.open(icon_path) as original:
            image=original.convert("RGBA")
        item=pystray.MenuItem
        menu=pystray.Menu(
            item("เปิด Studio Hub",self._enqueue("show"),default=True),
            item("ย่อไปที่ Tray",self._enqueue("hide")),
            item("เปิดพร้อม Windows",self._enqueue("startup"),checked=lambda _:self._startup_checked,enabled=startup is not None),
            pystray.Menu.SEPARATOR,
            item("รีสตาร์ต",self._enqueue("restart")),
            item("ออกจาก Studio Hub",self._enqueue("exit")))
        factory=icon_factory or pystray.Icon
        self.icon=factory("StudioHub",image,"Studio Hub | AI Production",menu)
        self.app.protocol("WM_DELETE_WINDOW",self.hide)
        self.app.bind("<Unmap>",self._on_unmap,add="+")
        self.icon.run_detached(setup=self._setup)
        self._poll_job=self.app.after(100,self.poll)
        # Never make the app inaccessible while waiting for the tray icon.
        if hidden:self.app.withdraw()
        self._ready_job=self.app.after(4000,self._check_ready)

    def _enqueue(self,action):
        def callback(icon,item):
            self.events.put(action)
        return callback

    def _setup(self,icon):
        try:
            icon.visible=True
            if not icon.visible:raise RuntimeError("Tray icon unavailable")
            self.ready.set()
        except Exception:
            self.failed.set()

    def _check_ready(self):
        self._ready_job=None
        if self.stopped:return
        if not self.ready.is_set():
            self.failed.set();self.show()

    def _on_unmap(self,event):
        if event.widget is self.app and self.app.state()=="iconic" and self._hide_job is None:
            self._hide_job=self.app.after_idle(self._hide_if_iconic)

    def _hide_if_iconic(self):
        self._hide_job=None
        if not self.stopped and self.app.state()=="iconic":self.hide()

    def _usable(self):
        return self.ready.is_set() and not self.failed.is_set() and bool(self.icon.visible)

    def hide(self):
        if self.stopped:return
        if not self._usable():
            # If tray setup failed, preserve access and the original close.
            if self.failed.is_set():self.app.close()
            return
        # One existing mascot and Runtime follow the app into the tray.
        # Promote an embedded mascot to its existing floating presentation;
        # never destroy or duplicate a floating window just to hide the Hub.
        self.app.mascot_on_screen.set(True)
        self.app.toggle_screen_mascot()
        self.hidden=True
        self.app.withdraw()

    def show(self):
        if self.stopped:return
        self.hidden=False;self._initial_hidden=False
        self.app.deiconify();self.app.lift()
        # Keep the same floating character; the existing checkbox can move
        # it back into the visible Hub if the owner explicitly chooses.

    def _startup(self):
        if self.startup is None:return
        try:
            if self.startup.enabled():self.startup.disable()
            else:self.startup.enable()
            self._startup_checked=self.startup.enabled()
            self.icon.update_menu()
        except Exception:
            self.show()
            from tkinter import messagebox
            messagebox.showerror(APP_NAME,"เปลี่ยนการเปิดพร้อม Windows ไม่สำเร็จ",parent=self.app)

    def _exit(self,restart=False):
        # Existing Workspace.close refuses ongoing rendering/L4 allocation.
        # Show the owner its guard dialog if it needs attention.
        if self.hidden:self.show()
        self.app.close()
        if self.app.closed:
            self.restart=restart
            self.stop()

    def poll(self):
        self._poll_job=None
        if self.stopped or self.app.closed:return
        if self.failed.is_set() and self.hidden:self.show()
        if self.instance.show_requested():self.show()
        if self._initial_hidden and self._usable():
            self._initial_hidden=False;self.hide()
        for _ in range(10):
            try:action=self.events.get_nowait()
            except queue.Empty:break
            if action=="show":self.show()
            elif action=="hide":self.hide()
            elif action=="startup":self._startup()
            elif action in ("exit","restart"):
                self._exit(action=="restart")
                if self.stopped or self.app.closed:return
        self._poll_job=self.app.after(100,self.poll)

    def stop(self):
        if self.stopped:return
        self.stopped=True
        # Cancel only our scheduled callbacks; Tk can otherwise emit a stale
        # command warning during teardown or a subsequent test root.
        import tkinter as tk
        for attr in ("_poll_job","_ready_job","_hide_job"):
            job=getattr(self,attr,None)
            if job is not None:
                try:self.app.after_cancel(job)
                except tk.TclError:pass
                setattr(self,attr,None)
        self.icon.stop()
        # The Windows backend removes its icon when the message loop exits.
        # Do not launch a replacement while the old tray owner still lives.
        thread=getattr(self.icon,"_thread",None)
        if isinstance(thread,threading.Thread) and thread is not threading.current_thread():
            thread.join(timeout=4)
            if thread.is_alive():self.restart=False


def run_workspace(factory,root,*,hidden=False,restart_command=None):
    """Shared entry for desktop shortcut, startup and normal GUI launches."""
    if os.name!="nt":
        factory().mainloop();return
    instance=Instance()
    controller=None;app=None;restart=False
    try:
        if not instance.primary:
            if not hidden:instance.signal()
            return
        app=factory()
        root=Path(root)
        try:
            startup=StartupShortcut(root)
            controller=Controller(app,instance,root/"scripts"/ICON_NAME,startup=startup,hidden=hidden)
        except Exception:
            # Fall back to a visible regular window, never an invisible app.
            app.protocol("WM_DELETE_WINDOW",app.close)
            app.deiconify()
        app.mainloop()
        restart=bool(controller and controller.restart and app.closed)
        if restart:
            # Wait for existing read/model worker shutdown before replacing
            # the process. Do not start a second production owner.
            for pool in (getattr(app,"pool",None),getattr(getattr(app,"luna_runtime",None),"pool",None)):
                if pool is not None:pool.shutdown(wait=True,cancel_futures=True)
    finally:
        if controller:controller.stop()
        instance.close()
    if restart and restart_command:
        subprocess.Popen(list(restart_command),cwd=str(root),shell=False)
