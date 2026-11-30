"""How Alembic runs here. Everything comes from db_schema.config(): the open connection to work on and the models'
metadata. There is no database URL in a file, so a migration can only ever touch the database the app is using."""
from alembic import context

context.configure(
    connection=context.config.attributes['connection'],
    target_metadata=context.config.attributes.get('metadata'),
    render_as_batch=True,            # SQLite cannot alter a column in place; batch mode copies the table
    compare_type=True,
    transaction_per_migration=True,  # a later failure keeps the record of the migrations that finished
)
with context.begin_transaction():
    context.run_migrations()
