"""Help topic: payments"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'List, create, and analyze payments.', 'tools': ['otask_payments_list', 'otask_payment_create', 'otask_payment_categories_list', 'otask_payment_analytics'], 'example': "otask_payment_create(ws_slug='<your-ws-slug>', name='Office rent', amount=50000, type='expense', date='2026-05-20')", 'tips': ['Payment types: expense=200, income=100 (aliases or numeric type_id).', 'Required: name, date (YYYY-MM-DD), type.', 'Use date_from/date_to to scope list results.', 'otask_payment_categories_list returns category IDs for filtering.'], 'next_tool': 'otask_payments_list', 'related_topics': ['workspace-setup']}
