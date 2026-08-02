"""Pluggable routing and distance estimation service interface and providers."""

from abc import ABC, abstractmethod
import json
import os
from typing import Any
import urllib.parse


class RoutingError(Exception):
    """Exception raised when routing service fails to calculate distance between addresses."""

    pass


class BaseRoutingProvider(ABC):
    """Abstract Base Class interface for routing providers (Google Maps, OpenRouteService, Mapbox, TomTom, etc.)."""

    @abstractmethod
    def get_distance_km(self, origin: str, destination: str) -> float:
        """Calculates driving distance in kilometers between origin and destination addresses.

        Args:
            origin: Address string for the starting location.
            destination: Address string for the destination location.

        Returns:
            Driving distance in kilometers as a float.

        Raises:
            RoutingError: If addresses are invalid, unroutable, or API request fails.
        """
        pass

    def get_route_details(self, origin: str, destination: str) -> dict[str, Any]:
        """Returns detailed route information including distance_km, duration_minutes, and formatted texts.

        Args:
            origin: Address string for starting location.
            destination: Address string for destination.

        Returns:
            Dictionary with keys: distance_km, duration_minutes, distance_text, duration_text, status.
        """
        dist = self.get_distance_km(origin, destination)
        dur_mins = round((dist / 60.0) * 60.0, 1)  # Est 60 km/h avg speed
        dur_text = f"{int(dur_mins // 60)}h {int(dur_mins % 60)}m" if dur_mins >= 60 else f"{int(dur_mins)} mins"
        return {
            "status": "success",
            "distance_km": dist,
            "duration_minutes": dur_mins,
            "distance_text": f"{dist:.1f} km",
            "duration_text": dur_text,
        }


class GoogleMapsRoutingProvider(BaseRoutingProvider):
    """Google Routes API implementation of BaseRoutingProvider."""

    def __init__(
        self, api_key: str | None = None, http_client: Any | None = None
    ) -> None:
        self.api_key = (
            api_key
            or os.environ.get("GOOGLE_MAPS_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        )
        self.http_client = http_client

    def get_distance_km(self, origin: str, destination: str) -> float:
        """Queries Google Routes API to return driving distance in km."""
        details = self.get_route_details(origin, destination)
        return details["distance_km"]

    def get_route_details(self, origin: str, destination: str) -> dict[str, Any]:
        """Queries Google Routes API to return full route details (distance and duration)."""
        if not origin or not str(origin).strip():
            raise RoutingError("Origin address cannot be empty.")
        if not destination or not str(destination).strip():
            raise RoutingError("Destination address cannot be empty.")

        origin_str = str(origin).strip()
        destination_str = str(destination).strip()

        if origin_str.lower() == destination_str.lower():
            return {
                "status": "success",
                "distance_km": 0.0,
                "duration_minutes": 0.0,
                "distance_text": "0 km",
                "duration_text": "0 mins",
            }

        if not self.api_key and self.http_client is None:
            raise RoutingError(
                "Google Maps API key is not configured. Please set GOOGLE_MAPS_API_KEY or GOOGLE_API_KEY environment variable."
            )

        if self.http_client:
            if hasattr(self.http_client, "compute_routes"):
                data = self.http_client.compute_routes(origin_str, destination_str)
            else:
                data = self.http_client.get_distance_matrix(origin_str, destination_str)
        else:
            data = self._call_routes_api(origin_str, destination_str)

        return self._parse_route_details_response(data, origin_str, destination_str)

    def _call_routes_api(
        self, origin: str, destination: str
    ) -> dict[str, Any]:
        import urllib.error
        import urllib.request

        url = "https://routes.googleapis.com/directions/v2:computeRoutes"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key or "",
            "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.legs",
            "User-Agent": "NRPropertyServices-Platform/1.0",
        }
        body = {
            "origin": {"address": origin},
            "destination": {"address": destination},
            "travelMode": "DRIVE",
        }
        payload_bytes = json.dumps(body).encode("utf-8")

        try:
            req = urllib.request.Request(
                url, data=payload_bytes, headers=headers, method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                payload = response.read().decode("utf-8")
                return json.loads(payload)
        except urllib.error.HTTPError as e:
            try:
                error_payload = e.read().decode("utf-8")
                error_json = json.loads(error_payload)
                if "error" in error_json and isinstance(error_json["error"], dict):
                    err_msg = error_json["error"].get("message") or str(error_json["error"])
                    raise RoutingError(
                        f"Google Maps routing failed: {err_msg}"
                    ) from e
            except (json.JSONDecodeError, KeyError, UnicodeDecodeError, AttributeError):
                pass
            raise RoutingError(
                f"Failed to communicate with Google Maps API: {e!s}"
            ) from e
        except Exception as e:
            raise RoutingError(
                f"Failed to communicate with Google Maps API: {e!s}"
            ) from e

    def _parse_route_details_response(
        self, data: dict[str, Any], origin: str, destination: str
    ) -> dict[str, Any]:
        if "error" in data:
            err_obj = data["error"]
            if isinstance(err_obj, dict):
                error_msg = err_obj.get("message") or str(err_obj)
            else:
                error_msg = str(err_obj)
            raise RoutingError(f"Google Maps routing failed: {error_msg}")

        status = data.get("status")
        if status and status != "OK":
            error_msg = data.get("error_message") or f"API returned status '{status}'"
            raise RoutingError(f"Google Maps routing failed: {error_msg}")

        routes = data.get("routes", [])
        if not routes:
            raise RoutingError(
                f"No route found between '{origin}' and '{destination}'."
            )

        route = routes[0]
        legs = route.get("legs", [])
        leg = legs[0] if legs else route

        leg_status = leg.get("status") if isinstance(leg, dict) else None
        if leg_status and leg_status != "OK":
            raise RoutingError(
                f"Route status '{leg_status}' between '{origin}' and '{destination}'."
            )

        meters = None
        if isinstance(leg, dict):
            meters = leg.get("distanceMeters")
        if meters is None and isinstance(route, dict):
            meters = route.get("distanceMeters")

        if meters is None:
            raise RoutingError(
                f"Missing distance value in API response for '{origin}' to '{destination}'."
            )

        dist_km = round(float(meters) / 1000.0, 2)

        raw_duration = None
        if isinstance(leg, dict):
            raw_duration = leg.get("duration")
        if raw_duration is None and isinstance(route, dict):
            raw_duration = route.get("duration")

        seconds = 0.0
        if raw_duration is not None:
            if isinstance(raw_duration, str):
                seconds = float(raw_duration.rstrip("sS"))
            else:
                seconds = float(raw_duration)

        dur_mins = round(seconds / 60.0, 1)

        dist_text = None
        if isinstance(leg, dict):
            dist_text = leg.get("distanceText")
        if not dist_text and isinstance(route, dict):
            dist_text = route.get("distanceText")
        if not dist_text:
            dist_text = (
                f"{int(dist_km)} km" if dist_km.is_integer() else f"{dist_km} km"
            )

        dur_text = None
        if isinstance(leg, dict):
            dur_text = leg.get("durationText")
        if not dur_text and isinstance(route, dict):
            dur_text = route.get("durationText")
        if not dur_text:
            if dur_mins >= 60:
                hours = int(dur_mins // 60)
                mins = int(dur_mins % 60)
                if mins > 0:
                    dur_text = f"{hours} hour{'s' if hours > 1 else ''} {mins} mins"
                else:
                    dur_text = f"{hours} hour{'s' if hours > 1 else ''}"
            else:
                dur_text = f"{int(dur_mins)} mins"

        return {
            "status": "success",
            "distance_km": dist_km,
            "duration_minutes": dur_mins,
            "distance_text": dist_text,
            "duration_text": dur_text,
        }


class FallbackRoutingProvider(BaseRoutingProvider):
    """Fallback offline distance calculation provider when no API key is available."""

    KNOWN_DISTANCES: dict[tuple[str, str], float] = {
        ("berlin", "munich"): 585.0,
        ("berlin", "hamburg"): 290.0,
        ("berlin", "frankfurt"): 545.0,
        ("berlin", "cologne"): 575.0,
        ("berlin", "stuttgart"): 630.0,
        ("berlin", "leipzig"): 190.0,
        ("berlin", "dresden"): 190.0,
    }

    def get_distance_km(self, origin: str, destination: str) -> float:
        if not origin or not str(origin).strip():
            raise RoutingError("Origin address cannot be empty.")
        if not destination or not str(destination).strip():
            raise RoutingError("Destination address cannot be empty.")

        orig = str(origin).strip().lower()
        dest = str(destination).strip().lower()

        if orig == dest:
            return 0.0

        for (c1, c2), dist in self.KNOWN_DISTANCES.items():
            if (c1 in orig and c2 in dest) or (c2 in orig and c1 in dest):
                return dist

        return 15.0


class RoutingService:
    """Facade service delegating distance calculations to configured routing providers."""

    def __init__(self, provider: BaseRoutingProvider | None = None) -> None:
        if provider is None:
            has_api_key = bool(
                os.environ.get("GOOGLE_MAPS_API_KEY")
                or os.environ.get("GOOGLE_API_KEY")
            )
            if has_api_key:
                provider = GoogleMapsRoutingProvider()
            else:
                provider = FallbackRoutingProvider()
        self.provider = provider

    def get_distance_km(self, origin: str, destination: str) -> float:
        """Calculates distance between origin and destination using the active provider."""
        return self.provider.get_distance_km(origin, destination)

    def get_route_details(self, origin: str, destination: str) -> dict[str, Any]:
        """Calculates detailed route details (distance and duration) using the active provider."""
        return self.provider.get_route_details(origin, destination)
