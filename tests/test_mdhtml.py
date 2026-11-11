"""common.mdhtml.neutralize_html — Qt が後続の文字を消さない形への生の HTML の書き換え。

Qt を通した確認は tests/test_math_render.py にある。"""
from __future__ import annotations

import pytest

from common.mdhtml import neutralize_html


@pytest.mark.parametrize("md,want", [
    ("x<br>y", "x<br />y"),
    ("x<BR>y", "x<br />y"),
    ("x<br >y", "x<br />y"),
    ("x<br/>y", "x<br />y"),
    ("x</br>y", "x<br />y"),
    ("<br> text", "<br /> text"),
    ("| r1 | x<br>y |", "| r1 | x<br />y |"),
    ("x ](<br>) y", "x ](<br />) y"),
    ("x<br>y\r\nz<br>w\r\n", "x<br />y\r\nz<br />w\r\n"),
])
def test_br_becomes_self_closing(md, want):
    assert neutralize_html(md) == want


@pytest.mark.parametrize("md", [
    "x <b>y</b> z",
    "<sub>2</sub>",
    "<B>x</b>",
    "- <kbd>K</kbd>",
    "<b>a &lt; b</b>",
    "<b >a > b</b >",
    "a < b",
    "`List<String>`",
    "see <https://x.y/a?b=1> ok",
    "\\<x>",
])
def test_kept_as_is(md):
    assert neutralize_html(md) == md


def test_no_lt_returns_same_object():
    md = "plain *text* `code`"
    assert neutralize_html(md) is md


@pytest.mark.parametrize("md,want", [
    ("use <label> here", "use &lt;label> here"),
    ("x </div> y", "x &lt;/div> y"),
    ("Vec<Vec<u8>> x", "Vec&lt;Vec&lt;u8>> x"),
    ("x <script>a</script> y", "x &lt;script>a&lt;/script> y"),
    ("x <!-- c --> y", "x &lt;!-- c --> y"),
    ("x <?php y ?> z", "x &lt;?php y ?> z"),
    ('<div class="x\nmore', '&lt;div class="x\nmore'),
    ("<pre>x</pre> y", "&lt;pre>x&lt;/pre> y"),
    ("<textarea>", "&lt;textarea>"),
    ("<summary>S</summary> rest", "&lt;summary>S&lt;/summary> rest"),
    ("x <a href=x/>t</a> y", "x &lt;a href=x/>t&lt;/a> y"),
    ('<span class="x">t</span>', '&lt;span class="x">t&lt;/span>'),
    ("<b a名=1>t</b>", "&lt;b a名=1>t&lt;/b>"),
    ("<b><i>x</i></b>", "&lt;b><i>x</i>&lt;/b>"),
    ("<b><i>x</b></i>", "&lt;b>&lt;i>x&lt;/b>&lt;/i>"),
    ("<b>x\ny</b>", "&lt;b>x\ny&lt;/b>"),
    ("<b>x</i>", "&lt;b>x&lt;/i>"),
    # 内側に Markdown の記号・< を含む対
    ("<b>a `c` b</b>", "&lt;b>a `c` b&lt;/b>"),
    ("<b>a < b</b>", "&lt;b>a < b&lt;/b>"),
    ("<b>*x*</b>", "&lt;b>*x*&lt;/b>"),
    ("<b>![m](u)</b>", "&lt;b>![m](u)&lt;/b>"),
    ("<b>a|b</b>", "&lt;b>a|b&lt;/b>"),
    ("<b>a\\*b</b>", "&lt;b>a\\*b&lt;/b>"),
    ("[x](<b>)y</b> z", "[x](&lt;b>)y&lt;/b> z"),
    # 行に <br> だけ（HTML ブロックの type 7）
    ("<br>", "&lt;br>"),
    ("- > <br />", "- > &lt;br />"),
    ("a\n  <br>  \nb", "a\n  &lt;br>  \nb"),
])
def test_escaped(md, want):
    assert neutralize_html(md) == want


@pytest.mark.parametrize("md,want", [
    ("# T `\ntext <br> more `", "# T `\ntext &lt;br> more `"),
    ("- a `\n- b <br> c `", "- a `\n- b &lt;br> c `"),
    ("foo `bar\nbaz` <br> `qux`", "foo `bar\nbaz` &lt;br> `qux`"),
    ("a `x<b>y</b>\nb", "a `x&lt;b>y&lt;/b>\nb"),
    ("see <https://a`b> and <br>", "see &lt;https://a`b> and &lt;br>"),
    ("a `\n\\<b> x", "a `\n\\<b> x"),
])
def test_uncertain_block_escapes_everything(md, want):
    """バッククォートの並びを行の中で対にできないブロックは、コードの中も含めて全部 &lt; にする。"""
    assert neutralize_html(md) == want


def test_uncertain_is_per_block():
    assert neutralize_html("a `\n\nb<br>c `x<y>`") == "a `\n\nb<br />c `x<y>`"


@pytest.mark.parametrize("md,want", [
    ("```\n<br>\n```\nx<br>y", "```\n<br>\n```\nx<br />y"),
    ("~~~ `x`\n<br>\n~~~", "~~~ `x`\n<br>\n~~~"),
    ("```\n<br>\n\n<label>", "```\n<br>\n\n<label>"),
    # 字下げ 4 の ``` の後の字下げの浅い行は本文として扱う
    ("    ```\nx <br> after", "    ```\nx <br /> after"),
    # リストの項目・引用が終わるとフェンスも終わる
    ("- a\n  ```\n  code <br>\n- next <br> x", "- a\n  ```\n  code <br>\n- next <br /> x"),
    ("> ```\n> code <br>\nplain <br> x", "> ```\n> code <br>\nplain <br /> x"),
    ("> ```\n> code\n\n> more <br> x", "> ```\n> code\n\n> more <br /> x"),
])
def test_fences(md, want):
    assert neutralize_html(md) == want


def test_literal_line_passes_no_html():
    md = "🔧 echo <br> <b>x</b> `<i>`\nnext <br> y"
    out = neutralize_html(md, literal_line=lambda ln: ln.startswith("🔧 "))
    assert out == "🔧 echo &lt;br> &lt;b>x&lt;/b> `<i>`\nnext <br /> y"


def test_literal_line_error_counts_as_literal():
    def boom(_ln):
        raise RuntimeError
    assert neutralize_html("x<br>y", literal_line=boom) == "x&lt;br>y"
