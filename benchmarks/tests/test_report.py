from benchmarks.lib import report


def test_render_report_formats_sections_tsv():
    sections = [
        {"title": "META", "header": ["key", "value"],
         "rows": [["file", "a.pdf"], ["chars", 1234]]},
        {"title": "SUMMARY", "header": ["File Name", "Recall %"],
         "rows": [["a.pdf", 50.0]]},
    ]
    out = report.render_report(sections)
    lines = out.split("\n")
    assert lines[0] == "# META"
    assert lines[1] == "key\tvalue"
    assert lines[2] == "file\ta.pdf"
    assert lines[3] == "chars\t1234"
    assert lines[4] == ""            # blank line between sections
    assert lines[5] == "# SUMMARY"
    assert lines[6] == "File Name\tRecall %"
    assert lines[7] == "a.pdf\t50.0"


def test_render_report_none_renders_empty():
    sections = [{"title": "X", "header": ["a", "b"], "rows": [[None, 1]]}]
    out = report.render_report(sections)
    assert "\t1" in out          # None -> "" , so line is "\t1"
