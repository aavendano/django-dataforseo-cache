"""Pruebas de la caché, el tope y la sincronización. Usan la base de pruebas, sin red."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from dataforseo_cache import api, client, services
from dataforseo_cache.models import CachedResponse, MonthlySpend, WatchedRequest

PATH = "/v3/dataforseo_labs/google/ranked_keywords/live"
PARAMS = [{"target": "example.com", "location_code": 2124, "language_code": "en"}]


def ok(cost=0.05, task_id="t1"):
    return {
        "status_code": 20000,
        "status_message": "Ok.",
        "cost": cost,
        "tasks": [{"id": task_id, "status_code": 20000, "result": [{"items": [{"keyword": "lube"}]}]}],
    }


class FakeCaller:
    def __init__(self, *payloads):
        self.payloads = list(payloads)
        self.calls = []

    def __call__(self, credential, method, path, payload):
        self.calls.append((method, path, payload))
        item = self.payloads.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FetchTests(TestCase):
    def test_segunda_consulta_sale_de_la_cache(self):
        caller = FakeCaller(ok())
        first, hit1 = services.fetch(PATH, PARAMS, "u:p", caller=caller)
        second, hit2 = services.fetch(PATH, PARAMS, "u:p", caller=caller)
        self.assertFalse(hit1)
        self.assertTrue(hit2)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(len(caller.calls), 1)
        spend = MonthlySpend.objects.get()
        self.assertEqual(spend.spent_usd, Decimal("0.05"))
        self.assertEqual((spend.calls, spend.cache_hits), (1, 1))

    def test_la_credencial_no_se_pide_si_hay_cache(self):
        services.fetch(PATH, PARAMS, "u:p", caller=FakeCaller(ok()))

        def boom():
            raise AssertionError("no debía descifrar la credencial")

        _, hit = services.fetch(PATH, PARAMS, boom, caller=FakeCaller())
        self.assertTrue(hit)

    def test_vencida_se_vuelve_a_pagar_y_queda_la_historia(self):
        now = timezone.now()
        services.fetch(PATH, PARAMS, "u:p", caller=FakeCaller(ok()), now=now)
        later = now + timedelta(days=8)
        _, hit = services.fetch(PATH, PARAMS, "u:p", caller=FakeCaller(ok()), now=later)
        self.assertFalse(hit)
        self.assertEqual(CachedResponse.objects.count(), 2)

    @override_settings(DATAFORSEO_MONTHLY_CAP_USD="0.05")
    def test_tope_del_mes(self):
        services.fetch(PATH, PARAMS, "u:p", caller=FakeCaller(ok(cost=0.05)))
        with self.assertRaises(services.BudgetExceeded):
            services.fetch(PATH, [{"target": "otro.com"}], "u:p", caller=FakeCaller(ok()))

    def test_error_con_costo_se_anota(self):
        caller = FakeCaller(client.DataForSEOError("mal", cost=Decimal("0.01")))
        with self.assertRaises(client.DataForSEOError):
            services.fetch(PATH, PARAMS, "u:p", caller=caller)
        self.assertEqual(MonthlySpend.objects.get().spent_usd, Decimal("0.01"))
        self.assertEqual(CachedResponse.objects.count(), 0)


class SyncTests(TestCase):
    def test_vigilada_live_se_renueva_solo_al_vencer(self):
        WatchedRequest.objects.create(name="ranked", path=PATH, params=PARAMS)
        now = timezone.now()
        caller = FakeCaller(ok(), ok())
        self.assertEqual(services.sync_all("u:p", now=now, caller=caller), {"ranked": "renovada"})
        self.assertEqual(services.sync_all("u:p", now=now, caller=caller), {"ranked": "vigente"})
        self.assertEqual(
            services.sync_all("u:p", now=now + timedelta(days=8), caller=caller), {"ranked": "renovada"}
        )
        self.assertEqual(len(caller.calls), 2)

    def test_cola_estandar_encola_y_recoge(self):
        WatchedRequest.objects.create(
            name="serp",
            path="/v3/serp/google/organic/task_post",
            params=[{"keyword": "lube", "location_code": 2124}],
            get_path="/v3/serp/google/organic/task_get/advanced/{id}",
        )
        queued = {"status_code": 20000, "cost": 0.0006, "tasks": [{"id": "abc", "status_code": 20100}]}
        caller = FakeCaller(
            queued,
            client.DataForSEOError("Tarea con error 40602: Task In Queue."),
            ok(cost=0),
        )
        self.assertEqual(services.sync_all("u:p", caller=caller), {"serp": "encolada"})
        self.assertEqual(services.sync_all("u:p", caller=caller), {"serp": "en_cola"})
        self.assertEqual(services.sync_all("u:p", caller=caller), {"serp": "recogida"})
        self.assertEqual(caller.calls[1], ("GET", "/v3/serp/google/organic/task_get/advanced/abc", None))
        entry = CachedResponse.objects.get()
        self.assertEqual(entry.cost_usd, Decimal("0.0006"))
        self.assertEqual(services.sync_all("u:p", caller=caller), {"serp": "vigente"})

    @override_settings(DATAFORSEO_MONTHLY_CAP_USD="0")
    def test_sincronizacion_se_detiene_en_el_tope(self):
        WatchedRequest.objects.create(name="a", path=PATH, params=PARAMS)
        WatchedRequest.objects.create(name="b", path=PATH, params=[{"target": "b.com"}])
        self.assertEqual(services.sync_all("u:p", caller=FakeCaller()), {"a": "tope"})

    def test_comando_en_seco_no_llama(self):
        WatchedRequest.objects.create(name="ranked", path=PATH, params=PARAMS)
        out = StringIO()
        call_command("sync_dataforseo", "--dry-run", stdout=out)
        self.assertIn("pendiente\tranked", out.getvalue())


class ApiTests(TestCase):
    def test_ruta_no_permitida(self):
        status, body = api.dataforseo_request(None, api.RequestIn(path="/v3/backlinks/summary/live"))
        self.assertEqual(status, 400)
        self.assertIn("not allowed", body["detail"])

    @override_settings(DATAFORSEO_LOGIN="", DATAFORSEO_PASSWORD="")
    def test_sin_credencial_responde_502_sin_llamar(self):
        status, body = api.dataforseo_request(None, api.RequestIn(path=PATH, tasks=PARAMS))
        self.assertEqual(status, 502)
        self.assertIn("credencial", body["detail"])

    def test_cache_y_gasto(self):
        services.fetch(PATH, PARAMS, "u:p", caller=FakeCaller(ok()))
        listing = api.list_dataforseo_cache(None, text="example.com")
        self.assertEqual(len(listing), 1)
        self.assertTrue(listing[0]["valid"])
        status, body = api.get_dataforseo_cache_entry(None, listing[0]["id"])
        self.assertEqual(status, 200)
        self.assertEqual(body["response"]["tasks"][0]["result"][0]["items"][0]["keyword"], "lube")
        budget = api.get_dataforseo_budget(None)
        self.assertEqual((budget["paid_calls"], budget["cache_hits"]), (1, 0))
        self.assertAlmostEqual(budget["spent_usd"], 0.05)


class AdminConfigTests(TestCase):
    def test_la_configuracion_del_admin_manda(self):
        from dataforseo_cache import conf
        from dataforseo_cache.models import DataForSEOConfig, TtlRule

        config = DataForSEOConfig(login="api@example.com", monthly_cap_usd=Decimal("3.50"))
        config.set_password("secreto")
        config.save()
        self.assertNotIn("secreto", DataForSEOConfig.objects.get().password_encrypted)
        self.assertEqual(conf.credential(), "api@example.com:secreto")
        self.assertEqual(conf.monthly_cap(), Decimal("3.50"))
        TtlRule.objects.create(path_prefix="/v3/serp", ttl_days=3)
        self.assertEqual(client.ttl_for("/v3/serp/google/organic/live/advanced", conf.ttls()), 3 * 24 * 3600)

    def test_formulario_no_muestra_ni_borra_la_contrasena(self):
        from dataforseo_cache.admin import DataForSEOConfigForm
        from dataforseo_cache.models import DataForSEOConfig

        form = DataForSEOConfigForm(
            data={"login": "a@b.com", "password": "uno", "monthly_cap_usd": "10", "sync_enabled": "on"}
        )
        self.assertTrue(form.is_valid(), form.errors)
        config = form.save()
        self.assertNotIn("uno", str(form.fields["password"].widget.render("password", "uno")))
        form = DataForSEOConfigForm(
            instance=config, data={"login": "a@b.com", "password": "", "monthly_cap_usd": "10", "sync_enabled": "on"}
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(DataForSEOConfig.objects.get().reveal_password(), "uno")

    def test_sincronizacion_apagada(self):
        from dataforseo_cache.models import DataForSEOConfig

        DataForSEOConfig.objects.create(sync_enabled=False)
        WatchedRequest.objects.create(name="ranked", path=PATH, params=PARAMS)
        self.assertEqual(services.sync_all("u:p", caller=FakeCaller()), {})


class RunSyncTests(TestCase):
    def test_resumen_queda_en_la_configuracion(self):
        from dataforseo_cache.models import DataForSEOConfig

        DataForSEOConfig.objects.create()
        WatchedRequest.objects.create(name="ranked", path=PATH, params=PARAMS)
        text = services.run_sync(caller=FakeCaller(ok()), credential="u:p")
        self.assertIn("renovada\tranked", text)
        config = DataForSEOConfig.objects.get()
        self.assertIsNotNone(config.last_sync_at)
        self.assertIn("Gasto", config.last_sync_summary)

    def test_sin_django_celery_beat_no_crea_tarea(self):
        from dataforseo_cache.schedule import ensure_periodic_task

        self.assertFalse(ensure_periodic_task())

    def test_accion_del_admin(self):
        from django.contrib.admin.sites import AdminSite
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.test import RequestFactory

        from dataforseo_cache.admin import DataForSEOConfigAdmin
        from dataforseo_cache.models import DataForSEOConfig

        DataForSEOConfig.objects.create()
        request = RequestFactory().post("/")
        request.session = {}
        request._messages = FallbackStorage(request)
        admin = DataForSEOConfigAdmin(DataForSEOConfig, AdminSite())
        admin.sync_now(request, DataForSEOConfig.objects.all())
        texts = [str(m) for m in request._messages]
        self.assertTrue(any("Sin peticiones vigiladas" in t for t in texts), texts)
