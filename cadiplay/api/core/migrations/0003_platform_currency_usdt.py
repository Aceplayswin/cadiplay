"""Platform currency INR → USDT (schema only).

* Every ``currency`` default becomes 'USDT' (model state, plus the MySQL column
  default for rows written by raw SQL).
* ``transactions`` and ``affiliate_payouts`` gain the rupee side of a UPI / bank
  request: ``fiat_amount``, ``fiat_currency``, ``exchange_rate``.

No money is converted here. Existing INR amounts are converted only by the
explicit, one-time command ``python manage.py convert_currency_to_usdt`` (run it
after a backup), because deployments run migrations automatically and a
conversion of real balances must never happen by accident or twice.

The database side is idempotent, like 0002: a fresh database built from
database/init.sql already has the new columns, so only missing ones are added.
"""

from django.db import migrations, models

FIAT_COLUMNS = (
    ('fiat_amount', 'DECIMAL(18,2) NULL DEFAULT NULL'),
    ('fiat_currency', 'VARCHAR(10) NULL DEFAULT NULL'),
    ('exchange_rate', 'DECIMAL(18,6) NULL DEFAULT NULL'),
)

# table → column the new rupee columns are placed after
FIAT_TABLES = {
    'transactions': 'payment_proof_url',
    'affiliate_payouts': 'method_details',
}

CURRENCY_TABLES = (
    'user_settings', 'wallets', 'transactions', 'game_sessions', 'game_rounds',
    'affiliates', 'affiliate_commission_ledger', 'affiliate_payouts', 'agents',
)


def _columns(cursor, connection, table):
    try:
        return {c.name for c in connection.introspection.get_table_description(cursor, table)}
    except Exception:
        return None  # table absent (e.g. an older database) — nothing to alter


def forwards(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'mysql':
        # Test databases are built from the model state, which already holds
        # the new columns and defaults.
        return
    qn = connection.ops.quote_name
    with connection.cursor() as cursor:
        for table, after in FIAT_TABLES.items():
            existing = _columns(cursor, connection, table)
            if existing is None:
                continue
            anchor = after if after in existing else None
            for name, ddl in FIAT_COLUMNS:
                if name in existing:
                    anchor = name
                    continue
                position = f' AFTER {qn(anchor)}' if anchor else ''
                cursor.execute(f'ALTER TABLE {qn(table)} ADD COLUMN {qn(name)} {ddl}{position}')
                existing.add(name)
                anchor = name
        for table in CURRENCY_TABLES:
            existing = _columns(cursor, connection, table)
            if existing and 'currency' in existing:
                cursor.execute(
                    f"ALTER TABLE {qn(table)} ALTER COLUMN {qn('currency')} SET DEFAULT 'USDT'"
                )


class Migration(migrations.Migration):
    dependencies = [('core', '0002_login_protection')]

    state_operations = [
        migrations.AddField(
            model_name='affiliatepayout',
            name='exchange_rate',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=18, null=True),
        ),
        migrations.AddField(
            model_name='affiliatepayout',
            name='fiat_amount',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=18, null=True),
        ),
        migrations.AddField(
            model_name='affiliatepayout',
            name='fiat_currency',
            field=models.CharField(blank=True, max_length=10, null=True),
        ),
        migrations.AddField(
            model_name='transaction',
            name='exchange_rate',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=18, null=True),
        ),
        migrations.AddField(
            model_name='transaction',
            name='fiat_amount',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=18, null=True),
        ),
        migrations.AddField(
            model_name='transaction',
            name='fiat_currency',
            field=models.CharField(blank=True, max_length=10, null=True),
        ),
        migrations.AlterField(
            model_name='affiliate',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='affiliatecommissionledger',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='affiliatepayout',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='agent',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='gameround',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='gamesession',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='transaction',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='usersetting',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
        migrations.AlterField(
            model_name='wallet',
            name='currency',
            field=models.CharField(default='USDT', max_length=10),
        ),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=state_operations,
            database_operations=[migrations.RunPython(forwards, migrations.RunPython.noop)],
        ),
    ]
