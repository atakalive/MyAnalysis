"""Shared test isolation: keep the suite from writing repo-real PC-local state.

save_all のライドアロング write_last_window と open_dataset の
note_recent_dataset は data/llm_state/ の実ファイル（last_window.json /
recent_datasets.json）を書く。テストがこれを素通しすると、スイートを走らせる
たびに開発者の実ワークスペース記録（File → 前回のセッションを復元 の対象）と
picker の MRU が空/テスト用データセット名で破壊される。autouse で tmp へ
リダイレクトする（自前で patch するテストはその patch が後勝ちで有効）。

backend_sessions.json（ネイティブ resume token の PC ローカルストア）も同様。
_capture_backend_session がターン毎に書くので、隔離しないと開発者の実チャットの
token をテストが上書きするうえ、残留エントリで後続テストが順序依存になる。

ui_prefs.json（言語・tool_display・全体ペルソナ・数式の描画等の UI 設定）と personas.json
（ペルソナ定義ストア）も同じ層: update_ui_pref / personas の save 経路を素通し
すると、スイートを走らせるたびに開発者の実設定・実定義が書き換わる。
global_state_dir 経由で ui_prefs を解決するテストは、同一属性 ui_prefs_path を
自前で patch し直すこと（後勝ちで autouse に勝つ）。

チャットの関連検索（Issue #125）の索引 data/llm_state/chat_index/ と埋め込みモデルの導入先
~/.myanalysis/embeddings/ も同じく tmp に向ける（開発者の実索引・実モデルに触らない）。

dataset_registry の既定パス（`<repo>/datasets.local.json`）も同様。config は import 時
（module 末尾の reload_datasets()）に登録簿を読むので、autouse fixture では collection 中の
読み込みを隔離できない。**このモジュールのロード時**に `dataset_registry.registry_path` を
一時領域の未作成 JSON へ差し替え、どのテストモジュールが `config` を import するより前に
隔離を成立させる（差し替え先は使用側モジュール `dataset_registry` — `config.registry_path`
は再公開の別名で read/transaction の本体が見る名前ではない）。
"""

import tempfile
from pathlib import Path

import pytest

import dataset_registry as _dataset_registry

# --- collection 前に既定登録簿を一時領域へ向ける（実 datasets.local.json を触らない） ---
_REG_TMP = tempfile.TemporaryDirectory(prefix="myanalysis-registry-")
_ORIG_REGISTRY_PATH = _dataset_registry.registry_path
_dataset_registry.registry_path = lambda: Path(_REG_TMP.name) / "datasets.local.json"


def pytest_unconfigure(config):
    _dataset_registry.registry_path = _ORIG_REGISTRY_PATH
    _REG_TMP.cleanup()


@pytest.fixture(autouse=True)
def _isolate_pc_local_state(monkeypatch, tmp_path):
    monkeypatch.setenv("MYANALYSIS_SETUP_HOME", str(tmp_path / "installer-state"))
    monkeypatch.setenv("MYANALYSIS_BACKENDS_DIR", str(tmp_path / "backends"))
    from llm_bridge import paths as lb_paths

    # コマンドのキューとログ（data/llm_state）。実物のままだと、動いている GUI がテストの
    # コマンドを取って実行してしまう（test_rename_dataset の rename-dataset が届いていた）。
    def _state_dir():
        p = tmp_path / "llm_state"
        p.mkdir(parents=True, exist_ok=True)
        return p

    monkeypatch.setattr(lb_paths, "global_state_dir", _state_dir)
    monkeypatch.setattr(
        lb_paths, "last_window_path", lambda: tmp_path / "last_window.json"
    )
    monkeypatch.setattr(
        lb_paths, "recent_datasets_path",
        lambda: tmp_path / "recent_datasets.json",
    )
    monkeypatch.setattr(
        lb_paths, "backend_sessions_path",
        lambda: tmp_path / "backend_sessions.json",
    )
    monkeypatch.setattr(
        lb_paths, "ui_prefs_path", lambda: tmp_path / "ui_prefs.json"
    )
    monkeypatch.setattr(
        lb_paths, "personas_path", lambda: tmp_path / "personas.json"
    )
    # データセットの改名（Issue #132）が属性で引く PC ローカルの状態。
    monkeypatch.setattr(lb_paths, "active_state_path", lambda: tmp_path / "active.json")
    monkeypatch.setattr(lb_paths, "gui_presence_path", lambda: tmp_path / "gui.lock")
    # チャットの関連検索の埋め込み索引（Issue #125）。呼び出し側は lb_paths.chat_index_dir() と属性で引く。
    monkeypatch.setattr(lb_paths, "chat_index_dir", lambda: tmp_path / "chat_index")
    # 数式描画モジュール（MathJax）の導入先も PC ローカルの状態（Issue #123）。呼び出し側は
    # mathjax_install.install_root() と属性で引くので、ここでの差し替えが効く。
    from common import mathjax_install
    monkeypatch.setattr(mathjax_install, "install_root", lambda: tmp_path / "mathjax")
    # チャットの関連検索の埋め込みモデルの導入先も同じ（Issue #125）。呼び出し側は
    # embed_model.install_root() と属性で引く。embed_model は numpy を関数の中で import するので軽い。
    from common import embed_model
    monkeypatch.setattr(embed_model, "install_root", lambda: tmp_path / "embeddings")


@pytest.fixture(autouse=True)
def _release_gui_presence():
    """commands.start_watcher が QApplication に持たせる GUI のロック（Issue #132）をテストごとに離す。

    QApplication はテストをまたいで 1 つなので、離さないと次のテストの tmp のロックを取らない。"""
    yield
    import sys
    cmds = sys.modules.get("llm_bridge.commands")
    if cmds is not None and sys.modules.get("PySide6.QtCore") is not None:
        cmds.release_gui_presence()


@pytest.fixture(autouse=True)
def _isolate_chat_index():
    """チャットの埋め込み索引のプロセス内キャッシュ（埋め込み器・shard）をテストごとに捨てる（Issue #125）。

    モジュールを import しない（numpy を全テストに読ませない）。テストの途中で初めて import された
    ときも片付くように、前と後の両方で直接空にする（monkeypatch で元に戻す方式だと、前のテストの
    残りが戻ってくる）。"""
    import sys

    def _reset():
        ci = sys.modules.get("llm_bridge.chat_index")
        if ci is not None:
            ci.release_embedder()
            ci._SHARD_CACHE.clear()

    _reset()
    yield
    _reset()


@pytest.fixture(autouse=True)
def _isolate_math_engine():
    """数式の変換エンジンの単一インスタンス（QApplication の属性）をテストごとに捨てる（Issue #123）。

    エンジンは作られた時点の ui_prefs を持つので、持ち越すと結果が順序依存になる。"""
    yield
    import sys
    me = sys.modules.get("gui.math_engine")
    if me is None:
        return
    qtw = sys.modules.get("PySide6.QtWidgets")     # conftest は PySide6 を import しない（Qt 非依存）
    app = qtw.QApplication.instance() if qtw is not None else None
    eng = getattr(app, me._APP_ATTR, None) if app is not None else None
    if eng is not None:
        try:
            eng.stop()
        finally:
            delattr(app, me._APP_ATTR)
    mr = sys.modules.get("gui.math_render")
    if mr is not None:
        mr.clear_raster_cache()


@pytest.fixture(autouse=True)
def _isolate_dataset_registry(monkeypatch, tmp_path):
    """各テストの既定登録簿を tmp_path 配下の未作成 JSON へ向け、DATASETS を空にする。

    ロック実体の退避先（`repo_root()/data/locks/`）へ漏らさないため、FS 判定を
    tmp_path=local に固定する（`MYANALYSIS_FORCE_FRAGILE` / `MYANALYSIS_WRITE_STRATEGY` は
    継承させない）。`common.paths.repo_root` はここでは差し替えない — i18n カタログの
    lazy ロードが `repo_root()/i18n` を見るため。
    """
    import config
    import config_share
    import dataset_registry

    monkeypatch.delenv("MYANALYSIS_FORCE_FRAGILE", raising=False)
    monkeypatch.delenv("MYANALYSIS_WRITE_STRATEGY", raising=False)
    monkeypatch.setenv("MYANALYSIS_FS_OVERRIDE", f"{tmp_path}=local")
    from common import fs_kind
    fs_kind.cache_clear()

    # 同期（config_share）の実接続・実状態ファイル・実 .env を遮断する（設計 §6.1）。
    # register-dataset CLI 等は main の try_sync まで到達するため、共通 autouse で塞ぐ。
    # 同期専用の env fixture のみが後勝ちで FakeS3 等へ上書きする。
    monkeypatch.setenv("R2_AUTOSYNC", "0")
    monkeypatch.setattr(config_share, "load_env", lambda *a, **k: None)
    monkeypatch.setattr(
        config_share, "_state_path",
        lambda: tmp_path / "config_share_state.json",
    )

    def _no_client(_creds):
        raise RuntimeError("network disabled in tests (config_share._client stub)")

    monkeypatch.setattr(config_share, "_client", _no_client)

    monkeypatch.setattr(
        dataset_registry, "registry_path",
        lambda: tmp_path / "datasets.local.json",
    )
    # in-place で空にする（再代入すると `from config import DATASETS` の保持者が
    # 古い dict を見続け、reload の反映契約がテスト内だけ壊れる）。
    saved = {k: dict(v) for k, v in config.DATASETS.items()}
    config.DATASETS.clear()
    try:
        yield
    finally:
        config.DATASETS.clear()
        config.DATASETS.update(saved)
        fs_kind.cache_clear()


@pytest.fixture(autouse=True)
def _isolate_session_ownership(monkeypatch):
    """session の持ち主・チャット baseline の記録と保存対象の集合をテストごとに空にする（Issue #106）。

    テスト間で持ち越すと結果が順序依存になる。関数はモジュールグローバルを実行時に
    引くので、新しい dict / set への差し替えが効く。

    `_touched`（save_all が書く先のデータセット）が漏れると、後のテストの save_all が前のテストの
    データセット名を拾い、そのテストの get_dataset_dir では存在しない work_dir に myanalysis.toml を
    書こうとする。書込は失敗して検証の待ち（約 6 秒）を使い切り、save_all の failed に入ったまま
    次のテストへ残り続けていた。
    """
    from llm_bridge import session
    for name in ("_restored", "_unreadable", "_chat_baseline", "_last_skipped"):
        monkeypatch.setattr(session, name, {})
    monkeypatch.setattr(session, "_touched", set())


@pytest.fixture(autouse=True)
def _no_chat_dataset_env(monkeypatch):
    """GUI がエージェントに渡す MYANALYSIS_CHAT_DATASET をテストに継承させない（Issue #111）。"""
    from common.chat_dataset import CHAT_DATASET_ENV
    monkeypatch.delenv(CHAT_DATASET_ENV, raising=False)


@pytest.fixture(autouse=True)
def _isolate_claude_sub_token(monkeypatch, tmp_path):
    """Claude サブのトークンの置き場と claude の設定の検査を tmp に向ける（どのテストも実物に触れない。Issue #120）。"""
    from llm_backend import claude_sub
    monkeypatch.setattr(
        claude_sub, "token_path", lambda: tmp_path / "secrets" / "claude_sub.bin"
    )
    # claude の設定の検査も実際の ~/.claude・管理者の設定・レジストリ・cwd の上のフォルダを読まない。
    monkeypatch.setattr(claude_sub, "_claude_config_dirs", lambda cwd: [tmp_path / "claude_config"])
    monkeypatch.setattr(claude_sub, "_managed_settings_files", lambda: [])
    monkeypatch.setattr(claude_sub, "_policy_registry_present", lambda: False)
    monkeypatch.setattr(claude_sub, "_ancestor_dirs", lambda cwd: [])
    # マウントの判定は common.fs_kind（conftest の上の fixture が tmp_path を local に固定）に任せる。
    # /proc/mounts の無い OS でもテストの保存が通るように、読める扱いにする。
    monkeypatch.setattr(claude_sub, "_mounts_readable", lambda: True)
    # macOS でも本物のキーチェーン（/usr/bin/security）に触れない。keychain の経路を試すテストは
    # _use_keychain と _security の両方を自分で差し替える。
    monkeypatch.setattr(claude_sub, "_use_keychain", lambda: False)
    monkeypatch.setattr(claude_sub, "_security", _forbid_security)


def _forbid_security(*a, **k):
    raise AssertionError("real /usr/bin/security must not run in tests")


def _forbid_scutil(*a, **k):
    raise AssertionError("real /usr/sbin/scutil must not run in tests")


@pytest.fixture(autouse=True)
def _isolate_host_key(monkeypatch):
    """この PC の登録簿のキーを非 macOS の経路に固定し、本物の scutil に触れない（Issue #122）。

    macOS の経路を試すテストだけが、自分で _is_darwin を True・_scutil を偽物に差し替える。
    """
    from common import host_key
    monkeypatch.setattr(host_key, "_is_darwin", lambda: False)
    monkeypatch.setattr(host_key, "_scutil", _forbid_scutil)
    host_key.cache_clear()
    yield
    host_key.cache_clear()


@pytest.fixture(autouse=True)
def _isolate_codex_home(monkeypatch, tmp_path):
    """実際の codex カタログ（`~/.codex/models_cache.json`）を読まない（Issue #117）。"""
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex_home"))


@pytest.fixture(autouse=True)
def _isolate_agent_stage(monkeypatch, tmp_path):
    """エージェントの stage（`<repo>/data/agent_stage`）を tmp に向ける（Issue #118）。

    バックエンドの `_build_env` が stage を作り、`save_text` / `save_code` の `src=` が
    stage のファイルを消す。どちらも `common.paths.agent_stage_dir` を呼び出し時に引くので、
    ここを差し替えれば実リポジトリの `data/` に触れない。GUI がエージェントに渡す
    `MYANALYSIS_AGENT_STAGE` も継承させない（チャットのエージェント内で pytest を実行しても）。
    """
    import common.paths
    monkeypatch.setattr(common.paths, "agent_stage_dir", lambda: tmp_path / "agent_stage")
    monkeypatch.delenv(common.paths.AGENT_STAGE_ENV, raising=False)


@pytest.fixture(autouse=True)
def _claude_replay_unsupported(monkeypatch):
    """claude の --replay-user-messages 対応判定を「非対応」にする（Issue #119）。

    判定は `<bin> --version` を subprocess で起動しうる。subprocess.Popen を捕まえて cmd を
    検査するテスト（test_cmd_shim など）に紛れ込まないよう、全テストで止める。追加送信の
    テストはこの上から対応側（True）に差し替える。"""
    from llm_backend import claude_code
    monkeypatch.setattr(claude_code, "_replay_supported", lambda claude_bin: False)
