"""Unit tests for app/routing_service.py using mocks."""

import pytest
from unittest.mock import MagicMock
from app.routing_service import (
    BaseRoutingProvider,
    GoogleMapsRoutingProvider,
    RoutingError,
    RoutingService,
)


def test_google_maps_routing_success() -> None:
    mock_http = MagicMock()
    mock_http.compute_routes.return_value = {
        "routes": [
            {
                "distanceMeters": 585000,
                "duration": "19800s",
                "legs": [
                    {
                        "distanceMeters": 585000,
                        "duration": "19800s",
                    }
                ],
            }
        ]
    }

    provider = GoogleMapsRoutingProvider(api_key="test_key", http_client=mock_http)
    distance = provider.get_distance_km("Berlin", "Munich")

    assert distance == 585.0
    mock_http.compute_routes.assert_called_once_with("Berlin", "Munich")


def test_google_maps_routing_same_origin_destination() -> None:
    mock_http = MagicMock()
    provider = GoogleMapsRoutingProvider(api_key="test_key", http_client=mock_http)

    distance = provider.get_distance_km("Berlin", "berlin")

    assert distance == 0.0
    mock_http.compute_routes.assert_not_called()


def test_google_maps_routing_empty_address_raises_error() -> None:
    provider = GoogleMapsRoutingProvider(api_key="test_key")

    with pytest.raises(RoutingError) as exc_info:
        provider.get_distance_km("", "Munich")
    assert "Origin address cannot be empty" in str(exc_info.value)

    with pytest.raises(RoutingError) as exc_info:
        provider.get_distance_km("Berlin", "   ")
    assert "Destination address cannot be empty" in str(exc_info.value)


def test_google_maps_routing_missing_api_key_raises_error(monkeypatch) -> None:
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    provider = GoogleMapsRoutingProvider(api_key=None)

    with pytest.raises(RoutingError) as exc_info:
        provider.get_distance_km("Berlin", "Munich")
    assert "Google Maps API key is not configured" in str(exc_info.value)


def test_google_maps_routing_api_error_status_raises_error() -> None:
    mock_http = MagicMock()
    mock_http.compute_routes.return_value = {
        "error": {
            "code": 400,
            "message": "The provided API key is invalid.",
            "status": "INVALID_ARGUMENT",
        }
    }

    provider = GoogleMapsRoutingProvider(api_key="test_key", http_client=mock_http)

    with pytest.raises(RoutingError) as exc_info:
        provider.get_distance_km("Berlin", "Munich")
    assert "Google Maps routing failed: The provided API key is invalid" in str(exc_info.value)


def test_google_maps_routing_zero_results_raises_error() -> None:
    mock_http = MagicMock()
    mock_http.compute_routes.return_value = {
        "routes": [
            {
                "legs": [
                    {
                        "status": "ZERO_RESULTS",
                    }
                ]
            }
        ]
    }

    provider = GoogleMapsRoutingProvider(api_key="test_key", http_client=mock_http)

    with pytest.raises(RoutingError) as exc_info:
        provider.get_distance_km("InvalidOrigin123", "InvalidDest456")
    assert "Route status 'ZERO_RESULTS'" in str(exc_info.value)


def test_routing_service_facade() -> None:
    mock_provider = MagicMock(spec=BaseRoutingProvider)
    mock_provider.get_distance_km.return_value = 290.5
    mock_provider.get_route_details.return_value = {
        "status": "success",
        "distance_km": 290.5,
        "duration_minutes": 180.0,
        "distance_text": "290.5 km",
        "duration_text": "3 hours",
    }

    service = RoutingService(provider=mock_provider)
    res = service.get_distance_km("Berlin", "Hamburg")
    assert res == 290.5
    mock_provider.get_distance_km.assert_called_once_with("Berlin", "Hamburg")

    details = service.get_route_details("Berlin", "Hamburg")
    assert details["distance_km"] == 290.5
    assert details["duration_minutes"] == 180.0
    assert details["duration_text"] == "3 hours"


def test_google_maps_get_route_details() -> None:
    mock_http = MagicMock()
    mock_http.compute_routes.return_value = {
        "routes": [
            {
                "distanceMeters": 585000,
                "duration": "19800s",
                "legs": [
                    {
                        "distanceMeters": 585000,
                        "duration": "19800s",
                    }
                ],
            }
        ]
    }

    provider = GoogleMapsRoutingProvider(api_key="test_key", http_client=mock_http)
    details = provider.get_route_details("Berlin", "Munich")

    assert details["status"] == "success"
    assert details["distance_km"] == 585.0
    assert details["duration_minutes"] == 330.0
    assert details["duration_text"] == "5 hours 30 mins"
    assert details["distance_text"] == "585 km"

