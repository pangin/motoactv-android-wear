#!/usr/bin/env python3
"""The installer in a window. Every step is motoactv.py's; this only shows it.

Needs Python with Tk: part of the python.org installers for Windows and macOS, python3-tk on Linux.
"""

import argparse
import locale
import os
import queue
import subprocess
import sys
import threading
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import motoactv                                             # noqa: E402
from motoactv import tr                                     # noqa: E402

STEPS = (("Check", motoactv.cmd_check), ("Back up", motoactv.cmd_backup), ("Build", motoactv.cmd_build),
         ("Install", motoactv.cmd_install))
WAITING, RUNNING, DONE, FAILED = "○", "●", "✓", "✕"
COLOUR = {WAITING: "#8a8f98", RUNNING: "#1a73e8", DONE: "#188038", FAILED: "#d93025"}


def language():
    if os.environ.get("ACTV_LANG"):
        return os.environ["ACTV_LANG"]
    names = [os.environ.get(k, "") for k in ("LC_ALL", "LC_MESSAGES", "LANG")]
    if sys.platform == "win32":
        import ctypes
        names = [locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")]
    return "ko" if any(n.startswith("ko") for n in names) else "en"


class Window:
    def __init__(self, root, home):
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
        self.tk, self.root, self.messagebox, self.filedialog = tk, root, messagebox, filedialog
        self.places = motoactv.Places(home)
        self.args = argparse.Namespace(serial=None, dev=False, again=False, files=False)
        self.inbox = queue.Queue()
        self.worker = None
        self.writing = False
        motoactv.show = lambda text: self.inbox.put(("line", text))
        motoactv.confirm = self.confirm

        root.title(tr("Android Wear for MOTOACTV"))
        root.minsize(620, 500)
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(root)
        if sys.platform.startswith("linux") and "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Title.TLabel", font=("TkDefaultFont", 16, "bold"))
        style.configure("Big.TButton", font=("TkDefaultFont", 12, "bold"), padding=10)

        page = ttk.Frame(root, padding=20)
        page.pack(fill="both", expand=True)
        ttk.Label(page, text=tr("Android Wear for MOTOACTV"), style="Title.TLabel").pack(anchor="w")
        ttk.Label(page, text=tr("Connect the watch with its stock firmware running and USB debugging on."),
                  wraplength=560, justify="left").pack(anchor="w", pady=(4, 14))

        row = ttk.Frame(page)
        row.pack(fill="x")
        self.marks = []
        for i, (name, _command) in enumerate(STEPS):
            cell = ttk.Frame(row)
            cell.grid(row=0, column=i, sticky="ew", padx=(0, 8))
            row.columnconfigure(i, weight=1)
            mark = tk.Label(cell, text=WAITING, font=("TkDefaultFont", 14), fg=COLOUR[WAITING])
            mark.pack(side="left")
            ttk.Label(cell, text="%d. %s" % (i + 1, tr(name))).pack(side="left", padx=4)
            self.marks.append(mark)

        self.main = ttk.Button(page, text=tr("Install Android Wear"), style="Big.TButton", command=self.install)
        self.main.pack(fill="x", pady=(16, 8))
        self.bar = ttk.Progressbar(page, mode="indeterminate")
        self.bar.pack(fill="x")
        self.state = ttk.Label(page, text=tr("Ready."), wraplength=560, justify="left")
        self.state.pack(anchor="w", pady=(8, 4))

        box = ttk.Frame(page)
        box.pack(fill="both", expand=True, pady=(4, 10))
        self.log = tk.Text(box, height=10, wrap="word", state="disabled", relief="flat", background="#f4f5f7",
                           foreground="#202124", font="TkFixedFont", padx=8, pady=6)
        scroll = ttk.Scrollbar(box, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)

        backups = ttk.Frame(page)
        backups.pack(fill="x", pady=(0, 6))
        self.buttons = [self.main]
        for label, command in (("Back up", motoactv.cmd_backup), ("Verify backup on this PC", motoactv.cmd_verify_backup),
                               ("Restore original recovery", motoactv.cmd_restore)):
            button = ttk.Button(backups, text=tr(label), command=lambda cmd=command: self.run(
                lambda: cmd(self.places, self.args)))
            button.pack(side="left", padx=(0, 6))
            self.buttons.append(button)

        row = ttk.Frame(page)
        row.pack(fill="x")
        for name, command in (("Check", self.check), ("Start Wear", self.start), ("Remove Wear", self.remove)):
            button = ttk.Button(row, text=tr(name), command=command)
            button.pack(side="left", padx=(0, 6))
            self.buttons.append(button)
        ttk.Button(row, text=tr("Open folder"), command=self.folder).pack(side="right")
        button = ttk.Button(row, text=tr("Find adb ..."), command=self.find_adb)
        button.pack(side="right", padx=6)
        self.buttons.append(button)
        root.after(100, self.read)

    # ── what the buttons do ──
    def install(self):
        def work():
            watch = None
            for i, (_name, command) in enumerate(STEPS):
                self.inbox.put(("mark", i, RUNNING))
                if command is motoactv.cmd_install:         # a good while after the check
                    watch = motoactv.cmd_check(self.places, self.args)
                    command(self.places, self.args, watch)
                elif command is motoactv.cmd_check:
                    watch = command(self.places, self.args)
                else:
                    command(self.places, self.args, watch)
                self.inbox.put(("mark", i, DONE))
        for i in range(len(STEPS)):
            self.mark(i, WAITING)
        self.run(work)

    def check(self):
        self.mark(0, RUNNING)

        def work():
            motoactv.cmd_check(self.places, self.args)
            self.inbox.put(("mark", 0, DONE))
        self.run(work)

    def start(self):
        self.run(lambda: motoactv.cmd_start(self.places, self.args))

    def remove(self):
        self.run(lambda: motoactv.cmd_uninstall(self.places, self.args))

    def folder(self):
        self.places.make()
        path = str(self.places.home)
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])

    def find_adb(self):
        path = self.filedialog.askopenfilename(title="adb")
        if path:
            motoactv.ADB = path

    # ── the work, in a thread of its own ──
    def run(self, work):
        if self.worker and self.worker.is_alive():
            return

        def guarded():
            try:
                self.places.make()
                work()
                self.inbox.put(("end", DONE, tr("Finished.")))
            except motoactv.Problem as problem:
                self.inbox.put(("end", FAILED, str(problem)))
            except Exception:
                text = traceback.format_exc()
                self.inbox.put(("line", text))
                self.inbox.put(("end", FAILED, tr("An error in the installer:\n%s", text.strip().splitlines()[-1])))

        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        for button in self.buttons:
            button.state(["disabled"])
        self.state.configure(text=tr("Working. Leave the cable in."), foreground="")
        self.bar.start(12)
        self.worker = threading.Thread(target=guarded, daemon=True)
        self.worker.start()

    def confirm(self, what):
        """Called from the worker: the question itself belongs to the window's thread."""
        text = (tr("Restore the recovery image from this watch's backup? Its boot partition and data will be preserved.")
                if what == "restore" else tr("This puts the recovery partition back as it was before. Android Wear can no longer be started.\n\n"
                   "Remove it now?") if what == "uninstall" else
                tr("This writes the watch's recovery partition and puts Android Wear's files on its storage. The stock "
                   "firmware stays and still starts at a normal power-on.\n\nThere is no factory image for this watch, so "
                   "keep a copy of the backup on another disk:\n%s\n\nInstall now?", self.places.backups))
        answer = queue.Queue()
        self.inbox.put(("ask", text, answer))
        return answer.get()

    def read(self):
        try:
            while True:
                what, *rest = self.inbox.get_nowait()
                if what == "line":
                    self.log.configure(state="normal")
                    self.log.insert("end", rest[0] + "\n")
                    self.log.see("end")
                    self.log.configure(state="disabled")
                elif what == "mark":
                    self.mark(*rest)
                elif what == "ask":
                    self.writing = self.messagebox.askyesno(
                        tr("Android Wear for MOTOACTV"), rest[0], icon="warning", default="no", parent=self.root)
                    rest[1].put(self.writing)
                elif what == "end":
                    self.end(*rest)
        except queue.Empty:
            pass
        self.root.after(100, self.read)

    def end(self, how, text):
        self.bar.stop()
        self.writing = False
        for button in self.buttons:
            button.state(["!disabled"])
        if how == FAILED:
            for i, mark in enumerate(self.marks):
                if mark["text"] == RUNNING:
                    self.mark(i, FAILED)
        self.state.configure(text=text, foreground=COLOUR[how])

    def mark(self, i, how):
        self.marks[i].configure(text=how, fg=COLOUR[how])

    def close(self):
        if self.worker and self.worker.is_alive():
            if self.writing:
                self.messagebox.showwarning(tr("Android Wear for MOTOACTV"),
                                            tr("The watch is being written to. Please wait until it is finished."))
                return
            if not self.messagebox.askyesno(tr("Android Wear for MOTOACTV"), tr("Stop and close?")):
                return
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", default="~/motoactv-wear")
    args = parser.parse_args()
    motoactv.LANGUAGE = language()
    try:
        import tkinter
        root = tkinter.Tk()
    except Exception as error:
        sys.exit("This Python has no window system (%s).\nOn Linux: install python3-tk. "
                 "Or use the command line: motoactv.py all" % error)
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    Window(root, args.home)
    root.mainloop()


if __name__ == "__main__":
    main()
