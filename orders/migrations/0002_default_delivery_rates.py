from django.db import migrations

from orders.defaults import ensure_delivery_rates


def add_rates(apps, schema_editor):
    ensure_delivery_rates(apps.get_model("orders", "DeliveryRate"))


class Migration(migrations.Migration):
    dependencies = [("orders", "0001_initial")]

    operations = [migrations.RunPython(add_rates, migrations.RunPython.noop)]
