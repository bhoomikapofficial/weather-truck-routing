from __future__ import annotations

from django.core.cache import cache
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from common.errors import TripValidationError
from . import providers
from .serializers import TripRequestSerializer
from .services import analyze_trip


class AnalyzeThrottle(AnonRateThrottle):
    scope = "analyze"


class HealthView(APIView):
    authentication_classes = permission_classes = ()

    def get(self, request):
        return Response({"status": "ok"})


class AnalyzeTripView(APIView):
    authentication_classes = permission_classes = ()
    throttle_classes = [AnalyzeThrottle]

    def post(self, request):
        serializer = TripRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client = providers.tomtom_client()
        weather = providers.weather_client()
        result = analyze_trip(
            serializer.to_request(),
            geocoder=client,
            router=client,
            weather_fetch=weather.fetch,
            config=providers.analysis_config(),
        )
        return Response(result)


class LocationSuggestView(APIView):
    """Autocomplete proxy so the TomTom key never reaches the browser."""
    authentication_classes = permission_classes = ()

    def get(self, request):
        q = request.query_params.get("q", "").strip()
        if len(q) < 3:
            raise TripValidationError("Type at least 3 characters.", field="q")
        key = "suggest:" + q.lower()
        results = cache.get(key)
        if results is None:
            found = providers.tomtom_client().search(q, limit=5)
            results = [{"label": l.label, "lat": l.lat, "lng": l.lng} for l in found]
            cache.set(key, results, 600)
        return Response({"results": results})
