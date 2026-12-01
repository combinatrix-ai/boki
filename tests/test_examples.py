"""Every example plan exports to Excel and recalculates to boki's values, as the READMEs say."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import excel_check  # noqa: E402

EXAMPLES = sorted(p.parent.name for p in (ROOT / "examples").glob("*/plan.py"))


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_recalculates_in_excel_without_mismatches(name, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)                    # a plan may write its workbook to the working directory
    result = excel_check.check(ROOT / "examples" / name, keep=tmp_path / "model.xlsx")
    assert result["compared"] > 0
    assert result["bad"] == []


@pytest.mark.parametrize("names", [("Acme Manufacturing Holdings Ltd East", "Acme Manufacturing Holdings Ltd West"),
                                   ("East", "east")], ids=["cut-to-the-same-title", "differ-by-case"])
def test_excel_check_reads_each_entity_s_own_statements(names, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    plan = tmp_path / "plan"
    plan.mkdir()
    (plan / "plan.py").write_text(
        "import boki as b\n"
        "from boki.units import USD, year\n"
        "m = b.Model('m', start='2027-01', periods=2, step=year)\n"
        f"for name, sales in (({names[0]!r}, 10), ({names[1]!r}, 20)):\n"
        "    co = m.entity(name, standard=b.USGAAP, currency=USD)\n"
        "    co.bs.opening(cash=10 * USD)\n"
        "    co.pl.revenue('sales', sales * USD)\n"
        "r = m.render()\n")
    result = excel_check.check(plan, keep=tmp_path / "model.xlsx")
    assert result["compared"] > 0
    assert result["bad"] == []


def test_excel_check_detects_wrong_consolidated_net_income(tmp_path, monkeypatch):
    import openpyxl
    from boki import excel
    from test_consolidation import _s2_group

    model, _, _, group = _s2_group()
    result = model.render()
    monkeypatch.setattr(excel_check.runpy, "run_path", lambda *args, **kwargs: {"r": result})
    assert excel_check.check(tmp_path, keep=tmp_path / "clean.xlsx")["bad"] == []
    export = excel.to_excel

    def change_group_profit(result, path):
        report = export(result, path)
        wb = openpyxl.load_workbook(path)
        sheet = wb[report.statements[(group.books.name, "IS")]]
        label = excel.styles.banker.label("net_income", group.books.standard)
        row = next(cell.row for cell in sheet["A"] if cell.value == label)
        sheet.cell(row, excel.FIRST_COL, -987654)
        wb.save(path)
        return report

    monkeypatch.setattr(excel, "to_excel", change_group_profit)
    checked = excel_check.check(tmp_path, keep=tmp_path / "group.xlsx")
    assert any(got == -987654 for _, _, _, got, _ in checked["bad"])
