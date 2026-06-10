"""Help topic: performance"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Reduce token usage with compact tools and schema summaries.', 'tools': ['otask_tasks_compact_list', 'otask_tasks_list', 'otask_schema_summary', 'otask_tool_schema', 'otask_crm_deals_compact_list'], 'example': "otask_tasks_compact_list(ws_slug='<your-ws-slug>', project=<project_id>, max_pages=3)", 'tips': ['Use compact list tools when you only need basic task info — saves ~89% tokens.', 'Prefer otask_tasks_compact_list over otask_tasks_list for routine triage.', 'Use otask_schema_summary before otask_tool_schema when exploring write tools (~81% smaller).', 'otask_call(compact=True) strips envelope noise but does not shrink raw list payloads.'], 'next_tool': 'otask_tasks_compact_list', 'related_topics': ['tasks-overview', 'getting_started']}
