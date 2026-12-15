"""
Py2EXE Builder - a simple GUI to convert Python scripts into executables.

Uses PyInstaller under the hood.

Run from source:   python py2exe_gui.py
Package this app:  pip install pyinstaller
                   pyinstaller --onefile --windowed --name Py2EXE_Builder py2exe_gui.py

Notes:
- PyInstaller builds for the OS you run it on. For a Windows .exe, run on Windows.
- When this app is itself packaged as an .exe, it cannot use its own
  interpreter to run PyInstaller, so it uses a Python installed on the
  machine (auto-detected, or pick one with the "Python interpreter" field).
"""

import multiprocessing
import os
import queue
import shlex
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

FROZEN = getattr(sys, "frozen", False)
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def _works(cmd):
    """Return True if `cmd + ['--version']` runs and looks like Python."""
    try:
        r = subprocess.run(cmd + ["--version"], capture_output=True, text=True,
                           timeout=15, stdin=subprocess.DEVNULL,
                           creationflags=NO_WINDOW)
        return r.returncode == 0 and "python" in (r.stdout + r.stderr).lower()
    except Exception:
        return False


def find_python():
    """Find a usable Python interpreter command (list of args), or None."""
    if not FROZEN:
        return [sys.executable]
    candidates = []
    for name in ("python", "python3"):
        p = shutil.which(name)
        # skip the Microsoft Store stub that only opens the Store
        if p and "WindowsApps" not in p:
            candidates.append([p])
    if os.name == "nt" and shutil.which("py"):
        candidates.append([shutil.which("py"), "-3"])
    for c in candidates:
        if _works(c):
            return c
    return None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Py2EXE Builder")
        self.geometry("780x700")
        self.minsize(720, 620)

        self.log_q = queue.Queue()
        self.proc = None
        self.building = False

        default_out = os.path.join(os.path.expanduser("~"), "py2exe_output")
        self.script_var = tk.StringVar()
        self.name_var = tk.StringVar()
        self.out_var = tk.StringVar(value=default_out)
        self.icon_var = tk.StringVar()
        self.python_var = tk.StringVar()
        self.onefile_var = tk.BooleanVar(value=True)
        self.windowed_var = tk.BooleanVar(value=False)
        self.clean_var = tk.BooleanVar(value=True)
        self.hidden_var = tk.StringVar()
        self.extra_var = tk.StringVar()
        self.data_items = []

        self._build_ui()
        self.after(100, self._drain_log)
        self.after(400, self._startup_check)

    # ---------- UI ----------
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self, padding=10)
        main.pack(fill="both", expand=True)

        files = ttk.LabelFrame(main, text="Files")
        files.pack(fill="x", **pad)
        files.columnconfigure(1, weight=1)

        self._row(files, 0, "Python script *", self.script_var, self._pick_script)
        self._row(files, 1, "Output folder", self.out_var, self._pick_out)
        self._row(files, 2, "Icon (.ico)", self.icon_var, self._pick_icon)
        self._row(files, 3, "Python interpreter", self.python_var, self._pick_python)
        ttk.Label(files, text="leave blank to auto-detect", foreground="gray").grid(
            row=4, column=1, sticky="w", padx=8)

        ttk.Label(files, text="App name").grid(row=5, column=0, sticky="w", **pad)
        ttk.Entry(files, textvariable=self.name_var).grid(
            row=5, column=1, columnspan=2, sticky="ew", **pad)

        opts = ttk.LabelFrame(main, text="Options")
        opts.pack(fill="x", **pad)
        opts.columnconfigure(1, weight=1)
        ttk.Checkbutton(opts, text="Single file (--onefile)",
                        variable=self.onefile_var).grid(row=0, column=0, sticky="w", **pad)
        ttk.Checkbutton(opts, text="No console window (--windowed)",
                        variable=self.windowed_var).grid(row=0, column=1, sticky="w", **pad)
        ttk.Checkbutton(opts, text="Clean cache (--clean)",
                        variable=self.clean_var).grid(row=0, column=2, sticky="w", **pad)

        ttk.Label(opts, text="Hidden imports").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(opts, textvariable=self.hidden_var).grid(
            row=1, column=1, columnspan=2, sticky="ew", **pad)
        ttk.Label(opts, text="comma separated, e.g. pkg_a,pkg_b",
                  foreground="gray").grid(row=2, column=1, sticky="w", padx=8)
        ttk.Label(opts, text="Extra PyInstaller args").grid(row=3, column=0, sticky="w", **pad)
        ttk.Entry(opts, textvariable=self.extra_var).grid(
            row=3, column=1, columnspan=2, sticky="ew", **pad)

        data = ttk.LabelFrame(main, text="Extra data files / folders to bundle")
        data.pack(fill="x", **pad)
        self.data_list = tk.Listbox(data, height=3)
        self.data_list.pack(side="left", fill="x", expand=True, padx=8, pady=6)
        btns = ttk.Frame(data)
        btns.pack(side="right", padx=8)
        ttk.Button(btns, text="Add file", command=self._add_data_file).pack(fill="x", pady=1)
        ttk.Button(btns, text="Add folder", command=self._add_data_dir).pack(fill="x", pady=1)
        ttk.Button(btns, text="Remove", command=self._remove_data).pack(fill="x", pady=1)

        actions = ttk.Frame(main)
        actions.pack(fill="x", **pad)
        self.build_btn = ttk.Button(actions, text="Build EXE", command=self._start_build)
        self.build_btn.pack(side="left")
        self.cancel_btn = ttk.Button(actions, text="Cancel", command=self._cancel,
                                     state="disabled")
        self.cancel_btn.pack(side="left", padx=6)
        ttk.Button(actions, text="Open output folder",
                   command=self._open_out).pack(side="left")
        self.install_btn = ttk.Button(actions, text="Install/Update PyInstaller",
                                      command=self._install_pyinstaller)
        self.install_btn.pack(side="right")

        self.progress = ttk.Progressbar(main, mode="indeterminate")
        self.progress.pack(fill="x", **pad)

        logf = ttk.LabelFrame(main, text="Build log")
        logf.pack(fill="both", expand=True, **pad)
        self.log = tk.Text(logf, height=10, wrap="none", state="disabled",
                           bg="#111", fg="#ddd", insertbackground="#ddd")
        sb = ttk.Scrollbar(logf, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)

    def _row(self, parent, r, label, var, cmd):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=8, pady=4)
        ttk.Entry(parent, textvariable=var).grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(parent, text="Browse...", command=cmd).grid(row=r, column=2, padx=8, pady=4)

    # ---------- pickers ----------
    def _pick_script(self):
        p = filedialog.askopenfilename(title="Select Python script",
                                       filetypes=[("Python", "*.py *.pyw"), ("All", "*.*")])
        if p:
            self.script_var.set(p)
            self.name_var.set(os.path.splitext(os.path.basename(p))[0])

    def _pick_out(self):
        p = filedialog.askdirectory(title="Select output folder")
        if p:
            self.out_var.set(p)

    def _pick_icon(self):
        p = filedialog.askopenfilename(title="Select icon",
                                       filetypes=[("Icon", "*.ico"), ("All", "*.*")])
        if p:
            self.icon_var.set(p)

    def _pick_python(self):
        ft = [("Python", "python*.exe python*"), ("All", "*.*")] if os.name == "nt" \
            else [("All", "*.*")]
        p = filedialog.askopenfilename(title="Select python executable", filetypes=ft)
        if p:
            self.python_var.set(p)

    def _add_data_file(self):
        for p in filedialog.askopenfilenames(title="Add data files"):
            self._add_data(p, ".")

    def _add_data_dir(self):
        p = filedialog.askdirectory(title="Add data folder")
        if p:
            self._add_data(p, os.path.basename(p))

    def _add_data(self, src, dest):
        self.data_items.append((src, dest))
        self.data_list.insert("end", f"{src}  ->  {dest}")

    def _remove_data(self):
        for i in reversed(self.data_list.curselection()):
            self.data_list.delete(i)
            del self.data_items[i]

    # ---------- logging ----------
    def _log(self, text):
        self.log_q.put(text)

    def _drain_log(self):
        try:
            while True:
                text = self.log_q.get_nowait()
                self.log.configure(state="normal")
                self.log.insert("end", text)
                self.log.see("end")
                self.log.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self._drain_log)

    # ---------- Python / PyInstaller ----------
    def _python(self):
        """Interpreter command list to use, or None."""
        custom = self.python_var.get().strip().strip('"')
        if custom:
            return [custom]
        return find_python()

    def _run_quiet(self, cmd):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                               stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            return r.returncode == 0
        except Exception:
            return False

    def _has_pyinstaller(self, py):
        return self._run_quiet(py + ["-m", "PyInstaller", "--version"])

    def _need_python_msg(self):
        messagebox.showerror(
            "Python not found",
            "No Python installation was found on this computer.\n\n"
            "Install Python from python.org (tick 'Add python.exe to PATH'),\n"
            "or choose a python executable in the 'Python interpreter' field.")

    def _startup_check(self):
        py = self._python()
        if py is None:
            self._log("No Python interpreter found. Install Python or set the path above.\n")
            self._need_python_msg()
            return
        self._log("Using Python: " + " ".join(py) + "\n")
        if not self._has_pyinstaller(py):
            if messagebox.askyesno("PyInstaller not found",
                                   "PyInstaller is not installed for this Python. Install it now?"):
                self._install_pyinstaller()

    def _install_pyinstaller(self):
        if self.building:
            return
        py = self._python()
        if py is None:
            self._need_python_msg()
            return
        self._set_busy(True)
        self._log("Installing/updating PyInstaller...\n")
        threading.Thread(
            target=self._run,
            args=(py + ["-m", "pip", "install", "--upgrade", "pyinstaller"], None, False),
            daemon=True).start()

    def _build_cmd(self, py):
        script = self.script_var.get().strip()
        out = self.out_var.get().strip() or os.path.join(os.path.expanduser("~"), "py2exe_output")
        name = self.name_var.get().strip() or os.path.splitext(os.path.basename(script))[0]
        work = os.path.join(out, "_build")

        cmd = py + ["-m", "PyInstaller", "--noconfirm", "--name", name,
                    "--distpath", out, "--workpath", work, "--specpath", work]
        if self.onefile_var.get():
            cmd.append("--onefile")
        if self.windowed_var.get():
            cmd.append("--windowed")
        if self.clean_var.get():
            cmd.append("--clean")
        if self.icon_var.get().strip():
            cmd += ["--icon", self.icon_var.get().strip()]
        sep = ";" if os.name == "nt" else ":"
        for src, dest in self.data_items:
            cmd += ["--add-data", f"{src}{sep}{dest}"]
        for h in self.hidden_var.get().split(","):
            if h.strip():
                cmd += ["--hidden-import", h.strip()]
        if self.extra_var.get().strip():
            cmd += shlex.split(self.extra_var.get().strip(), posix=(os.name != "nt"))
        cmd.append(script)
        return cmd, os.path.dirname(script) or None

    def _start_build(self):
        script = self.script_var.get().strip()
        if not script or not os.path.isfile(script):
            messagebox.showerror("Missing script", "Please select a valid Python script.")
            return
        py = self._python()
        if py is None:
            self._need_python_msg()
            return
        if not self._has_pyinstaller(py):
            if messagebox.askyesno("PyInstaller not found",
                                   "PyInstaller is not installed for this Python. Install it now?"):
                self._install_pyinstaller()
            return
        try:
            os.makedirs(self.out_var.get().strip(), exist_ok=True)
        except OSError as e:
            messagebox.showerror("Output folder", f"Cannot create output folder:\n{e}")
            return
        cmd, cwd = self._build_cmd(py)
        self._log("\n$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd) + "\n")
        self._set_busy(True)
        threading.Thread(target=self._run, args=(cmd, cwd, True), daemon=True).start()

    def _run(self, cmd, cwd, is_build):
        ok = False
        try:
            self.proc = subprocess.Popen(
                cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, errors="replace",
                bufsize=1, creationflags=NO_WINDOW)
            for line in self.proc.stdout:
                self._log(line)
            self.proc.wait()
            ok = self.proc.returncode == 0
        except Exception as e:
            self._log(f"Error: {e}\n")
        finally:
            self.proc = None
            self.after(0, self._finish, ok, is_build)

    def _finish(self, ok, is_build):
        self._set_busy(False)
        if ok:
            self._log("\n=== SUCCESS ===\n")
            if is_build:
                messagebox.showinfo("Done", f"Build finished.\nOutput: {self.out_var.get()}")
        else:
            self._log("\n=== FAILED / CANCELLED ===\n")
            if is_build:
                messagebox.showerror("Build failed", "See the build log for details.")

    def _cancel(self):
        if self.proc:
            self.proc.terminate()

    def _set_busy(self, busy):
        self.building = busy
        state = "disabled" if busy else "normal"
        self.build_btn.configure(state=state)
        self.install_btn.configure(state=state)
        self.cancel_btn.configure(state="normal" if busy else "disabled")
        if busy:
            self.progress.start(12)
        else:
            self.progress.stop()

    def _open_out(self):
        p = self.out_var.get().strip()
        if not os.path.isdir(p):
            messagebox.showinfo("Not found", "Output folder does not exist yet.")
            return
        if os.name == "nt":
            os.startfile(p)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])


if __name__ == "__main__":
    multiprocessing.freeze_support()
    App().mainloop()
