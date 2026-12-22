import pytest

from app.utils import upc


@pytest.mark.critical
def test_find_new_upc():
    """Tests the find_new_upc function."""

    new_upc = upc.find_new_upc([])
    assert len(str(new_upc)) == 8


@pytest.mark.critical
def test_validate_upc():
    """Tests the validate_upc function."""

    new_upc = upc.find_new_upc(avoid_upc_list=[])
    assert upc.validate_upc(new_upc)

    wrong_upc = str(int(new_upc) + 1) if new_upc[-1] != 9 else str(int(new_upc) - 1)
    assert not upc.validate_upc(wrong_upc)
    assert not upc.validate_upc("test")
    assert not upc.validate_upc("000")


def test_find_new_upc_gives_up_after_1000_attempts(mocker):
    # If generate_upc keeps returning the same value that's on the avoid list,
    # the loop must escape with RuntimeError instead of spinning forever
    mocker.patch.object(upc, "generate_upc", return_value="12345678")
    with pytest.raises(RuntimeError, match="Unable to generate valid UPC"):
        upc.find_new_upc(["12345678"])


def test_validate_upc_rejects_non_string():
    # TypeError path: int() on something that isn't a string / int
    assert upc.validate_upc(None) is False  # ty:ignore[invalid-argument-type]


def test_validate_upc_rejects_non_numeric_string():
    # ValueError path
    assert upc.validate_upc("abcdefgh") is False
    assert upc.validate_upc("1234567x") is False
