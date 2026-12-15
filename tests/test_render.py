from notewell.render import inline, render


def resolver(name: str):
    return "alpha" if name.lower() == "alpha" else None


def test_wikilinks():
    out = inline("see [[Alpha]] and [[Alpha|that one]] and [[Nope]]", resolver)
    assert '<a class="wikilink" href="#/note/alpha">Alpha</a>' in out
    assert ">that one</a>" in out
    assert 'class="wikilink missing" href="#/note/nope"' in out


def test_escapes_html_and_blocks_js_urls():
    out = inline("<script>alert(1)</script> [x](javascript:alert(1))")
    assert "<script>" not in out
    assert "<a href" not in out
    assert "&lt;script&gt;" in out


def test_formatting_and_tags():
    out = inline("**bold** *it* `code `` #tag-1 snake_case_word")
    assert "<strong>bold</strong>" in out
    assert "<em>it</em>" in out
    assert 'href="#/tag/tag-1"' in out
    assert "snake_case_word" in out


def test_links_external():
    out = inline("[site](https://example.com/a?b=1&c=2)")
    assert 'target="_blank"' in out and "b=1&amp;c=2" in out


def test_blocks():
    md = "# Title\n\npara one\nline two\n\n- a\n- [x] done\n\n1. one\n2. two\n\n> quote\n\n```py\nx = '<b>'\n```\n\n---\n\n| h1 | h2 |\n|----|----|\n| 1 | 2 |\n"
    html = render(md)
    assert '<h1 id="title">Title</h1>' in html
    assert "<p>para one\nline two</p>" in html
    assert "<ul><li>a</li><li><input type=\"checkbox\" disabled checked> done</li></ul>" in html
    assert "<ol><li>one</li><li>two</li></ol>" in html
    assert "<blockquote><p>quote</p></blockquote>" in html
    assert '<code class="language-py">x = &#x27;&lt;b&gt;&#x27;</code>' in html
    assert "<hr>" in html
    assert "<th>h1</th>" in html and "<td>2</td>" in html
