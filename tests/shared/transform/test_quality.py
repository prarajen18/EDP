from unittest.mock import MagicMock

import pytest

from shared.transform.quality import (
    require_columns,
    require_non_negative,
    require_non_null,
    require_unique,
)


def test_missing_columns_fail_before_a_spark_action():
    frame = MagicMock()
    frame.columns = ["order_id"]
    with pytest.raises(ValueError, match="customer_id"):
        require_columns(frame, "order_id", "customer_id")
    frame.filter.assert_not_called()


@pytest.mark.parametrize("invalid", [False, True])
@pytest.mark.parametrize(
    "check", [require_non_null, require_unique, require_non_negative]
)
def test_blocking_checks_reject_invalid_rows(extract_modules, check, invalid):
    extractor, _ = extract_modules
    extractor.F.col.return_value.__gt__.return_value = MagicMock()
    extractor.F.col.return_value.__lt__.return_value = MagicMock()
    frame = MagicMock()
    frame.columns = ["order_id"]
    frame.filter.return_value.limit.return_value.count.return_value = int(invalid)
    frame.groupBy.return_value.agg.return_value.filter.return_value.limit.return_value.count.return_value = int(
        invalid
    )
    if invalid:
        with pytest.raises(ValueError):
            check(frame, "order_id")
    else:
        check(frame, "order_id")
