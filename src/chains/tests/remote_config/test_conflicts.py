# SPDX-License-Identifier: FSL-1.1-MIT
"""Cross-source conflict handling for Feature-level fields (description/scope)."""
import responses
from django.test import TestCase, override_settings

from chains.admin_views import (
    _cross_source_conflicts,
    build_source_results,
    units_for_change,
)
from chains.models import Feature
from chains.remote_config.declaration import parse_declaration
from chains.remote_config.diff import Change, ChangeType, FieldDelta, FieldName

from ..factories import FeatureFactory, ServiceFactory

BASE = "https://raw.example.test"
WEB_URL = f"{BASE}/r/main/web.json"
CGW_URL = f"{BASE}/r/main/cgw.json"
TWO_SOURCES = [
    {
        "label": "Web",
        "service_key": "WALLET_WEB",
        "repo": "r",
        "path": "web.json",
        "default_ref": "main",
    },
    {
        "label": "CGW",
        "service_key": "CGW",
        "repo": "r",
        "path": "cgw.json",
        "default_ref": "main",
    },
]


def _decl(
    service: str, description: str, scope: str = "PER_CHAIN", enabled: bool = True
) -> object:
    return parse_declaration(
        {
            "service": service,
            "features": [
                {
                    "key": "SHARED",
                    "description": description,
                    "scope": scope,
                    "enabled": enabled,
                }
            ],
        }
    )


class CrossSourceConflictTestCase(TestCase):
    def test_detects_differing_description(self) -> None:
        conflicts = _cross_source_conflicts(
            {"WALLET_WEB": _decl("WALLET_WEB", "A"), "CGW": _decl("CGW", "B")}
        )
        assert conflicts == {"SHARED": frozenset({"description"})}

    def test_detects_differing_scope(self) -> None:
        conflicts = _cross_source_conflicts(
            {
                "WALLET_WEB": _decl("WALLET_WEB", "A", "PER_CHAIN"),
                "CGW": _decl("CGW", "A", "GLOBAL"),
            }
        )
        assert conflicts == {"SHARED": frozenset({"scope"})}

    def test_ignores_a_disabled_declaration(self) -> None:
        conflicts = _cross_source_conflicts(
            {
                "WALLET_WEB": _decl("WALLET_WEB", "A"),
                "CGW": _decl("CGW", "B", enabled=False),
            }
        )
        assert conflicts == {}

    def test_no_conflict_when_fields_match(self) -> None:
        conflicts = _cross_source_conflicts(
            {"WALLET_WEB": _decl("WALLET_WEB", "A"), "CGW": _decl("CGW", "A")}
        )
        assert conflicts == {}


class ConflictAwareUnitsTestCase(TestCase):
    def _update(self) -> Change:
        return Change(
            type=ChangeType.UPDATE,
            service_key="WALLET_WEB",
            key="SHARED",
            feature_id=1,
            deltas=(FieldDelta(FieldName.DESCRIPTION, "old", "new", True),),
        )

    def test_conflicting_update_is_unchecked_and_warned(self) -> None:
        units = units_for_change(self._update(), frozenset({"description"}))
        assert len(units) == 1
        assert units[0].default_checked is False
        assert units[0].warnings
        assert "different description" in units[0].warnings[0]

    def test_nonconflicting_update_is_prechecked(self) -> None:
        units = units_for_change(self._update(), frozenset())
        assert units[0].default_checked is True
        assert units[0].warnings == ()

    def _add(self) -> Change:
        return Change(
            type=ChangeType.ADD,
            service_key="WALLET_WEB",
            key="SHARED",
            declared_description="web text",
            declared_scope="GLOBAL",
        )

    def test_conflicting_add_is_unchecked_and_warned(self) -> None:
        units = units_for_change(self._add(), frozenset({"scope"}))
        assert len(units) == 1
        assert units[0].default_checked is False
        assert "different scope" in units[0].warnings[0]

    def test_nonconflicting_add_is_prechecked(self) -> None:
        units = units_for_change(self._add(), frozenset())
        assert units[0].default_checked is True
        assert units[0].warnings == ()


class ScopeUnitsTestCase(TestCase):
    def _update(self, current: str, declared: str) -> Change:
        return Change(
            type=ChangeType.UPDATE,
            service_key="WALLET_WEB",
            key="X",
            feature_id=1,
            deltas=(
                FieldDelta(FieldName.DESCRIPTION, "old", "new", True),
                FieldDelta(FieldName.SCOPE, current, declared, True),
            ),
        )

    def test_scope_change_to_per_chain_is_unchecked_and_warns_it_turns_the_flag_off(
        self,
    ) -> None:
        description, scope = units_for_change(self._update("GLOBAL", "PER_CHAIN"))

        assert description.default_checked is True
        assert "scope" not in description.detail
        assert scope.default_checked is False
        assert "turns the flag off" in scope.warnings[0]

    def test_scope_change_to_global_is_unchecked_and_warns_it_turns_the_flag_on(
        self,
    ) -> None:
        _, scope = units_for_change(self._update("PER_CHAIN", "GLOBAL"))

        assert scope.default_checked is False
        assert "turns the flag on for every chain" in scope.warnings[0]


    def test_scope_change_to_exclude_chains_applies_the_chain_list_in_the_same_unit(
        self,
    ) -> None:
        chains = FieldDelta(FieldName.CHAINS, ("1", "10"), ("4217",), False)
        change = Change(
            type=ChangeType.UPDATE,
            service_key="WALLET_WEB",
            key="X",
            feature_id=1,
            deltas=(FieldDelta(FieldName.SCOPE, "PER_CHAIN", "EXCLUDE_CHAINS", True), chains),
        )

        (scope,) = units_for_change(change)

        assert scope.default_checked is False
        assert "'EXCLUDE_CHAINS'" in scope.detail
        assert "('4217',)" in scope.detail
        assert "turns the flag on for every chain that is not in its chain list" in (
            scope.warnings[0]
        )

@override_settings(REMOTE_CONFIG_RAW_BASE_URL=BASE, REMOTE_CONFIG_SOURCES=TWO_SOURCES)
class BuildSourceResultsConflictTestCase(TestCase):
    @responses.activate
    def test_shared_key_with_differing_descriptions_warns_and_unchecks(self) -> None:
        web = ServiceFactory(key="WALLET_WEB")
        cgw = ServiceFactory(key="CGW")
        FeatureFactory(
            key="SHARED",
            description="db value",
            scope=Feature.Scope.PER_CHAIN,
            services=[web, cgw],
        )
        responses.add(
            responses.GET,
            WEB_URL,
            body='{"service":"WALLET_WEB","features":'
            '[{"key":"SHARED","description":"web text","scope":"PER_CHAIN","enabled":true}]}',
        )
        responses.add(
            responses.GET,
            CGW_URL,
            body='{"service":"CGW","features":'
            '[{"key":"SHARED","description":"cgw text","scope":"PER_CHAIN","enabled":true}]}',
        )

        results = build_source_results({"WALLET_WEB": "main", "CGW": "main"})

        web_result = next(r for r in results if r.source.service_key == "WALLET_WEB")
        assert any("different description" in w for w in web_result.warnings)
        # The conflicting description update must not be pre-checked.
        assert web_result.units
        assert all(not unit.default_checked for unit in web_result.units)

    @responses.activate
    def test_warns_that_the_conflict_check_is_incomplete_when_a_source_fails(self) -> None:
        responses.add(
            responses.GET,
            WEB_URL,
            body='{"service":"WALLET_WEB","features":'
            '[{"key":"SHARED","description":"web text","scope":"PER_CHAIN","enabled":true}]}',
        )
        responses.add(responses.GET, CGW_URL, status=500)

        results = build_source_results({"WALLET_WEB": "main", "CGW": "main"})

        web_result = next(r for r in results if r.source.service_key == "WALLET_WEB")
        assert "Conflict check is incomplete: CGW could not be fetched." in web_result.warnings
