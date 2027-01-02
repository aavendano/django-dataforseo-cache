"""Carga de keywords como peticiones vigiladas. Sin red."""

from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse

from dataforseo_cache import keywords, services
from dataforseo_cache.models import WatchedRequest

CSV = """keyword,country,language,target_url,group
Sex Shop Laval,CA,en,https://example.ca/pages/laval,city
sex shop laval,CA,en,https://example.ca/pages/laval,city
muñeca sexual,US,es,,glossary
best lube,,en,,plan
"""


class ImportTests(TestCase):
    def test_crea_una_por_keyword_sin_repetidas(self):
        text = CSV.replace("best lube,,en", "best lube,MX,en")
        result = keywords.import_keywords(text)
        self.assertEqual(len(result.created), 3)
        laval = WatchedRequest.objects.get(name="serp CA en: sex shop laval")
        self.assertEqual(laval.path, keywords.SERP_POST)
        self.assertEqual(laval.get_path, keywords.SERP_GET)
        self.assertEqual(laval.ttl_days, 14)
        self.assertEqual(laval.params[0]["location_code"], 2124)
        self.assertEqual(laval.params[0]["depth"], 100)
        self.assertFalse(laval.params[0]["resolve_poisoned_results"])
        self.assertIn("grupo: city", laval.notes)
        # 3 keywords x 10 páginas x 0,0006 = 0,018 por vuelta; cada 14 días, unos 0,04 al mes.
        self.assertEqual(result.cost_per_run_usd, Decimal("0.02"))
        self.assertEqual(result.cost_per_month_usd, Decimal("0.04"))

    def test_pais_desconocido_falla_sin_guardar(self):
        with self.assertRaises(keywords.ImportErrorList) as ctx:
            keywords.import_keywords(CSV)
        self.assertIn("fila 5", str(ctx.exception))
        self.assertFalse(WatchedRequest.objects.exists())

    def test_location_code_directo(self):
        text = "keyword,location_code,language\nlube,1001234,en\n"
        keywords.import_keywords(text)
        self.assertEqual(WatchedRequest.objects.get().params[0]["location_code"], 1001234)

    def test_segunda_carga_no_cambia_nada_y_desactiva_las_que_faltan(self):
        keywords.import_keywords("keyword,country,language\nlube,CA,en\ndildo,CA,en\n")
        result = keywords.import_keywords(
            "keyword,country,language\nlube,CA,en\n", deactivate_missing=True
        )
        self.assertEqual(result.unchanged, ["serp CA en: lube"])
        self.assertEqual(result.deactivated, ["serp CA en: dildo"])
        self.assertFalse(WatchedRequest.objects.get(name="serp CA en: dildo").active)
        self.assertEqual(result.active_total, 1)

    def test_cambiar_la_vigencia_actualiza(self):
        keywords.import_keywords("keyword,country,language\nlube,CA,en\n")
        result = keywords.import_keywords("keyword,country,language\nlube,CA,en\n", ttl_days=7)
        self.assertEqual(result.updated, ["serp CA en: lube"])
        self.assertEqual(WatchedRequest.objects.get().ttl_days, 7)

    def test_en_seco_no_guarda(self):
        result = keywords.import_keywords("keyword,country,language\nlube,CA,en\n", dry_run=True)
        self.assertEqual(result.created, ["serp CA en: lube"])
        self.assertEqual(result.active_total, 1)
        self.assertFalse(WatchedRequest.objects.exists())

    def test_la_sincronizacion_encola_la_keyword_importada(self):
        keywords.import_keywords("keyword,country,language\nlube,CA,en\n")
        calls = []

        def caller(credential, method, path, payload):
            calls.append((method, path))
            return {"status_code": 20000, "cost": 0.006, "tasks": [{"id": "t9", "status_code": 20100}]}

        summary = services.sync_all("u:p", caller=caller)
        self.assertEqual(summary, {"serp CA en: lube": "encolada"})
        self.assertEqual(calls, [("POST", keywords.SERP_POST)])


class CommandTests(TestCase):
    def test_comando_lee_el_archivo(self):
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("keyword,country,language\nlube,US,en\n")
        out = StringIO()
        call_command("import_keywords", f.name, "--ttl-days", "14", stdout=out)
        self.assertIn("Creadas 1", out.getvalue())
        self.assertEqual(WatchedRequest.objects.get().params[0]["location_code"], 2840)

    def test_comando_con_error(self):
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("keyword,language\nlube,en\n")
        with self.assertRaises(CommandError):
            call_command("import_keywords", f.name, stdout=StringIO())


class AdminImportTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_superuser("admin", "admin@example.com", "x")
        self.client.force_login(user)
        self.url = reverse("admin:dataforseo_cache_watchedrequest_import_keywords")

    def upload(self, **extra):
        data = {"prefix": "serp", "ttl_days": 14, "depth": 100, **extra}
        data["csv_file"] = SimpleUploadedFile("k.csv", b"keyword,country,language\nlube,CA,en\n")
        return self.client.post(self.url, data)

    def test_enlace_en_la_lista(self):
        response = self.client.get(reverse("admin:dataforseo_cache_watchedrequest_changelist"))
        self.assertContains(response, self.url)

    def test_revisar_no_guarda(self):
        response = self.upload(dry_run="on")
        self.assertContains(response, "Se crearían 1")
        self.assertFalse(WatchedRequest.objects.exists())

    def test_cargar_guarda_y_vuelve_a_la_lista(self):
        response = self.upload()
        self.assertEqual(response.status_code, 302)
        self.assertTrue(WatchedRequest.objects.filter(name="serp CA en: lube").exists())
