# Recipe: Create a workspace from scratch

**Goal:** Onboard a new team — create workspace, invite members, set up project.

**Tools:** 5 calls · **Workspace:** not required initially

## Step 1 — Create the workspace

```
otask_workspace_create(
    name="Engineering Team",
    slug="engineering"
)
→ save ws_slug from response
```

## Step 2 — Invite team members

```
otask_members_invite(
    ws_slug="engineering",
    emails=["alice@company.com", "bob@company.com"],
    role="member"
)
→ members receive invitation emails
```

## Step 3 — Verify members joined

```
otask_resolve(entity_type="member", query="Alice", ws_slug="engineering")
→ confirm member is active, note user_id for assignments
```

## Step 4 — Create initial project

See [Create a project with tasks](create-project-with-tasks.md) for the full sequence.

Quick start:
```
otask_project_create(
    ws_slug="engineering",
    name="Sprint 1",
    description="Initial sprint"
)
```

## Step 5 — Assign workspace admin (optional)

```
otask_member_role_set(
    ws_slug="engineering",
    member_id="<user-id>",
    role="admin"
)
```

## Pitfalls

- Workspace slug must be unique — `otask_resolve(entity_type="workspace")` to check
- Invitations are email-based — members must accept before they appear in the list
- New workspace has no projects or columns — create them before assigning tasks
