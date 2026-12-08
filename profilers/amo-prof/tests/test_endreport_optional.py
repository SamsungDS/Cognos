"""The End Report is left out of analyze's reports unless --endreport is given.

`analyze --combined-report` used to build the End Report (the static
deep-dive) and embed it as a third tab.  It is now opt-in: --endreport (or
its older name --amoprof-report) builds it and adds the tab.  collect and
aggregate are unchanged.
"""
import html as _html
import pathlib
import re
import sys

from amoprof import cli
from amoprof.report.combined import build_combined_report, merge_reports

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402


def _parse(*argv):
    return cli._build_parser().parse_args(list(argv))


def test_analyze_combined_report_no_longer_requests_the_end_report():
    a = _parse("analyze", "--prometheus", "http://p:9090", "--combined-report")
    assert a.combined_report and not a.amoprof_report


def test_endreport_and_its_old_name_request_it():
    assert _parse("analyze", "--prometheus", "http://p:9090", "--endreport").amoprof_report
    assert _parse("analyze", "--prometheus", "http://p:9090", "--amoprof-report").amoprof_report


def test_collect_and_aggregate_keep_their_flags():
    assert _parse("collect", "--amoprof-report").amoprof_report
    with_cr = _parse("collect", "--combined-report")
    assert with_cr.combined_report          # collect's own logic still implies the End Report


def test_merge_without_end_report_has_two_tabs():
    page = merge_reports("<html><body>END</body></html>", "<html><body>I</body></html>",
                         "<html><body>E</body></html>", include_end_report=False)
    assert 'id="frame-static"' not in page and 'id="btn-static"' not in page
    assert 'id="frame-executive"' in page and 'id="frame-interactive"' in page
    assert "Alt+1 / Alt+2</div>" in page and "Alt+3" not in page
    # The tab script lists only the frames the page has.
    assert "document.getElementById('frame-' + t)" in page


def test_merge_with_end_report_keeps_three_tabs():
    page = merge_reports("<html><body>END</body></html>", "<html><body>I</body></html>",
                         "<html><body>E</body></html>")
    assert 'id="frame-static"' in page and 'id="btn-static"' in page and "Alt+3" in page


def test_combined_report_without_the_end_report_tab(tmp_path):
    raw = _mk(tmp_path / "r", backend="mooncake")
    out = build_combined_report(raw.parent, tmp_path / "combined.html", run_label="t",
                                include_end_report=False)
    page = out.read_text(encoding="utf-8")
    assert 'id="frame-static"' not in page
    assert not (tmp_path / "_tmp_static.html").exists()      # never generated
    txt = re.sub(r"\s+", " ", _html.unescape(page))
    # The Executive pointer says how to get the End Report, not to open a tab.
    assert "Re-run <code>amoprof analyze</code> with <code>--endreport</code>" in txt
    assert "Reference material lives in the End Report tab" not in txt
