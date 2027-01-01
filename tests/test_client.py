"""Pruebas del cliente de DataForSEO. No necesitan Django ni red.

Corren con ``pytest``.
"""

import base64
import io
import json
import unittest
import urllib.error
from decimal import Decimal

from dataforseo_cache import client


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        if isinstance(self.payload, Exception):
            raise self.payload
        return FakeResponse(json.dumps(self.payload).encode())


OK_PAYLOAD = {
    "status_code": 20000,
    "status_message": "Ok.",
    "cost": 0.0133,
    "tasks": [{"id": "t1", "status_code": 20000, "result": [{"items": []}]}],
}


class KeyTests(unittest.TestCase):
    def test_misma_peticion_misma_huella_sin_importar_el_orden(self):
        a = client.request_key("/v3/serp/x", [{"keyword": "lube", "location_code": 2124}])
        b = client.request_key("v3/serp/x/", [{"location_code": 2124, "keyword": "lube"}])
        self.assertEqual(a, b)

    def test_parametros_distintos_huella_distinta(self):
        a = client.request_key("/v3/serp/x", [{"keyword": "lube"}])
        b = client.request_key("/v3/serp/x", [{"keyword": "lubricant"}])
        self.assertNotEqual(a, b)

    def test_ruta_fuera_de_v3_se_rechaza(self):
        with self.assertRaises(client.DataForSEOError):
            client.normalize_path("/v2/serp")
        with self.assertRaises(client.DataForSEOError):
            client.normalize_path("/v3/../secret")


class TtlTests(unittest.TestCase):
    def test_gana_el_prefijo_mas_largo(self):
        day = 24 * 3600
        self.assertEqual(client.ttl_for("/v3/dataforseo_labs/google/ranked_keywords/live"), 7 * day)
        self.assertEqual(client.ttl_for("/v3/dataforseo_labs/google/keyword_overview/live"), 30 * day)
        self.assertEqual(client.ttl_for("/v3/keywords_data/google_ads/search_volume/live"), 30 * day)
        self.assertEqual(client.ttl_for("/v3/serp/google/organic/live/advanced"), day)
        self.assertEqual(client.ttl_for("/v3/content_analysis/search/live"), client.DEFAULT_TTL)

    def test_rutas_permitidas(self):
        self.assertTrue(client.is_allowed("/v3/dataforseo_labs/google/ranked_keywords/live"))
        self.assertFalse(client.is_allowed("/v3/backlinks/summary/live"))
        self.assertFalse(client.is_allowed("/v3/on_page/task_post"))


class CallTests(unittest.TestCase):
    def test_envia_basic_y_tareas(self):
        opener = FakeOpener(OK_PAYLOAD)
        payload = client.call("user@x.com:secreto", "POST", "/v3/serp/x", [{"keyword": "a"}], opener)
        self.assertEqual(client.response_cost(payload), Decimal("0.0133"))
        request = opener.requests[0]
        self.assertEqual(request.full_url, "https://api.dataforseo.com/v3/serp/x")
        expected = "Basic " + base64.b64encode(b"user@x.com:secreto").decode()
        self.assertEqual(request.get_header("Authorization"), expected)
        self.assertEqual(json.loads(request.data), [{"keyword": "a"}])

    def test_tarea_con_error_lleva_el_costo(self):
        bad = dict(OK_PAYLOAD, tasks=[{"status_code": 40501, "status_message": "Invalid field"}])
        with self.assertRaises(client.DataForSEOError) as ctx:
            client.call("u:p", "POST", "/v3/serp/x", [], FakeOpener(bad))
        self.assertEqual(ctx.exception.cost, Decimal("0.0133"))

    def test_http_error_sin_secretos(self):
        error = urllib.error.HTTPError("https://api.dataforseo.com", 401, "Unauthorized", {}, None)
        with self.assertRaises(client.DataForSEOError) as ctx:
            client.call("u:secreto", "GET", "/v3/appendix/user_data", None, FakeOpener(error))
        self.assertNotIn("secreto", str(ctx.exception))

    def test_credencial_mal_formada(self):
        with self.assertRaises(client.DataForSEOError):
            client.parse_credential("solo-usuario")

    def test_metodo(self):
        self.assertEqual(client.method_for("/v3/serp/google/organic/task_get/advanced/abc"), "GET")
        self.assertEqual(client.method_for("/v3/appendix/user_data"), "GET")
        self.assertEqual(client.method_for("/v3/serp/google/organic/task_post"), "POST")


if __name__ == "__main__":
    unittest.main()
