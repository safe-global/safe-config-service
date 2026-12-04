# SPDX-License-Identifier: FSL-1.1-MIT
from decimal import Decimal
from typing import Any

from django.urls import reverse
from faker import Faker
from rest_framework.test import APITestCase

from ..models import Chain, Feature
from .factories import (
    ChainFactory,
    FeatureFactory,
    GasPriceFactory,
    GasTokenFactory,
    ServiceFactory,
    WalletFactory,
)


class EmptyChainsListViewTests(APITestCase):
    def test_empty_chains(self) -> None:
        url = reverse("v1:chains:list")
        json_response: dict[str, Any] = {
            "count": 0,
            "next": None,
            "previous": None,
            "results": [],
        }

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), json_response)


class ChainJsonPayloadFormatViewTests(APITestCase):
    def test_json_payload_format(self) -> None:
        chain = ChainFactory.create()
        gas_price = GasPriceFactory.create(chain=chain)
        json_response = {
            "count": 1,
            "next": None,
            "previous": None,
            "results": [
                {
                    "chainId": str(gas_price.chain.id),
                    "chainName": chain.name,
                    "shortName": chain.short_name,
                    "description": chain.description,
                    # Absolute URL because chain_logo_uri is defined at top level and BASE_DIR
                    # is folder structure dependent, see currency_logo_uri for relative URL
                    "chainLogoUri": f"http://testserver{chain.chain_logo_uri.url}",
                    "l2": chain.l2,
                    "isTestnet": chain.is_testnet,
                    "zk": chain.zk,
                    "rpcUri": {
                        "authentication": chain.rpc_authentication,
                        "value": chain.rpc_uri,
                    },
                    "safeAppsRpcUri": {
                        "authentication": chain.safe_apps_rpc_authentication,
                        "value": chain.safe_apps_rpc_uri,
                    },
                    "publicRpcUri": {
                        "authentication": chain.public_rpc_authentication,
                        "value": chain.public_rpc_uri,
                    },
                    "blockExplorerUriTemplate": {
                        "address": chain.block_explorer_uri_address_template,
                        "txHash": chain.block_explorer_uri_tx_hash_template,
                        "api": chain.block_explorer_uri_api_template,
                    },
                    "beaconChainExplorerUriTemplate": {
                        "publicKey": chain.beacon_chain_explorer_uri_public_key_template,
                    },
                    "nativeCurrency": {
                        "name": chain.currency_name,
                        "symbol": chain.currency_symbol,
                        "decimals": chain.currency_decimals,
                        "logoUri": f"http://testserver{chain.currency_logo_uri.url}",
                    },
                    "pricesProvider": {
                        "nativeCoin": chain.prices_provider_native_coin,
                        "chainName": chain.prices_provider_chain_name,
                    },
                    "balancesProvider": {
                        "chainName": chain.balances_provider_chain_name,
                        "enabled": chain.balances_provider_enabled,
                    },
                    "transactionService": chain.transaction_service_uri,
                    "theme": {
                        "textColor": chain.theme_text_color,
                        "backgroundColor": chain.theme_background_color,
                    },
                    "gasPrice": [
                        {
                            "type": "fixed",
                            "weiValue": str(gas_price.fixed_wei_value),
                        }
                    ],
                    "ensRegistryAddress": chain.ens_registry_address,
                    "recommendedMasterCopyVersion": chain.recommended_master_copy_version,
                    "disabledWallets": [],
                    "features": [],
                    "relayer": {
                        "type": chain.relayer_type,
                        "safeCreationSponsored": chain.relayer_safe_creation_sponsored,
                        "safeTransactionSponsored": chain.relayer_safe_transaction_sponsored,
                        "enableTenderlySimulationBeforeRelay": chain.relayer_enable_tenderly_simulation_before_relay,
                        "gasPaymentOptions": chain.relayer_gas_payment_options,
                    },
                }
            ],
        }
        url = reverse("v1:chains:list")

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), json_response)


class ChainPaginationViewTests(APITestCase):
    def test_pagination_next_page(self) -> None:
        ChainFactory.create_batch(41)
        url = reverse("v1:chains:list")

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        # number of items should be equal to the number of total items
        self.assertEqual(response.json()["count"], 41)
        self.assertEqual(
            response.json()["next"],
            "http://testserver/api/v1/chains/?limit=40&offset=40",
        )
        self.assertEqual(response.json()["previous"], None)
        # returned items should be equal to default_limit
        self.assertEqual(len(response.json()["results"]), 40)

    def test_request_more_than_max_limit_should_return_max_limit(self) -> None:
        ChainFactory.create_batch(101)
        # requesting limit > max_limit
        url = reverse("v1:chains:list") + f'{"?limit=101"}'

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        # number of items should be equal to the number of total items
        self.assertEqual(response.json()["count"], 101)
        self.assertEqual(
            response.json()["next"],
            "http://testserver/api/v1/chains/?limit=100&offset=100",
        )
        self.assertEqual(response.json()["previous"], None)
        # returned items should still be equal to max_limit
        self.assertEqual(len(response.json()["results"]), 100)

    def test_offset_greater_than_count(self) -> None:
        ChainFactory.create_batch(41)
        # requesting offset of number of chains
        url = reverse("v1:chains:list") + f'{"?offset=41"}'

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 41)
        self.assertEqual(response.json()["next"], None)
        self.assertEqual(
            response.json()["previous"],
            "http://testserver/api/v1/chains/?limit=40&offset=1",
        )
        # returned items should still be zero
        self.assertEqual(len(response.json()["results"]), 0)


class ChainDetailViewTests(APITestCase):
    def test_json_payload_format(self) -> None:
        chain = ChainFactory.create(id=1)
        gas_price = GasPriceFactory.create(chain=chain)
        url = reverse("v1:chains:detail", args=[1])
        json_response = {
            "chainId": str(chain.id),
            "chainName": chain.name,
            "shortName": chain.short_name,
            "description": chain.description,
            # Absolute URL because chain_logo_uri is defined at top level and BASE_DIR
            # is folder structure dependent, see currency_logo_uri for relative URL
            "chainLogoUri": f"http://testserver{chain.chain_logo_uri.url}",
            "l2": chain.l2,
            "isTestnet": chain.is_testnet,
            "zk": chain.zk,
            "rpcUri": {
                "authentication": chain.rpc_authentication,
                "value": chain.rpc_uri,
            },
            "safeAppsRpcUri": {
                "authentication": chain.safe_apps_rpc_authentication,
                "value": chain.safe_apps_rpc_uri,
            },
            "publicRpcUri": {
                "authentication": chain.public_rpc_authentication,
                "value": chain.public_rpc_uri,
            },
            "blockExplorerUriTemplate": {
                "address": chain.block_explorer_uri_address_template,
                "txHash": chain.block_explorer_uri_tx_hash_template,
                "api": chain.block_explorer_uri_api_template,
            },
            "beaconChainExplorerUriTemplate": {
                "publicKey": chain.beacon_chain_explorer_uri_public_key_template,
            },
            "nativeCurrency": {
                "name": chain.currency_name,
                "symbol": chain.currency_symbol,
                "decimals": chain.currency_decimals,
                "logoUri": f"http://testserver{chain.currency_logo_uri.url}",
            },
            "pricesProvider": {
                "nativeCoin": chain.prices_provider_native_coin,
                "chainName": chain.prices_provider_chain_name,
            },
            "balancesProvider": {
                "chainName": chain.balances_provider_chain_name,
                "enabled": chain.balances_provider_enabled,
            },
            "transactionService": chain.transaction_service_uri,
            "theme": {
                "textColor": chain.theme_text_color,
                "backgroundColor": chain.theme_background_color,
            },
            "gasPrice": [
                {
                    "type": "fixed",
                    "weiValue": str(gas_price.fixed_wei_value),
                }
            ],
            "ensRegistryAddress": chain.ens_registry_address,
            "recommendedMasterCopyVersion": chain.recommended_master_copy_version,
            "disabledWallets": [],
            "features": [],
            "relayer": {
                "type": chain.relayer_type,
                "safeCreationSponsored": chain.relayer_safe_creation_sponsored,
                "safeTransactionSponsored": chain.relayer_safe_transaction_sponsored,
                "enableTenderlySimulationBeforeRelay": chain.relayer_enable_tenderly_simulation_before_relay,
                "gasPaymentOptions": chain.relayer_gas_payment_options,
            },
        }

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), json_response)

    def test_no_match(self) -> None:
        ChainFactory.create(id=1)
        url = reverse("v1:chains:detail", args=[2])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 404)

    def test_hidden_chain_no_match(self) -> None:
        ChainFactory.create(id=1, hidden=True)
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 404)

    def test_by_short_name(self) -> None:
        ChainFactory.create(id=1, short_name="eth")
        url_by_id = reverse("v1:chains:detail", args=[1])
        url_by_short_name = reverse("v1:chains:detail_by_short_name", args=["eth"])

        response_by_id = self.client.get(path=url_by_id, data=None, format="json")
        response_by_short_name = self.client.get(
            path=url_by_short_name, data=None, format="json"
        )

        self.assertEqual(response_by_id.status_code, 200)
        self.assertEqual(response_by_short_name.status_code, 200)
        self.assertEqual(response_by_id.json(), response_by_short_name.json())

    def test_hidden_chain_by_short_name_no_match(self) -> None:
        ChainFactory.create(id=1, short_name="eth", hidden=True)
        url_by_short_name = reverse("v1:chains:detail_by_short_name", args=["eth"])

        response_by_short_name = self.client.get(
            path=url_by_short_name, data=None, format="json"
        )

        self.assertEqual(response_by_short_name.status_code, 404)


class ChainsListViewRelevanceTests(APITestCase):
    def test_relevance_sorting(self) -> None:
        chain_1 = ChainFactory.create(name="aaa", relevance=10)
        chain_2 = ChainFactory.create(name="bbb", relevance=1)
        url = reverse("v1:chains:list")

        response = self.client.get(path=url, data=None, format="json")

        chain_ids = [result["chainId"] for result in response.json()["results"]]
        self.assertEqual(response.status_code, 200)
        self.assertEqual(chain_ids, [str(chain_2.id), str(chain_1.id)])

    def test_same_relevance_sorting(self) -> None:
        chain_1 = ChainFactory.create(name="ccc", relevance=10)
        chain_2 = ChainFactory.create(name="bbb", relevance=10)
        chain_3 = ChainFactory.create(name="aaa", relevance=10)
        url = reverse("v1:chains:list")

        response = self.client.get(path=url, data=None, format="json")

        chain_ids = [result["chainId"] for result in response.json()["results"]]
        self.assertEqual(response.status_code, 200)
        self.assertEqual(chain_ids, [str(chain_3.id), str(chain_2.id), str(chain_1.id)])


class ChainsListViewHiddenTests(APITestCase):
    def test_hidden_chains_get_ignored(self) -> None:
        ChainFactory.create_batch(5)
        ChainFactory.create(hidden=True)
        ChainFactory.create(hidden=True)
        url = reverse("v1:chains:list")

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 5)
        self.assertEqual(len(response.json()["results"]), 5)


class ChainsEnsRegistryTests(APITestCase):
    def test_null_ens_registry_address(self) -> None:
        ChainFactory.create(id=1, ens_registry_address=None)
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ensRegistryAddress"], None)


class ChainRelayerTypeTests(APITestCase):
    def test_null_relayer_type(self) -> None:
        ChainFactory.create(id=1, relayer_type=None)
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["relayer"]["type"])

    def test_each_relayer_type_value(self) -> None:
        for index, relayer_type in enumerate(Chain.RelayerType):
            with self.subTest(relayer_type=relayer_type.value):
                ChainFactory.create(id=index, relayer_type=relayer_type)
                url = reverse("v1:chains:detail", args=[index])

                response = self.client.get(path=url, data=None, format="json")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.json()["relayer"]["type"], relayer_type.value
                )

    def test_relayer_sponsoring_flags(self) -> None:
        ChainFactory.create(
            id=1,
            relayer_type=Chain.RelayerType.GTF,
            relayer_safe_creation_sponsored=True,
            relayer_safe_transaction_sponsored=False,
            relayer_enable_tenderly_simulation_before_relay=True,
        )
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        relayer = response.json()["relayer"]
        self.assertEqual(relayer["type"], Chain.RelayerType.GTF.value)
        self.assertTrue(relayer["safeCreationSponsored"])
        self.assertFalse(relayer["safeTransactionSponsored"])
        self.assertTrue(relayer["enableTenderlySimulationBeforeRelay"])

    def test_relayer_sponsoring_defaults_off(self) -> None:
        ChainFactory.create(id=1, relayer_type=None)
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        relayer = response.json()["relayer"]
        self.assertFalse(relayer["safeCreationSponsored"])
        self.assertFalse(relayer["safeTransactionSponsored"])

    def test_gas_payment_options_empty(self) -> None:
        ChainFactory.create(id=1, relayer_gas_payment_options=[])
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["relayer"]["gasPaymentOptions"], [])

    def test_gas_payment_options_in_declaration_order(self) -> None:
        options = [option.value for option in Chain.GasPaymentOption]
        ChainFactory.create(id=1, relayer_gas_payment_options=options[::-1])
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["relayer"]["gasPaymentOptions"], options)


class ChainGasPriceTests(APITestCase):
    faker = Faker()

    def test_rank_sort(self) -> None:
        chain = ChainFactory.create(id=1)
        # fixed price rank 100
        gas_price_100 = GasPriceFactory.create(
            chain=chain,
            rank=100,
        )
        # oracle price rank 50
        gas_price_50 = GasPriceFactory.create(
            chain=chain,
            oracle_uri=self.faker.url(),
            oracle_parameter="fast",
            fixed_wei_value=None,
            rank=50,
        )
        # fixed price rank 1
        gas_price_1 = GasPriceFactory.create(
            chain=chain,
            rank=1,
        )
        expected = [
            {
                "type": "fixed",
                "weiValue": str(gas_price_1.fixed_wei_value),
            },
            {
                "type": "oracle",
                "uri": gas_price_50.oracle_uri,
                "gasParameter": gas_price_50.oracle_parameter,
                "gweiFactor": str(
                    gas_price_50.gwei_factor.quantize(Decimal("1.000000000"))
                ),
            },
            {
                "type": "fixed",
                "weiValue": str(gas_price_100.fixed_wei_value),
            },
        ]
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["gasPrice"], expected)

    def test_empty_gas_prices(self) -> None:
        ChainFactory.create(id=1)
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["gasPrice"], [])

    def test_oracle_json_payload_format(self) -> None:
        chain = ChainFactory.create(id=1)
        gas_price = GasPriceFactory.create(
            chain=chain, oracle_uri=self.faker.url(), fixed_wei_value=None
        )
        url = reverse("v1:chains:detail", args=[1])
        expected_oracle_json_payload = [
            {
                "type": "oracle",
                "uri": gas_price.oracle_uri,
                "gasParameter": gas_price.oracle_parameter,
                "gweiFactor": "{0:.9f}".format(gas_price.gwei_factor),
            }
        ]

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["gasPrice"], expected_oracle_json_payload)

    def test_fixed_gas_price_json_payload_format(self) -> None:
        chain = ChainFactory.create(id=1)
        gas_price = GasPriceFactory.create(
            chain=chain, fixed_wei_value=self.faker.pyint()
        )
        url = reverse("v1:chains:detail", args=[1])
        expected_oracle_json_payload = [
            {
                "type": "fixed",
                "weiValue": str(gas_price.fixed_wei_value),
            }
        ]

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["gasPrice"], expected_oracle_json_payload)

    def test_oracle_with_fixed(self) -> None:
        chain = ChainFactory.create(id=1)
        GasPriceFactory.create(
            chain=chain,
            oracle_uri=self.faker.url(),
            fixed_wei_value=self.faker.pyint(),
        )
        url = reverse("v1:chains:detail", args=[1])
        expected_error_body = {
            "detail": f"The gas price oracle or a fixed gas price was not provided for chain {chain}"
        }

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), expected_error_body)

    def test_fixed_gas_256_bit(self) -> None:
        chain = ChainFactory.create(id=1)
        GasPriceFactory.create(
            chain=chain,
            fixed_wei_value=115792089237316195423570985008687907853269984665640564039457584007913129639935,
        )
        url = reverse("v1:chains:detail", args=[1])
        expected_oracle_json_payload = [
            {
                "type": "fixed",
                "weiValue": "115792089237316195423570985008687907853269984665640564039457584007913129639935",
            }
        ]

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["gasPrice"], expected_oracle_json_payload)

    def test_fixed_gas_price_1559_json_payload_format(self) -> None:
        chain = ChainFactory.create(id=1)
        gas_price = GasPriceFactory.create(
            chain=chain,
            max_fee_per_gas=self.faker.pyint(),
            max_priority_fee_per_gas=self.faker.pyint(),
            fixed_wei_value=None,
        )
        url = reverse("v1:chains:detail", args=[1])
        expected_oracle_json_payload = [
            {
                "type": "fixed1559",
                "maxFeePerGas": str(gas_price.max_fee_per_gas),
                "maxPriorityFeePerGas": str(gas_price.max_priority_fee_per_gas),
            }
        ]

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["gasPrice"], expected_oracle_json_payload)


class WalletTests(APITestCase):
    def test_wallet_with_no_chains_show_as_disabled(self) -> None:
        ChainFactory.create(id=1)
        wallet = WalletFactory.create(chains=())
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["disabledWallets"], [wallet.key])

    def test_multiple_disabled_wallets_name_sorting(self) -> None:
        ChainFactory.create(id=1)
        wallet_1 = WalletFactory.create(key="zWallet", chains=())
        wallet_2 = WalletFactory.create(key="gWallet", chains=())
        wallet_3 = WalletFactory.create(key="aWallet", chains=())
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["disabledWallets"],
            [wallet_3.key, wallet_2.key, wallet_1.key],
        )

    def test_wallet_with_chains_does_not_show(self) -> None:
        chain = ChainFactory.create(id=1)
        WalletFactory.create(chains=(chain,))
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["disabledWallets"], [])


class FeatureTests(APITestCase):
    def test_feature_disabled_for_chain(self) -> None:
        ChainFactory.create(id=1)
        feature = FeatureFactory.create(chains=())
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(feature.key not in response.json()["features"])

    def test_feature_enabled_for_chain(self) -> None:
        chain = ChainFactory.create(id=1)
        feature = FeatureFactory.create(chains=(chain,))
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(feature.key in response.json()["features"])

    def test__multiple_features_sorting(self) -> None:
        chain = ChainFactory.create(id=1)
        feature_1 = FeatureFactory.create(key="zFeature", chains=(chain,))
        feature_2 = FeatureFactory.create(key="gFeature", chains=(chain,))
        feature_3 = FeatureFactory.create(key="aFeature", chains=(chain,))
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["features"],
            [feature_3.key, feature_2.key, feature_1.key],
        )


class V1FeatureRegressionTests(APITestCase):
    """Ensure v1 behavior remains unchanged after adding service-aware features."""

    def test_v1_ignores_global_scope(self) -> None:
        """v1 should not return GLOBAL features unless they have the chain in chains."""
        chain = ChainFactory.create(id=1)
        global_feature = FeatureFactory.create(
            key="global_feature", scope=Feature.Scope.GLOBAL, chains=()
        )
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(global_feature.key, response.json()["features"])

    def test_v1_ignores_service_assignment(self) -> None:
        """v1 should return features based on chain assignment only, ignoring services."""
        chain = ChainFactory.create(id=1)
        service = ServiceFactory.create(key="cgw")
        feature_with_service = FeatureFactory.create(
            key="feature_with_service", chains=(chain,), services=(service,)
        )
        feature_without_service = FeatureFactory.create(
            key="feature_without_service", chains=(chain,), services=()
        )
        url = reverse("v1:chains:detail", args=[1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertIn(feature_with_service.key, response.json()["features"])
        self.assertIn(feature_without_service.key, response.json()["features"])


class V2ChainsListViewTests(APITestCase):
    """Tests for v2 service-aware chain list endpoint."""

    def test_nonexistent_service_returns_404(self) -> None:
        url = reverse("v2:chains:list", args=["nonexistent"])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 404)

    def test_returns_chains_for_valid_service(self) -> None:
        service = ServiceFactory.create(key="cgw")
        ChainFactory.create(id=1)
        ChainFactory.create(id=2)
        url = reverse("v2:chains:list", args=["cgw"])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)


class V2ChainsDetailViewTests(APITestCase):
    """Tests for v2 service-aware chain detail endpoint."""

    def test_nonexistent_service_returns_404(self) -> None:
        ChainFactory.create(id=1)
        url = reverse("v2:chains:detail", args=["nonexistent", 1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 404)

    def test_nonexistent_chain_returns_404(self) -> None:
        service = ServiceFactory.create(key="cgw")
        url = reverse("v2:chains:detail", args=["cgw", 999])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 404)


class V2FeatureFilteringTests(APITestCase):
    """Tests for v2 service-aware feature filtering."""

    def test_global_feature_appears_for_all_chains(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain1 = ChainFactory.create(id=1)
        chain2 = ChainFactory.create(id=2)
        global_feature = FeatureFactory.create(
            key="global_feature",
            scope=Feature.Scope.GLOBAL,
            chains=(),
            services=(service,),
        )

        url1 = reverse("v2:chains:detail", args=["cgw", 1])
        url2 = reverse("v2:chains:detail", args=["cgw", 2])

        response1 = self.client.get(path=url1, data=None, format="json")
        response2 = self.client.get(path=url2, data=None, format="json")

        self.assertEqual(response1.status_code, 200)
        self.assertEqual(response2.status_code, 200)
        self.assertIn(global_feature.key, response1.json()["features"])
        self.assertIn(global_feature.key, response2.json()["features"])

    def test_per_chain_feature_only_for_assigned_chains(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain1 = ChainFactory.create(id=1)
        chain2 = ChainFactory.create(id=2)
        per_chain_feature = FeatureFactory.create(
            key="per_chain_feature",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain1,),
            services=(service,),
        )

        url1 = reverse("v2:chains:detail", args=["cgw", 1])
        url2 = reverse("v2:chains:detail", args=["cgw", 2])

        response1 = self.client.get(path=url1, data=None, format="json")
        response2 = self.client.get(path=url2, data=None, format="json")

        self.assertEqual(response1.status_code, 200)
        self.assertEqual(response2.status_code, 200)
        self.assertIn(per_chain_feature.key, response1.json()["features"])
        self.assertNotIn(per_chain_feature.key, response2.json()["features"])

    def test_feature_not_assigned_to_service_not_returned(self) -> None:
        service_cgw = ServiceFactory.create(key="cgw")
        service_frontend = ServiceFactory.create(key="frontend")
        chain = ChainFactory.create(id=1)
        feature_for_cgw = FeatureFactory.create(
            key="cgw_only",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain,),
            services=(service_cgw,),
        )
        feature_for_frontend = FeatureFactory.create(
            key="frontend_only",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain,),
            services=(service_frontend,),
        )

        url_cgw = reverse("v2:chains:detail", args=["cgw", 1])
        url_frontend = reverse("v2:chains:detail", args=["frontend", 1])

        response_cgw = self.client.get(path=url_cgw, data=None, format="json")
        response_frontend = self.client.get(path=url_frontend, data=None, format="json")

        self.assertEqual(response_cgw.status_code, 200)
        self.assertEqual(response_frontend.status_code, 200)
        self.assertIn(feature_for_cgw.key, response_cgw.json()["features"])
        self.assertNotIn(feature_for_frontend.key, response_cgw.json()["features"])
        self.assertIn(feature_for_frontend.key, response_frontend.json()["features"])
        self.assertNotIn(feature_for_cgw.key, response_frontend.json()["features"])

    def test_feature_assigned_to_multiple_services(self) -> None:
        service_cgw = ServiceFactory.create(key="cgw")
        service_frontend = ServiceFactory.create(key="frontend")
        chain = ChainFactory.create(id=1)
        shared_feature = FeatureFactory.create(
            key="shared_feature",
            scope=Feature.Scope.GLOBAL,
            chains=(),
            services=(service_cgw, service_frontend),
        )

        url_cgw = reverse("v2:chains:detail", args=["cgw", 1])
        url_frontend = reverse("v2:chains:detail", args=["frontend", 1])

        response_cgw = self.client.get(path=url_cgw, data=None, format="json")
        response_frontend = self.client.get(path=url_frontend, data=None, format="json")

        self.assertEqual(response_cgw.status_code, 200)
        self.assertEqual(response_frontend.status_code, 200)
        self.assertIn(shared_feature.key, response_cgw.json()["features"])
        self.assertIn(shared_feature.key, response_frontend.json()["features"])

    def test_feature_with_no_services_not_returned_in_v2(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain = ChainFactory.create(id=1)
        feature_no_services = FeatureFactory.create(
            key="no_services",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain,),
            services=(),
        )

        url = reverse("v2:chains:detail", args=["cgw", 1])

        response = self.client.get(path=url, data=None, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(feature_no_services.key, response.json()["features"])


class EmptyGasTokensListViewTests(APITestCase):
    def test_empty_response_when_no_gas_tokens(self) -> None:
        chain = ChainFactory.create()
        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[chain.id]), format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"count": 0, "next": None, "previous": None, "results": []},
        )

    def test_returns_404_for_nonexistent_chain(self) -> None:
        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[9999]), format="json"
        )
        self.assertEqual(response.status_code, 404)

    def test_returns_404_for_hidden_chain(self) -> None:
        chain = ChainFactory.create(hidden=True)
        GasTokenFactory.create(chains=(chain,))
        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[chain.id]), format="json"
        )
        self.assertEqual(response.status_code, 404)

    def test_empty_response_when_tokens_belong_to_other_chain(self) -> None:
        chain = ChainFactory.create()
        other_chain = ChainFactory.create()
        GasTokenFactory.create(chains=(other_chain,))
        GasTokenFactory.create(chains=(other_chain,))

        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[chain.id]), format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 0)
        self.assertEqual(response.json()["results"], [])


class GasTokensJsonPayloadFormatTests(APITestCase):
    def test_json_payload_format(self) -> None:
        chain = ChainFactory.create()
        gas_token = GasTokenFactory.create(chains=(chain,))

        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[chain.id]), format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "count": 1,
                "next": None,
                "previous": None,
                "results": [
                    {
                        "address": gas_token.address,
                        "symbol": gas_token.symbol,
                    }
                ],
            },
        )

    def test_token_shared_across_chains_appears_in_each_chain_response(self) -> None:
        chain_a = ChainFactory.create()
        chain_b = ChainFactory.create()
        gas_token = GasTokenFactory.create(chains=(chain_a, chain_b))

        for chain in (chain_a, chain_b):
            response = self.client.get(
                path=reverse("v1:chains:gas-tokens-list", args=[chain.id]),
                format="json",
            )
            self.assertEqual(response.status_code, 200)
            result = response.json()["results"][0]
            self.assertEqual(result["address"], gas_token.address)
            self.assertEqual(result["symbol"], gas_token.symbol)


class GasTokensOrderingTests(APITestCase):
    def test_orders_by_priority_ascending(self) -> None:
        chain = ChainFactory.create()
        GasTokenFactory.create(chains=(chain,), symbol="LOW", priority=3)
        GasTokenFactory.create(chains=(chain,), symbol="HIGH", priority=1)
        GasTokenFactory.create(chains=(chain,), symbol="MID", priority=2)

        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[chain.id]), format="json"
        )

        self.assertEqual(response.status_code, 200)
        symbols = [token["symbol"] for token in response.json()["results"]]
        self.assertEqual(symbols, ["HIGH", "MID", "LOW"])

    def test_default_priority_tokens_sorted_after_prioritised_ones_by_symbol(
        self,
    ) -> None:
        chain = ChainFactory.create()
        # Prioritised token must come first regardless of its symbol.
        GasTokenFactory.create(chains=(chain,), symbol="ZZZ", priority=1)
        # Tokens left at the default priority (100) keep the default symbol
        # ordering, after the prioritised ones.
        GasTokenFactory.create(chains=(chain,), symbol="BBB")
        GasTokenFactory.create(chains=(chain,), symbol="AAA")

        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[chain.id]), format="json"
        )

        self.assertEqual(response.status_code, 200)
        symbols = [token["symbol"] for token in response.json()["results"]]
        self.assertEqual(symbols, ["ZZZ", "AAA", "BBB"])

    def test_same_priority_and_symbol_ordered_by_id(self) -> None:
        chain = ChainFactory.create()
        # Same priority and symbol (e.g. bridged/pegged variants); only the
        # address and id differ.
        first = GasTokenFactory.create(chains=(chain,), symbol="USDC", priority=1)
        second = GasTokenFactory.create(chains=(chain,), symbol="USDC", priority=1)
        self.assertLess(first.id, second.id)

        response = self.client.get(
            path=reverse("v1:chains:gas-tokens-list", args=[chain.id]), format="json"
        )

        self.assertEqual(response.status_code, 200)
        addresses = [token["address"] for token in response.json()["results"]]
        # Deterministic fallback to ascending id.
        self.assertEqual(addresses, [first.address, second.address])


class ExcludeChainsFeatureTests(APITestCase):
    """EXCLUDE_CHAINS features are on for every chain except the chains in their list."""

    def _features(self, url: str) -> list[str]:
        response = self.client.get(path=url, data=None, format="json")
        self.assertEqual(response.status_code, 200)
        features: list[str] = response.json()["features"]
        return features

    def test_v2_enabled_on_all_chains_except_excluded(self) -> None:
        service = ServiceFactory.create(key="cgw")
        ChainFactory.create(id=1)
        ChainFactory.create(id=2)
        excluded = ChainFactory.create(id=3)
        FeatureFactory.create(
            key="EXCLUDING",
            scope=Feature.Scope.EXCLUDE_CHAINS,
            chains=(excluded,),
            services=(service,),
        )

        self.assertIn("EXCLUDING", self._features(reverse("v2:chains:detail", args=["cgw", 1])))
        self.assertIn("EXCLUDING", self._features(reverse("v2:chains:detail", args=["cgw", 2])))
        self.assertNotIn(
            "EXCLUDING", self._features(reverse("v2:chains:detail", args=["cgw", 3]))
        )

    def test_v2_enabled_on_chain_added_after_the_feature(self) -> None:
        service = ServiceFactory.create(key="cgw")
        excluded = ChainFactory.create(id=1)
        FeatureFactory.create(
            key="EXCLUDING",
            scope=Feature.Scope.EXCLUDE_CHAINS,
            chains=(excluded,),
            services=(service,),
        )
        ChainFactory.create(id=2)

        self.assertIn("EXCLUDING", self._features(reverse("v2:chains:detail", args=["cgw", 2])))

    def test_v2_empty_exclude_list_enables_every_chain(self) -> None:
        service = ServiceFactory.create(key="cgw")
        ChainFactory.create(id=1)
        FeatureFactory.create(
            key="EXCLUDING", scope=Feature.Scope.EXCLUDE_CHAINS, chains=(), services=(service,)
        )

        self.assertIn("EXCLUDING", self._features(reverse("v2:chains:detail", args=["cgw", 1])))

    def test_v2_not_returned_for_other_service(self) -> None:
        ServiceFactory.create(key="cgw")
        mobile = ServiceFactory.create(key="mobile")
        ChainFactory.create(id=1)
        FeatureFactory.create(
            key="EXCLUDING", scope=Feature.Scope.EXCLUDE_CHAINS, chains=(), services=(mobile,)
        )

        self.assertNotIn(
            "EXCLUDING", self._features(reverse("v2:chains:detail", args=["cgw", 1]))
        )

    def test_v2_list_resolves_each_chain_and_sorts_all_scopes_by_key(self) -> None:
        service = ServiceFactory.create(key="cgw")
        chain1 = ChainFactory.create(id=1, relevance=1)
        chain2 = ChainFactory.create(id=2, relevance=2)
        FeatureFactory.create(
            key="B_EXCLUDING",
            scope=Feature.Scope.EXCLUDE_CHAINS,
            chains=(chain2,),
            services=(service,),
        )
        FeatureFactory.create(
            key="C_GLOBAL", scope=Feature.Scope.GLOBAL, chains=(), services=(service,)
        )
        FeatureFactory.create(
            key="A_PER_CHAIN",
            scope=Feature.Scope.PER_CHAIN,
            chains=(chain1, chain2),
            services=(service,),
        )

        response = self.client.get(
            path=reverse("v2:chains:list", args=["cgw"]), data=None, format="json"
        )

        self.assertEqual(response.status_code, 200)
        features_by_chain = {
            chain["chainId"]: chain["features"] for chain in response.json()["results"]
        }
        self.assertEqual(features_by_chain["1"], ["A_PER_CHAIN", "B_EXCLUDING", "C_GLOBAL"])
        self.assertEqual(features_by_chain["2"], ["A_PER_CHAIN", "C_GLOBAL"])

    def test_v1_resolves_exclude_list_instead_of_returning_membership(self) -> None:
        ChainFactory.create(id=1)
        excluded = ChainFactory.create(id=2)
        FeatureFactory.create(
            key="EXCLUDING", scope=Feature.Scope.EXCLUDE_CHAINS, chains=(excluded,), services=()
        )

        self.assertIn("EXCLUDING", self._features(reverse("v1:chains:detail", args=[1])))
        self.assertNotIn("EXCLUDING", self._features(reverse("v1:chains:detail", args=[2])))

    def test_v1_list_resolves_exclude_list(self) -> None:
        ChainFactory.create(id=1)
        excluded = ChainFactory.create(id=2)
        FeatureFactory.create(
            key="EXCLUDING", scope=Feature.Scope.EXCLUDE_CHAINS, chains=(excluded,)
        )

        response = self.client.get(path=reverse("v1:chains:list"), data=None, format="json")

        self.assertEqual(response.status_code, 200)
        features_by_chain = {
            chain["chainId"]: chain["features"] for chain in response.json()["results"]
        }
        self.assertEqual(features_by_chain, {"1": ["EXCLUDING"], "2": []})
