"""docs/inventory.md against the code: nothing the kit offers may disappear without the owner's written agreement."""
import importlib.util
import pytest
from pktmodels.util import ROOT

spec = importlib.util.spec_from_file_location("check_inventory", ROOT / "tools" / "check_inventory.py")
ci = importlib.util.module_from_spec(spec); spec.loader.exec_module(ci)
TEXT = ci.INVENTORY.read_text(encoding="utf-8")


def test_the_inventory_is_the_code():
    assert ci.compare(TEXT) == []


def test_a_removed_or_renamed_item_fails():
    gone = TEXT.replace("```inventory:cli\n", "```inventory:cli\npkt-models fetch --no-such-flag\n", 1)
    assert ci.compare(gone) == ["cli: removed or renamed, without the owner's agreement: pkt-models fetch --no-such-flag"]


def test_the_owner_s_written_agreement_excuses_a_removal():
    gone = TEXT.replace("```inventory:cli\n", "```inventory:cli\npkt-models fetch --no-such-flag\n", 1)
    agreed = gone.replace("```inventory:agreed\n",
                          "```inventory:agreed\npkt-models fetch --no-such-flag | 2026-12-26 | issue #1, the owner\n", 1)
    assert ci.compare(agreed) == []


def test_an_item_missing_from_the_inventory_fails():
    missing = TEXT.replace("Study.report(self, file)\n", "", 1)
    assert ci.compare(missing) == ["api: in the code but not in the inventory (add it): Study.report(self, file)"]


def test_a_changed_parameter_is_a_rename():
    changed = TEXT.replace("Study.report(self, file)\n", "Study.report(self, path)\n", 1)
    assert "api: removed or renamed, without the owner's agreement: Study.report(self, path)" in ci.compare(changed)


def test_a_file_the_kit_no_longer_names_fails():
    gone = TEXT.replace("```inventory:files\n", "```inventory:files\nno_such_file.json  nobody writes it\n", 1)
    assert ci.compare(gone) == ["files: no longer named in src/ or tools/: no_such_file.json  nobody writes it"]


def test_write_refuses_to_drop_an_item():
    gone = TEXT.replace("```inventory:cli\n", "```inventory:cli\npkt-models fetch --no-such-flag\n", 1)
    with pytest.raises(SystemExit, match="refusing to drop"):
        ci.write(gone)


def test_write_keeps_the_page_as_it_is():
    assert ci.write(TEXT) == TEXT
