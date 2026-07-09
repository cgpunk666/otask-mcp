# oTask API Coverage Matrix

> Post-1.6.0 gap closure. Run `python scripts/generate_coverage_matrix.py` to refresh.

## Summary

- Catalog endpoints: **242**
- Mapped to MCP tools (heuristic + aliases): **225** (**93.0%**)
- UNMAPPED (Phase 2): **5**
- Intentionally unmapped: **12**

## Phase 2 gap list (UNMAPPED)

- `POST /api/v1/ws/{ws_slug}/crm/tasks/list` — Получить задачи (Список)
- `GET /api/v1/ws/{ws_slug}/crm/tasks/{task}` — Получить задачу
- `PATCH /api/v1/ws/{ws_slug}/crm/tasks/{task}` — Обновить задачу
- `POST /api/v1/ws/{ws_slug}/crm/tasks/{task}/duplicate` — Дублировать задачу
- `DELETE /api/v1/ws/{ws_slug}/crm/tasks/{task}` — Удалить задачу

## Intentionally unmapped

- `GET /api/v1/me` — user profile — covered by otask_user_get → GET /api/v1/users
- `DELETE /api/v1/remove-account` — account deletion — intentionally blocked
- `POST /api/v1/analytics/1` — onboarding analytics — not agent-facing
- `POST /api/v1/analytics/2` — onboarding analytics — not agent-facing
- `POST /api/v1/auth/login` — auth bootstrap — handled by OtaskClient.login(), not a tool
- `POST /api/v1/auth/register` — account signup — out of MCP scope
- `POST /api/v1/auth/reset` — password reset — out of MCP scope
- `POST /api/v1/auth/logout` — session teardown — no MCP use case
- `POST /api/v1/users/updatePassword` — password change — out of MCP scope
- `POST /api/v1/users/pictureUpdate` — avatar upload — out of MCP scope
- `POST /api/v1/users/start-partner` — partner program — out of MCP scope
- `POST /api/v1/users/subscribes/update` — notification prefs — use otask_user_update_settings

## Scanner notes

- UI duplicate list routes (`projects/all`, `projects/list`) map to `otask_projects_list` → `panel/projects`.
- Catalog `PUT` on task files may be implemented as `POST` in tools (`otask_task_files_list`, `otask_task_file_upload`).
- Path param aliases: `roleSlug`↔`role_slug`, `intervalId`↔`interval_id`, `members/{id}/invite`↔`cancel`.

## Full matrix

| Method | Path | Section | Title | MCP tool(s) |
|---|---|---|---|---|
| GET | `/api/v1/ws/{ws_slug}/panel/projects` | Проекты | Получить проекты | otask_projects_list |
| GET | `/api/v1/ws/{ws_slug}/projects/all` | Проекты | Получить список всех проектов #1 | otask_projects_list |
| GET | `/api/v1/ws/{ws_slug}/projects/list` | Проекты | Получить список всех проектов #2 | otask_projects_list |
| GET | `/api/v1/ws/{ws_slug}/projects/grouped-by-manager` | Проекты | Получить проекты сгруппированные по колонкам | otask_projects_grouped_by_manager |
| POST | `/api/v1/ws/{ws_slug}/projects/grouped-by-manager/load-more` | Проекты | Получить проекты для колонки | otask_projects_grouped_by_manager_load_more |
| POST | `/api/v1/ws/{ws_slug}/projects/create` | Проекты | Создать проект | otask_project_create |
| POST | `/api/v1/ws/{ws_slug}/projects/export` | Проекты | Экспорт проектов | otask_projects_export |
| POST | `/api/v1/ws/{ws_slug}/projects/example-import` | Проекты | Скачать пример файла для импорта проектов | otask_projects_import_example |
| POST | `/api/v1/ws/{ws_slug}/projects/import` | Проекты | Импорт проектов | otask_projects_import |
| PATCH | `/api/v1/ws/{ws_slug}/projects/{project_slug}` | Проекты | Обновить проект | otask_board_update, otask_project_update |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}` | Проекты | Обновить проект | otask_project_create, otask_projects_export, otask_projects_import, otask_projects_import_example |
| PUT | `/api/v1/ws/{ws_slug}/projects/{project_slug}/change-position` | Проекты | Изменить позицию проекта | otask_project_change_position |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/update-pinned` | Проекты | Закрепить/открепить проект | otask_project_update_pinned |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description` | Проекты | Изменить описание проекта | otask_project_update, otask_project_update_description |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/update-tags` | Проекты | Прикрепить/открепить метку проекта | otask_project_update_tags |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/move-kanban` | Проекты | Переместить проект в колонку | otask_project_move_kanban |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/destroy` | Проекты | Удалить проект | otask_project_delete, otask_workspace_cleanup |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/close` | Проекты | Завершить/восстановить проект | otask_project_close |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/summary` | Проекты | Получить проект | otask_project_get, otask_project_summary |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/files` | Проекты | Получить файлы проекта для сводки | otask_project_files_summary |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/statistics` | Проекты | Получить статистику по финансам проекта | otask_project_statistics |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards` | Проекты | Получить список досок проекта | otask_project_board_columns_list, otask_project_boards_compact_list, otask_project_boards_list, otask_project_update_pinned |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards` | Проекты | Создать доску для проекта | otask_board_create |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/change-position` | Проекты | Изменить позицию досок | otask_project_boards_change_position |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` | Проекты | Получить задачи для доски | otask_board_snapshot, otask_board_tasks, otask_project_board_tasks_list |
| PATCH | `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` | Проекты | Обновить название доски | otask_board_update |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` | Проекты | Удалить доску проекта | otask_board_delete |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media` | Проекты | Получить файлы проекта | otask_project_media |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/create-folder` | Проекты | Создать папку в файлах проекта | otask_project_media_create_folder |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/mediaDownloadGenerate` | Проекты | Скачать файлы/папки из проекта | otask_project_media_download_generate |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/destroy` | Проекты | Удалить папки/файлы проекта | otask_project_media_destroy |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}` | Проекты | Получить файла папки проекта | otask_project_media_item |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/download` | Проекты | Скачать файл проекта | otask_project_media_download |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/editname` | Проекты | Изменить имя файла/папки проекта | otask_project_media_rename |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/upload` | Проекты | Загрузить файл в папку | otask_project_media_upload |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes` | Проекты | Получить блокноты проекта | otask_project_notes |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/create` | Проекты | Создать блокнот для проекта | otask_project_note_create |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/update-list` | Проекты | Изменить порядок блокнотов | otask_project_notes_reorder |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update` | Проекты | Изменить блокнот | otask_project_note_update |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/destroy` | Проекты | Удалить блокнот | otask_project_note_delete |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update-pinned` | Проекты | Закрепить/открепить блокнот | otask_project_note_update_pinned |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/pdf/download` | Проекты | Экспорт блокнота в PDF | otask_project_note_pdf_download |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications` | Проекты | Получить приложения проекта | otask_project_applications |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications` | Проекты | Создать приложение для проекта | otask_project_application_create |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/change-position` | Проекты | Изменить порядок приложений проекта | otask_project_application_change_position |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}` | Проекты | Удалить приложение проекта | otask_project_application_delete |
| PUT | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}` | Проекты | Изменить приложение проекта | otask_project_application_update |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}/update-pinned` | Проекты | Закрепить/открепить приложение проекта | otask_project_application_update_pinned |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks` | Проекты | Получить список задач проекта | otask_project_tasks |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks/destroy` | Проекты | Удалить задачи проекта | otask_project_tasks_bulk_destroy |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/payments` | Проекты | Получить список платежей проекта | otask_project_payments |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/create` | Проекты | Создать платеж для проекта | otask_project_payment_create |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/destroy` | Проекты | Создать платеж для проекта | otask_project_payments_bulk_destroy |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/{payment_slug}/update` | Проекты | Изменить платеж проекта | otask_project_payment_update |
| GET | `/api/v1/ws/{ws_slug}/kanbans` | Задачи | Получить канбан задач | otask_kanban_list |
| GET | `/api/v1/ws/{ws_slug}/kanbans/tags` | Задачи | Получить метки | otask_kanban_tags, otask_tags_list |
| POST | `/api/v1/ws/{ws_slug}/kanbans/tasks` | Задачи | Получить еще задачи в колонку канбана | otask_kanban_tasks |
| GET | `/api/v1/ws/{ws_slug}/tasks` | Задачи | Получить список задач | otask_changes_since, otask_review_queue, otask_task_resolve, otask_tasks_compact_list, otask_tasks_digest, otask_tasks_for_member, otask_tasks_list |
| GET | `/api/v1/ws/{ws_slug}/tasks/calendar` | Задачи | Получить недельный календарь | otask_calendar_weekly, otask_task_calendar |
| POST | `/api/v1/ws/{ws_slug}/tasks/calendar/days` | Задачи | Получить еще задачи в колонку недельного календаря | otask_calendar_days_load_more, otask_task_calendar_load_more |
| GET | `/api/v1/ws/{ws_slug}/tasks/month-calendar` | Задачи | Получить календарь | otask_task_month_calendar |
| POST | `/api/v1/ws/{ws_slug}/tasks/month-calendar/days` | Задачи | Получить еще задачи для дня в календаре | otask_calendar_month_days, otask_task_month_calendar_load_more |
| POST | `/api/v1/ws/{ws_slug}/tasks/create` | Задачи | Создать задачу | otask_task_create, otask_task_create_subtask |
| POST | `/api/v1/ws/{ws_slug}/tasks/upload` | Задачи | Загрузка файла во временное хранилище | otask_task_upload_temp |
| POST | `/api/v1/ws/{ws_slug}/tasks/export` | Задачи | Экспорт задач | otask_tasks_export |
| POST | `/api/v1/ws/{ws_slug}/tasks/example-import` | Задачи | Скачать пример файла для импорта | otask_tasks_import_example |
| POST | `/api/v1/ws/{ws_slug}/tasks/import` | Задачи | Импорт задач | otask_tasks_import |
| POST | `/api/v1/ws/{ws_slug}/tasks/list/get` | Задачи | Получить список задач | otask_task_list_get |
| POST | `/api/v1/ws/{ws_slug}/tasks/list/get-more` | Задачи | Получить еще задачи в список | otask_task_list_get_more |
| POST | `/api/v1/ws/{ws_slug}/tasks/list/get-children` | Задачи | Получить подзадачи в списке задач | otask_task_list_get_children, otask_task_tree |
| POST | `/api/v1/ws/{ws_slug}/tasks/columns` | Задачи | Создать статус задачи | otask_task_column_create |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/columns/{taskColumn_id}` | Задачи | Удалить статус задачи | otask_task_column_delete |
| PUT | `/api/v1/ws/{ws_slug}/tasks/columns/{taskColumn_id}` | Задачи | Обновить статус задачи | otask_task_column_update |
| POST | `/api/v1/ws/{ws_slug}/tasks/custom-fields` | Задачи | Создать поле пользователя для задач | otask_custom_fields_create |
| POST | `/api/v1/ws/{ws_slug}/tasks/custom-fields/change-position` | Задачи | Изменить порядок полей пользователя в задачах | otask_custom_field_change_position |
| PUT | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}` | Задачи | Обновить поле пользователя в задачах | otask_custom_field_update |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}` | Задачи | Удалить поле пользователя в задачах | otask_custom_field_delete |
| POST | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options` | Задачи | Создать вариант значения для кастомного поля задачи | otask_custom_field_option_create |
| PATCH | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options/{option_id}` | Задачи | Обновить вариант значения для кастомного поля задачи | otask_custom_field_option_update |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options/{option_id}` | Задачи | Удалить вариант значения для кастомного поля задачи | otask_custom_field_option_delete |
| GET | `/api/v1/ws/{ws_slug}/tasks/{task_slug}` | Задачи | Получить задачу | otask_calendar_weekly, otask_custom_fields_list, otask_task_calendar, otask_task_columns, otask_task_get, otask_task_month_calendar, otask_task_search_within, otask_task_tags_list |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId}` | Задачи | Обновить значение поля пользователя | otask_task_custom_field_set_value |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId}` | Задачи | Прикрепить поле пользователя к задаче | otask_task_custom_field_attach |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId}` | Задачи | Открепить поле пользователя от задачи | otask_task_custom_field_detach |
| GET | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/search` | Задачи | Поиск родительской задачи | otask_task_parent_search |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/move-calendar` | Задачи | Переместить задачу в календаре | otask_task_move_calendar |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/update` | Задачи | Обновить задачу | otask_task_move, otask_task_patch, otask_task_tag_add, otask_task_tag_remove, otask_task_update |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-picture` | Задачи | Обновить обложку задачи | otask_task_update_picture |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/move` | Задачи | Переместить задачу | otask_task_move |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-recurring` | Задачи | Обновить повторение задачи | otask_task_update_recurring |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/disable-recurring` | Задачи | Выключить повторение задачи | otask_task_disable_recurring |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder` | Задачи | Установить напоминание о задаче | otask_task_set_reminder |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder` | Задачи | Выключить напоминание о задаче | otask_task_remove_reminder |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/start-timer` | Задачи | Запустить таймер задачи | otask_task_timer_start |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/stop-timer` | Задачи | Остановить таймер задачи | otask_task_timer_stop |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/duplicate` | Задачи | Дублировать задачу | otask_task_duplicate |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/parent` | Задачи | Установить родителя для задачи | otask_task_set_parent |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/destroy` | Задачи | Удалить задачу | otask_task_delete, otask_workspace_cleanup |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/in-archive` | Задачи | Переместить задачу в архив | otask_task_archive |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/check/change-status` | Задачи | Проверить может ли пользователь менять статус задачи | otask_task_check_change_status |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/get` | Задачи | Получить комментарии | otask_comments_list |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/store` | Задачи | Отправить комментарий | otask_comment_add |
| PATCH | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/update` | Задачи | Обновить комментарий | otask_task_comment_update |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/destroy` | Задачи | Удалить комментарий | otask_task_comment_delete |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get` | Задачи | Получить файлы задачи | otask_task_files_list |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload` | Задачи | Загрузить файл в задачу | otask_task_file_upload |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/{file_slug}` | Задачи | Удалить файл в задаче | otask_task_file_delete |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/get` | Задачи | Получить интервалы задачи | otask_task_intervals |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals` | Задачи | Добавить интервал в задачу | otask_task_interval_add |
| PATCH | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}/update-comment` | Задачи | Обновить комментарий интервала | otask_task_interval_update_comment |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}` | Задачи | Обновить интервал задачи | otask_task_interval_update |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}` | Задачи | Удалить интервал задачи | otask_task_interval_delete |
| GET | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/media/{mediaSlug}/download` | Задачи | Скачать файл задачи | otask_task_media_download |
| POST | `/api/v1/ws/{ws_slug}/tags/create` | Задачи | Создать метку | otask_tag, otask_tag_create |
| PUT | `/api/v1/ws/{ws_slug}/tags/{tag_id}/update` | Задачи | Обновить метку | otask_tag_update |
| DELETE | `/api/v1/ws/{ws_slug}/tags/{tag_id}/destroy` | Задачи | Удалить метку | otask_tag_delete |
| POST | `/api/v1/ws/{ws_slug}/tags/{tag_id}/change-position` | Задачи | Изменить позицию метки | otask_tag, otask_tag_change_position |
| GET | `/api/v1/ws/{ws_slug}/payments` | Финансы | Получить платежи | otask_payment, otask_payments_list, otask_payments_summary |
| GET | `/api/v1/ws/{ws_slug}/payments/members` | Финансы | Получить список участников команды для платежей | otask_payments_members |
| POST | `/api/v1/ws/{ws_slug}/payments/create` | Финансы | Создать платеж | otask_payment_create |
| GET | `/api/v1/ws/{ws_slug}/payments/analytics` | Финансы | Получить аналитику финансов | otask_payment, otask_payment_analytics |
| POST | `/api/v1/ws/{ws_slug}/payments/export` | Финансы | Экспорт платежей | otask_payments_export |
| POST | `/api/v1/ws/{ws_slug}/payments/example-import` | Задачи | Скачать пример файла для импорта | otask_payments_import_example |
| POST | `/api/v1/ws/{ws_slug}/payments/import` | Финансы | Импорт платежей | otask_payments_import |
| POST | `/api/v1/ws/{ws_slug}/payments/{payment_slug}/update` | Финансы | Обновление платежа | otask_payment_update |
| DELETE | `/api/v1/ws/{ws_slug}/payments/destroy` | Финансы | Удалить платежи | otask_payments_delete, otask_workspace_cleanup |
| GET | `/api/v1/ws/{ws_slug}/payments/categories` | Финансы | Получить категории | otask_payment, otask_payment_categories_list |
| POST | `/api/v1/ws/{ws_slug}/payments/categories` | Финансы | Создать категорию | otask_payment_category_create |
| GET | `/api/v1/ws/{ws_slug}/payments/categories/{category}` | Финансы | Получить категорию | otask_payment_category_get |
| PATCH | `/api/v1/ws/{ws_slug}/payments/categories/{category}` | Финансы | Обновить категорию | otask_payment_category_update |
| DELETE | `/api/v1/ws/{ws_slug}/payments/categories/{category}` | Финансы | Удалить категорию | otask_payment_category_delete |
| GET | `/api/v1/ws/{ws_slug}/clients` | Клиенты | Получить список клиентов | otask_clients_list |
| GET | `/api/v1/ws/{ws_slug}/clients/all` | Клиенты | Получить список всех клиентов | otask_clients_list |
| POST | `/api/v1/ws/{ws_slug}/clients/create` | Клиенты | Создать клиента | otask_client_create |
| POST | `/api/v1/ws/{ws_slug}/clients/export` | Клиенты | Экспорт клиентов | otask_clients_export |
| POST | `/api/v1/ws/{ws_slug}/clients/example-import` | Задачи | Скачать пример файла для импорта | otask_clients_import_example |
| POST | `/api/v1/ws/{ws_slug}/clients/import` | Клиенты | Импорт клиентов | otask_clients_import |
| POST | `/api/v1/ws/{ws_slug}/clients/{client_slug}/update` | Клиенты | Обновить клиента | otask_client_update |
| DELETE | `/api/v1/ws/{ws_slug}/clients/destroy` | Клиенты | Удалить клиентов | otask_clients_delete |
| GET | `/api/v1/ws/{ws_slug}/storages` | Хранилище | Получить хранилище | otask_storage, otask_storage_browse |
| POST | `/api/v1/ws/{ws_slug}/storages/media/create-folder` | Хранилище | Создать папку в хранилище | otask_storage_create_folder |
| POST | `/api/v1/ws/{ws_slug}/storages/media/upload` | Хранилище | Загрузка файла в системную папку "Без проекта" | otask_storage_upload |
| POST | `/api/v1/ws/{ws_slug}/storages/media/download-generate` | Хранилище | Скачать несколько файлов или папок | otask_storage_media_download_generate |
| DELETE | `/api/v1/ws/{ws_slug}/storages/media/destroy` | Хранилище | Удалить файлы/папки | otask_storage_delete, otask_workspace_cleanup |
| GET | `/api/v1/ws/{ws_slug}/storages/media/{mediaSlug}/download` | Хранилище | Скачать файл | otask_storage, otask_storage_download |
| POST | `/api/v1/ws/{ws_slug}/storages/media/{mediaSlug}/editname` | Хранилище | Изменить название файла/папки | otask_storage_rename |
| GET | `/api/v1/ws/{ws_slug}/storages/{media_slug}` | Хранилище | Получить содержимое папки | otask_storage, otask_storage_browse |
| POST | `/api/v1/ws/{ws_slug}/storages/{media_slug}/upload` | Проекты | Загрузить файл в папку | otask_storage_upload |
| GET | `/api/v1/teams` | Команда | Получить пространства пользователя | otask_teams_list |
| GET | `/api/v1/teams/requests` | Команда | Получить приглашения в команду | otask_team_requests_list |
| POST | `/api/v1/teams/requests/{requestId}/accept` | Команда | Принять приглашение в команду | otask_team_request_accept |
| POST | `/api/v1/teams/requests/{requestId}/cancel` | Команда | Отклонить приглашение в команду | otask_team_request_cancel |
| POST | `/api/v1/ws/create` | Команда | Создать пространство | otask_workspace_create |
| POST | `/api/v1/ws/change-position` | Команда | Изменить порядок пространств | otask_workspaces_change_position |
| POST | `/api/v1/ws/{ws_slug}` | Команда | Получить доски проектов и статусы задач | otask_workspace_overview |
| GET | `/api/v1/ws/{ws_slug}/statistics` | Команда | Получить статистику пространства | otask_workspace_statistics |
| GET | `/api/v1/ws/{ws_slug}/global-search` | Команда | Глобальный поиск | otask_global_search |
| DELETE | `/api/v1/ws/{ws_slug}/destroy` | Команда | Удалить пространство | otask_workspace_destroy |
| POST | `/api/v1/ws/{ws_slug}/update` | Команда | Обновить пространство | otask_workspace_update |
| GET | `/api/v1/ws/{ws_slug}/panel/summary` | Команда | Получить данные сводки | otask_workspace_panel_summary |
| GET | `/api/v1/ws/{ws_slug}/leave` | Команда | Покинуть пространство | otask_workspace_leave |
| GET | `/api/v1/ws/{ws_slug}/members` | Команда | Получить список участников пространства/приглашенных пользователей с пагинацией | otask_member, otask_member_resolve, otask_members_list |
| GET | `/api/v1/ws/{ws_slug}/members/list` | Команда | Получить список всех активных участников пространства | otask_members_list |
| POST | `/api/v1/ws/{ws_slug}/members/change-role` | Команда | Изменить роль участника | otask_member_change_role |
| POST | `/api/v1/ws/{ws_slug}/members/invite` | Команда | Пригласить пользователей в пространство | otask_member_invite |
| POST | `/api/v1/ws/{ws_slug}/members/export` | Команда | Экспорт участников команды | otask_members_export |
| PUT | `/api/v1/ws/{ws_slug}/members/{id}/update` | Команда | Обновить информацию участника команды | otask_member_update |
| DELETE | `/api/v1/ws/{ws_slug}/members/{id}/destroy` | Команда | Удалить пользователя из пространства | otask_member_destroy, otask_member_remove |
| DELETE | `/api/v1/ws/{ws_slug}/members/{id}/cancel` | Команда | Отклонить ожидающего пользователя | otask_member_cancel, otask_member_cancel_invite |
| POST | `/api/v1/ws/{ws_slug}/members/{id}/accept` | Команда | Принять ожидающего пользователя | otask_member_accept |
| DELETE | `/api/v1/ws/{ws_slug}/members/{id}/invite` | Команда | Отменить приглашение | otask_member_cancel_invite |
| GET | `/api/v1/ws/{ws_slug}/members/{id}/info` | Команда | Получить информацию об участнике команды | otask_member, otask_member_get, otask_member_info |
| GET | `/api/v1/ws/{ws_slug}/roles` | Команда | Получить список ролей пространства | otask_roles_list |
| POST | `/api/v1/ws/{ws_slug}/roles/create` | Команда | Создать роль | otask_role_create |
| PUT | `/api/v1/ws/{ws_slug}/roles/{roleSlug}/update` | Команда | Обновить роль | otask_role_update |
| DELETE | `/api/v1/ws/{ws_slug}/roles/{roleSlug}/destroy` | Команда | Удалить роль | otask_role_delete |
| GET | `/api/v1/me` | Пользователь | Получить информацию о пользователе | intentionally unmapped (user profile — covered by otask_user_get → GET /api/v1/users) |
| DELETE | `/api/v1/remove-account` | Пользователь | Удаление аккаунта пользователя | intentionally unmapped (account deletion — intentionally blocked) |
| POST | `/api/v1/analytics/1` | Пользователь | Первый шаг онбординга | intentionally unmapped (onboarding analytics — not agent-facing) |
| POST | `/api/v1/analytics/2` | Пользователь | Второй шаг онбординга | intentionally unmapped (onboarding analytics — not agent-facing) |
| POST | `/api/v1/auth/login` | Пользователь | Вход | intentionally unmapped (auth bootstrap — handled by OtaskClient.login(), not a tool) |
| POST | `/api/v1/auth/register` | Пользователь | Регистрация | intentionally unmapped (account signup — out of MCP scope) |
| POST | `/api/v1/auth/reset` | Пользователь | Сброс пароля | intentionally unmapped (password reset — out of MCP scope) |
| POST | `/api/v1/auth/logout` | Пользователь | Выход | intentionally unmapped (session teardown — no MCP use case) |
| GET | `/api/v1/users` | Пользователь | Получить информацию о пользователе #2 | otask_user_get |
| POST | `/api/v1/users/update-settings` | Пользователь | Изменить настройки пользователя | otask_user_update_settings |
| POST | `/api/v1/users/update` | Пользователь | Изменить данные пользователя | otask_user_update |
| POST | `/api/v1/users/updatePassword` | Пользователь | Изменить пароль | intentionally unmapped (password change — out of MCP scope) |
| POST | `/api/v1/users/pictureUpdate` | Пользователь | Изменить аватарку пользователя | intentionally unmapped (avatar upload — out of MCP scope) |
| POST | `/api/v1/users/start-partner` | Пользователь | Стать партнером | intentionally unmapped (partner program — out of MCP scope) |
| POST | `/api/v1/users/subscribes/update` | Пользователь | Изменить уведомления | intentionally unmapped (notification prefs — use otask_user_update_settings) |
| GET | `/api/v1/ws/{ws_slug}/crm/contacts/all` | CRM | Получить все контакты | otask_crm_contacts_list |
| POST | `/api/v1/ws/{ws_slug}/crm/contacts` | CRM | Получить контакты с пагинацией | otask_crm_contact, otask_crm_contacts_list |
| POST | `/api/v1/ws/{ws_slug}/crm/contacts/create` | CRM | Создать контакт | otask_crm_contact, otask_crm_contact_create |
| POST | `/api/v1/ws/{ws_slug}/crm/contacts/duplicate` | CRM | Дублировать контакты | otask_crm_contact_duplicate |
| DELETE | `/api/v1/ws/{ws_slug}/crm/contacts` | CRM | Удалить контакты | otask_crm_contact_delete |
| PATCH | `/api/v1/ws/{ws_slug}/crm/contacts/{contact}` | CRM | Обновить поле контакта | otask_crm_contact_update |
| GET | `/api/v1/ws/{ws_slug}/crm/contacts/{contact}` | CRM | Получить контакт | otask_crm_contact_get |
| GET | `/api/v1/ws/{ws_slug}/crm/companies/all` | CRM | Получить все компании | otask_crm_companies_list |
| POST | `/api/v1/ws/{ws_slug}/crm/companies` | CRM | Получить компании с пагинацией | otask_crm_companies_list, otask_crm_company |
| POST | `/api/v1/ws/{ws_slug}/crm/companies/create` | CRM | Создать компанию | otask_crm_company, otask_crm_company_create |
| POST | `/api/v1/ws/{ws_slug}/crm/companies/duplicate` | CRM | Дублировать компании | otask_crm_company_duplicate |
| DELETE | `/api/v1/ws/{ws_slug}/crm/companies` | CRM | Удалить компании | otask_crm_company_delete, otask_workspace_cleanup |
| PATCH | `/api/v1/ws/{ws_slug}/crm/companies/{company}` | CRM | Обновить поле компании | otask_crm_company_update |
| GET | `/api/v1/ws/{ws_slug}/crm/companies/{company}` | CRM | Получить компанию | _crm_helpers, otask_crm_company_custom_fields_list, otask_crm_company_get |
| GET | `/api/v1/ws/{ws_slug}/crm/funnels` | CRM | Получить воронки | _crm_helpers, otask_crm_funnel, otask_crm_funnels_list, otask_workspace_cleanup |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/statuses` | CRM | Получить этапы воронок | _crm_helpers, otask_crm_funnel_statuses_list |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels` | CRM | Создать воронку | otask_crm_funnel_create |
| GET | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}` | CRM | Получить воронку | otask_crm_funnel, otask_crm_funnel_get |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals` | CRM | Получить сделки воронки (Столбцы) | otask_crm_deal, otask_crm_deals_compact_list, otask_crm_deals_list |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list` | CRM | Получить сделки воронки (Список) | otask_crm_deal, otask_crm_deals_compact_list, otask_crm_deals_list |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/duplicate` | CRM | Дублировать воронку | otask_crm_funnel_duplicate |
| PATCH | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}` | CRM | Обновить воронку | otask_crm_funnel_update |
| DELETE | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}` | CRM | Удалить воронку | otask_crm_funnel_delete |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses` | CRM | Создать этап для воронки | otask_crm_funnel_status_create |
| PATCH | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}` | CRM | Обновить этап воронки | otask_crm_funnel_status_update |
| DELETE | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}` | CRM | Удалить этап воронки | otask_crm_funnel_status_delete |
| POST | `/api/v1/ws/{ws_slug}/crm/deals` | CRM | Создать сделку | otask_crm_deal, otask_crm_deal_create |
| DELETE | `/api/v1/ws/{ws_slug}/crm/deals` | CRM | Удалить сделки | otask_crm_deals_bulk_delete |
| GET | `/api/v1/ws/{ws_slug}/crm/deals/{deal}` | CRM | Получить сделку | otask_crm_deal_get |
| POST | `/api/v1/ws/{ws_slug}/crm/deals/{deal}/duplicate` | CRM | Дублировать сделку | otask_crm_deal, otask_crm_deal_duplicate |
| PATCH | `/api/v1/ws/{ws_slug}/crm/deals/{deal}` | CRM | Обновить сделку | otask_crm_deal_update |
| PATCH | `/api/v1/ws/{ws_slug}/crm/deals/{deal}/complete` | CRM | Завершить/Отменить завершение сделки | otask_crm_deal_complete |
| DELETE | `/api/v1/ws/{ws_slug}/crm/deals/{deal}` | CRM | Удалить сделку | otask_crm_deal_delete, otask_workspace_cleanup, workspace_tools |
| POST | `/api/v1/ws/{ws_slug}/crm/tasks` | CRM | Получить задачи (Столбцы) | otask_crm_tasks_columns |
| POST | `/api/v1/ws/{ws_slug}/crm/tasks/list` | CRM | Получить задачи (Список) | UNMAPPED (Phase 2) |
| DELETE | `/api/v1/ws/{ws_slug}/crm/tasks` | CRM | Удалить задачи | otask_crm_tasks_bulk_delete |
| GET | `/api/v1/ws/{ws_slug}/crm/tasks/{task}` | Задачи | Получить задачу | UNMAPPED (Phase 2) |
| PATCH | `/api/v1/ws/{ws_slug}/crm/tasks/{task}` | Задачи | Обновить задачу | UNMAPPED (Phase 2) |
| POST | `/api/v1/ws/{ws_slug}/crm/tasks/{task}/duplicate` | Задачи | Дублировать задачу | UNMAPPED (Phase 2) |
| DELETE | `/api/v1/ws/{ws_slug}/crm/tasks/{task}` | Задачи | Удалить задачу | UNMAPPED (Phase 2) |
| GET | `/api/v1/ws/{ws_slug}/articles` | База знаний | Получить документы | otask_article, otask_articles_list |
| POST | `/api/v1/ws/{ws_slug}/articles` | База знаний | Создать документ | otask_article_create |
| GET | `/api/v1/ws/{ws_slug}/articles/{article_slug}` | База знаний | Получить документ | otask_article, otask_article_get |
| GET | `/api/v1/ws/{ws_slug}/articles/{article_slug}/children` | База знаний | Получить дочерние документы | otask_article_children |
| POST | `/api/v1/ws/{ws_slug}/articles/{article_slug}/duplicate` | База знаний | Дублировать документ | otask_article_duplicate |
| POST | `/api/v1/ws/{ws_slug}/articles/{article_slug}/update` | База знаний | Обновить документ | otask_article_update |
| DELETE | `/api/v1/ws/{ws_slug}/articles/{article_slug}/delete` | База знаний | Удалить документ | otask_article_delete |
| POST | `/api/v1/ws/{ws_slug}/reports/members` | Отчеты | Получить отчет по участникам | otask_report_members |
| POST | `/api/v1/ws/{ws_slug}/reports/projects` | Отчеты | Получить отчет по проектам | otask_report_projects |
| POST | `/api/v1/ws/{ws_slug}/reports/tasks` | Отчеты | Получить отчет по задачам | otask_report_tasks |
| POST | `/api/v1/ws/{ws_slug}/reports/tasks/{task_slug}` | Отчеты | Получить подзадачи в отчетах | otask_report_subtasks |
