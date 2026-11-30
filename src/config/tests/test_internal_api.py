# SPDX-License-Identifier: FSL-1.1-MIT
from typing import Any

from django.core.cache import caches
from django.urls import reverse
from rest_framework.test import APITestCase

from chains.tests.factories import ChainFactory, GasTokenFactory, ServiceFactory
from safe_apps.tests.factories import SafeAppFactory

VPC_FIELDS = ("vpcTransactionService", "vpcRpcUri")

CHAIN_ROUTES: list[tuple[str, list[Any]]] = [
    ("v1:chains:detail", [1]),
    ("v1:chains:detail_by_short_name", ["eth"]),
    ("v2:chains:detail", ["cgw", 1]),
]

CHAIN_LIST_ROUTES: list[tuple[str, list[Any]]] = [
    ("v1:chains:list", []),
    ("v2:chains:list", ["cgw"]),
]

OTHER_ROUTES: list[tuple[str, list[Any]]] = [
    ("v1:about:detail", []),
    ("v1:safe-apps:list", []),
    ("v1:chains:gas-tokens-list", [1]),
]


class InternalApiTests(APITestCase):
    def setUp(self) -> None:
        self.chain = ChainFactory.create(id=1, short_name="eth")
        GasTokenFactory.create(chains=(self.chain,))
        ServiceFactory.create(key="cgw")
        SafeAppFactory.create(chain_ids=[1])

    def tearDown(self) -> None:
        caches["safe-apps"].clear()

    def _get(self, name: str, args: list[Any]) -> dict[str, Any]:
        response = self.client.get(reverse(name, args=args), format="json")
        self.assertEqual(response.status_code, 200)
        body: dict[str, Any] = response.json()
        return body

    def _vpc_values(self) -> dict[str, str]:
        return {
            "vpcTransactionService": self.chain.vpc_transaction_service_uri,
            "vpcRpcUri": self.chain.vpc_rpc_uri,
        }

    def test_public_chains_omit_vpc_fields(self) -> None:
        for name, args in CHAIN_ROUTES:
            with self.subTest(route=name):
                chain = self._get(name, args)
                self.assertEqual([f for f in VPC_FIELDS if f in chain], [])
        for name, args in CHAIN_LIST_ROUTES:
            with self.subTest(route=name):
                chain = self._get(name, args)["results"][0]
                self.assertEqual([f for f in VPC_FIELDS if f in chain], [])

    def test_internal_chains_add_vpc_fields_to_the_public_payload(self) -> None:
        for name, args in CHAIN_ROUTES:
            with self.subTest(route=name):
                public = self._get(name, args)
                internal = self._get(f"internal:{name}", args)
                self.assertEqual(internal, {**public, **self._vpc_values()})
        for name, args in CHAIN_LIST_ROUTES:
            with self.subTest(route=name):
                public = self._get(name, args)["results"][0]
                internal = self._get(f"internal:{name}", args)["results"][0]
                self.assertEqual(internal, {**public, **self._vpc_values()})

    def test_other_internal_routes_return_the_public_payload(self) -> None:
        for name, args in OTHER_ROUTES:
            with self.subTest(route=name):
                internal_url = reverse(f"internal:{name}", args=args)
                self.assertEqual(internal_url, f"/internal{reverse(name, args=args)}")
                self.assertEqual(
                    self._get(f"internal:{name}", args), self._get(name, args)
                )

    def test_internal_about_reports_the_api_version(self) -> None:
        self.assertEqual(self._get("internal:v1:about:detail", [])["apiVersion"], "v1")


class InternalApiPaginationTests(APITestCase):
    def test_next_page_stays_on_the_internal_api(self) -> None:
        ChainFactory.create_batch(41)

        response = self.client.get(reverse("internal:v1:chains:list"), format="json")

        self.assertEqual(
            response.json()["next"],
            "http://testserver/internal/api/v1/chains/?limit=40&offset=40",
        )


class SchemaSeparationTests(APITestCase):
    def _schema(self, schema_name: str) -> dict[str, Any]:
        response = self.client.get(reverse(schema_name, args=(".json",)))
        self.assertEqual(response.status_code, 200)
        schema: dict[str, Any] = response.json()
        return schema

    def _paths(self, schema: dict[str, Any]) -> list[str]:
        base_path = schema["basePath"].rstrip("/")
        return [f"{base_path}{path}" for path in schema["paths"]]

    def _properties(self, schema: dict[str, Any]) -> set[str]:
        return {
            name
            for definition in schema["definitions"].values()
            for name in definition.get("properties", {})
        }

    def test_public_schema_has_no_internal_paths_or_vpc_fields(self) -> None:
        schema = self._schema("schema-json")
        paths = self._paths(schema)

        self.assertIn("/api/v1/chains/", paths)
        self.assertEqual([p for p in paths if p.startswith("/internal")], [])
        self.assertEqual(self._properties(schema) & set(VPC_FIELDS), set())

    def test_internal_schema_documents_internal_paths_and_vpc_fields(self) -> None:
        schema = self._schema("internal-schema-json")
        paths = self._paths(schema)

        self.assertIn("/internal/api/v1/chains/", paths)
        self.assertIn("/internal/api/v2/chains/{service_key}/", paths)
        self.assertEqual([p for p in paths if not p.startswith("/internal")], [])
        self.assertEqual(self._properties(schema) & set(VPC_FIELDS), set(VPC_FIELDS))

    def test_internal_swagger_ui(self) -> None:
        response = self.client.get(reverse("internal-schema-swagger-ui"))

        self.assertEqual(response.status_code, 200)
