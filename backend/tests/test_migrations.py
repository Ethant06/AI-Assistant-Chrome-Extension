"""Checks that the Alembic migrations are reversible and match the models."""

from alembic import command


def test_migrations_downgrade_and_upgrade_cleanly(migrated_db, alembic_config):
  command.downgrade(alembic_config, "base")
  command.upgrade(alembic_config, "head")


def test_models_match_migrations(migrated_db, alembic_config):
  # Fails if a model changed without a matching `alembic revision --autogenerate`.
  command.check(alembic_config)
