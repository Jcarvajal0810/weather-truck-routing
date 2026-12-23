from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from trips.container import services

from .presenters import present_place, present_plan
from .serializers import PlacesQuerySerializer, PlanTripSerializer


class HealthView(APIView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, _request: Request) -> Response:
        return Response({"status": "ok", "provider": settings.TRIPS_PROVIDER})


class PlacesView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "places"

    @extend_schema(
        parameters=[OpenApiParameter("q", str, required=True)], responses=OpenApiTypes.OBJECT
    )
    def get(self, request: Request) -> Response:
        query = PlacesQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        places = services().geocoding.search(query.validated_data["q"])
        return Response({"places": [present_place(p) for p in places]})


class PlanTripView(APIView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "plan"

    @extend_schema(request=PlanTripSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request) -> Response:
        body = PlanTripSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        wired = services()
        return Response(present_plan(wired.plan_trip(body.validated_data["trip"]), wired.demo))
