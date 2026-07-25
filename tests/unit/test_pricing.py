"""Unit tests for the production pricing engine in app/pricing.py."""

import pytest
from app.pricing import PricingBreakdown, calculate_pricing_breakdown, extract_number


def test_extract_number() -> None:
    assert extract_number(42) == 42.0
    assert extract_number("150 sqm") == 150.0
    assert extract_number("3.5") == 3.5
    assert extract_number(None) == 0.0
    assert extract_number("") == 0.0


def test_moving_pricing_breakdown() -> None:
    service_details = {
        "distance": 10.0,
        "number_of_floors": 2,
        "elevator_available": False,
        "fragile_items": True,
    }
    pricing_rules = {
        "moving": {
            "base_fee": 80.0,
            "per_km": 1.2,
            "worker_fee": 35.0,
            "floor_fee": 15.0,
            "no_elevator_fee": 20.0,
            "fragile_items_fee": 25.0,
        },
        "tax": {"enabled": True, "vat_percentage": 19.0},
        "discounts": {"student": 10.0, "family": 15.0},
    }

    breakdown = calculate_pricing_breakdown(
        service_type="Moving",
        service_details=service_details,
        additional_notes="Handle fragile glass carefully",
        assigned_workers="Worker 1, Worker 2",
        discount_type="Student",
        pricing_rules=pricing_rules,
    )

    # Base: 80.0
    # Travel: 10 * 1.2 * 1.5 (return half) = 18.0
    # Labor: 2 workers * 35.0 = 70.0
    # Extra: Floor (2*15=30) + Elevator (20) + Fragile (25) = 75.0
    # Subtotal: 80 + 18 + 70 + 75 = 243.0
    assert breakdown.base_fee == 80.0
    assert breakdown.travel_cost == 18.0
    assert breakdown.labor_cost == 70.0
    assert breakdown.extra_charges == 75.0
    assert breakdown.subtotal == 243.0

    # Discount: 10% of 243.0 = 24.30
    assert breakdown.discount_type == "Student"
    assert breakdown.discount_percentage == 10.0
    assert abs(breakdown.discount - 24.30) < 1e-5

    # Net: 243.0 - 24.30 = 218.70
    # VAT: 19% of 218.70 = 41.553 -> 41.55
    # Total: 218.70 + 41.553 = 260.253
    res_dict = breakdown.to_dict()
    assert res_dict["base_fee"] == 80.0
    assert res_dict["labor_cost"] == 70.0
    assert res_dict["travel_cost"] == 18.0
    assert res_dict["extra_charges"] == 75.0
    assert res_dict["subtotal"] == 243.0
    assert res_dict["discount"] == 24.30
    assert res_dict["vat"] == 41.55
    assert res_dict["total"] == 260.25


def test_cleaning_pricing_breakdown() -> None:
    service_details = {
        "property_size": "100 sqm",
        "cleaning_type": "Deep Cleaning",
    }
    pricing_rules = {
        "cleaning": {
            "base_fee": 70.0,
            "per_size_unit": 0.40,
            "deep_cleaning_fee": 60.0,
        },
        "tax": {"enabled": True, "vat_percentage": 19.0},
    }

    breakdown = calculate_pricing_breakdown(
        service_type="Cleaning",
        service_details=service_details,
        pricing_rules=pricing_rules,
    )

    # Base: 70.0
    # Size: 100 * 0.40 = 40.0
    # Deep: 60.0
    # Subtotal: 70 + 40 + 60 = 170.0
    assert breakdown.base_fee == 70.0
    assert breakdown.labor_cost == 100.0  # size fee (40) + deep fee (60)
    assert breakdown.subtotal == 170.0
    assert breakdown.discount == 0.0


def test_kitchen_installation_pricing() -> None:
    service_details = {
        "kitchen_brand": "Custom Modular",
        "old_kitchen_removed": "Yes",
    }
    pricing_rules = {
        "kitchen_installation": {
            "base_fee": 250.0,
            "custom_kitchen_fee": 150.0,
            "old_kitchen_removal_fee": 120.0,
        }
    }

    breakdown = calculate_pricing_breakdown(
        service_type="Kitchen Installation",
        service_details=service_details,
        pricing_rules=pricing_rules,
    )

    # Base: 250.0
    # Labor: Custom (150) + Old removal (120) = 270.0
    # Subtotal: 520.0
    assert breakdown.base_fee == 250.0
    assert breakdown.labor_cost == 270.0
    assert breakdown.subtotal == 520.0


def test_furniture_assembly_pricing() -> None:
    service_details = {
        "furniture_quantity": "3 large wardrobes",
    }
    pricing_rules = {
        "furniture_assembly": {
            "base_fee": 60.0,
            "per_item_fee": 20.0,
            "large_item_fee": 15.0,
        }
    }

    breakdown = calculate_pricing_breakdown(
        service_type="Furniture Assembly",
        service_details=service_details,
        pricing_rules=pricing_rules,
    )

    # Base: 60.0
    # Per item: 3 * 20 = 60.0
    # Large item fee: 15.0
    # Subtotal: 135.0
    assert breakdown.base_fee == 60.0
    assert breakdown.labor_cost == 60.0
    assert breakdown.extra_charges == 15.0
    assert breakdown.subtotal == 135.0


def test_plumbing_emergency_pricing() -> None:
    service_details = {"emergency": True}
    pricing_rules = {
        "plumbing": {
            "base_fee": 90.0,
            "emergency_fee": 60.0,
        }
    }

    breakdown = calculate_pricing_breakdown(
        service_type="Plumbing",
        service_details=service_details,
        pricing_rules=pricing_rules,
    )

    # Base: 90.0, Emergency: 60.0 -> Subtotal: 150.0
    assert breakdown.base_fee == 90.0
    assert breakdown.extra_charges == 60.0
    assert breakdown.subtotal == 150.0


from unittest.mock import MagicMock
from app.routing_service import RoutingError
from app.tools import calculate_invoice, save_booking


def test_routing_service_integration_success() -> None:
    mock_routing = MagicMock()
    mock_routing.get_distance_km.return_value = 585.0

    service_details = {
        "from_address": "Berlin",
        "to_address": "Munich",
    }
    breakdown = calculate_pricing_breakdown(
        service_type="Moving",
        service_details=service_details,
        routing_service=mock_routing,
    )

    mock_routing.get_distance_km.assert_called_once_with("Berlin", "Munich")
    assert breakdown.travel_cost == 1053.0  # 585.0 * 1.2 * 1.5


def test_existing_numeric_distance_bypasses_routing() -> None:
    mock_routing = MagicMock()

    service_details = {
        "from_address": "Berlin",
        "to_address": "Munich",
        "distance": 10.0,
    }
    breakdown = calculate_pricing_breakdown(
        service_type="Moving",
        service_details=service_details,
        routing_service=mock_routing,
    )

    mock_routing.get_distance_km.assert_not_called()
    assert breakdown.travel_cost == 18.0  # 10.0 * 1.2 * 1.5


def test_routing_failure_handling() -> None:
    mock_routing = MagicMock()
    mock_routing.get_distance_km.side_effect = RoutingError("Google Maps API error")

    service_details = {
        "from_address": "UnknownStart",
        "to_address": "UnknownEnd",
    }

    with pytest.raises(RoutingError) as exc_info:
        calculate_pricing_breakdown(
            service_type="Moving",
            service_details=service_details,
            routing_service=mock_routing,
        )
    assert "Google Maps API error" in str(exc_info.value)


def test_berlin_to_munich_moving_quotation_invoice(tmp_path, monkeypatch) -> None:
    import shutil
    from pathlib import Path

    proj_root = Path(__file__).resolve().parent.parent.parent
    if (proj_root / "pricing_config.json").exists():
        shutil.copy(proj_root / "pricing_config.json", tmp_path / "pricing_config.json")
    if (proj_root / "pricing.json").exists():
        shutil.copy(proj_root / "pricing.json", tmp_path / "pricing.json")

    monkeypatch.chdir(tmp_path)
    mock_routing = MagicMock()
    mock_routing.get_distance_km.return_value = 585.0

    save_res = save_booking(
        customer_name="Dharani",
        phone_number="9678126527",
        service_type="Moving",
        preferred_date="2026-07-25",
        service_details={
            "from_address": "Berlin",
            "to_address": "Munich",
            "elevator_available": False,
            "number_of_floors": 0,
            "furniture_quantity": "2 bedrooms",
        },
    )
    assert save_res["status"] == "success"
    booking_id = save_res["booking_id"]

    inv_res = calculate_invoice(booking_id, routing_service=mock_routing)
    assert inv_res["status"] == "success"

    breakdown = inv_res["pricing_breakdown"]
    assert breakdown["travel_cost"] == 1053.0  # 585 km * 1.2 €/km * 1.5
    assert inv_res["charges"]["Distance Charge"] == 1053.0
    assert inv_res["subtotal"] > 700.0


from app.pricing import estimate_crew_size, calculate_service_charges


def test_crew_estimation_2_bedroom_move() -> None:
    details = {"furniture_quantity": "2 bedrooms"}
    crew = estimate_crew_size("Moving", details)
    assert crew == 2


def test_crew_estimation_3_bedroom_move() -> None:
    details = {"furniture_quantity": "3 bedrooms"}
    crew = estimate_crew_size("Moving", details)
    assert crew == 3


def test_crew_estimation_no_elevator_adjustment() -> None:
    details = {
        "furniture_quantity": "2 bedrooms",
        "number_of_floors": 2,
        "elevator_available": False,
    }
    crew = estimate_crew_size("Moving", details)
    assert crew == 3  # Base 2 + 1 (no elevator on floor 2)


def test_crew_estimation_floors_adjustment() -> None:
    details = {
        "furniture_quantity": "2 bedrooms",
        "number_of_floors": 3,
        "elevator_available": True,
    }
    crew = estimate_crew_size("Moving", details)
    assert crew == 3  # Base 2 + 1 (3 floors)


def test_assigned_workers_override_estimated_crew() -> None:
    details = {"furniture_quantity": "2 bedrooms"}
    assigned = "Worker 1, Worker 2, Worker 3, Worker 4"

    charges, base_fee, labor_cost, travel_cost, extra_charges, estimated_crew, estimated_duration = (
        calculate_service_charges("Moving", details, assigned_workers=assigned)
    )

    assert estimated_crew == 4
    assert labor_cost == 4 * 35.0  # 140.0
    assert charges["Workers"] == 140.0


from app.pricing import estimate_duration_hours


def test_duration_estimation_1_bedroom_move() -> None:
    details = {"furniture_quantity": "1 bedroom", "distance": 10.0}
    dur = estimate_duration_hours("Moving", details, distance_km=10.0)
    assert dur == 2.1  # 2.0 base + 0.1 travel


def test_duration_estimation_3_bedroom_move() -> None:
    details = {"furniture_quantity": "3 bedrooms", "distance": 10.0}
    dur = estimate_duration_hours("Moving", details, distance_km=10.0)
    assert dur == 4.6  # 4.5 base + 0.1 travel


def test_duration_estimation_local_vs_long_distance_move() -> None:
    details_local = {"furniture_quantity": "2 bedrooms", "distance": 10.0}
    details_long = {"furniture_quantity": "2 bedrooms", "distance": 585.0}

    dur_local = estimate_duration_hours("Moving", details_local, distance_km=10.0)
    dur_long = estimate_duration_hours("Moving", details_long, distance_km=585.0)

    assert dur_local == 3.1  # 3.0 base + 0.1 travel
    assert dur_long == 10.3  # 3.0 base + 7.3 travel (585/80)
    assert dur_long > dur_local + 5.0


def test_duration_estimation_no_elevator_adjustment() -> None:
    details = {
        "furniture_quantity": "2 bedrooms",
        "number_of_floors": 2,
        "elevator_available": False,
        "distance": 0.0,
    }
    dur = estimate_duration_hours("Moving", details)
    # 3.0 base + 0.5 travel + 0.5 (no elevator on floor 2) = 4.0
    assert dur == 4.0


def test_actual_duration_overrides_estimated_duration() -> None:
    details = {
        "furniture_quantity": "2 bedrooms",
        "actual_duration_hours": 8.0,
        "distance": 10.0,
    }
    dur = estimate_duration_hours("Moving", details, distance_km=10.0)
    assert dur == 8.0



