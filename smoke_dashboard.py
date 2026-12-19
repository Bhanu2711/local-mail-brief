"""Explicit Windows dashboard smoke with synthetic data and a temporary app-data folder."""
from contextlib import closing
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, simpledialog
import time
from unittest.mock import patch

import agent


def widgets(w):
    for child in w.winfo_children():
        yield child
        yield from widgets(child)


def main():
    original_tk = tk.Tk
    seen = {}
    checked = 0
    started = time.monotonic()

    def make_window(*args, **kwargs):
        window = original_tk(*args, **kwargs)
        window.withdraw()
        window.winfo_screenwidth = lambda: 1024
        window.winfo_screenheight = lambda: 576

        def inspect():
            nonlocal checked
            found = list(widgets(window))
            trees = [w for w in found if isinstance(w, ttk.Treeview)]
            texts = [w for w in found if isinstance(w, tk.Text)]
            labels = [str(w.cget("text")) for w in found if isinstance(w, ttk.Label)]
            close = window.protocol("WM_DELETE_WINDOW")
            if close and window.title().endswith("OFFLINE DEMO") and "Complete" in labels and len(trees) == len(texts) == 1:
                tree, detail = trees[0], texts[0]
                checked += 1
                if len(tree.get_children()) == 3 and "old-fixture" not in tree.get_children():
                    tree.selection_set(tree.get_children()[0])
                    if checked > 2 and "Synthetic preview:" in detail.get("1.0","end"):
                        seen["summary"] = True
                        seen["interval_rows"] = 3
                        seen["offline_status"] = True
                        window.tk.call(close)
                        return
            if time.monotonic() - started > 14:
                seen["timed_out"] = True
                if close: window.tk.call(close)
                else: window.destroy()
                return
            window.after(200, inspect)

        window.after(100, inspect)
        return window

    with tempfile.TemporaryDirectory(prefix="email-v7-ui-") as isolated:
        directory = Path(isolated) / "LocalEmailAgent"
        directory.mkdir()
        with closing(agent.database(directory / "demo.sqlite3")) as db, db:
            checkpoint = agent.now_ms() - 60000
            agent.put(db, "checkpoint", checkpoint)
            db.execute("INSERT INTO results VALUES (?,?,?,?,?,?,?)",
                       ("old-fixture", checkpoint-1, "fixture@example.invalid", "Prior interval",
                        "Never show this in current interval", "Other", 1))
        with patch.dict(os.environ,{"LOCALAPPDATA":isolated}), patch.object(sys,"argv",["agent.py"]), \
                patch.object(tk,"Tk",side_effect=make_window), \
                patch.object(agent,"GmailReadOnly",side_effect=AssertionError("Live Gmail prohibited")), \
                patch.object(simpledialog,"askinteger",side_effect=AssertionError("Unexpected first-run prompt")):
            agent.main()
        with closing(agent.database(directory / "demo.sqlite3")) as db:
            assert agent.get(db,"checkpoint") > checkpoint, "Demo did not advance its separate checkpoint."
    assert seen == {"summary":True,"interval_rows":3,"offline_status":True}, repr(seen)
    print("PASS: Windows dashboard opened offline at 1024x576 layout target, showed its current three rows, displayed a summary, and closed via its normal handler.")

if __name__ == "__main__":
    main()
