import pytest

from shopstream.utils import table_name


def test_shared_environment_has_no_suffix():
    assert table_name("shopstream_dev", "bronze", "orders") == "shopstream_dev.bronze.orders"


def test_sandbox_suffix_goes_on_the_schema():
    assert table_name("shopstream_dev", "bronze", "orders", "_vasu") == "shopstream_dev.bronze_vasu.orders"


def test_unknown_schema_is_rejected():
    with pytest.raises(ValueError, match="unknown schema"):
        table_name("shopstream_dev", "bronz", "orders")
