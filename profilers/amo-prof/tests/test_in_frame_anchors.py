"""In-page links inside a combined-report tab stay in that tab.

Each tab is an <iframe srcdoc>, which takes its base URL from the combined
page.  The End Report's layer chips (href="#layer-a5" ...) therefore
resolved to <combined file>#layer-a5 and loaded the whole combined report
inside the End Report frame -- one more tab bar on every click.
"""
import html as _html
import re

from amoprof.report.combined import _IN_FRAME_ANCHORS_JS, merge_reports

END = ('<html><body><a href="#layer-a5">A5 Application</a>'
       '<div id="layer-a5">A5</div></body></html>')


def _frames(page):
    """{frame id: unescaped child document} for each tab."""
    out = {}
    for m in re.finditer(r'<iframe id="(frame-[a-z]+)"[^>]*?(?:data-)?srcdoc="([^"]*)"', page):
        out[m.group(1)] = _html.unescape(m.group(2))
    return out


def test_every_tab_carries_the_handler_once():
    page = merge_reports(END, "<html><body>i</body></html>", "<html><body>e</body></html>")
    frames = _frames(page)
    assert set(frames) == {"frame-executive", "frame-interactive", "frame-static"}
    for fid, doc in frames.items():
        assert doc.count('data-amoprof="in-frame-anchors"') == 1, fid
        assert doc.index('data-amoprof="in-frame-anchors"') < doc.lower().rindex("</body>"), fid
    assert 'href="#layer-a5"' in frames["frame-static"]         # links kept


def test_handler_keeps_fragment_links_in_the_frame():
    js = _IN_FRAME_ANCHORS_JS
    assert "a[href^=\"#\"]" in js and "preventDefault" in js and "scrollIntoView" in js


def test_a_document_without_body_still_gets_it():
    page = merge_reports("<p>no body</p>", "", "")
    assert _frames(page)["frame-static"].count('data-amoprof="in-frame-anchors"') == 1
