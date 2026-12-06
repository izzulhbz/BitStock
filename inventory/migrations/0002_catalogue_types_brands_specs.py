"""Product types (a category tree with spec fields), brands, and spec values and warranty on products.

Products that already exist go under a 'General' type so the type can be required.
"""
import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


def put_existing_products_under_general(apps, schema_editor):
    Product = apps.get_model("inventory", "Product")
    ProductType = apps.get_model("inventory", "ProductType")
    if Product.objects.filter(product_type__isnull=True).exists():
        general, _ = ProductType.objects.get_or_create(slug="general", defaults={"name": "General", "sort_order": 999})
        Product.objects.filter(product_type__isnull=True).update(product_type=general)


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="Brand",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, unique=True)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="ProductType",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(max_length=60, unique=True)),
                ("name", models.CharField(max_length=80)),
                ("sort_order", models.PositiveIntegerField(default=0)),
                (
                    "parent",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                        related_name="children", to="inventory.producttype",
                    ),
                ),
            ],
            options={"ordering": ["sort_order", "name"]},
        ),
        migrations.CreateModel(
            name="SpecField",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "key",
                    models.CharField(
                        max_length=40,
                        validators=[
                            django.core.validators.RegexValidator(
                                "^[a-z][a-z0-9_]{0,39}$", "Use lower case letters, digits and _."
                            )
                        ],
                    ),
                ),
                ("label", models.CharField(max_length=80)),
                (
                    "kind",
                    models.CharField(
                        choices=[("TEXT", "Text"), ("NUMBER", "Number"), ("BOOLEAN", "Yes or no")],
                        default="TEXT", max_length=10,
                    ),
                ),
                ("unit", models.CharField(blank=True, max_length=20)),
                ("filterable", models.BooleanField(default=False)),
                ("sort_order", models.PositiveIntegerField(default=0)),
                (
                    "product_type",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="spec_fields",
                        to="inventory.producttype",
                    ),
                ),
            ],
            options={
                "ordering": ["sort_order", "key"],
                "constraints": [models.UniqueConstraint(fields=("product_type", "key"), name="unique_spec_key_per_type")],
            },
        ),
        migrations.AddField(
            model_name="product",
            name="brand",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="products",
                to="inventory.brand",
            ),
        ),
        migrations.AddField(model_name="product", name="specs", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="product", name="warranty_months", field=models.PositiveIntegerField(default=0)),
        migrations.AddField(
            model_name="product",
            name="product_type",
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.PROTECT, related_name="products",
                to="inventory.producttype",
            ),
        ),
        migrations.RunPython(put_existing_products_under_general, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="product",
            name="product_type",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name="products", to="inventory.producttype"
            ),
        ),
    ]
