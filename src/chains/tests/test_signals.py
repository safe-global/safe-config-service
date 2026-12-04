# SPDX-License-Identifier: FSL-1.1-MIT
import json
from unittest.mock import patch

import responses
from django.core.signals import request_finished
from django.test import TestCase, override_settings
from faker import Faker

from ..models import Feature, Service, Wallet
from ..signals import _clear_feature_old_scope, _feature_scope_storage, _set_feature_old_scope
from .factories import ChainFactory, FeatureFactory, GasPriceFactory, ServiceFactory, WalletFactory

fake = Faker()
Faker.seed(0)


class ChainNetworkHookTestCaseSetupCheck(TestCase):
    @responses.activate
    @override_settings(CGW_URL=None, CGW_AUTH_TOKEN="example-token")
    def test_no_cgw_call_with_no_url(self) -> None:
        ChainFactory.create()

        assert len(responses.calls) == 0

    @responses.activate
    @override_settings(CGW_URL="http://127.0.0.1", CGW_AUTH_TOKEN=None)
    def test_no_cgw_call_with_no_token(self) -> None:
        ChainFactory.create()

        assert len(responses.calls) == 0


@override_settings(CGW_URL="http://127.0.0.1", CGW_AUTH_TOKEN="example-token")
class ChainNetworkHookTestCase(TestCase):
    @responses.activate
    def test_on_chain_create(self) -> None:
        chain_id = fake.pyint()
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
            match=[
                responses.matchers.header_matcher(
                    {"Authorization": "Basic example-token"}
                ),
                responses.matchers.json_params_matcher(
                    {"type": "CHAIN_UPDATE", "chainId": str(chain_id)}
                ),
            ],
        )

        ChainFactory.create(id=chain_id)

        assert len(responses.calls) == 1
        assert isinstance(responses.calls[0], responses.Call)
        assert responses.calls[
            0
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain_id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[0].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[0].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_chain_delete(self) -> None:
        # Deleting an object sets the primary key to None so we set it in a separate variable
        chain_id = fake.pyint()
        chain = ChainFactory.create(id=chain_id)
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
            match=[
                responses.matchers.header_matcher(
                    {"Authorization": "Basic example-token"}
                ),
                responses.matchers.json_params_matcher(
                    {"type": "CHAIN_UPDATE", "chainId": str(chain.id)}
                ),
            ],
        )

        chain.delete()

        # 2 calls: one for creation and one for deletion
        assert len(responses.calls) == 2
        assert isinstance(responses.calls[1], responses.Call)
        assert responses.calls[
            1
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain_id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[1].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[1].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_chain_update(self) -> None:
        chain = ChainFactory.create()

        # Not updating using queryset because hooks are not triggered that way
        chain.currency_name = "Ether"
        chain.save()

        # 2 calls: one for creation and one for updating
        assert len(responses.calls) == 2
        assert isinstance(responses.calls[1], responses.Call)
        assert responses.calls[
            1
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[0].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[0].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_chain_create_no_services_fallback(self) -> None:
        chain_id = fake.pyint()
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
            match=[
                responses.matchers.json_params_matcher(
                    {"type": "CHAIN_UPDATE", "chainId": str(chain_id)}
                ),
            ],
        )

        ChainFactory.create(id=chain_id)

        assert len(responses.calls) == 1
        body = responses.calls[0].request.body.decode("utf-8")
        assert "service" not in body

    @responses.activate
    def test_on_chain_create_with_services(self) -> None:
        ServiceFactory.create(key="CGW")
        ServiceFactory.create(key="WALLET_WEB")
        chain_id = fake.pyint()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        ChainFactory.create(id=chain_id)

        assert len(responses.calls) == 2
        bodies = {call.request.body.decode("utf-8") for call in responses.calls}
        assert any('"service": "CGW"' in b for b in bodies)
        assert any('"service": "WALLET_WEB"' in b for b in bodies)
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            assert f'"chainId": "{chain_id}"' in body

    @responses.activate
    def test_on_chain_update_with_services(self) -> None:
        ServiceFactory.create(key="CGW")
        ServiceFactory.create(key="WALLET_WEB")
        chain = ChainFactory.create()
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        chain.currency_name = "Ether"
        chain.save()

        assert len(responses.calls) == 2
        bodies = {call.request.body.decode("utf-8") for call in responses.calls}
        assert any('"service": "CGW"' in b for b in bodies)
        assert any('"service": "WALLET_WEB"' in b for b in bodies)
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            assert f'"chainId": "{chain.id}"' in body


@override_settings(CGW_URL="http://127.0.0.1", CGW_AUTH_TOKEN="example-token")
class FeatureHookTestCase(TestCase):
    @responses.activate
    def test_on_feature_create_with_no_chain(self) -> None:
        Feature(key="Test Feature").save()

        # Creating a feature with no chains should not trigger any webhook
        assert len(responses.calls) == 0

    @responses.activate
    def test_on_feature_create_with_chain(self) -> None:
        chain = ChainFactory.create()
        FeatureFactory.create(key="Test Feature", chains=(chain,))

        # 1 call for Chain creation, 1 call for feature creation, 1 call for M2M update
        assert len(responses.calls) == 3
        assert isinstance(responses.calls[2], responses.Call)
        assert responses.calls[
            2
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[2].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[2].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_feature_delete_with_no_chain(self) -> None:
        feature = Feature(key="Test Feature")

        feature.save()  # create
        feature.delete()  # delete

        # Deleting a feature with no chains should not trigger any webhook
        assert len(responses.calls) == 0

    @responses.activate
    def test_on_feature_delete_with_chain(self) -> None:
        chain = ChainFactory.create()
        feature = FeatureFactory.create(key="Test Feature", chains=(chain,))

        feature.delete()

        # 1 call for Chain creation, 1 call for feature creation, 1 call for M2M update, 1 call for feature deletion
        assert len(responses.calls) == 4
        assert isinstance(responses.calls[3], responses.Call)
        assert responses.calls[
            3
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[3].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[3].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_feature_update_with_no_chain(self) -> None:
        feature = Feature(key="Test Feature")

        feature.save()  # create
        feature.key = "New Test Feature"
        feature.save()  # update

        # Updating a feature with no chains should not trigger any webhook
        assert len(responses.calls) == 0

    @responses.activate
    def test_on_feature_update_with_chain(self) -> None:
        chain = ChainFactory.create()
        feature = FeatureFactory.create(key="Test Feature", chains=(chain,))

        feature.chains.remove(chain)

        # 1 call for Chain creation, 1 call for feature creation,
        # 1 call for M2M update, 1 call for removing m2m relationship
        assert len(responses.calls) == 4
        assert isinstance(responses.calls[3], responses.Call)
        assert responses.calls[
            3
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[3].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[3].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_feature_update_with_multiple_chains(self) -> None:
        chain_1 = ChainFactory.create()
        chain_2 = ChainFactory.create()

        FeatureFactory.create(key="Test Feature", chains=(chain_1, chain_2))

        # 1 call for Chain 1 creation, 1 call for Chain 2 creation, 1 call for feature creation,
        # 1 call for Chain 1 M2M update, 1 call for Chain 2 M2M update, 1 call for Feature update
        assert len(responses.calls) == 6
        assert isinstance(responses.calls[3], responses.Call)
        assert isinstance(responses.calls[4], responses.Call)
        assert responses.calls[
            3
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain_2.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[
            4
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain_1.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[3].request.url == "http://127.0.0.1/v1/hooks/events"
        assert responses.calls[4].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[3].request.headers.get("Authorization")
            == "Basic example-token"
        )
        assert (
            responses.calls[4].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_feature_scope_change_per_chain_to_global(self) -> None:
        # chain_1 is assigned to the feature; chain_2 is not.
        # When the scope switches to GLOBAL the handler must notify every chain
        # in the database, not only the ones previously associated.
        chain_1 = ChainFactory.create()
        chain_2 = ChainFactory.create()

        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
        )

        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain_1,),
        )

        # Clear calls produced by feature creation before testing scope change.
        responses.reset()
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
        )

        feature.scope = Feature.Scope.GLOBAL
        feature.save()

        # Exactly one webhook call per chain in the DB.
        assert len(responses.calls) == 2

        chain_ids_called = set()
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            if f'"chainId": "{chain_1.id}"' in body:
                chain_ids_called.add(chain_1.id)
            elif f'"chainId": "{chain_2.id}"' in body:
                chain_ids_called.add(chain_2.id)

        assert chain_ids_called == {chain_1.id, chain_2.id}

    @responses.activate
    def test_on_feature_scope_change_global_to_per_chain(self) -> None:
        chain_1 = ChainFactory.create()
        chain_2 = ChainFactory.create()

        # Add mock responses for all expected webhook calls
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
        )

        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.GLOBAL,
            chains=()
        )

        # Clear previous calls
        responses.reset()

        # Re-add the mock for scope change calls
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
        )

        # Change scope from GLOBAL to PER_CHAIN
        feature.scope = Feature.Scope.PER_CHAIN
        feature.save()

        # With the updated logic, scope changes trigger webhooks for ALL chains
        # Only the scope change handler should be triggered
        assert len(responses.calls) == 2  # Exactly one for each chain

        # Verify both chains are called
        chain_ids_called = set()
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            if f'"chainId": "{chain_1.id}"' in body:
                chain_ids_called.add(chain_1.id)
            elif f'"chainId": "{chain_2.id}"' in body:
                chain_ids_called.add(chain_2.id)

        assert chain_1.id in chain_ids_called
        assert chain_2.id in chain_ids_called

        # Now assign specific chains - this should trigger M2M change hooks
        responses.reset()
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
        )

        feature.chains.set([chain_1])

        # This should trigger the M2M change hook for chain_1
        # The M2M handler should work normally since the scope change is already complete
        assert len(responses.calls) == 1
        body = responses.calls[0].request.body.decode("utf-8")
        assert f'"chainId": "{chain_1.id}"' in body

    @responses.activate
    def test_on_feature_scope_no_change(self) -> None:
        chain = ChainFactory.create()

        # Add mock responses for all expected webhook calls
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
        )

        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain,)
        )

        # Clear previous calls
        responses.reset()

        # Re-add the mock for feature update calls
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
        )

        # Update feature without changing scope
        feature.key = "Updated Test Feature"
        feature.save()

        # Should trigger normal feature update webhook, not scope change webhook
        # Since there's no scope change, the regular feature update handler should work
        assert len(responses.calls) == 1
        body = responses.calls[0].request.body.decode("utf-8")
        assert f'"chainId": "{chain.id}"' in body

    @responses.activate
    def test_on_feature_chains_changed_skipped_during_scope_change(self) -> None:
        chain_1 = ChainFactory.create()
        chain_2 = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain_1,),
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        _set_feature_old_scope(feature, Feature.Scope.GLOBAL)
        feature.scope = Feature.Scope.PER_CHAIN
        feature.chains.add(chain_2)

        assert len(responses.calls) == 0

    @responses.activate
    def test_on_feature_services_add_triggers_webhook(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain,),
            services=(),
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        feature.services.add(service)

        assert len(responses.calls) == 1
        body = responses.calls[0].request.body.decode("utf-8")
        assert f'"chainId": "{chain.id}"' in body
        assert '"service": "cgw"' in body

    @responses.activate
    def test_on_feature_services_remove_triggers_webhook(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain,),
            services=(service,),
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        feature.services.remove(service)

        assert len(responses.calls) == 1
        body = responses.calls[0].request.body.decode("utf-8")
        assert f'"chainId": "{chain.id}"' in body
        assert '"service": "cgw"' in body

    @responses.activate
    def test_on_feature_services_global_feature_notifies_all_chains(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain_1 = ChainFactory.create()
        chain_2 = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.GLOBAL,
            chains=(),
            services=(),
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        feature.services.add(service)

        assert len(responses.calls) == 2
        chain_ids = set()
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            if f'"chainId": "{chain_1.id}"' in body:
                chain_ids.add(chain_1.id)
            elif f'"chainId": "{chain_2.id}"' in body:
                chain_ids.add(chain_2.id)
        assert chain_ids == {chain_1.id, chain_2.id}

    @responses.activate
    def test_on_exclude_chains_feature_update_notifies_all_chains(self) -> None:
        chain_1 = ChainFactory.create()
        excluded = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature", scope=Feature.Scope.EXCLUDE_CHAINS, chains=(excluded,)
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        feature.description = "Updated"
        feature.save()

        assert _notified_chain_ids() == {chain_1.id, excluded.id}

    @responses.activate
    def test_on_exclude_chains_feature_services_add_notifies_all_chains(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain_1 = ChainFactory.create()
        excluded = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.EXCLUDE_CHAINS,
            chains=(excluded,),
            services=(),
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        feature.services.add(service)

        assert _notified_chain_ids() == {chain_1.id, excluded.id}

    @responses.activate
    def test_on_exclude_chains_feature_chain_excluded_notifies_that_chain(self) -> None:
        ChainFactory.create()
        newly_excluded = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature", scope=Feature.Scope.EXCLUDE_CHAINS, chains=()
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        feature.chains.add(newly_excluded)

        assert _notified_chain_ids() == {newly_excluded.id}


def _notified_chain_ids() -> set[int]:
    return {int(json.loads(call.request.body)["chainId"]) for call in responses.calls}


class FeatureScopeStorageTestCase(TestCase):
    @responses.activate
    @override_settings(CGW_URL="http://127.0.0.1", CGW_AUTH_TOKEN="example-token")
    def test_pre_save_handles_feature_does_not_exist(self) -> None:
        chain = ChainFactory.create()
        feature = FeatureFactory.create(
            key="Test Feature",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain,),
        )
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        with patch(
            "chains.signals.Feature.objects.get",
            side_effect=Feature.DoesNotExist,
        ):
            feature.key = "Updated"
            feature.save()

        assert len(responses.calls) == 1

    def test_request_finished_clears_scope_cache(self) -> None:
        feature = FeatureFactory.create(key="Test Feature", scope=Feature.Scope.PER_CHAIN)
        _set_feature_old_scope(feature, Feature.Scope.GLOBAL)
        feature_id = id(feature)
        assert feature_id in _feature_scope_storage.cache

        request_finished.send(sender=None)

        assert feature_id not in _feature_scope_storage.cache

    def test_clear_feature_old_scope_removes_entry(self) -> None:
        feature = FeatureFactory.create(key="Test Feature", scope=Feature.Scope.PER_CHAIN)
        _set_feature_old_scope(feature, Feature.Scope.GLOBAL)
        assert id(feature) in _feature_scope_storage.cache

        _clear_feature_old_scope(feature)

        assert id(feature) not in _feature_scope_storage.cache


@override_settings(CGW_URL="http://127.0.0.1", CGW_AUTH_TOKEN="example-token")
class WalletHookTestCase(TestCase):
    @responses.activate
    def test_on_wallet_create_with_no_chain(self) -> None:
        Wallet(key="Test Wallet").save()

        # Creating a wallet with no chains should not trigger any webhook
        assert len(responses.calls) == 0

    @responses.activate
    def test_on_wallet_create_with_chain(self) -> None:
        chain = ChainFactory.create()
        WalletFactory.create(key="Test Wallet", chains=(chain,))

        # 1 call for Chain creation, 1 call for Wallet creation, 1 call for M2M update
        assert len(responses.calls) == 3
        assert isinstance(responses.calls[2], responses.Call)
        assert responses.calls[
            2
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[2].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[2].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_wallet_delete_with_no_chain(self) -> None:
        wallet = Wallet(key="Test Wallet")

        wallet.save()  # create
        wallet.delete()  # delete

        # deleting a wallet with no chains should not trigger any webhook
        assert len(responses.calls) == 0

    @responses.activate
    def test_on_wallet_delete_with_chain(self) -> None:
        chain = ChainFactory.create()
        wallet = WalletFactory.create(key="Test Wallet", chains=(chain,))

        wallet.delete()

        # 1 call for Chain creation, 1 call for Wallet creation, 1 call for M2M update, 1 call for Wallet deletion
        assert len(responses.calls) == 4
        assert isinstance(responses.calls[3], responses.Call)
        assert responses.calls[
            3
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[3].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[3].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_wallet_update_with_no_chain(self) -> None:
        wallet = Wallet(key="Test Wallet")

        wallet.save()  # create
        wallet.key = "Test Wallet v2"
        wallet.save()  # update

        # Updating a wallet with no chains should not trigger any webhook
        assert len(responses.calls) == 0

    @responses.activate
    def test_on_wallet_update_with_chain(self) -> None:
        chain = ChainFactory.create()
        wallet = WalletFactory.create(key="Test Wallet", chains=(chain,))

        wallet.chains.remove(chain)

        # 1 call for Chain creation, 1 call for Wallet creation,
        # 1 call for M2M update, 1 call for removing m2m relationship
        assert len(responses.calls) == 4
        assert isinstance(responses.calls[3], responses.Call)
        assert responses.calls[
            3
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[3].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[3].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_wallet_update_with_multiple_chains(self) -> None:
        chain_1 = ChainFactory.create()
        chain_2 = ChainFactory.create()

        WalletFactory.create(key="Test Wallet", chains=(chain_1, chain_2))

        # 1 call for Chain 1 creation, 1 call for Chain 2 creation, 1 call for Wallet creation,
        # 1 call for Chain 1 M2M update, 1 call for Chain 2 M2M update, 1 call for Wallet update
        assert len(responses.calls) == 6
        assert isinstance(responses.calls[3], responses.Call)
        assert isinstance(responses.calls[4], responses.Call)
        assert responses.calls[
            3
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain_2.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[
            4
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{chain_1.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[3].request.url == "http://127.0.0.1/v1/hooks/events"
        assert responses.calls[4].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[3].request.headers.get("Authorization")
            == "Basic example-token"
        )
        assert (
            responses.calls[4].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_wallet_create_with_chain_and_services(self) -> None:
        ServiceFactory.create(key="CGW")
        chain = ChainFactory.create()
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        WalletFactory.create(key="Test Wallet", chains=(chain,))

        # Wallet save (1 chain x 1 service) + M2M add (1 chain x 1 service) = 2 hooks
        assert len(responses.calls) == 2
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            assert f'"chainId": "{chain.id}"' in body
            assert '"service": "CGW"' in body

    @responses.activate
    def test_on_wallet_delete_with_chain_and_services(self) -> None:
        ServiceFactory.create(key="CGW")
        chain = ChainFactory.create()
        wallet = WalletFactory.create(key="Test Wallet", chains=(chain,))
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        wallet.delete()

        assert len(responses.calls) == 1
        body = responses.calls[0].request.body.decode("utf-8")
        assert f'"chainId": "{chain.id}"' in body
        assert '"service": "CGW"' in body


@override_settings(CGW_URL="http://127.0.0.1", CGW_AUTH_TOKEN="example-token")
class GasPriceHookTestCase(TestCase):
    def setUp(self) -> None:
        self.chain = (
            ChainFactory.create()
        )  # chain creation: a GasPrice requires a chain

    @responses.activate
    def test_on_gas_price_create(self) -> None:
        responses.add(
            responses.POST,
            "http://127.0.0.1/v1/hooks/events",
            status=200,
            match=[
                responses.matchers.header_matcher(
                    {"Authorization": "Basic example-token"}
                ),
                responses.matchers.json_params_matcher(
                    {"type": "CHAIN_UPDATE", "chainId": str(self.chain.id)}
                ),
            ],
        )

        GasPriceFactory.create(chain=self.chain)

        assert len(responses.calls) == 1
        assert isinstance(responses.calls[0], responses.Call)
        assert responses.calls[
            0
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{self.chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[0].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[0].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_gas_price_delete(self) -> None:
        gas_price = GasPriceFactory.create(chain=self.chain)  # create
        gas_price.delete()  # delete

        # 2 calls: one for creation and one for deletion
        assert len(responses.calls) == 2
        assert isinstance(responses.calls[1], responses.Call)
        assert responses.calls[
            1
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{self.chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[1].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[1].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_gas_price_update(self) -> None:
        gas_price = GasPriceFactory.create(
            chain=self.chain, fixed_wei_value=1000
        )  # create

        gas_price.fixed_wei_value = 2000
        gas_price.save()  # update

        # 2 calls: one for creation and one for updating
        assert len(responses.calls) == 2
        assert isinstance(responses.calls[1], responses.Call)
        assert responses.calls[
            1
        ].request.body == f'{{"type": "CHAIN_UPDATE", "chainId": "{self.chain.id}"}}'.encode(
            "utf-8"
        )
        assert responses.calls[1].request.url == "http://127.0.0.1/v1/hooks/events"
        assert (
            responses.calls[1].request.headers.get("Authorization")
            == "Basic example-token"
        )

    @responses.activate
    def test_on_gas_price_create_with_services(self) -> None:
        ServiceFactory.create(key="CGW")
        ServiceFactory.create(key="WALLET_WEB")
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        GasPriceFactory.create(chain=self.chain)

        assert len(responses.calls) == 2
        bodies = {call.request.body.decode("utf-8") for call in responses.calls}
        assert any('"service": "CGW"' in b for b in bodies)
        assert any('"service": "WALLET_WEB"' in b for b in bodies)
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            assert f'"chainId": "{self.chain.id}"' in body

    @responses.activate
    def test_on_gas_price_delete_with_services(self) -> None:
        ServiceFactory.create(key="CGW")
        ServiceFactory.create(key="WALLET_WEB")
        gas_price = GasPriceFactory.create(chain=self.chain)
        responses.reset()
        responses.add(responses.POST, "http://127.0.0.1/v1/hooks/events", status=200)

        gas_price.delete()

        assert len(responses.calls) == 2
        bodies = {call.request.body.decode("utf-8") for call in responses.calls}
        assert any('"service": "CGW"' in b for b in bodies)
        assert any('"service": "WALLET_WEB"' in b for b in bodies)
        for call in responses.calls:
            body = call.request.body.decode("utf-8")
            assert f'"chainId": "{self.chain.id}"' in body
