# Recipe: Build a CRM funnel with deals

**Goal:** Create a CRM pipeline with stages, then add deals to each stage.

**Tools:** ~5 calls · **Workspace:** required

## Step 1 — Ensure CRM board exists

The CRM board is auto-provisioned when you use CRM tools.
Check it exists:

```
otask_crm_stages_list(ws_slug="<workspace-slug>")
→ default stages: Lead, Contacted, Proposal, Negotiation, Won, Lost
```

## Step 2 — Create client contacts

```
otask_clients_create(
    ws_slug="<workspace-slug>",
    name="Acme Corp",
    email="contact@acme.com"
)
→ save client_id
```

## Step 3 — Seed deals in each stage

```
otask_crm_deals_bulk_create(
    ws_slug="<workspace-slug>",
    deals=[
        {"name": "Acme — Initial", "stage": "Lead", "client_id": "<id>", "amount": 5000},
        {"name": "Globex — Proposal", "stage": "Proposal", "client_id": "<id>", "amount": 15000},
        {"name": "Initech — Negotiation", "stage": "Negotiation", "client_id": "<id>", "amount": 25000},
    ]
)
```

If `otask_crm_deals_bulk_create` is unavailable, use `otask_crm_task_create` per deal:

```
otask_crm_task_create(
    ws_slug="<workspace-slug>",
    name="Acme — Initial",
    stage="Lead",
    client_id="<id>",
    budget=5000
)
```

## Step 4 — Verify the funnel

```
otask_crm_tasks_list(ws_slug="<workspace-slug>")
→ review deals across stages
```

## Pitfalls

- Stage names must match existing CRM stages (case-sensitive)
- `client_id` must exist before creating deals — create clients first
- CRM deals use `budget` (not `amount`) for financial value
