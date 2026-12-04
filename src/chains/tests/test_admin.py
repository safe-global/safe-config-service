# SPDX-License-Identifier: FSL-1.1-MIT
from unittest.mock import patch

from django.contrib.admin import site
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse

import web3

from ..admin import ChainAdmin, ChainAdminForm, FeatureInline
from ..models import Chain, Feature, GasToken
from .factories import ChainFactory, FeatureFactory, GasTokenFactory


class ChainAdminGlobalFeaturesContextTests(TestCase):
    """Tests for ChainAdmin change_view and add_view global_features context."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.superuser = User.objects.create_superuser(
            "admin", "admin@example.com", "password"
        )

    def setUp(self) -> None:
        self.client = Client()
        self.client.force_login(self.superuser)

    def test_change_view_includes_global_features_in_context(self) -> None:
        """change_view passes global_features in extra_context with scope=GLOBAL."""
        chain = ChainFactory.create()
        global_feature = FeatureFactory.create(
            key="GLOBAL_FEATURE", scope=Feature.Scope.GLOBAL
        )
        url = reverse("admin:chains_chain_change", args=[chain.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"FEATURES ENABLED FOR THIS CHAIN BY SCOPE", response.content)
        self.assertIn(global_feature.key.encode(), response.content)

    def test_add_view_includes_global_features_in_context(self) -> None:
        """add_view passes global_features in extra_context with scope=GLOBAL."""
        FeatureFactory.create(key="GLOBAL_ADD", scope=Feature.Scope.GLOBAL)
        url = reverse("admin:chains_chain_add")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"FEATURES ENABLED FOR THIS CHAIN BY SCOPE", response.content)
        self.assertIn(b"GLOBAL_ADD", response.content)

    def test_global_features_queryset_filters_scope_and_orders_by_key(self) -> None:
        """global_features contains only GLOBAL scope and is ordered by key."""
        chain = ChainFactory.create()
        FeatureFactory.create(key="z_global", scope=Feature.Scope.GLOBAL)
        FeatureFactory.create(key="a_global", scope=Feature.Scope.GLOBAL)
        FeatureFactory.create(
            key="only_per_chain_list", scope=Feature.Scope.PER_CHAIN
        )
        url = reverse("admin:chains_chain_change", args=[chain.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        global_features = response.context["scope_features"]
        keys = [f.key for f in global_features]
        self.assertEqual(keys, ["a_global", "z_global"])
        self.assertNotIn(
            "only_per_chain_list",
            keys,
            msg="PER_CHAIN feature must not appear in the global features list",
        )

    def test_change_view_hides_global_section_when_no_global_features(self) -> None:
        """Change view does not render global section when global_features is empty."""
        chain = ChainFactory.create()
        FeatureFactory.create(key="per_chain_feature", scope=Feature.Scope.PER_CHAIN)
        url = reverse("admin:chains_chain_change", args=[chain.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"FEATURES ENABLED FOR THIS CHAIN BY SCOPE", response.content)

    def test_add_view_hides_global_section_when_no_global_features(self) -> None:
        """Add view does not render global section when global_features is empty."""
        url = reverse("admin:chains_chain_add")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"FEATURES ENABLED FOR THIS CHAIN BY SCOPE", response.content)

    def test_global_feature_description_rendered_when_present(self) -> None:
        """Feature description is rendered when set."""
        chain = ChainFactory.create()
        FeatureFactory.create(
            key="WITH_DESC",
            description="My feature description",
            scope=Feature.Scope.GLOBAL,
        )
        url = reverse("admin:chains_chain_change", args=[chain.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"WITH_DESC", response.content)
        self.assertIn(b"My feature description", response.content)

    def test_global_feature_no_description_when_empty(self) -> None:
        """Feature list item does not show description suffix when description is empty."""
        chain = ChainFactory.create()
        FeatureFactory.create(
            key="NO_DESC",
            description="",
            scope=Feature.Scope.GLOBAL,
        )
        url = reverse("admin:chains_chain_change", args=[chain.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"NO_DESC", response.content)
        # Template only outputs " - description" when f.description is truthy
        self.assertNotIn(
            b"NO_DESC - ",
            response.content,
            msg="Empty description should not render ' - ' after key",
        )

    def test_global_feature_link_has_correct_change_url(self) -> None:
        """Rendered HTML includes correct admin change URL for each global feature."""
        chain = ChainFactory.create()
        global_feature = FeatureFactory.create(
            key="LINKED_FEATURE",
            scope=Feature.Scope.GLOBAL,
        )
        expected_url = reverse(
            "admin:chains_feature_change", args=[global_feature.pk]
        )
        url = reverse("admin:chains_chain_change", args=[chain.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            expected_url.encode(),
            response.content,
            msg="Feature change URL should appear in rendered HTML",
        )
        self.assertIn(b"LINKED_FEATURE", response.content)

    def test_change_view_lists_exclude_chains_feature_only_when_chain_not_excluded(
        self,
    ) -> None:
        chain = ChainFactory.create()
        excluded_chain = ChainFactory.create()
        FeatureFactory.create(
            key="EXCLUDING", scope=Feature.Scope.EXCLUDE_CHAINS, chains=(excluded_chain,)
        )

        enabled = self.client.get(reverse("admin:chains_chain_change", args=[chain.pk]))
        excluded = self.client.get(
            reverse("admin:chains_chain_change", args=[excluded_chain.pk])
        )

        self.assertEqual([f.key for f in enabled.context["scope_features"]], ["EXCLUDING"])
        self.assertIn(b"All chains except", enabled.content)
        self.assertEqual(list(excluded.context["scope_features"]), [])

    def test_add_view_lists_exclude_chains_features(self) -> None:
        FeatureFactory.create(
            key="EXCLUDING", scope=Feature.Scope.EXCLUDE_CHAINS, chains=(ChainFactory.create(),)
        )

        response = self.client.get(reverse("admin:chains_chain_add"))

        self.assertEqual([f.key for f in response.context["scope_features"]], ["EXCLUDING"])

    def test_change_view_sets_global_features_queryset_scope_and_order(self) -> None:
        """change_view passes extra_context with global_features (GLOBAL scope, ordered by key)."""
        from django.contrib.admin import ModelAdmin
        from django.test import RequestFactory

        chain = ChainFactory.create()
        FeatureFactory.create(key="b", scope=Feature.Scope.GLOBAL)
        FeatureFactory.create(key="a", scope=Feature.Scope.GLOBAL)
        request = RequestFactory().get("/")
        request.user = User.objects.create_superuser(
            "u", "u@example.com", "pass"
        )
        model_admin = ChainAdmin(Chain, site)
        captured: list = []
        real_change_view = ModelAdmin.change_view

        def capturing_change_view(
            self, request, object_id, form_url="", extra_context=None
        ):  # noqa: N802
            captured.append(extra_context)
            return real_change_view(
                self, request, object_id, form_url, extra_context
            )

        with patch.object(ModelAdmin, "change_view", capturing_change_view):
            model_admin.change_view(
                request, str(chain.pk), extra_context={"existing": True}
            )
        self.assertEqual(len(captured), 1)
        passed = captured[0]
        self.assertIsNotNone(passed)
        self.assertIn("scope_features", passed)
        self.assertIn("existing", passed)
        keys = [f.key for f in passed["scope_features"]]
        self.assertEqual(keys, ["a", "b"])
        self.assertTrue(
            all(f.scope == Feature.Scope.GLOBAL for f in passed["scope_features"])
        )

    def test_add_view_sets_global_features_queryset_scope_and_order(self) -> None:
        """add_view passes extra_context with global_features (GLOBAL scope, ordered by key)."""
        from django.contrib.admin import ModelAdmin
        from django.test import RequestFactory

        FeatureFactory.create(key="m", scope=Feature.Scope.GLOBAL)
        FeatureFactory.create(key="k", scope=Feature.Scope.GLOBAL)
        request = RequestFactory().get("/")
        request.user = User.objects.create_superuser(
            "u2", "u2@example.com", "pass"
        )
        model_admin = ChainAdmin(Chain, site)
        captured: list = []
        real_add_view = ModelAdmin.add_view

        def capturing_add_view(
            self, request, form_url="", extra_context=None
        ):  # noqa: N802
            captured.append(extra_context)
            return real_add_view(self, request, form_url, extra_context)

        with patch.object(ModelAdmin, "add_view", capturing_add_view):
            model_admin.add_view(request, extra_context={"existing": True})
        self.assertEqual(len(captured), 1)
        passed = captured[0]
        self.assertIsNotNone(passed)
        self.assertIn("scope_features", passed)
        self.assertIn("existing", passed)
        keys = [f.key for f in passed["scope_features"]]
        self.assertEqual(keys, ["k", "m"])
        self.assertTrue(
            all(f.scope == Feature.Scope.GLOBAL for f in passed["scope_features"])
        )


class ChainAdminGasPaymentOptionsTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.superuser = User.objects.create_superuser(
            "gas_admin", "gas_admin@example.com", "password"
        )

    def setUp(self) -> None:
        self.client = Client()
        self.client.force_login(self.superuser)

    def test_change_view_renders_a_checkbox_per_option(self) -> None:
        chain = ChainFactory.create(
            relayer_gas_payment_options=[Chain.GasPaymentOption.SUBSCRIPTION.value]
        )
        url = reverse("admin:chains_chain_change", args=[chain.pk])

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        field = response.context["adminform"].form["relayer_gas_payment_options"]
        checkboxes = list(field)
        self.assertEqual(
            [checkbox.data["value"] for checkbox in checkboxes],
            [option.value for option in Chain.GasPaymentOption],
        )
        self.assertEqual(
            [
                checkbox.data["value"]
                for checkbox in checkboxes
                if checkbox.data["selected"]
            ],
            [Chain.GasPaymentOption.SUBSCRIPTION.value],
        )

    def test_field_accepts_no_option(self) -> None:
        field = ChainAdminForm.base_fields["relayer_gas_payment_options"]

        self.assertEqual(field.clean([]), [])

    def test_field_accepts_several_options(self) -> None:
        field = ChainAdminForm.base_fields["relayer_gas_payment_options"]
        options = [
            Chain.GasPaymentOption.FREE_DAILY_LIMIT.value,
            Chain.GasPaymentOption.SUBSCRIPTION.value,
        ]

        self.assertEqual(field.clean(options), options)

    def test_field_rejects_unknown_option(self) -> None:
        field = ChainAdminForm.base_fields["relayer_gas_payment_options"]

        with self.assertRaises(ValidationError):
            field.clean(["UNKNOWN"])


class TokenAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.superuser = User.objects.create_superuser(
            "token_admin", "token_admin@example.com", "password"
        )

    def setUp(self) -> None:
        self.client = Client()
        self.client.force_login(self.superuser)

    def test_create_token(self) -> None:
        address = web3.Account.create().address
        response = self.client.post(
            reverse("admin:chains_gastoken_add"),
            {"address": address, "symbol": "USDC", "priority": "100", "_save": "Save"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(GasToken.objects.filter(symbol="USDC").exists())

    def test_create_token_with_chains(self) -> None:
        chain = ChainFactory.create()
        address = web3.Account.create().address
        response = self.client.post(
            reverse("admin:chains_gastoken_add"),
            {
                "address": address,
                "symbol": "WETH",
                "priority": "100",
                "chains": [chain.pk],
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)
        token = GasToken.objects.get(symbol="WETH")
        self.assertIn(chain, token.chains.all())

    def test_update_token_symbol(self) -> None:
        token = GasTokenFactory.create(symbol="OLD")
        response = self.client.post(
            reverse("admin:chains_gastoken_change", args=[token.pk]),
            {
                "address": str(token.address),
                "symbol": "NEW",
                "priority": str(token.priority),
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)
        token.refresh_from_db()
        self.assertEqual(token.symbol, "NEW")

    def test_update_token_assigns_chains(self) -> None:
        chain = ChainFactory.create()
        token = GasTokenFactory.create()
        response = self.client.post(
            reverse("admin:chains_gastoken_change", args=[token.pk]),
            {
                "address": str(token.address),
                "symbol": token.symbol,
                "priority": str(token.priority),
                "chains": [chain.pk],
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(chain, token.chains.all())

    def test_delete_token(self) -> None:
        token = GasTokenFactory.create()
        response = self.client.post(
            reverse("admin:chains_gastoken_delete", args=[token.pk]),
            {"post": "yes"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(GasToken.objects.filter(pk=token.pk).exists())

    def test_shows_disabled_when_token_has_no_chains(self) -> None:
        GasTokenFactory.create()
        response = self.client.get(reverse("admin:chains_gastoken_changelist"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Disabled", response.content)

    def test_shows_chain_name_when_token_has_chains(self) -> None:
        chain = ChainFactory.create(name="Ethereum")
        GasTokenFactory.create(chains=(chain,))
        response = self.client.get(reverse("admin:chains_gastoken_changelist"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Ethereum", response.content)

    def test_filter_by_chain_returns_only_matching_tokens(self) -> None:
        chain_a = ChainFactory.create()
        chain_b = ChainFactory.create()
        token_on_a = GasTokenFactory.create(chains=(chain_a,))
        token_on_b = GasTokenFactory.create(chains=(chain_b,))

        response = self.client.get(
            reverse("admin:chains_gastoken_changelist") + f"?chain={chain_a.pk}"
        )

        self.assertEqual(response.status_code, 200)
        pks_in_qs = list(response.context["cl"].queryset.values_list("pk", flat=True))
        self.assertIn(token_on_a.pk, pks_in_qs)
        self.assertNotIn(token_on_b.pk, pks_in_qs)


class FeatureInlineQuerysetTests(TestCase):
    """FeatureInline.get_queryset() must exclude GLOBAL feature associations."""

    def setUp(self) -> None:
        self.request = RequestFactory().get("/")
        self.request.user = User.objects.create_superuser(
            "admin", "admin@example.com", "password"
        )
        self.inline = FeatureInline(Chain, site)

    def test_global_feature_association_excluded(self) -> None:
        chain = ChainFactory.create()
        global_feature = FeatureFactory.create(scope=Feature.Scope.GLOBAL)
        global_feature.chains.add(chain)

        qs = self.inline.get_queryset(self.request)

        self.assertFalse(
            qs.filter(feature=global_feature, chain=chain).exists(),
            "GLOBAL feature association must not appear in the inline queryset",
        )

    def test_per_chain_feature_association_included(self) -> None:
        chain = ChainFactory.create()
        per_chain_feature = FeatureFactory.create(scope=Feature.Scope.PER_CHAIN)
        per_chain_feature.chains.add(chain)

        qs = self.inline.get_queryset(self.request)

        self.assertTrue(
            qs.filter(feature=per_chain_feature, chain=chain).exists(),
            "PER_CHAIN feature association must appear in the inline queryset",
        )

    def test_mixed_features_only_per_chain_included(self) -> None:
        chain = ChainFactory.create()
        global_feature = FeatureFactory.create(scope=Feature.Scope.GLOBAL)
        per_chain_feature = FeatureFactory.create(scope=Feature.Scope.PER_CHAIN)
        global_feature.chains.add(chain)
        per_chain_feature.chains.add(chain)

        qs = self.inline.get_queryset(self.request).filter(chain=chain)

        feature_ids = set(qs.values_list("feature_id", flat=True))
        self.assertIn(per_chain_feature.pk, feature_ids)
        self.assertNotIn(global_feature.pk, feature_ids)
