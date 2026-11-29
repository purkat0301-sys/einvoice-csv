import csv
import io
from pathlib import Path

from conftest import CII, ubl

from einvoice_csv.cli import main
from einvoice_csv.export import HEADER_COLUMNS, write
from einvoice_csv.reader import from_bytes


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def test_header_and_lines_csv():
    h, ln, v = io.StringIO(), io.StringIO(), io.StringIO()
    n = write([("a.xml", from_bytes(ubl())), ("b.xml", from_bytes(CII))], h, ln, v)
    assert n == 2
    hr = rows(h.getvalue())
    assert list(hr[0]) == HEADER_COLUMNS
    assert hr[0]["invoice_id"] == "INV-1" and hr[0]["payable"] == "25" and hr[0]["buyer"] == 'Buyer, "Ltd"'
    assert hr[1]["syntax"] == "cii" and hr[1]["due_date"] == "2026-12-05" and hr[1]["line_count"] == "1"
    lr = rows(ln.getvalue())
    assert [r["invoice_id"] for r in lr] == ["INV-1", "CII-9"]
    assert lr[0]["quantity"] == "2" and lr[0]["unit"] == "C62" and lr[1]["net"] == "30.00"
    vr = rows(v.getvalue())
    assert vr[0]["percent"] == "25" and vr[1]["vat"] == "5.70"


def test_formula_injection_is_neutralised():
    h, ln = io.StringIO(), io.StringIO()
    write([("c.xml", from_bytes(CII))], h, ln)
    assert rows(h.getvalue())[0]["buyer"].startswith("'=")


def test_amounts_are_not_converted_to_floats():
    h, ln = io.StringIO(), io.StringIO()
    write([("a.xml", from_bytes(ubl(net="0.1", vat="0.03", gross="0.13", payable="0.13", lines=(("1", "1", "0.1", "0.1"),), pct="30")))], h, ln)
    assert rows(h.getvalue())[0]["lines_net"] == "0.1"


def test_cli_convert(tmp_path, capsys):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "a.xml").write_bytes(ubl())
    (tmp_path / "in" / "b.XML").write_bytes(CII)
    (tmp_path / "in" / "notes.txt").write_text("ignore me")
    out = tmp_path / "out"
    assert main(["convert", str(tmp_path / "in"), "-o", str(out)]) == 0
    assert len(rows((out / "headers.csv").read_text())) == 2
    assert "2 invoice(s)" in capsys.readouterr().err


def test_cli_convert_reports_unreadable_files(tmp_path, capsys):
    (tmp_path / "bad.xml").write_text("<nope")
    (tmp_path / "ok.xml").write_bytes(ubl())
    assert main(["convert", str(tmp_path), "-o", str(tmp_path / "o")]) == 2
    err = capsys.readouterr().err
    assert "bad.xml" in err and "1 invoice(s)" in err


def test_cli_check_exit_codes(tmp_path, capsys):
    ok, bad = tmp_path / "ok.xml", tmp_path / "bad.xml"
    ok.write_bytes(ubl())
    bad.write_bytes(ubl(payable="1"))
    assert main(["check", str(ok)]) == 0
    assert main(["check", str(bad)]) == 1
    out = capsys.readouterr().out
    assert "bad.xml: BR-CO-16" in out
    assert main(["check", str(tmp_path / "missing.xml")]) == 2


def test_cli_check_options(tmp_path):
    f = tmp_path / "x.xml"
    f.write_bytes(ubl(payable="24.99"))
    assert main(["check", str(f), "--tolerance", "0.01"]) == 0
    f.write_bytes(ubl(vat="5.40", gross="25.40", payable="25.40"))
    assert main(["check", str(f)]) == 0
    assert main(["check", str(f), "--exact"]) == 1


def test_cli_rejects_bad_tolerance(capsys):
    try:
        main(["check", "x.xml", "--tolerance", "-1"])
    except SystemExit as e:
        assert e.code == 2


def test_cli_rules_and_empty(tmp_path, capsys):
    assert main(["check", "--rules", "x"]) == 0
    assert "BR-CO-17" in capsys.readouterr().out
    assert main(["check", str(tmp_path)]) == 2


def test_cli_warnings_for_bad_numbers(tmp_path, capsys):
    f = tmp_path / "w.xml"
    f.write_bytes(ubl(net="abc"))
    main(["check", str(f)])
    assert "warning" in capsys.readouterr().out
