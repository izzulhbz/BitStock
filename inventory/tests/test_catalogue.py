"""Product types, brands and specs: the category tree, spec checking and catalogue search."""
from decimal import Decimal

from django.test import TestCase

from contracts import CatalogueQuery
from inventory import container
from inventory.enums import ProductCategory, TrackingMethod
from inventory.errors import Conflict, DomainError, NotFound
from inventory.models import ProductType

from . import factories as f
from .test_api import basic

GPU_FIELDS = [
    {"key": "vram_gb", "label": "VRAM", "kind": "NUMBER", "unit": "GB", "filterable": True},
    {"key": "ray_tracing", "label": "Ray tracing", "kind": "BOOLEAN", "filterable": True},
]


class CatalogueTreeMixin:
    """components > graphics-cards, and components > memory; two brands; three graphics cards."""

    def build(self):
        self.catalogue = container.catalogue()
        c = self.catalogue
        c.create_type("components", "Components", spec_fields=[{"key": "interface", "label": "Interface"}])
        c.create_type("graphics-cards", "Graphics cards", "components", GPU_FIELDS)
        c.create_type("memory", "Memory", "components", [{"key": "capacity_gb", "label": "Capacity", "kind": "NUMBER", "unit": "GB",
                                                          "filterable": True}])
        c.create_brand("Asus")
        c.create_brand("MSI")
        self.add_gpu("Asus Dual RTX 4060", "Asus", "GPU-4060", 8, True)
        self.add_gpu("MSI Ventus RTX 4070", "MSI", "GPU-4070", 12, True)
        self.add_gpu("Asus Radeon RX 7600", "Asus", "GPU-7600", 8, False)
        ram = c.create_product("Vengeance DDR5", "memory", None, ProductCategory.STANDARD, {"interface": "DDR5"})
        c.add_sku(ram.pk, "RAM-16", {"capacity_gb": 16}, 60, "79.00", TrackingMethod.BATCH)
        c.add_sku(ram.pk, "RAM-32", {"capacity_gb": 32}, 60, "139.00", TrackingMethod.BATCH)

    def add_gpu(self, name, brand, code, vram, rt):
        product = self.catalogue.create_product(name, "graphics-cards", brand, ProductCategory.FRAGILE,
                                                {"vram_gb": str(vram), "ray_tracing": "yes" if rt else "no", "interface": "PCIe 4.0"},
                                                warranty_months=36)
        self.catalogue.add_sku(product.pk, code, {}, 900, "399.00", TrackingMethod.SERIAL)
        return product

    def codes(self, **query):
        return [s.code for s in self.catalogue.search(CatalogueQuery(**query))]


class ProductTypeTests(CatalogueTreeMixin, TestCase):
    def setUp(self):
        self.build()

    def test_child_types_inherit_spec_fields(self):
        gpu = ProductType.objects.get(slug="graphics-cards")
        self.assertEqual([t.slug for t in gpu.path()], ["components", "graphics-cards"])
        self.assertEqual([fld.key for fld in gpu.all_spec_fields()], ["interface", "vram_gb", "ray_tracing"])
        self.assertEqual({t.slug for t in ProductType.objects.get(slug="components").subtree()},
                         {"components", "graphics-cards", "memory"})

    def test_product_types_list_parents_first_with_inherited_fields(self):
        types = self.catalogue.product_types()
        self.assertEqual([t.slug for t in types], ["components", "graphics-cards", "memory"])
        gpu = types[1]
        self.assertEqual(gpu.parent_slug, "components")
        self.assertEqual([(fld.key, fld.kind, fld.filterable) for fld in gpu.spec_fields],
                         [("interface", "TEXT", False), ("vram_gb", "NUMBER", True), ("ray_tracing", "BOOLEAN", True)])

    def test_type_rules(self):
        with self.assertRaises(Conflict):
            self.catalogue.create_type("memory", "Memory again")
        with self.assertRaises(DomainError):
            self.catalogue.create_type("cases", "Cases", parent_slug="nope")
        with self.assertRaises(DomainError):
            self.catalogue.create_type("psu", "PSUs", spec_fields=[{"key": "watts", "kind": "COLOUR"}])
        with self.assertRaises(DomainError):
            self.catalogue.create_type("fans", "Fans", spec_fields=[{"key": "rpm"}, {"key": "rpm"}])

    def test_brand_names_are_unique_ignoring_case(self):
        with self.assertRaises(Conflict):
            self.catalogue.create_brand("asus")
        self.assertEqual(self.catalogue.brands(), ["Asus", "MSI"])


class SpecTests(CatalogueTreeMixin, TestCase):
    def setUp(self):
        self.build()

    def test_specs_are_checked_and_stored_in_their_kind(self):
        dto = self.catalogue.get_sku("GPU-4070")
        self.assertEqual(dto.specs, {"vram_gb": 12, "ray_tracing": True, "interface": "PCIe 4.0"})
        self.assertEqual((dto.brand, dto.type_slug, dto.warranty_months), ("MSI", "graphics-cards", 36))

    def test_bad_specs_are_refused(self):
        bad = [{"vram_gb": "lots"}, {"ray_tracing": "maybe"}, {"colour": "red"}, ["vram_gb"]]
        for specs in bad:
            with self.subTest(specs=specs), self.assertRaises(DomainError):
                self.catalogue.create_product("Bad", "graphics-cards", None, ProductCategory.STANDARD, specs)

    def test_unknown_type_or_brand_is_a_bad_request(self):
        with self.assertRaises(DomainError) as e:
            self.catalogue.create_product("X", "nope", None, ProductCategory.STANDARD)
        self.assertEqual(e.exception.status, 400)
        with self.assertRaises(DomainError) as e:
            self.catalogue.create_product("X", "memory", "Nobody", ProductCategory.STANDARD)
        self.assertEqual(e.exception.status, 400)

    def test_variant_overrides_product_specs(self):
        self.assertEqual(self.catalogue.get_sku("RAM-32").specs, {"interface": "DDR5", "capacity_gb": 32})

    def test_changing_the_type_checks_the_specs_again(self):
        gpu = self.catalogue.sku("GPU-4060").product
        with self.assertRaises(DomainError):
            self.catalogue.update_product(gpu.pk, {"type_slug": "memory"})  # memory has no vram_gb
        updated = self.catalogue.update_product(gpu.pk, {"type_slug": "memory", "specs": {"capacity_gb": 8}, "brand": None})
        self.assertEqual((updated.product_type.slug, updated.specs, updated.brand), ("memory", {"capacity_gb": 8}, None))

    def test_numbers_keep_decimals(self):
        self.catalogue.create_type("cables", "Cables", spec_fields=[{"key": "length_m", "kind": "NUMBER"}])
        p = self.catalogue.create_product("Cable", "cables", None, ProductCategory.STANDARD, {"length_m": "1.5"})
        self.assertEqual(p.specs, {"length_m": 1.5})
        self.assertEqual(ProductType.objects.get(slug="cables").spec_fields.get().parse("2"), Decimal("2"))


class VariantTests(CatalogueTreeMixin, TestCase):
    """A SKU's variant holds spec values of its product's type and sets it apart from the product's other SKUs."""

    def setUp(self):
        self.build()
        self.ram = self.catalogue.sku("RAM-16").product

    def add(self, code, variant, product=None):
        return self.catalogue.add_sku((product or self.ram).pk, code, variant, 60, "99.00", TrackingMethod.BATCH)

    def test_variant_values_are_checked_and_stored_in_their_kind(self):
        self.assertEqual(self.add("RAM-64", {"capacity_gb": "64"}).variant, {"capacity_gb": 64})
        with self.assertRaises(DomainError) as e:
            self.add("RAM-X", {"capacity_gb": "lots"})
        self.assertEqual(e.exception.details["field"], "variant.capacity_gb")
        with self.assertRaises(DomainError) as e:
            self.add("RAM-Y", {"colour": "red"})  # memory has no colour field
        self.assertEqual(e.exception.details["field"], "variant")

    def test_each_sku_of_a_product_must_differ(self):
        with self.assertRaises(Conflict):
            self.add("RAM-16B", {"capacity_gb": "16"})  # same as RAM-16 once read as a number
        with self.assertRaises(DomainError):
            self.add("RAM-NONE", {})  # a second SKU needs a variant

    def test_a_sku_without_a_variant_must_get_one_before_a_sibling_joins(self):
        gpu = self.catalogue.sku("GPU-4060").product  # one SKU, no variant: fine on its own
        with self.assertRaises(DomainError) as e:
            self.add("GPU-4060-OC", {"vram_gb": 16}, gpu)
        self.assertIn("GPU-4060", e.exception.message)
        self.catalogue.update_sku("GPU-4060", {"variant": {"vram_gb": "8"}})
        self.assertEqual(self.add("GPU-4060-16", {"vram_gb": 16}, gpu).specs()["vram_gb"], 16)

    def test_deactivated_skus_do_not_block_a_replacement(self):
        self.catalogue.deactivate_sku("RAM-16")
        self.assertEqual(self.add("RAM-16-V2", {"capacity_gb": 16}).variant, {"capacity_gb": 16})

    def test_editing_a_variant_is_checked_too(self):
        with self.assertRaises(Conflict):
            self.catalogue.update_sku("RAM-32", {"variant": {"capacity_gb": 16}})
        self.assertEqual(self.catalogue.update_sku("RAM-32", {"variant": {"capacity_gb": "32"}}).variant, {"capacity_gb": 32})

    def test_a_new_type_must_fit_every_variant(self):
        with self.assertRaises(DomainError) as e:
            self.catalogue.update_product(self.ram.pk, {"type_slug": "graphics-cards", "specs": {}})
        self.assertIn("RAM-16", e.exception.message)
        self.ram.refresh_from_db()
        self.assertEqual(self.ram.product_type.slug, "memory")

    def test_a_product_and_its_skus_are_created_together_or_not_at_all(self):
        client_auth = basic(f.manager())
        sku = {"unit_weight_g": 60, "unit_price": "79.00", "tracking": "BATCH"}
        r = self.client.post("/api/products/", {
            "name": "Fury DDR5", "type_slug": "memory", "category": "STANDARD",
            "skus": [{"code": "FURY-16", "variant": {"capacity_gb": 16}, **sku},
                     {"code": "FURY-16B", "variant": {"capacity_gb": 16}, **sku}],
        }, content_type="application/json", **client_auth)
        self.assertEqual((r.status_code, r.json()["field"]), (409, "variant"))
        self.assertEqual(self.codes(text="fury"), [])


class SearchTests(CatalogueTreeMixin, TestCase):
    def setUp(self):
        self.build()

    def test_type_includes_its_subtypes(self):
        self.assertEqual(self.codes(type_slug="graphics-cards"), ["GPU-4060", "GPU-4070", "GPU-7600"])
        self.assertEqual(len(self.codes(type_slug="components")), 5)
        with self.assertRaises(NotFound):
            self.codes(type_slug="nope")

    def test_brand_and_text(self):
        self.assertEqual(self.codes(brand="asus"), ["GPU-4060", "GPU-7600"])
        self.assertEqual(self.codes(text="msi 4070"), ["GPU-4070"])  # every word must match somewhere
        self.assertEqual(self.codes(text="graphics"), ["GPU-4060", "GPU-4070", "GPU-7600"])  # type name counts

    def test_spec_filters(self):
        self.assertEqual(self.codes(specs={"vram_gb": ["8"]}), ["GPU-4060", "GPU-7600"])
        self.assertEqual(self.codes(specs={"vram_gb": ["8", "12"]}), ["GPU-4060", "GPU-4070", "GPU-7600"])  # any value
        self.assertEqual(self.codes(specs={"vram_gb": ["8"], "ray_tracing": ["true"]}), ["GPU-4060"])  # every key
        self.assertEqual(self.codes(specs={"capacity_gb": ["32"]}), ["RAM-32"])  # variant specs count

    def test_only_sellable_skus_reach_orders(self):
        self.catalogue.deactivate_sku("GPU-7600")
        self.assertEqual(self.codes(brand="Asus"), ["GPU-4060"])


class CatalogueApiTests(CatalogueTreeMixin, TestCase):
    def setUp(self):
        self.build()
        self.m, self.s = basic(f.manager()), basic(f.staff())

    def post(self, url, data, auth):
        return self.client.post(url, data, content_type="application/json", **auth)

    def test_types_and_brands_endpoints(self):
        types = self.client.get("/api/product-types/", **self.s).json()
        self.assertEqual(types[1]["spec_fields"][1], {"key": "vram_gb", "label": "VRAM", "kind": "NUMBER", "unit": "GB",
                                                      "filterable": True})
        self.assertEqual(self.post("/api/product-types/", {"slug": "cases", "name": "Cases"}, self.s).status_code, 403)
        r = self.post("/api/product-types/", {"slug": "cases", "name": "Cases", "parent_slug": "components"}, self.m)
        self.assertEqual((r.status_code, r.json()["parent_slug"]), (201, "components"))
        self.assertEqual(self.post("/api/brands/", {"name": "Corsair"}, self.m).status_code, 201)
        self.assertEqual(self.post("/api/brands/", {"name": "corsair"}, self.m).status_code, 409)
        self.assertEqual(self.client.get("/api/brands/", **self.s).json(), ["Asus", "Corsair", "MSI"])

    def test_product_list_filters(self):
        r = self.client.get("/api/products/?type=graphics-cards&brand=Asus&spec.vram_gb=8&spec.ray_tracing=yes", **self.s)
        self.assertEqual([row["code"] for row in r.json()], ["GPU-4060"])
        self.assertEqual(r.json()[0]["product"]["brand"], "Asus")

    def test_product_specs_are_validated_over_http(self):
        r = self.post("/api/products/", {"name": "X", "type_slug": "graphics-cards", "category": "STANDARD",
                                         "specs": {"vram_gb": "lots"}}, self.m)
        self.assertEqual((r.status_code, r.json()["field"]), (400, "specs.vram_gb"))
        r = self.post("/api/products/", {"name": "X", "type_slug": "graphics-cards", "category": "STANDARD",
                                         "brand": "MSI", "warranty_months": 24, "specs": {"vram_gb": 16}}, self.m)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()["brand"], r.json()["specs"], r.json()["warranty_months"]), ("MSI", {"vram_gb": 16}, 24))
