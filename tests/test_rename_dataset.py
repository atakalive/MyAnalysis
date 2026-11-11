"""登録済みデータセットの改名（Issue #132）。

conftest の autouse が登録簿・config_share の状態ファイル・PC ローカルの状態（MRU・last_window・
active.json・GUI のロック）を tmp に向け、R2 の自動同期を止めている。
"""

from __future__ import annotations

import json
import os

import pytest

import config
import config_share
import dataset_registry
from common.paths import bak_path
from llm_bridge import dataset_rename
from llm_bridge.dataset_rename import rewrite_dataset_assignment, string_mentions


def _reg_bytes():
    p = dataset_registry.registry_path()
    return p.read_bytes() if p.exists() else None


# ---- config.rename_dataset ----


def test_config_rename_moves_all_hosts_and_records_sync_state():
    config.write_registry({"a": {"H1": "/p", "H2": "/q"}, "other": {"H1": "/o"}})
    res = config.rename_dataset("a", "b")
    assert res == {"old": "a", "new": "b", "hosts": {"H1": "/p", "H2": "/q"}}
    assert config.read_registry() == {"b": {"H1": "/p", "H2": "/q"}, "other": {"H1": "/o"}}
    st = config_share._local_state()
    assert {"a/H1", "a/H2"} <= set(st["deleted"])
    assert {"b/H1", "b/H2"} <= set(st["entry_meta"])
    assert not any(k.startswith("a/") for k in st["entry_meta"])


def test_config_rename_beats_an_old_tombstone_of_the_new_name():
    config.write_registry({"b": {"H1": "/old_b"}})
    config.unregister_dataset("b")                       # tombstone b/H1
    config.write_registry({"a": {"H1": "/p"}})
    config.rename_dataset("a", "b")
    st = config_share._local_state()
    assert "b/H1" not in st["deleted"] and "b/H1" in st["entry_meta"]


@pytest.mark.parametrize("old,new,exc", [
    ("a", "b", ValueError),          # b は登録済み
    ("zz", "c", KeyError),           # zz は未登録
    ("a", "bad name", ValueError),   # 空白
    ("a", "a", ValueError),          # 同じ名前
])
def test_config_rename_refusals_write_nothing(old, new, exc):
    config.write_registry({"a": {"H1": "/p"}, "b": {"H1": "/q"}})
    before = _reg_bytes()
    with pytest.raises(exc):
        config.rename_dataset(old, new)
    assert _reg_bytes() == before


# ---- DATASET の書き換え ----


def test_rewrite_quotes_comment_and_keeps_other_lines():
    src = b"import x\nDATASET = 'old'  # the dataset\nNAME = 'old'\n"
    out = rewrite_dataset_assignment(src, "old", "new")
    assert out == b'import x\nDATASET = "new"  # the dataset\nNAME = \'old\'\n'


def test_rewrite_uses_byte_offsets_for_non_ascii():
    src = 'X = "日本語"; DATASET = "旧データ"\nY = 1\n'.encode()
    out = rewrite_dataset_assignment(src, "旧データ", "新しい名前")
    assert out.decode("utf-8") == 'X = "日本語"; DATASET = "新しい名前"\nY = 1\n'


def test_rewrite_keeps_crlf_and_bom():
    src = b'\xef\xbb\xbf"""doc"""\r\nDATASET = "old"\r\nZ = 2\r\n'
    out = rewrite_dataset_assignment(src, "old", "new")
    assert out == b'\xef\xbb\xbf"""doc"""\r\nDATASET = "new"\r\nZ = 2\r\n'


def test_rewrite_annotated_and_escapes():
    src = b'DATASET: str = "old"\n'
    out = rewrite_dataset_assignment(src, "old", 'we"ird')
    assert out == b'DATASET: str = "we\\"ird"\n'


@pytest.mark.parametrize("src", [
    b'DATASET = "other"\n',                        # 値が違う
    b'if True:\n    DATASET = "old"\n',            # モジュール直下でない
    b'DATASET, X = "old", 1\n',                    # 単純な代入でない
    b'NAME = "old"\n',
])
def test_rewrite_leaves_non_matching(src):
    assert rewrite_dataset_assignment(src, "old", "new") is None


def test_rewrite_syntax_error_raises():
    with pytest.raises(ValueError):
        rewrite_dataset_assignment(b'DATASET = "old"\ndef (\n', "old", "new")


def test_string_mentions_ignores_comments_and_fstrings():
    text = 'A = "old"\n# "old"\nB = f"old"\nC = ("x", \'old\')\nD = b"old"\n'
    assert string_mentions(text, "old") == [1, 4]


# ---- dataset_rename.rename_dataset（GUI 無し） ----


@pytest.fixture()
def ds_env(tmp_path):
    """登録済みのデータセット src（解析・.bak・draft・チャット・検索タブ・検索履歴・PC ローカル）。"""
    from llm_backend.base import Message
    from llm_bridge import chat_search_history, chat_store
    from llm_bridge import paths as lb_paths

    root = tmp_path / "data" / "src_dir"
    (root / "analyses" / "probe").mkdir(parents=True)
    config.register_dataset("src", str(root))
    config.register_dataset("other", str(tmp_path / "data" / "other_dir"))
    config.reload_datasets()
    af = root / "analyses" / "probe" / "analysis.py"
    af.write_bytes(b'DATASET = "src"\nLABEL = "src"\n')
    bak_path(af).write_bytes(b'DATASET = "src"\n')
    work = root / "_work"
    (work / "analyses" / "probe").mkdir(parents=True)
    draft = work / "analyses" / "probe" / "analysis.draft.py"
    draft.write_bytes(b'DATASET = "src"\nEXTRA = 1\n')

    chat = chat_store.new_session("mock", "sys", dataset="src", title="c")
    chat.messages.append(Message(role="user", content="hello"))
    chat_store.write_session_file(work, chat)
    search = chat_store.new_session(
        "mock", "sys", dataset="src", title="s", kind="search",
        search_spec={"scope": "dataset", "dataset": "src",
                     "include_archived": False, "ai": False})
    search.messages.append(Message(role="user", content="q"))
    chat_store.write_session_file(work, search)
    sp = work / "chat_sessions" / f"{search.id}.json"
    data = json.loads(sp.read_text(encoding="utf-8"))
    data["future_key"] = 1                          # 未知のキーは残す
    sp.write_text(json.dumps(data), encoding="utf-8")
    entry = {"id": "e1", "ts": 1.0, "mode": "text", "query": "q", "hint": "",
             "scope": "dataset", "datasets": ["src"], "include_archived": False,
             "n_hits": 0, "session_id": search.id}
    assert chat_search_history.append_history(work, entry)

    lb_paths.note_recent_dataset("src")
    lb_paths.last_window_path().write_text(
        json.dumps({"version": 1, "datasets": ["other", "src"], "active": "src"}),
        encoding="utf-8")
    lb_paths.active_state_path().write_text(json.dumps(
        {"active_tab": "probe", "dataset": "src", "active_analysis_dataset": "src",
         "open_datasets": ["src", "other"], "active_dataset": "src"}), encoding="utf-8")
    return {"root": root, "work": work, "af": af, "draft": draft,
            "chat": chat, "search": search, "search_path": sp}


def test_rename_dataset_moves_everything(ds_env):
    from llm_bridge import chat_search_history
    from llm_bridge import paths as lb_paths

    before_updated = json.loads(ds_env["search_path"].read_text(encoding="utf-8"))["updated"]
    rep = dataset_rename.rename_dataset("src", "dst")

    assert config.read_registry()["dst"] == rep["hosts"]
    assert "src" not in config.read_registry()
    assert "dst" in config.DATASETS and "src" not in config.DATASETS
    af, draft = ds_env["af"], ds_env["draft"]
    assert af.read_bytes() == b'DATASET = "dst"\nLABEL = "src"\n'
    assert bak_path(af).read_bytes() == b'DATASET = "dst"\n'
    assert draft.read_bytes() == b'DATASET = "dst"\nEXTRA = 1\n'
    assert set(rep["analyses"]["rewritten"]) == {str(af), str(bak_path(af)), str(draft)}
    assert rep["analyses"]["failed"] == []
    assert rep["analyses"]["mentions"] == [{"path": str(af), "line": 2}]

    data = json.loads(ds_env["search_path"].read_text(encoding="utf-8"))
    assert data["search_spec"]["dataset"] == "dst" and data["dataset"] == "dst"
    assert data["updated"] == before_updated and data["future_key"] == 1
    assert rep["chats"]["rewritten"] == [str(ds_env["search_path"])]
    entries, _st = chat_search_history.load_history(ds_env["work"])
    assert entries[0]["datasets"] == ["dst"]
    assert rep["search_history"] == "rewritten"

    assert "dst" in lb_paths.read_recent_datasets()
    assert "src" not in lb_paths.read_recent_datasets()
    lw = json.loads(lb_paths.last_window_path().read_text(encoding="utf-8"))
    assert lw == {"version": 1, "datasets": ["other", "dst"], "active": "dst"}
    act = json.loads(lb_paths.active_state_path().read_text(encoding="utf-8"))
    assert act["dataset"] == act["active_dataset"] == act["active_analysis_dataset"] == "dst"
    assert act["open_datasets"] == ["dst", "other"]
    assert rep["local"] == {"recent": "rewritten", "last_window": "rewritten",
                            "active": "rewritten"}


def test_rename_reports_unparsable_analysis(ds_env):
    ds_env["af"].write_bytes(b'DATASET = "src"\ndef (\n')
    rep = dataset_rename.rename_dataset("src", "dst")
    assert [f["path"] for f in rep["analyses"]["failed"]] == [str(ds_env["af"])]
    assert ds_env["af"].read_bytes() == b'DATASET = "src"\ndef (\n'


def test_rename_keeps_unreadable_chat_file(ds_env):
    bad = ds_env["work"] / "chat_sessions" / "broken.json"
    bad.write_text("{not json", encoding="utf-8")
    rep = dataset_rename.rename_dataset("src", "dst")
    assert {"path": str(bad), "error": "unreadable"} in rep["chats"]["failed"]
    assert bad.read_text(encoding="utf-8") == "{not json"


@pytest.mark.parametrize("old,new,code", [
    ("src", "other", "exists"),
    ("nope", "x", "unknown"),
    ("src", "bad name", "invalid"),
    ("src", "src", "same"),
])
def test_check_codes(ds_env, old, new, code):
    assert dataset_rename.check(old, new) == code
    before = _reg_bytes()
    with pytest.raises(dataset_rename.RenameRefused) as ei:
        dataset_rename.rename_dataset(old, new)
    assert ei.value.code == code
    assert _reg_bytes() == before


def test_unreachable_folder_writes_nothing(tmp_path):
    config.register_dataset("gone", str(tmp_path / "missing"))
    before = _reg_bytes()
    assert dataset_rename.check("gone", "new") == "unreachable"
    with pytest.raises(dataset_rename.RenameRefused):
        dataset_rename.rename_dataset("gone", "new")
    assert _reg_bytes() == before


# ---- コマンドのキュー: 取り下げ・GUI のロック ----


def test_withdraw_unclaimed_and_claimed():
    from llm_bridge import commands
    cid = commands.submit("window", None, "rename-dataset", {"old": "a", "new": "b"})
    assert commands.withdraw(cid) is True
    assert commands.withdraw(cid) is False
    cid2 = commands.submit("window", None, "rename-dataset", {"old": "a", "new": "b"})
    from llm_bridge.paths import commands_queue_dir
    [f] = list(commands_queue_dir().glob(f"*_{cid2[:8]}.json"))
    f.replace(f.with_suffix(".json.processing"))      # GUI が先に取った
    try:
        assert commands.withdraw(cid2) is False
    finally:
        f.with_suffix(".json.processing").unlink()


def test_hold_gui_presence(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from common.filelock import try_exclusive_lock
    from llm_bridge import commands
    from llm_bridge import paths as lb_paths
    assert commands.hold_gui_presence() is True
    assert commands.hold_gui_presence() is True         # 2 回目は何もしない
    with try_exclusive_lock(lb_paths.gui_presence_path()) as free:
        assert free is False
    commands.release_gui_presence()
    with try_exclusive_lock(lb_paths.gui_presence_path()) as free:
        assert free is True


# ---- CLI ----


def test_cli_direct_when_no_gui(ds_env, capsys, monkeypatch):
    from llm_bridge import commands
    from llm_bridge.__main__ import main
    monkeypatch.setattr(commands, "submit", lambda *a, **k: pytest.fail("must not queue"))
    assert main(["rename-dataset", "src", "dst"]) == 0
    out = capsys.readouterr()
    data = json.loads(out.out)
    assert data["via"] == "direct" and data["new"] == "dst" and data["sync"] is None
    assert "still contains the old name 'src'" in out.err
    assert "dst" in config.read_registry()


def test_cli_hands_over_to_running_gui(ds_env, capsys, monkeypatch):
    from common.filelock import try_exclusive_lock
    from llm_bridge import commands
    from llm_bridge import paths as lb_paths
    from llm_bridge.__main__ import main
    sent = []
    monkeypatch.setattr(commands, "submit",
                        lambda tier, target, verb, args: sent.append((verb, args)) or "a" * 32)
    monkeypatch.setattr(commands, "wait_for", lambda cid, timeout=0: {
        "status": "ok", "result": {"ok": True, "reopen": "restored:1",
                                   "report": {"old": "src", "new": "dst"}}})
    before = _reg_bytes()
    with try_exclusive_lock(lb_paths.gui_presence_path()) as free:   # GUI が起動している
        assert free is True
        assert main(["rename-dataset", "src", "dst"]) == 0
    assert sent == [("rename-dataset", {"old": "src", "new": "dst"})]
    assert json.loads(capsys.readouterr().out)["via"] == "gui"
    assert _reg_bytes() == before                     # CLI 自身は書かない


def test_cli_gui_not_taking_request(ds_env, capsys, monkeypatch):
    from common.filelock import try_exclusive_lock
    from llm_bridge import commands
    from llm_bridge import paths as lb_paths
    from llm_bridge.__main__ import main
    monkeypatch.setattr(commands, "submit", lambda *a, **k: "b" * 32)
    monkeypatch.setattr(commands, "wait_for", lambda cid, timeout=0: None)
    monkeypatch.setattr(commands, "withdraw", lambda cid: True)
    with try_exclusive_lock(lb_paths.gui_presence_path()):
        assert main(["rename-dataset", "src", "dst"]) == 1
    assert "nothing was changed" in capsys.readouterr().err


def test_cli_gui_refusal_is_error(ds_env, capsys, monkeypatch):
    from common.filelock import try_exclusive_lock
    from llm_bridge import commands
    from llm_bridge import paths as lb_paths
    from llm_bridge.__main__ import main
    monkeypatch.setattr(commands, "submit", lambda *a, **k: "c" * 32)
    monkeypatch.setattr(commands, "wait_for", lambda cid, timeout=0: {
        "status": "ok", "result": {"ok": False, "error": "chat-busy"}})
    with try_exclusive_lock(lb_paths.gui_presence_path()):
        assert main(["rename-dataset", "src", "dst"]) == 1
    assert "generating a reply" in capsys.readouterr().err


@pytest.mark.parametrize("args", [["src", "other"], ["nope", "x"], ["src", "bad name"]])
def test_cli_refusals_do_not_queue(ds_env, capsys, monkeypatch, args):
    from llm_bridge import commands
    from llm_bridge.__main__ import main
    monkeypatch.setattr(commands, "submit", lambda *a, **k: pytest.fail("must not queue"))
    before = _reg_bytes()
    assert main(["rename-dataset", *args]) == 1
    assert capsys.readouterr().err.startswith("error: cannot rename")
    assert _reg_bytes() == before


# ---- 会議共有 ----


def test_relay_rename_keeps_tab_optout():
    from types import SimpleNamespace

    from meeting.relay import MeetingRelay
    r = SimpleNamespace(
        _sharing=True,
        _published_tabs={("old", "pub"), ("x", "t")},
        _tab_known={("old", "pub"), ("old", "priv"), ("x", "t")},
        _tab_optout={("old", "priv")},
        _watched_ds_until={"old": 5.0},
    )
    MeetingRelay.rename_dataset(r, "old", "new")
    assert r._published_tabs == {("new", "pub"), ("x", "t")}
    assert r._tab_optout == {("new", "priv")}
    assert r._watched_ds_until == {"new": 5.0}
    r._all_ds_tab_pairs = lambda: {("new", "pub"), ("new", "priv"), ("x", "t")}
    assert MeetingRelay.absorb_new_tabs(r) == []       # 非公開のタブを共有し直さない
    assert ("new", "priv") not in r._published_tabs


# ---- 窓（実 ToolWindow + ChatWidget） ----


class _FakeBackend:
    name = "mock"
    model = "fake-model"

    def set_persona(self, value):
        pass


_ANALYSIS = '''import llm_bridge
from config import get_dataset_dir
from gui.tab import AnalysisTab

DATASET = "dsA"


def load():
    return {"root": str(get_dataset_dir(DATASET))}


def build_tab(parent, data):
    tab = AnalysisTab("a")
    llm_bridge.attach_tab(tab, lambda: {})
    return tab
'''


@pytest.fixture()
def gui(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import gui.chat as gchat
    import llm_bridge
    from gui.chat import ChatWidget
    from gui.window import ToolWindow
    from llm_backend.base import Message
    from llm_bridge import chat_store, session

    dirs = {}
    for ds in ("dsA", "dsB"):
        d = tmp_path / "data" / ds
        d.mkdir(parents=True)
        dirs[ds] = d
        config.register_dataset(ds, str(d))
    config.reload_datasets()
    (dirs["dsA"] / "analyses" / "a").mkdir(parents=True)
    (dirs["dsA"] / "analyses" / "a" / "analysis.py").write_text(_ANALYSIS, encoding="utf-8")

    monkeypatch.setattr(gchat._StreamWorker, "start", lambda self: None)
    win = ToolWindow()
    cw = ChatWidget(_FakeBackend, dispatch=lambda *a, **k: None)
    monkeypatch.setattr(cw, "_build_session_backend", lambda sess: _FakeBackend())
    win.set_chat_widget(cw)
    llm_bridge._rewire_window(win)
    assert win.dispatch_command("add-tab", name="a", dataset="dsA") == "added:a"
    assert not win.dispatch_command("open-dataset", name="dsB").startswith("error:")
    win.set_active_dataset("dsB")

    chat = chat_store.new_session("mock", "sys", dataset="dsA", title="c")
    chat.messages.append(Message(role="user", content="hello"))
    chat.messages.append(Message(role="assistant", content="hi"))
    cw._sessions.append(chat)
    _saved, failed = session.save_all(win)
    assert failed == []
    yield win, cw, chat, dirs
    win.deleteLater()


def test_window_rename_reopens_in_place(gui):
    from llm_backend.base import Message
    from llm_bridge import chat_store, session
    win, _cw, chat, dirs = gui
    res = win.rename_dataset("dsA", "dsC")
    assert res["ok"] is True and res["reopen"] == "restored:1"
    assert win.open_dataset_names() == ["dsC", "dsB"]
    assert win.current_dataset == "dsB"
    assert win.find_tab("a", "dsC") is not None          # 書き換えた DATASET で load() が通る
    assert 'DATASET = "dsC"' in (dirs["dsA"] / "analyses" / "a" / "analysis.py").read_text(
        encoding="utf-8")
    assert chat.dataset == "dsC"
    assert ("dsC", chat.id) in session._chat_baseline
    assert not any(k[0] == "dsA" for k in session._chat_baseline)
    assert "dsC" in config.DATASETS and "dsA" not in config.DATASETS

    chat.messages.append(Message(role="user", content="after rename"))
    chat.updated += 1
    _saved, failed = session.save_all(win)
    assert failed == []
    _st, disk = chat_store.read_session_file_status(dirs["dsA"] / "_work", chat.id)
    assert disk.messages[-1].content == "after rename"


def test_window_rename_via_verb_and_modal_refusal(gui, monkeypatch):
    import gui.window as gw
    win, _cw, _chat, _dirs = gui
    monkeypatch.setattr(gw.QApplication, "activeModalWidget", staticmethod(lambda: object()))
    res = win.dispatch_command("rename-dataset", old="dsA", new="dsC")
    assert res == {"ok": False, "error": "modal"}
    assert "dsA" in win.open_dataset_names()
    monkeypatch.setattr(gw.QApplication, "activeModalWidget", staticmethod(lambda: None))
    res = win.dispatch_command("rename-dataset", old="dsA", new="dsC")
    assert res["ok"] is True


def test_window_rename_refuses_before_closing(gui, monkeypatch):
    win, cw, _chat, _dirs = gui
    monkeypatch.setattr(cw, "dataset_busy", lambda ds: ds == "dsA")
    assert win.rename_dataset("dsA", "dsC") == {"ok": False, "error": "chat-busy"}
    assert win.open_dataset_names() == ["dsA", "dsB"]
    monkeypatch.setattr(cw, "dataset_busy", lambda ds: False)
    assert win.rename_dataset("dsA", "dsB") == {"ok": False, "error": "exists"}
    assert win.open_dataset_names() == ["dsA", "dsB"]


def test_window_rename_failure_reopens_old(gui, monkeypatch):
    win, _cw, chat, _dirs = gui

    def boom(old, new):
        raise OSError("disk full")

    monkeypatch.setattr(dataset_rename, "rename_dataset", boom)
    res = win.rename_dataset("dsA", "dsC")
    assert res["ok"] is False and res["error"] == "failed" and "disk full" in res["detail"]
    assert win.open_dataset_names() == ["dsA", "dsB"]
    assert win.current_dataset == "dsB"
    assert win.find_tab("a", "dsA") is not None
    assert chat.dataset == "dsA" and "dsA" in config.DATASETS


# ---- 一覧のダイアログ ----


def _meta(name, **kw):
    from llm_bridge.dataset_meta import DatasetMeta
    m = DatasetMeta(name=name)
    m.available = kw.pop("available", True)
    m.unavailable_reason = kw.pop("unavailable_reason", None)
    m.uncomputed = False
    for k, v in {"disk_size_bytes": 1, "last_measurement": 1.0,
                 "annotation_total": 1, "export_png_count": 1}.items():
        setattr(m, k, v)
    return m


class _FakeMain:
    def __init__(self, result):
        self._meta_workers = []
        self.calls = []
        self.result = result
        self.open = ["a"]

    def open_dataset_names(self):
        return list(self.open)

    def rename_dataset(self, old, new):
        self.calls.append((old, new))
        if self.result.get("ok"):
            self.open = [new if n == old else n for n in self.open]
        return self.result


@pytest.fixture()
def dialog_env(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from gui import open_dataset_dialog as mod
    metas = [_meta("a"), _meta("b"), _meta("far", available=False,
                                             unavailable_reason="no-host")]
    monkeypatch.setattr(config, "DATASETS", {m.name: {} for m in metas})
    monkeypatch.setattr(config, "reload_datasets", lambda config_path=None: None)
    monkeypatch.setattr(mod.dataset_meta, "load_for_picker", lambda ns: list(metas))
    monkeypatch.setattr(mod.dataset_meta, "load_one", lambda name: _meta(name))
    rec = {"answers": [], "critical": [], "warning": [], "question": []}

    def get_text(*a, **k):
        return rec["answers"].pop(0)

    monkeypatch.setattr(mod.QInputDialog, "getText", staticmethod(get_text))
    monkeypatch.setattr(mod.QMessageBox, "critical",
                        staticmethod(lambda *a, **k: rec["critical"].append(a[2])))
    monkeypatch.setattr(mod.QMessageBox, "warning",
                        staticmethod(lambda *a, **k: rec["warning"].append(a[2])))
    monkeypatch.setattr(mod.QMessageBox, "question",
                        staticmethod(lambda *a, **k: rec["question"].append(a[2])
                                     or QMessageBox.StandardButton.Yes))

    def make(result):
        from PySide6.QtWidgets import QWidget
        main = _FakeMain(result)
        holder = QWidget()
        dlg = mod.OpenDatasetDialog(main, parent=holder)
        rec["holder"] = holder
        return dlg, main

    return make, rec


def _select(dlg, name):
    dlg._select_by_name(name)
    assert dlg.selected_dataset() == name


def test_dialog_rename_button_only_for_available_rows(dialog_env):
    make, _rec = dialog_env
    dlg, _main = make({"ok": True})
    _select(dlg, "a")
    assert dlg._rename_btn.isEnabled()
    _select(dlg, "far")
    assert not dlg._rename_btn.isEnabled()


def test_dialog_rename_reprompts_then_renames_row(dialog_env):
    make, rec = dialog_env
    dlg, main = make({"ok": True, "reopen": "restored:1", "report": {
        "old": "a", "new": "c",
        "analyses": {"rewritten": [], "failed": [], "mentions": [{"path": "/x.py", "line": 3}]}}})
    _select(dlg, "a")
    rec["answers"] = [("bad name", True), ("b", True), ("c", True)]
    dlg._on_rename()
    assert len(rec["critical"]) == 2                 # 不正な名前・既にある名前で聞き直した
    assert main.calls == [("a", "c")]
    assert "a" in rec["question"][0] and "c" in rec["question"][0]
    assert dlg.selected_dataset() == "c"
    names = [dlg._model.meta_at(i).name for i in range(dlg._model.rowCount())]
    assert "c" in names and "a" not in names
    assert dlg._open_names == {"c"}
    assert len(rec["warning"]) == 1 and "/x.py:3" in rec["warning"][0]


def test_dialog_rename_cancel_and_failure(dialog_env):
    make, rec = dialog_env
    dlg, main = make({"ok": False, "error": "chat-busy"})
    _select(dlg, "a")
    rec["answers"] = [("", False)]
    dlg._on_rename()
    assert main.calls == [] and rec["question"] == []
    rec["answers"] = [("c", True)]
    dlg._on_rename()
    assert main.calls == [("a", "c")]
    assert len(rec["warning"]) == 1
    assert dlg.selected_dataset() == "a"             # 行はそのまま
