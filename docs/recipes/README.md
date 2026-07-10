# Job-to-be-done recipes for oTask MCP

These recipes show how to accomplish common tasks with minimal tool calls.
Each recipe is a concrete sequence of MCP tool invocations — copy, adapt, execute.

## Available recipes

| # | Recipe | Tools | When to use |
|---|---|---|---|
| 1 | [Create a project with tasks and columns](recipes/create-project-with-tasks.md) | 1-2 | Setting up a new workflow — use bootstrap! |
| 2 | [Find overdue tasks and assign a performer](recipes/find-overdue-tasks.md) | 3 | Cleaning up stale work |
| 3 | [Build a CRM funnel with deals](recipes/build-crm-funnel.md) | ~5 | Sales pipeline setup |
| 4 | [Import tasks from a file](recipes/import-tasks.md) | 2 | Bulk task creation |
| 5 | [Mass-update task statuses](recipes/mass-update-statuses.md) | 2 | Sprint cleanup |
| 6 | [Find all tasks for a performer](recipes/tasks-by-performer.md) | 2 | Workload review |
| 7 | [Create a workspace from scratch](recipes/create-workspace.md) | ~5 | New team onboarding |
| C1 | [Call optimization guide](recipes/compound-tools-guide.md) | — | ★ When to use compound tools vs CRUD |

## Using recipes with agents

Recipes are also registered as MCP prompts — the agent can load them dynamically:

```
otask_list_prompts(name="recipe-create-project")
```

Or search all available recipes:

```
otask_list_prompts()
```
