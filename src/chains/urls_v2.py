# SPDX-License-Identifier: FSL-1.1-MIT
from django.urls import URLPattern, path

from chains.serializers import ChainSerializer, InternalChainSerializer
from chains.views import ChainsDetailViewV2, ChainsListViewV2

app_name = "chains"


def _urlpatterns(serializer_class: type[ChainSerializer]) -> list[URLPattern]:
    return [
        path(
            "<slug:service_key>/",
            ChainsListViewV2.as_view(serializer_class=serializer_class),
            name="list",
        ),
        path(
            "<slug:service_key>/<int:pk>/",
            ChainsDetailViewV2.as_view(serializer_class=serializer_class),
            name="detail",
        ),
    ]


urlpatterns = _urlpatterns(ChainSerializer)
internal_urlpatterns = _urlpatterns(InternalChainSerializer)
