"""`build()` (Cognitive Complexity 16, SonarQube `python:S3776`) in this one-off,
not-cron-wired maintenance script had no test coverage. Extracted its pure,
network/file-free steps -- `group_members_and_titles`, `display_name`,
`build_rows` -- into standalone functions and tested those directly; `build()`
itself still does real network/file I/O and stays untested, same as before.
"""

from collections import Counter

from etl.scripts.build_jeugdzorgregios_csv import (
    ORG_ID_OVERRIDES,
    build_rows,
    display_name,
    group_members_and_titles,
)


class TestGroupMembersAndTitles:
    def test_groups_gemeenten_under_each_of_their_categories(self):
        records = [
            {"gm": "GM0001", "categories": ["Regio-A"], "title": "Regio A"},
            {"gm": "GM0002", "categories": ["Regio-A", "Regio-B"], "title": None},
        ]

        members, titles = group_members_and_titles(records)

        assert members["Regio-A"] == ["GM0001", "GM0002"]
        assert members["Regio-B"] == ["GM0002"]
        assert titles["Regio-A"]["Regio A"] == 1

    def test_titles_without_a_value_are_not_counted(self):
        records = [{"gm": "GM0001", "categories": ["Regio-A"], "title": None}]

        _members, titles = group_members_and_titles(records)

        assert titles["Regio-A"] == Counter()


class TestDisplayName:
    def test_returns_the_most_common_title_when_present(self):
        titles = {"Regio-A": Counter({"Regio A (mooi)": 3, "Ander label": 1})}

        assert display_name("Regio-A", titles) == "Regio A (mooi)"

    def test_falls_back_to_a_dash_stripped_slug_when_no_title_was_seen(self):
        titles: dict[str, Counter] = {"Regio-Zonder-Titel": Counter()}

        assert display_name("Regio-Zonder-Titel", titles) == "Regio Zonder Titel"


class TestBuildRows:
    def test_rows_are_sorted_by_display_name_then_gemeente_code(self):
        members = {"Regio-B": ["GM0002"], "Regio-A": ["GM0003", "GM0001"]}
        titles: dict[str, Counter] = {"Regio-B": Counter(), "Regio-A": Counter()}

        rows, _unresolved = build_rows(members, titles)

        assert rows == [
            ("Regio A", "", "GM0001"),
            ("Regio A", "", "GM0003"),
            ("Regio B", "", "GM0002"),
        ]

    def test_unresolved_lists_slugs_missing_from_org_id_overrides(self):
        members = {"Regio-Zonder-Org": ["GM0001"], "Regio-Food-Valley": ["GM0002"]}
        titles: dict[str, Counter] = {"Regio-Zonder-Org": Counter(), "Regio-Food-Valley": Counter()}
        assert "Regio-Food-Valley" in ORG_ID_OVERRIDES

        _rows, unresolved = build_rows(members, titles)

        assert unresolved == ["Regio-Zonder-Org"]

    def test_resolved_slugs_get_their_override_org_id_on_every_row(self):
        members = {"Regio-Food-Valley": ["GM0001", "GM0002"]}
        titles: dict[str, Counter] = {"Regio-Food-Valley": Counter()}

        rows, unresolved = build_rows(members, titles)

        assert unresolved == []
        assert all(row[1] == ORG_ID_OVERRIDES["Regio-Food-Valley"] for row in rows)
