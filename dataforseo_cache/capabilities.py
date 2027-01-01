"""Descripción de las operaciones de la API para catálogos de herramientas de agentes.

Cada entrada es un ``dict`` simple para que el proyecto anfitrión lo adapte a su
propio registro (por ejemplo, el ``agent_registry`` de PLT-CMS).
"""

CAPABILITIES = [
    {
        "operation_id": "dataforseo_request",
        "method": "POST",
        "path": "/request",
        "capability_type": "read",
        "summary": "Query DataForSEO through the cache",
        "when_to_use": (
            "Keyword volume, difficulty, ranked keywords, competitors, SERP positions or AI "
            "mentions. Returns the stored answer at no cost when the same query is still "
            "valid; otherwise pays once, stores it and respects the monthly cap."
        ),
        "response_schema": "CachedResponseOut",
        "next_tools": ("list_dataforseo_cache", "get_dataforseo_budget"),
        "prerequisites": ("DataForSEO credential saved in the Django admin (DataForSEO cache > Configuration)",),
    },
    {
        "operation_id": "list_dataforseo_cache",
        "method": "GET",
        "path": "/cache",
        "capability_type": "discover",
        "summary": "List stored DataForSEO answers",
        "when_to_use": "Look for data already paid for (by path, keyword or domain) before querying again. Free.",
        "response_schema": "list[CachedResponseSummaryOut]",
        "next_tools": ("get_dataforseo_cache_entry", "dataforseo_request"),
        "prerequisites": (),
    },
    {
        "operation_id": "get_dataforseo_cache_entry",
        "method": "GET",
        "path": "/cache/{entry_id}",
        "capability_type": "read",
        "summary": "Read one stored DataForSEO answer",
        "when_to_use": "Read a stored answer in full, including older snapshots kept as history. Free.",
        "response_schema": "CachedResponseOut",
        "next_tools": (),
        "prerequisites": (),
    },
    {
        "operation_id": "get_dataforseo_budget",
        "method": "GET",
        "path": "/budget",
        "capability_type": "read",
        "summary": "DataForSEO spend this month",
        "when_to_use": "Check spend against the monthly cap before a large batch of queries. Free.",
        "response_schema": "BudgetOut",
        "next_tools": ("dataforseo_request",),
        "prerequisites": (),
    },
]

TAG = "DataForSEO"
TAG_DESCRIPTION = (
    "Cached DataForSEO API: each query is paid once and read from the local database "
    "while it is still valid. Monthly spend cap."
)
