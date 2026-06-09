"""Property-based tests for envelope extraction helpers using hypothesis.

Focuses on invariants: functions that accept dict/list/None must never crash
and must return their documented types for any valid-typed input.
"""

from __future__ import annotations

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from otask_mcp.tools._envelopes import (
    extract_board_identity_from_payload,
    extract_created_task_identity,
    extract_entity_slug,
    extract_kanban_placements_from_board_payload,
    extract_payment_object,
    extract_response_meta,
    extract_subtasks_from_task,
    extract_tags_from_list_payload,
    flatten_category_tree,
    payment_type_id,
    unwrap_list,
)

# ── Shared strategies ───────────────────────────────────────────────────


def _leaf_value() -> st.SearchStrategy:
    """Atomic leaf values found in API responses."""
    return st.one_of(
        st.text(min_size=0, max_size=20),
        st.integers(min_value=-9999, max_value=9999),
        st.none(),
        st.booleans(),
    )


def _simple_dict(max_size: int = 5) -> st.SearchStrategy:
    """Flat dict with string keys and leaf values."""
    return st.dictionaries(
        st.text("abcdefgh", min_size=1, max_size=12),
        _leaf_value(),
        max_size=max_size,
    )


def _nested_payload(max_depth: int = 3) -> st.SearchStrategy:
    """Generate nested dict/list structures like oTask API responses."""
    if max_depth <= 0:
        return _simple_dict(3)

    inner: st.SearchStrategy = st.deferred(lambda: _nested_payload(max_depth - 1))

    return st.one_of(
        _simple_dict(3),
        st.dictionaries(
            st.text("abcdefgh", min_size=1, max_size=12),
            st.one_of(
                _leaf_value(),
                st.lists(inner, max_size=3),
                inner,
            ),
            max_size=4,
        ),
    )


def _slug_text() -> st.SearchStrategy:
    """Text values that look like slugs (UUID-like or readable)."""
    return st.text("abcdefgh0123456789-", min_size=1, max_size=40)


# ── extract_entity_slug ─────────────────────────────────────────────────


class TestExtractEntitySlug:
    """Property-based tests for extract_entity_slug."""

    @given(st.none() | _nested_payload())
    @settings(suppress_health_check=[HealthCheck.too_slow], max_examples=200)
    def test_never_crashes(self, payload: object) -> None:
        """extract_entity_slug must never raise on None or dict input."""
        result = extract_entity_slug(payload)
        assert result is None or isinstance(result, str)

    def test_returns_none_for_empty_dict(self) -> None:
        """Empty dict has no slug — returns None."""
        assert extract_entity_slug({}) is None

    def test_returns_none_for_none(self) -> None:
        """None input returns None."""
        assert extract_entity_slug(None) is None

    @given(_slug_text())
    def test_finds_top_level_slug(self, slug: str) -> None:
        """Slug at payload.slug is found."""
        result = extract_entity_slug({"slug": slug})
        if slug.strip():
            assert result == slug.strip()
        else:
            assert result is None

    @given(_slug_text())
    def test_finds_nested_data_slug(self, slug: str) -> None:
        """Slug at payload.data.slug is found."""
        result = extract_entity_slug({"data": {"slug": slug}})
        if slug.strip():
            assert result == slug.strip()
        else:
            assert result is None

    @given(_slug_text())
    def test_finds_double_nested_data_slug(self, slug: str) -> None:
        """Slug at payload.data.data.slug is found."""
        result = extract_entity_slug({"data": {"data": {"slug": slug}}})
        if slug.strip():
            assert result == slug.strip()
        else:
            assert result is None

    @given(_slug_text())
    def test_finds_row_slug_path(self, slug: str) -> None:
        """Slug at payload.data.data.row.slug is found."""
        result = extract_entity_slug({"data": {"data": {"row": {"slug": slug}}}})
        if slug.strip():
            assert result == slug.strip()
        else:
            assert result is None


# ── extract_board_identity_from_payload ──────────────────────────────────


class TestExtractBoardIdentity:
    """Property-based tests for extract_board_identity_from_payload."""

    @given(st.none() | _nested_payload())
    @settings(suppress_health_check=[HealthCheck.too_slow], max_examples=200)
    def test_never_crashes(self, payload: object) -> None:
        """Must never raise on None or dict input."""
        result = extract_board_identity_from_payload(payload)
        assert result is None or isinstance(result, dict)

    def test_returns_none_for_none(self) -> None:
        assert extract_board_identity_from_payload(None) is None

    def test_returns_none_for_empty_dict(self) -> None:
        assert extract_board_identity_from_payload({}) is None

    def test_returns_none_for_list(self) -> None:
        assert extract_board_identity_from_payload([1, 2, 3]) is None


# ── extract_created_task_identity ────────────────────────────────────────


class TestExtractCreatedTaskIdentity:
    """Property-based tests for extract_created_task_identity."""

    @given(st.none() | _nested_payload())
    @settings(
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
        max_examples=100,
        deadline=None,
    )
    def test_never_crashes_and_returns_tuple(self, payload: object) -> None:
        """Must return (slug, id) tuple, never raise."""
        result = extract_created_task_identity(payload)
        assert isinstance(result, tuple)
        assert len(result) == 2
        slug, task_id = result
        assert slug is None or isinstance(slug, str)
        assert task_id is None or isinstance(task_id, (int, str))

    @given(_slug_text(), st.integers(min_value=0, max_value=9999))
    def test_finds_slug_and_id_in_data_task(self, slug: str, task_id: int) -> None:
        """Should extract slug and id from data.task envelope."""
        payload = {"data": {"task": {"slug": slug, "id": task_id}}}
        result_slug, result_id = extract_created_task_identity(payload)
        if slug.strip():
            assert result_slug == slug.strip()
        assert result_id == task_id


# ── unwrap_list ──────────────────────────────────────────────────────────


class TestUnwrapList:
    """Property-based tests for unwrap_list — the core envelope helper."""

    @given(st.one_of(st.none(), st.lists(_simple_dict(3), max_size=10), _nested_payload()))
    @settings(suppress_health_check=[HealthCheck.too_slow], max_examples=200)
    def test_always_returns_list(self, payload: object) -> None:
        """unwrap_list must always return a list for any input."""
        result = unwrap_list(payload)
        assert isinstance(result, list)
        for item in result:
            assert isinstance(item, dict)

    @given(
        st.lists(
            st.dictionaries(
                st.text("ab", min_size=1, max_size=8),
                _leaf_value(),
                max_size=5,
            ),
            max_size=10,
        ),
        st.lists(st.text("ab", min_size=1, max_size=8), min_size=1, max_size=5),
    )
    def test_always_returns_list_with_custom_keys(
        self, items: list[dict[str, object]], keys: list[str]
    ) -> None:
        """unwrap_list must always return a list, regardless of keys given."""
        payload: dict[str, object] = {}
        if keys and items:
            payload[keys[0]] = items
        result = unwrap_list(payload, keys=tuple(keys))
        assert isinstance(result, list)

    def test_returns_empty_for_none(self) -> None:
        assert unwrap_list(None) == []

    def test_returns_empty_for_empty_dict(self) -> None:
        assert unwrap_list({}) == []

    def test_returns_empty_for_empty_list(self) -> None:
        assert unwrap_list([]) == []


# ── payment_type_id ─────────────────────────────────────────────────────


class TestPaymentTypeId:
    """Property-based tests for payment_type_id normalization."""

    @given(_leaf_value())
    def test_never_crashes_on_any_scalar(self, raw: object) -> None:
        """payment_type_id must never raise on any scalar input."""
        result = payment_type_id(raw)
        assert result is None or isinstance(result, int)
        if isinstance(result, int):
            assert result in (100, 200)

    @given(st.dictionaries(st.text(), _leaf_value(), max_size=3))
    def test_never_crashes_on_dict(self, raw: dict[str, object]) -> None:
        """payment_type_id must handle dict inputs (e.g. nested type objects)."""
        result = payment_type_id(raw)
        assert result is None or isinstance(result, int)

    @given(st.lists(_leaf_value(), max_size=5))
    def test_never_crashes_on_list(self, raw: list[object]) -> None:
        """payment_type_id must handle list inputs gracefully."""
        result = payment_type_id(raw)
        assert result is None or isinstance(result, int)


# ── extract_response_meta ────────────────────────────────────────────────


class TestExtractResponseMeta:
    """Property-based tests for extract_response_meta."""

    @given(st.none() | _nested_payload())
    @settings(suppress_health_check=[HealthCheck.too_slow], max_examples=200)
    def test_always_returns_dict(self, data: object) -> None:
        """extract_response_meta must always return a dict."""
        result = extract_response_meta(data)
        assert isinstance(result, dict)


# ── extract_subtasks_from_task ───────────────────────────────────────────


class TestExtractSubtasksFromTask:
    """Property-based tests for extract_subtasks_from_task."""

    @given(_simple_dict(5))
    def test_always_returns_list_for_any_dict(self, task_obj: dict[str, object]) -> None:
        """Must always return a list of dict items."""
        result = extract_subtasks_from_task(task_obj)
        assert isinstance(result, list)
        for item in result:
            assert isinstance(item, dict)


# ── extract_tags_from_list_payload ───────────────────────────────────────


class TestExtractTagsFromListPayload:
    """Property-based tests for extract_tags_from_list_payload."""

    @given(st.none() | _nested_payload())
    @settings(suppress_health_check=[HealthCheck.too_slow], max_examples=200)
    def test_always_returns_list(self, payload: object) -> None:
        """Must always return a list."""
        result = extract_tags_from_list_payload(payload)
        assert isinstance(result, list)


# ── extract_payment_object ──────────────────────────────────────────────


class TestExtractPaymentObject:
    """Property-based tests for extract_payment_object."""

    @given(st.none() | _nested_payload())
    @settings(suppress_health_check=[HealthCheck.too_slow], max_examples=200)
    def test_always_returns_dict(self, payload: object) -> None:
        """Must always return a dict, never crash."""
        result = extract_payment_object(payload)
        assert isinstance(result, dict)


# ── flatten_category_tree ───────────────────────────────────────────────


class TestFlattenCategoryTree:
    """Property-based tests for flatten_category_tree."""

    @given(st.lists(st.one_of(_simple_dict(4), st.none()), max_size=10))
    def test_always_returns_dict(self, categories: list[object]) -> None:
        """Must always return a dict."""
        result = flatten_category_tree(categories)
        assert isinstance(result, dict)


# ── extract_kanban_placements_from_board_payload ────────────────────────


class TestExtractKanbanPlacements:
    """Property-based tests for extract_kanban_placements_from_board_payload."""

    @given(st.none() | _nested_payload(2))
    @settings(
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
        max_examples=100,
        deadline=None,
    )
    def test_always_returns_two_tuple(self, payload: object) -> None:
        """Must return (index dict, columns list) tuple."""
        result = extract_kanban_placements_from_board_payload(payload)
        assert isinstance(result, tuple)
        assert len(result) == 2
        index, columns = result
        assert isinstance(index, dict)
        assert isinstance(columns, list)
