"""登録済みデータセットの改名（Issue #132）— Qt 非依存。

CLI の直接実行（GUI が起動していないとき）と、GUI の窓（`ToolWindow.rename_dataset`）が呼ぶ。
GUI のメモリ上の状態（開いているグループ・チャット・保存の基準・会議共有）は窓が直す。ここは
登録簿と、名前で引いているファイルだけを扱う:

- 登録簿: `config.rename_dataset`（R2 同期の tombstone と新しい名前の登録時刻を含む）。
- データセットのフォルダの中: 解析モジュールの直下の `DATASET = "<old>"`（analysis.py・その
  `.bak`・work_dir の analysis.draft.py）、検索タブの `search_spec.dataset`、検索履歴の
  `entries[].datasets`。旧名と一致するほかの文字列リテラルは書き換えずに `mentions` で報告する。
- PC ローカル: MRU（recent_datasets.json）・前回のワークスペース（last_window.json）・active.json。

チャット索引の shard（sha1(名前)）は移さない。旧名の shard は次の更新で消え、新しい名前で作り直される。
登録簿を書き換えた後は例外を出さない（各段の失敗は報告に載せる）。返り値は文章を含まない事実だけ。
"""

from __future__ import annotations

import ast
import io
import json
import re
import tokenize
from pathlib import Path

import config
import dataset_config
from common.paths import (
    atomic_write_bytes,
    bak_path,
    durable_read_json,
    durable_write_json,
    read_json_classified,
    validate_identifier_name,
)

# check() の拒否の理由（GUI は tr() で文にする）。
REFUSALS = ("invalid", "same", "registry", "unknown", "exists", "unreachable")

_BOM = b"\xef\xbb\xbf"
# CPython の tokenizer は文字列のソースの \r\n と \r を改行にする（ast の行番号はこれで数える）。
_NL = re.compile(rb"\r\n|\r|\n")


class RenameRefused(Exception):
    """改名の前提を満たさない（何も書いていない）。code は REFUSALS の 1 つ。"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def check(old, new) -> str | None:
    """書き込まない事前検査。拒否の理由のコード、通れば None。登録簿を読み直す（in-place）。"""
    if not isinstance(old, str) or not isinstance(new, str) or not old:
        return "invalid"
    try:
        validate_identifier_name(new, check_reserved=False)
    except ValueError:
        return "invalid"
    if old == new:
        return "same"
    try:
        config.reload_datasets()
    except config.RegistryError:
        return "registry"
    if old not in config.DATASETS:
        return "unknown"
    if new in config.DATASETS:
        return "exists"
    try:
        if not config.get_dataset_dir(old).is_dir():
            return "unreachable"
    except (KeyError, RuntimeError, OSError, ValueError):
        return "unreachable"
    return None


def rename_dataset(old: str, new: str) -> dict:
    """old を new へ改名し、名前で引いているファイルを移す。

    前提を満たさなければ RenameRefused（何も書かない）。登録簿の書込の失敗（ロックの待ち切れ・
    書込の検証の失敗）はそのまま送出する。登録簿を書き換えた後は送出しない。
    """
    reason = check(old, new)
    if reason is not None:
        raise RenameRefused(reason)
    try:
        res = config.rename_dataset(old, new)
    except config.RegistryError:
        raise RenameRefused("registry")
    except KeyError:
        raise RenameRefused("unknown")          # 検査の後に別のプロセスが消した
    except ValueError:
        raise RenameRefused("exists")           # 検査の後に別のプロセスが登録した
    # register_dataset と同じく、成功したときだけメモリに反映する（GUI と共有の dict）。
    config.DATASETS.pop(old, None)
    config.DATASETS[new] = dict(res["hosts"])

    report: dict = {"old": old, "new": new, "hosts": dict(res["hosts"])}
    report["analyses"] = _guard(_rewrite_analyses, old, new,
                                default={"rewritten": [], "failed": [], "mentions": []})
    work_dir = None
    try:
        work_dir = dataset_config.get_work_dir(new, create=False)
    except Exception as e:
        report["work_dir_error"] = str(e)
    if work_dir is not None:
        report["chats"] = _guard(_rewrite_search_tabs, work_dir, old, new,
                                 default={"rewritten": [], "failed": []})
        report["search_history"] = _guard(_rewrite_search_history, work_dir, old, new,
                                          default="failed")
    else:
        report["chats"] = {"rewritten": [], "failed": []}
        report["search_history"] = "failed"
    from llm_bridge import paths as lb_paths
    from llm_bridge import session
    report["local"] = {
        "recent": _guard(lb_paths.rename_recent_dataset, old, new, default="failed"),
        "last_window": _guard(session.rename_in_last_window, old, new, default="failed"),
        "active": _guard(_rename_in_active, old, new, default="failed"),
    }
    return report


def _guard(fn, *args, default):
    try:
        return fn(*args)
    except Exception:
        return default


# ---- 解析モジュールの DATASET ----


def _dataset_value(node, name: str):
    """モジュール直下の `DATASET = "<name>"`（注釈付きも）の値のノード。違えば None。"""
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
    elif isinstance(node, ast.AnnAssign) and node.value is not None and node.simple:
        target = node.target
    else:
        return None
    value = node.value
    if (isinstance(target, ast.Name) and target.id == "DATASET"
            and isinstance(value, ast.Constant) and type(value.value) is str
            and value.value == name):
        return value
    return None


def rewrite_dataset_assignment(source: bytes, old: str, new: str) -> bytes | None:
    """source のモジュール直下の `DATASET = "<old>"` の値を new の文字列リテラルに替えたバイト列。

    該当が無ければ None。UTF-8 でない・構文エラー・書き換えた結果の検証に通らないときは
    ValueError。値の外側（改行コード・BOM・コメント・ほかの行）はバイト単位で変えない。
    """
    bom = source.startswith(_BOM)
    body = source[len(_BOM):] if bom else source
    text = body.decode("utf-8")                       # UnicodeDecodeError は ValueError
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        raise ValueError(f"syntax error: line {e.lineno}: {e.msg}") from None
    values = [v for v in (_dataset_value(n, old) for n in tree.body) if v is not None]
    if not values:
        return None
    starts = [0] + [m.end() for m in _NL.finditer(body)]
    literal = json.dumps(new, ensure_ascii=False).encode("utf-8")
    out = body
    # col_offset は行頭からの UTF-8 のバイト数。後ろから差し替えて前の位置をずらさない。
    for v in sorted(values, key=lambda v: (v.lineno, v.col_offset), reverse=True):
        s = starts[v.lineno - 1] + v.col_offset
        e = starts[v.end_lineno - 1] + v.end_col_offset
        out = out[:s] + literal + out[e:]
    try:
        tree2 = ast.parse(out.decode("utf-8"))
    except (SyntaxError, ValueError) as e:
        raise ValueError(f"rewrite verification failed: {e}") from None
    after = [v for v in (_dataset_value(n, new) for n in tree2.body) if v is not None]
    if len(after) != len(values) or len(tree2.body) != len(tree.body):
        raise ValueError("rewrite verification failed")
    return (_BOM if bom else b"") + out


def string_mentions(text: str, name: str) -> list[int]:
    """text の中で値が name と一致する文字列リテラルの行番号（f-string は数えない）。never raise."""
    lines: set[int] = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text, newline=None).readline):
            if tok.type != tokenize.STRING:
                continue
            try:
                value = ast.literal_eval(tok.string)
            except Exception:
                continue
            if isinstance(value, str) and value == name:
                lines.add(tok.start[0])
    except Exception:
        pass
    return sorted(lines)


def _rewrite_file(path: Path, old: str, new: str, out: dict, *, mentions: bool) -> None:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return
    except OSError as e:
        out["failed"].append({"path": str(path), "error": f"unreadable: {e}"})
        return
    if not raw:
        out["failed"].append({"path": str(path), "error": "empty (0 bytes)"})
        return
    try:
        rewritten = rewrite_dataset_assignment(raw, old, new)
    except ValueError as e:
        out["failed"].append({"path": str(path), "error": str(e)})
        return
    if rewritten is not None:
        try:
            atomic_write_bytes(path, rewritten)
        except OSError as e:
            out["failed"].append({"path": str(path), "error": f"write failed: {e}"})
            return
        out["rewritten"].append(str(path))
    if mentions:
        final = rewritten if rewritten is not None else raw
        text = final.removeprefix(_BOM)
        for line in string_mentions(text.decode("utf-8"), old):
            out["mentions"].append({"path": str(path), "line": line})


def _rewrite_analyses(old: str, new: str) -> dict:
    out: dict = {"rewritten": [], "failed": [], "mentions": []}
    root = dataset_config.analyses_root(new)
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir(), key=lambda p: p.name):
        if not d.is_dir():
            continue
        try:
            af = dataset_config.analysis_file(new, d.name)   # 名前と封じ込めの検査
        except ValueError:
            continue
        files = [(af, True), (bak_path(af), False)]
        try:
            draft = dataset_config.analysis_out_dir(new, d.name, create=False) / "analysis.draft.py"
            files.append((draft, True))
        except Exception:
            pass
        for path, mentions in files:
            _rewrite_file(path, old, new, out, mentions=mentions)
    return out


# ---- チャット（検索タブ）と検索履歴 ----


def _rewrite_search_tabs(work_dir: Path, old: str, new: str) -> dict:
    """search_spec.dataset が old の検索タブを new にする（updated と未知のキーは残す）。

    updated を進めないのは、開き直すときの merge_sessions（同じ updated なら手元を残す）が
    メモリ上の未保存の内容を捨てないようにするため。読めないファイルは書かない。"""
    out: dict = {"rewritten": [], "failed": []}
    d = Path(work_dir) / "chat_sessions"
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.json")):
        status, data = durable_read_json(p)
        if status == "absent":
            continue
        if status not in ("ok", "recovered"):
            out["failed"].append({"path": str(p), "error": "unreadable"})
            continue
        spec = data.get("search_spec")
        if not (data.get("kind") == "search" and isinstance(spec, dict)
                and spec.get("dataset") == old):
            continue
        data["search_spec"] = {**spec, "dataset": new}
        if data.get("dataset") == old:
            data["dataset"] = new
        try:
            durable_write_json(p, data)
        except (OSError, ValueError, TypeError) as e:
            out["failed"].append({"path": str(p), "error": f"write failed: {e}"})
            continue
        out["rewritten"].append(str(p))
    return out


def _rewrite_search_history(work_dir: Path, old: str, new: str) -> str:
    """検索履歴の entries[].datasets の old を new にする。→ rewritten/unchanged/unreadable/failed。"""
    from llm_bridge.chat_search_history import history_path
    path = history_path(work_dir)
    status, data = durable_read_json(path)
    if status == "absent":
        return "unchanged"
    if status not in ("ok", "recovered") or not isinstance(data.get("entries"), list):
        return "unreadable"
    changed = False
    for e in data["entries"]:          # 将来のビルドが書いた entry も落とさずにそのまま残す
        ds = e.get("datasets") if isinstance(e, dict) else None
        if isinstance(ds, list) and old in ds:
            e["datasets"] = [new if x == old else x for x in ds]
            changed = True
    if not changed:
        return "unchanged"
    try:
        durable_write_json(path, data)
    except (OSError, ValueError, TypeError):
        return "failed"
    return "rewritten"


# ---- PC ローカル ----


def _rename_in_active(old: str, new: str) -> str:
    """active.json のデータセット名（GUI が無いときの CLI の既定）を new にする。"""
    from llm_bridge import paths as lb_paths
    path = lb_paths.active_state_path()
    status, data = read_json_classified(path)
    if status == "absent":
        return "unchanged"
    if status != "ok":
        return "unreadable"
    changed = False
    for key in ("dataset", "active_analysis_dataset", "active_dataset"):
        if data.get(key) == old:
            data[key] = new
            changed = True
    names = data.get("open_datasets")
    if isinstance(names, list) and old in names:
        data["open_datasets"] = [new if n == old else n for n in names]
        changed = True
    if not changed:
        return "unchanged"
    return "rewritten" if lb_paths._write_state_json(path, data) else "failed"
