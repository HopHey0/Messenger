import pytest

from test_support.postgres import check_repository, postgres

pytestmark = pytest.mark.integration


def test_clean_migration_and_repository(postgres):
    check_repository(postgres, "notifications")
