# django-dataforseo-cache

Installable Django app that caches the DataForSEO API in the project's database:
each query is paid once and read locally while it is still valid, a daily command
refreshes only what expired, and a monthly cap stops spending.

Full docs (Spanish): [`dataforseo_cache/docs/index.md`](dataforseo_cache/docs/index.md).

```bash
pip install "django-dataforseo-cache[api] @ git+https://github.com/aavendano/django-dataforseo-cache.git@main"
```

```python
INSTALLED_APPS += ["dataforseo_cache"]
```

Tests: `pip install -e ".[test]" && pytest`.
