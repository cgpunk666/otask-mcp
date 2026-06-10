"""Help topic: crm-delete"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Delete CRM companies and contacts safely.', 'tools': ['otask_crm_company_delete', 'otask_crm_contact_delete', 'otask_crm_companies_list', 'otask_crm_contacts_list'], 'example': "otask_crm_company_delete(ws_slug='<your-ws-slug>', company_ids=[12345])", 'tips': ['Use numeric ``company_ids`` / ``contact_ids`` from list tools — many CRM rows have ``slug: null``.', '``company_slugs`` / ``contact_slugs`` accept UUID strings; numeric strings are treated as ids.', 'By default tools verify deletion; ``ok: false`` with ``error_code=delete_not_verified`` means the oTask API returned success but the record still appears (upstream bug) — delete in the oTask UI.', 'Set ``verify_deletion=False`` only when you intentionally skip the post-delete list check.'], 'next_tool': 'otask_crm_companies_list', 'related_topics': ['crm-deal']}
