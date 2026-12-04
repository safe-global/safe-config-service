# SPDX-License-Identifier: FSL-1.1-MIT
from typing import Any

from django.db.models import Prefetch, QuerySet
from django.shortcuts import get_object_or_404
from drf_yasg.utils import swagger_auto_schema
from rest_framework import filters
from rest_framework.generics import GenericAPIView, ListAPIView, RetrieveAPIView
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.request import Request
from rest_framework.response import Response

from .models import Chain, Feature, GasToken, Service
from .serializers import ChainSerializer, GasTokenSerializer


class ChainsPagination(LimitOffsetPagination):
    default_limit = 40
    max_limit = 100


class ScopedFeaturesMixin(GenericAPIView[Chain]):
    """Adds the features that chain membership alone does not resolve to the serializer context.

    EXCLUDE_CHAINS features are on for every chain that is not in their chain list.
    GLOBAL features are added only for a service (v2): v1 returns chain membership.
    """

    feature_service: Service | None = None

    def get_serializer_context(self) -> dict[str, Any]:
        context = dict(super().get_serializer_context())
        if getattr(self, "swagger_fake_view", False):
            return context

        excluding = Feature.objects.filter(scope=Feature.Scope.EXCLUDE_CHAINS)
        if self.feature_service is not None:
            excluding = excluding.filter(services=self.feature_service)
            context["_global_features"] = list(
                Feature.objects.filter(
                    services=self.feature_service, scope=Feature.Scope.GLOBAL
                )
            )
        context["_exclude_chains_features"] = list(excluding.prefetch_related("chains"))
        return context


class ChainsListView(ScopedFeaturesMixin, ListAPIView[Chain]):
    serializer_class = ChainSerializer
    pagination_class = ChainsPagination
    queryset = Chain.objects.filter(hidden=False).prefetch_related("feature_set")
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["relevance", "name"]
    ordering = [
        "relevance",
        "name",
    ]


class ChainsDetailView(ScopedFeaturesMixin, RetrieveAPIView[Chain]):
    serializer_class = ChainSerializer
    queryset = Chain.objects.filter(hidden=False).prefetch_related("feature_set")

    @swagger_auto_schema(
        operation_id="Get chain by id"
    )  # type: ignore[untyped-decorator]
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)


class ChainsDetailViewByShortName(ScopedFeaturesMixin, RetrieveAPIView[Chain]):
    lookup_field = "short_name"
    serializer_class = ChainSerializer
    queryset = Chain.objects.filter(hidden=False).prefetch_related("feature_set")

    @swagger_auto_schema(
        operation_id="Get chain by shortName",
        operation_description="Warning: `shortNames` may contain characters that need to be URL encoded (i.e.: whitespaces)",  # noqa E501
    )  # type: ignore[untyped-decorator]
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)


class GasTokensListView(ListAPIView[GasToken]):
    serializer_class = GasTokenSerializer
    pagination_class = ChainsPagination

    def get_queryset(self) -> QuerySet[GasToken]:
        chain = get_object_or_404(Chain, pk=self.kwargs["pk"], hidden=False)
        return GasToken.objects.filter(chains=chain).order_by(
            "priority", "symbol", "id"
        )


class ChainsListViewV2(ScopedFeaturesMixin, ListAPIView[Chain]):
    """
    v2 endpoint that returns chain configs filtered by service.

    Features are filtered based on:
    - Service assignment (feature must be assigned to the service)
    - Scope (GLOBAL features apply to all chains, PER_CHAIN only to selected chains,
      EXCLUDE_CHAINS to all chains except the selected chains)
    """

    serializer_class = ChainSerializer
    pagination_class = ChainsPagination
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["relevance", "name"]
    ordering = ["relevance", "name"]

    def get_queryset(self) -> QuerySet[Chain]:
        self.feature_service = get_object_or_404(Service, key=self.kwargs["service_key"])
        return Chain.objects.filter(hidden=False).prefetch_related(
            Prefetch(
                "feature_set",
                queryset=Feature.objects.filter(
                    services=self.feature_service, scope=Feature.Scope.PER_CHAIN
                ).order_by("key"),
            )
        )

    @swagger_auto_schema(
        operation_id="Get chains by service"
    )  # type: ignore[untyped-decorator]
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)


class ChainsDetailViewV2(ScopedFeaturesMixin, RetrieveAPIView[Chain]):
    """
    v2 endpoint that returns a single chain config filtered by service.

    Features are filtered based on:
    - Service assignment (feature must be assigned to the service)
    - Scope (GLOBAL features apply to all chains, PER_CHAIN only to selected chains,
      EXCLUDE_CHAINS to all chains except the selected chains)
    """

    serializer_class = ChainSerializer
    queryset = Chain.objects.filter(hidden=False)

    def get_object(self) -> Chain:
        self.feature_service = get_object_or_404(Service, key=self.kwargs["service_key"])
        queryset = Chain.objects.filter(hidden=False).prefetch_related(
            Prefetch(
                "feature_set",
                queryset=Feature.objects.filter(
                    services=self.feature_service, scope=Feature.Scope.PER_CHAIN
                ).order_by("key"),
            )
        )
        return get_object_or_404(queryset, pk=self.kwargs["pk"])

    @swagger_auto_schema(
        operation_id="Get chain by id for service"
    )  # type: ignore[untyped-decorator]
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)
