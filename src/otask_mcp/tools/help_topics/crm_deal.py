"""Help topic: crm-deal"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Manage CRM deals through funnel stages.', 'tools': ['otask_crm_deal_create', 'otask_crm_deals_list', 'otask_crm_funnel_statuses_list', 'otask_crm_funnels_list'], 'example': "otask_crm_deal_create(ws_slug='<your-ws-slug>', name='New Deal')", 'tips': ['funnel_id and status_id are optional — otask_crm_deal_create auto-selects the first funnel and first status when omitted.', "When specifying funnel_id manually, status_id is auto-resolved to that funnel's first stage if omitted.", 'otask_crm_deals_list requires funnel_id — use otask_crm_funnels_list first to get funnel_id.', 'Use otask_crm_funnel_statuses_list to discover valid status_id values.'], 'next_tool': 'otask_crm_funnels_list', 'related_topics': ['crm-delete']}
