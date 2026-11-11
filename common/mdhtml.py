"""チャットの Markdown の生の HTML を、Qt が後続の文字を消さない形にする（Qt 非依存）。

Qt 6.12 の ``QTextDocument.setMarkdown`` は、md4c が生の HTML と判定した部分で ``<``+英字・``</``・``/>``
の出現を数え、0 に戻るまで後続の普通の文字を HTML のバッファに溜める。閉じない ``<br>``・閉じタグだけ・
``<a href=x/>``・HTML ブロック（中ではコードスパンも自動リンクも HTML として数えられる）があると、
そこから後ろはコードスパンと画像しか残らない（行頭の不完全なタグでは文書全体が消える）。対の内側の文字は
生の HTML として溜まるので ``\\<`` は効かず、コードスパン・画像・ソフト改行はその場で挿入されて順序が狂い、
強調とリンクは書式を失う。

そこで ``setMarkdown`` の前に、Qt に HTML として渡すものを次の 2 つに限る。

- 行内の ``<br />``（``<br>``・``<BR>``・``</br>`` なども書き換える）。行に ``<br>`` しか無いとき
  （HTML ブロックの type 7）は渡さない。
- 同じ行で閉じる、属性なしの書式タグ（``KEEP_NAMES``）の対で、内側が Markdown の記号を含まない平文のもの。
  どの名前も HTML ブロックの type 1・type 6 に入らず、開きと閉じがあるので type 7 にもならない。

それ以外の、タグになり得る ``<``（後ろが英字・``/``・``!``・``?``）は ``&lt;`` にする（``\\<`` と違い、
対の内側でも表のセルの中でも文字の ``<`` として残る）。``a < b`` のような ``<`` には触れない。フェンスの
中・コードスパン・自動リンクは写すだけ。バッククォートの並びを行の中で対にできない行があるブロックでは、
md4c とコードの範囲がずれ得るので、コードの中も含めて ``&lt;`` にする。``literal_line`` が真の行
（ツール行）も HTML を渡さない。

既知の制約（どれも表示だけで、文字は消えない）:

- 上のブロックとインデントのコードブロックでは、コードの中の ``<`` が ``&lt;`` に、``<br>`` が
  ``<br />`` に見えることがある。字下げの浅い行でフェンスが終わったとみなした場合も同じ。
- ホワイトリストの外のタグ・属性付きのタグ・行をまたぐ対・記号を含む対・単独行の ``<br>``・コメントは
  文字のまま見える。
- 画像の alt の中の ``<br>`` は画像の横の改行になる。
"""
from __future__ import annotations

import re
from collections.abc import Callable

from common.mathmd import _AUTOLINK_RE, _BLANK_RE, _FENCE_RE, _QUOTE_RE, _skip_code_span

__all__ = ["KEEP_NAMES", "neutralize_html"]

KEEP_NAMES = ("b", "i", "u", "s", "em", "strong", "sub", "sup", "kbd", "code", "tt", "small", "big",
              "del", "ins", "strike", "var", "samp", "cite")

# 内側に許さない文字: ` [ ] * _ ~ \ は Markdown の記号（コードスパン・画像・リンク・強調・エスケープ）、
# | は表のセルの区切り、< はタグ。) は、開きタグがリンクの宛先・題名の中にあり閉じタグだけが外にある形
# （[x](<b>)y</b>。Qt では後続が消える）を除くため（そのリンクは閉じタグより前の ) で閉じる）
_PAIR_RE = re.compile(
    r"<(" + "|".join(KEEP_NAMES) + r")[ \t]*>[^<`\[\])*_~|\\]*</\1[ \t]*>", re.IGNORECASE)
_BR_RE = re.compile(r"<br[ \t]*/?>|</br[ \t]*>", re.IGNORECASE)
_TAG_START = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz/!?")
_TAGLIKE_RE = re.compile(r"<(?=[A-Za-z/!?])")
_LINE_START_RE = re.compile(r"[ \t>*+\-0-9.)]*")   # 引用・リストの記号（緩く取る）
_SPECIAL_RE = re.compile(r"[`<\\]")


def _container(line: str) -> tuple[int, int, str]:
    """(引用の深さ, 字下げ, 本文)。本文は引用の接頭辞と字下げを外したもの。"""
    q = _QUOTE_RE.match(line).group(0)
    depth = q.count(">")
    rest = line[len(q):]
    if depth and rest.startswith(" "):
        rest = rest[1:]
    body = rest.lstrip(" \t")
    return depth, len(rest) - len(body), body


def _fence_open(line: str) -> tuple[str, int, int, int] | None:
    """フェンスの開きなら (文字, 長さ, 字下げ, 引用の深さ)。"""
    depth, indent, body = _container(line)
    m = _FENCE_RE.match(body)
    if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
        return m.group(1)[0], len(m.group(1)), indent, depth
    return None


def _line_certain(t: str) -> bool:
    """バッククォートの並びがすべて行の中で対になり、自動リンクの中にバッククォートが無いか。"""
    i = 0
    while True:
        m = _SPECIAL_RE.search(t, i)
        if m is None:
            return True
        j = m.start()
        c = t[j]
        if c == "\\":
            i = j + 2
            continue
        if c == "<":
            a = _AUTOLINK_RE.match(t, j)
            if a is None:
                i = j + 1
                continue
            if "`" in a.group(0):
                return False
            i = a.end()
            continue
        k = j
        while k < len(t) and t[k] == "`":
            k += 1
        e = _skip_code_span(t, j)
        if e == k:                 # 閉じが無い
            return False
        i = e


def _escape_all(t: str) -> str:
    """タグになり得る ``<`` をすべて ``&lt;`` にする（奇数個のバックスラッシュの後ろは除く。コードの中でも
    外でも文字の ``<`` になるので）。"""
    out: list[str] = []
    last = 0
    for m in _TAGLIKE_RE.finditer(t):
        j = m.start()
        n = 0
        while j - 1 - n >= 0 and t[j - 1 - n] == "\\":
            n += 1
        if n % 2 == 0:
            out.append(t[last:j])
            out.append("&lt;")
            last = j + 1
    if not out:
        return t
    out.append(t[last:])
    return "".join(out)


def _rewrite_line(t: str, literal: bool) -> str:
    out: list[str] = []
    last = 0
    i = 0
    while True:
        m = _SPECIAL_RE.search(t, i)
        if m is None:
            break
        j = m.start()
        c = t[j]
        if c == "\\":
            i = j + 2
            continue
        if c == "`":
            i = _skip_code_span(t, j)      # 行の中で閉じることは _line_certain で確かめてある
            continue
        a = _AUTOLINK_RE.match(t, j)
        if a is not None:
            i = a.end()
            continue
        if not literal:
            b = _BR_RE.match(t, j)
            if b is not None:
                out.append(t[last:j])
                if _LINE_START_RE.fullmatch(t, 0, j) and not t[b.end():].strip():
                    out.append("&lt;" + t[j + 1:b.end()])      # 行に <br> だけ（type 7）
                else:
                    out.append("<br />")
                last = i = b.end()
                continue
            p = _PAIR_RE.match(t, j)
            if p is not None:
                i = p.end()
                continue
        if j + 1 < len(t) and t[j + 1] in _TAG_START:
            out.append(t[last:j])
            out.append("&lt;")
            last = j + 1
        i = j + 1
    if not out:
        return t
    out.append(t[last:])
    return "".join(out)


def _is_literal(line: str, literal_line: Callable[[str], bool] | None) -> bool:
    if literal_line is None:
        return False
    try:
        return bool(literal_line(line))
    except Exception:  # noqa: BLE001 — 判定の失敗は HTML を渡さない側へ
        return True


def _rewrite_block(raws: list[str], literal_line: Callable[[str], bool] | None) -> list[str]:
    texts = [r.rstrip("\r\n") for r in raws]
    if not any("<" in t for t in texts):
        return raws
    certain = all(_line_certain(t) for t in texts)
    out = []
    for raw, t in zip(raws, texts):
        if "<" not in t:
            out.append(raw)
            continue
        new = _rewrite_line(t, _is_literal(t, literal_line)) if certain else _escape_all(t)
        out.append(new + raw[len(t):])
    return out


def neutralize_html(md: str, *, literal_line: Callable[[str], bool] | None = None) -> str:
    """md の生の HTML を、Qt の ``setMarkdown`` が後続の文字を消さない形にした Markdown を返す。

    ``literal_line`` は行（改行を除く）を受け、真ならその行では HTML を渡さない。"""
    if "<" not in md:
        return md
    out: list[str] = []
    block: list[str] = []
    fence: tuple[str, int, int, int] | None = None

    def flush() -> None:
        if block:
            out.extend(_rewrite_block(block, literal_line))
            block.clear()

    for raw in md.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        if fence is not None:
            ch, length, indent, depth = fence
            d, ind, body = _container(line)
            # 引用が浅くなる・字下げが浅い本文が来たら、フェンスは終わったとみなす（リストの項目・引用の
            # 終わりで閉じるフェンスに合わせる。外れても、コードを本文として扱う表示の乱れの側に倒れる）
            if d < depth or (body and ind < indent):
                fence = None
            else:
                out.append(raw)
                m = _FENCE_RE.match(body)
                if m and m.group(1)[0] == ch and len(m.group(1)) >= length and not m.group(2).strip():
                    fence = None
                continue
        f = _fence_open(line)
        if f is not None:
            flush()
            out.append(raw)
            fence = f
            continue
        if _BLANK_RE.fullmatch(line):
            flush()
            out.append(raw)
            continue
        block.append(raw)
    flush()
    return "".join(out)
