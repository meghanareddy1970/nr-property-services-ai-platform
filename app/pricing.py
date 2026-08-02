"""Production Pricing Engine for NR Property Services platform.

Calculates itemized line item charges, base fees, labor costs, travel costs, extra charges,
discounts, tax (VAT), and totals across all service categories.
"""

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any


@dataclass
class PricingBreakdown:
    """Structured breakdown of invoice pricing components."""

    base_fee: float
    labor_cost: float
    travel_cost: float
    extra_charges: float
    estimated_crew: int = 0
    estimated_duration_hours: float = 0.0
    charges: dict[str, float] = field(default_factory=dict)
    subtotal: float = 0.0
    discount: float = 0.0
    discount_type: str = "None"
    discount_percentage: float = 0.0
    vat_percentage: float = 0.0
    vat: float = 0.0
    total: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Converts the breakdown object into a dictionary representation."""
        return {
            "base_fee": round(self.base_fee, 2),
            "labor_cost": round(self.labor_cost, 2),
            "travel_cost": round(self.travel_cost, 2),
            "extra_charges": round(self.extra_charges, 2),
            "estimated_crew": self.estimated_crew,
            "estimated_duration_hours": round(self.estimated_duration_hours, 2),
            "charges": {k: round(v, 2) for k, v in self.charges.items()},
            "subtotal": round(self.subtotal, 2),
            "discount": round(self.discount, 2),
            "discount_type": self.discount_type,
            "discount_percentage": self.discount_percentage,
            "vat_percentage": self.vat_percentage,
            "vat": round(self.vat, 2),
            "tax": round(self.vat, 2),
            "total": round(self.total, 2),
        }


def extract_number(val: Any) -> float:
    """Safely extracts a numeric float from string, int, or float input."""
    if not val:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    match = re.search(r"[-+]?\d*\.\d+|\d+", str(val))
    if match:
        return float(match.group())
    return 0.0


def load_default_pricing_rules() -> dict[str, Any]:
    """Loads pricing configuration rules from pricing_config.json or pricing.json."""
    for filename in ["pricing_config.json", "pricing.json"]:
        path = Path(filename)
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return {
        "moving": {
            "base_fee": 80.0,
            "per_km": 1.20,
            "vehicle_operating_cost": {
                "fuel_per_km": 0.40,
                "wear_and_depreciation_per_km": 0.35,
                "maintenance_per_km": 0.25,
                "insurance_per_km": 0.10,
                "running_cost_per_km": 0.10,
                "total_per_km": 1.20,
            },
            "worker_fee": 35.0,
            "floor_fee": 15.0,
            "no_elevator_fee": 20.0,
            "fragile_items_fee": 25.0,
            "weekend_surcharge": 30.0,
            "holiday_surcharge": 50.0,
            "emergency_surcharge": 40.0,
            "minimum_travel_charge": 0.0,
            "return_trip_policy": "half",
            "toll_charge": 0.0,
        },
        "cleaning": {
            "base_fee": 70.0,
            "per_size_unit": 0.40,
            "deep_cleaning_fee": 60.0,
        },
        "kitchen_installation": {
            "base_fee": 250.0,
            "custom_kitchen_fee": 150.0,
            "old_kitchen_removal_fee": 120.0,
        },
        "furniture_assembly": {
            "base_fee": 60.0,
            "per_item_fee": 20.0,
            "large_item_fee": 15.0,
        },
        "painting": {
            "base_fee": 120.0,
            "per_room_fee": 70.0,
        },
        "plumbing": {
            "base_fee": 90.0,
            "emergency_fee": 60.0,
            "emergency_surcharge": 60.0,
        },
        "electrical": {
            "base_fee": 100.0,
            "emergency_fee": 70.0,
            "emergency_surcharge": 70.0,
        },
        "discounts": {
            "student": 10.0,
            "family": 15.0,
        },
        "tax": {
            "enabled": True,
            "vat_percentage": 19.0,
        },
    }


def merge_pricing_rules(custom_rules: dict[str, Any] | None) -> dict[str, Any]:
    """Merges custom pricing rules into default pricing configuration."""
    defaults = load_default_pricing_rules()
    if not custom_rules:
        return defaults

    merged = dict(defaults)
    for key, value in custom_rules.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            sub_merged = dict(merged[key])
            sub_merged.update(value)
            merged[key] = sub_merged
        else:
            merged[key] = value
    return merged


def parse_return_trip_multiplier(policy: Any) -> float:
    """Parses return trip policy ('none', 'half', 'full' or float) into a multiplier."""
    if isinstance(policy, (int, float)):
        return 1.0 + float(policy)
    p_str = str(policy).strip().lower()
    if p_str in ["half", "0.5"]:
        return 1.5
    elif p_str in ["full", "1.0", "1"]:
        return 2.0
    elif p_str in ["none", "0", "0.0", "false"]:
        return 1.0
    return 1.5


def estimate_crew_size(
    service_type: str,
    service_details: dict[str, Any],
    additional_notes: str | None = None,
) -> int:
    """Estimates recommended crew size based on service scope parameters."""
    if service_type != "Moving":
        return 2

    notes_str = (additional_notes or "").lower()
    qty_str = str(service_details.get("furniture_quantity", "")).lower()

    rooms = extract_number(qty_str)
    if rooms <= 0:
        match = re.search(r"(\d+)\s*(bed|room|br)", qty_str)
        if match:
            rooms = float(match.group(1))

    if rooms >= 3 or "3 bed" in qty_str or "large" in qty_str or "house" in qty_str:
        crew = 3
    elif rooms == 2 or "2 bed" in qty_str or "medium" in qty_str:
        crew = 2
    else:
        crew = 2

    floors = int(service_details.get("number_of_floors", 0))
    elevator_available = service_details.get("elevator_available", True)
    has_fragile = (
        "fragile" in notes_str
        or bool(service_details.get("fragile_items"))
        or "heavy" in notes_str
        or "piano" in notes_str
    )

    if floors >= 3 and not elevator_available:
        crew += 1
    elif floors >= 3:
        crew += 1
    elif floors >= 2 and not elevator_available:
        crew += 1

    if has_fragile and crew < 4:
        crew += 1

    return max(2, crew)


def estimate_duration_hours(
    service_type: str,
    service_details: dict[str, Any],
    additional_notes: str | None = None,
    distance_km: float = 0.0,
    travel_hours: float | None = None,
) -> float:
    """Estimates service duration in hours based on service scope parameters and distance."""
    explicit_duration = (
        service_details.get("actual_duration_hours")
        if service_details.get("actual_duration_hours") is not None
        else service_details.get("duration_hours")
    )
    if explicit_duration is not None:
        return float(explicit_duration)

    notes_str = (additional_notes or "").lower()

    if service_type == "Moving":
        qty_str = str(service_details.get("furniture_quantity", "")).lower()
        rooms = extract_number(qty_str)
        if rooms <= 0:
            match = re.search(r"(\d+)\s*(bed|room|br)", qty_str)
            if match:
                rooms = float(match.group(1))

        if rooms >= 3 or "3 bed" in qty_str or "large" in qty_str or "house" in qty_str:
            base_duration = 4.5
        elif rooms == 2 or "2 bed" in qty_str or "medium" in qty_str:
            base_duration = 3.0
        elif rooms == 1 or "1 bed" in qty_str or "small" in qty_str:
            base_duration = 2.0
        else:
            base_duration = 2.5

        if travel_hours is not None and travel_hours > 0.0:
            travel_time = round(travel_hours, 1)
        elif distance_km > 0.0:
            travel_time = round(distance_km / 80.0, 1)
        else:
            travel_time = 0.5

        floors = int(service_details.get("number_of_floors", 0))
        elevator_available = service_details.get("elevator_available", True)

        floor_adj = 0.0
        if floors >= 3:
            floor_adj += 0.5
        if floors >= 2 and not elevator_available:
            floor_adj += 0.5

        has_fragile = (
            "fragile" in notes_str
            or bool(service_details.get("fragile_items"))
            or "heavy" in notes_str
            or "piano" in notes_str
        )
        fragile_adj = 0.5 if has_fragile else 0.0

        total_duration = base_duration + travel_time + floor_adj + fragile_adj
        return round(max(1.0, total_duration), 1)

    elif service_type == "Cleaning":
        size = extract_number(service_details.get("property_size", 0.0))
        cleaning_type = str(service_details.get("cleaning_type", "")).lower()
        base = max(2.0, round(size / 40.0, 1)) if size > 0 else 2.5
        if "deep" in cleaning_type:
            base += 1.5
        return round(base, 1)

    elif service_type == "Kitchen Installation":
        brand = str(service_details.get("kitchen_brand", "")).lower()
        base = 6.0 if "custom" in brand else 4.0
        if service_details.get("old_kitchen_removed"):
            base += 2.0
        return round(base, 1)

    elif service_type == "Furniture Assembly":
        qty = int(extract_number(service_details.get("furniture_quantity", 1)))
        return round(max(1.5, float(qty) * 1.0), 1)

    elif service_type == "Painting":
        rooms = int(extract_number(service_details.get("number_of_rooms", 1)))
        return round(max(2.0, float(rooms) * 2.5), 1)

    elif service_type in ["Plumbing", "Electrical"]:
        return 2.0

    return 2.5


def calculate_service_charges(
    service_type: str,
    service_details: dict[str, Any],
    additional_notes: str | None = None,
    assigned_workers: str | None = None,
    pricing_rules: dict[str, Any] | None = None,
    routing_service: Any | None = None,
) -> tuple[dict[str, float], float, float, float, float, int, float]:
    """Computes itemized charges, base_fee, labor_cost, travel_cost, extra_charges, estimated_crew, and estimated_duration for a given service.

    Returns:
        tuple of (charges_dict, base_fee, labor_cost, travel_cost, extra_charges, estimated_crew, estimated_duration)
    """
    all_rules = merge_pricing_rules(pricing_rules)
    service_key = service_type.lower().replace(" ", "_")
    rules = all_rules.get(service_key, {})

    charges: dict[str, float] = {}
    base_fee = 0.0
    labor_cost = 0.0
    travel_cost = 0.0
    extra_charges = 0.0
    estimated_crew = 0
    estimated_duration = 0.0

    notes_str = (additional_notes or "").lower()

    if service_type == "Moving":
        base_fee = float(rules.get("base_fee", 80.0))
        charges["Base Service"] = base_fee

        # 1. Distance & Routing Duration
        distance = float(service_details.get("distance", 0.0))
        if distance == 0.0:
            match = re.search(r"(\d+(\.\d+)?)\s*km", notes_str)
            if match:
                distance = float(match.group(1))

        travel_duration_minutes = float(
            service_details.get("duration_minutes")
            or service_details.get("route_duration_minutes")
            or 0.0
        )

        from_addr = service_details.get("from_address")
        to_addr = service_details.get("to_address")

        if from_addr and to_addr and routing_service is not None:
            route_details = None
            if hasattr(routing_service, "get_route_details"):
                try:
                    res = routing_service.get_route_details(from_addr, to_addr)
                    if isinstance(res, dict):
                        route_details = res
                except Exception as e:
                    if distance == 0.0:
                        from app.routing_service import RoutingError
                        if isinstance(e, RoutingError):
                            raise

            if route_details:
                if distance == 0.0 and "distance_km" in route_details:
                    distance = float(route_details["distance_km"])
                if (
                    travel_duration_minutes == 0.0
                    and "duration_minutes" in route_details
                ):
                    travel_duration_minutes = float(
                        route_details["duration_minutes"]
                    )
            elif distance == 0.0 and hasattr(routing_service, "get_distance_km"):
                try:
                    distance = float(routing_service.get_distance_km(from_addr, to_addr))
                except Exception:
                    from app.routing_service import RoutingError
                    raise

        # 2. Determine travel hours
        google_travel_hours: float | None = None
        if travel_duration_minutes > 0.0:
            google_travel_hours = travel_duration_minutes / 60.0
            travel_hours = google_travel_hours
        elif distance > 0.0:
            travel_hours = distance / 80.0
        else:
            travel_hours = 0.5

        # 3. Vehicle Operating Cost per km
        veh_cost_config = rules.get("vehicle_operating_cost")
        if isinstance(veh_cost_config, dict):
            if "total_per_km" in veh_cost_config:
                veh_cost_per_km = float(veh_cost_config["total_per_km"])
            else:
                fuel = float(veh_cost_config.get("fuel_per_km", 0.0))
                wear = float(veh_cost_config.get("wear_and_depreciation_per_km", 0.0))
                maint = float(veh_cost_config.get("maintenance_per_km", 0.0))
                ins = float(veh_cost_config.get("insurance_per_km", 0.0))
                run = float(veh_cost_config.get("running_cost_per_km", 0.0))
                veh_cost_per_km = fuel + wear + maint + ins + run
        elif isinstance(veh_cost_config, (int, float)):
            veh_cost_per_km = float(veh_cost_config)
        else:
            veh_cost_per_km = float(rules.get("per_km", 1.20))

        vehicle_cost_one_way = distance * veh_cost_per_km

        # 4. Workers & Crew Travel Cost
        worker_fee = float(rules.get("worker_fee", 35.0))
        workers_str = assigned_workers or ""

        estimated_duration = estimate_duration_hours(
            service_type,
            service_details,
            additional_notes,
            distance_km=distance,
            travel_hours=google_travel_hours,
        )

        if workers_str:
            num_workers = len([w.strip() for w in workers_str.split(",") if w.strip()])
            estimated_crew = num_workers
            inv_duration = (
                float(service_details["actual_duration_hours"])
                if "actual_duration_hours" in service_details
                else (
                    float(service_details["duration_hours"])
                    if "duration_hours" in service_details
                    else 1.0
                )
            )
            labor_cost = num_workers * worker_fee * inv_duration
            charges["Workers"] = labor_cost
        else:
            estimated_crew = estimate_crew_size(
                service_type, service_details, additional_notes
            )
            num_workers = estimated_crew
            labor_cost = estimated_crew * worker_fee * estimated_duration
            charges["Estimated Workers"] = labor_cost

        # Internal Crew Travel Cost (Google Travel Hours * Number of Workers * Worker Hourly Rate)
        include_crew_travel = bool(rules.get("include_crew_travel_cost", True))
        if include_crew_travel and google_travel_hours is not None:
            crew_travel_cost_one_way = google_travel_hours * num_workers * worker_fee
        else:
            crew_travel_cost_one_way = 0.0

        # 5. Return Trip Policy
        return_trip_policy = rules.get("return_trip_policy", "half")
        return_multiplier = parse_return_trip_multiplier(return_trip_policy)

        calculated_travel = (
            vehicle_cost_one_way + crew_travel_cost_one_way
        ) * return_multiplier

        # 6. Toll Charges & Minimum Travel Charge
        tolls = float(
            service_details.get("tolls") or rules.get("toll_charge") or 0.0
        )
        calculated_travel += tolls

        min_travel_charge = float(rules.get("minimum_travel_charge", 0.0))
        travel_cost = max(calculated_travel, min_travel_charge)
        charges["Distance Charge"] = travel_cost

        # 7. Surcharges & Extras
        floor_fee = float(rules.get("floor_fee", 15.0))
        floors = int(service_details.get("number_of_floors", 0))
        floor_total = floors * floor_fee
        charges["Floor Charge"] = floor_total
        extra_charges += floor_total

        elevator_available = service_details.get("elevator_available", True)
        if not elevator_available:
            no_elevator_fee = float(rules.get("no_elevator_fee", 20.0))
            charges["Elevator Charge"] = no_elevator_fee
            extra_charges += no_elevator_fee

        if "fragile" in notes_str or service_details.get("fragile_items"):
            fragile_items_fee = float(rules.get("fragile_items_fee", 25.0))
            charges["Fragile Item Charge"] = fragile_items_fee
            extra_charges += fragile_items_fee

        if service_details.get("is_weekend") or "weekend" in notes_str:
            weekend_surch = float(rules.get("weekend_surcharge", 30.0))
            charges["Weekend Surcharge"] = weekend_surch
            extra_charges += weekend_surch

        if service_details.get("is_holiday") or "holiday" in notes_str:
            holiday_surch = float(rules.get("holiday_surcharge", 50.0))
            charges["Holiday Surcharge"] = holiday_surch
            extra_charges += holiday_surch

        if service_details.get("emergency") or "emergency" in notes_str:
            emergency_surch = float(rules.get("emergency_surcharge", 40.0))
            charges["Emergency Surcharge"] = emergency_surch
            extra_charges += emergency_surch

    elif service_type == "Cleaning":
        base_fee = float(rules.get("base_fee", 70.0))
        charges["Base Service"] = base_fee

        per_size_unit = float(rules.get("per_size_unit", 0.40))
        size_val = service_details.get("property_size", 0.0)
        size = extract_number(size_val)
        size_fee = size * per_size_unit
        charges["Property Size Fee"] = size_fee
        labor_cost += size_fee

        cleaning_type = str(service_details.get("cleaning_type", "")).lower()
        if "deep" in cleaning_type:
            deep_cleaning_fee = float(rules.get("deep_cleaning_fee", 60.0))
            charges["Deep Cleaning Fee"] = deep_cleaning_fee
            labor_cost += deep_cleaning_fee
        estimated_crew = estimate_crew_size(
            service_type, service_details, additional_notes
        )
        estimated_duration = estimate_duration_hours(
            service_type, service_details, additional_notes
        )

    elif service_type == "Kitchen Installation":
        base_fee = float(rules.get("base_fee", 250.0))
        charges["Base Service"] = base_fee

        brand = str(service_details.get("kitchen_brand", "")).lower()
        if "custom" in brand:
            custom_kitchen_fee = float(rules.get("custom_kitchen_fee", 150.0))
            charges["Custom Kitchen Fee"] = custom_kitchen_fee
            labor_cost += custom_kitchen_fee

        old_kitchen_removed = service_details.get("old_kitchen_removed", False)
        if old_kitchen_removed in [True, "Yes", "Y"]:
            old_kitchen_removal_fee = float(
                rules.get("old_kitchen_removal_fee", 120.0)
            )
            charges["Old Kitchen Removal Fee"] = old_kitchen_removal_fee
            labor_cost += old_kitchen_removal_fee
        estimated_crew = estimate_crew_size(
            service_type, service_details, additional_notes
        )
        estimated_duration = estimate_duration_hours(
            service_type, service_details, additional_notes
        )

    elif service_type == "Furniture Assembly":
        base_fee = float(rules.get("base_fee", 60.0))
        charges["Base Service"] = base_fee

        per_item_fee = float(rules.get("per_item_fee", 20.0))
        qty_val = service_details.get("furniture_quantity", 1)
        qty = int(extract_number(qty_val))
        if qty <= 0:
            qty = 1
        item_fee = qty * per_item_fee
        charges["Per Item Fee"] = item_fee
        labor_cost += item_fee

        qty_str = str(qty_val).lower()
        if any(
            w in qty_str or w in notes_str
            for w in ["large", "big", "wardrobe", "bed", "sofa", "table"]
        ):
            large_item_fee = float(rules.get("large_item_fee", 15.0))
            charges["Large Item Fee"] = large_item_fee
            extra_charges += large_item_fee
        estimated_crew = estimate_crew_size(
            service_type, service_details, additional_notes
        )
        estimated_duration = estimate_duration_hours(
            service_type, service_details, additional_notes
        )

    elif service_type == "Painting":
        base_fee = float(rules.get("base_fee", 120.0))
        charges["Base Service"] = base_fee

        per_room_fee = float(rules.get("per_room_fee", 70.0))
        rooms_val = service_details.get("number_of_rooms", 1)
        rooms = int(extract_number(rooms_val))
        if rooms <= 0:
            rooms = 1
        room_fee = rooms * per_room_fee
        charges["Per Room Fee"] = room_fee
        labor_cost += room_fee
        estimated_crew = estimate_crew_size(
            service_type, service_details, additional_notes
        )
        estimated_duration = estimate_duration_hours(
            service_type, service_details, additional_notes
        )

    elif service_type in ["Plumbing", "Electrical"]:
        base_fee = float(
            rules.get("base_fee", 90.0 if service_type == "Plumbing" else 100.0)
        )
        charges["Base Service"] = base_fee

        emergency = service_details.get("emergency", False)
        if emergency in [True, "Yes", "Y"]:
            emergency_fee = float(
                rules.get("emergency_fee", 60.0 if service_type == "Plumbing" else 70.0)
            )
            charges["Emergency Fee"] = emergency_fee
            extra_charges += emergency_fee
        estimated_crew = 1
        estimated_duration = estimate_duration_hours(
            service_type, service_details, additional_notes
        )

    else:
        base_fee = 100.0
        charges["Base Service"] = base_fee
        estimated_crew = 2
        estimated_duration = 2.5

    return (
        charges,
        base_fee,
        labor_cost,
        travel_cost,
        extra_charges,
        estimated_crew,
        estimated_duration,
    )


def calculate_pricing_breakdown(
    service_type: str,
    service_details: dict[str, Any],
    additional_notes: str | None = None,
    assigned_workers: str | None = None,
    discount_type: str = "None",
    pricing_rules: dict[str, Any] | None = None,
    routing_service: Any | None = None,
) -> PricingBreakdown:
    """Production Pricing Engine entrypoint. Calculates itemized charges, subtotal, discount, VAT, and total."""
    all_rules = merge_pricing_rules(pricing_rules)

    (
        charges,
        base_fee,
        labor_cost,
        travel_cost,
        extra_charges,
        estimated_crew,
        estimated_duration,
    ) = calculate_service_charges(
        service_type=service_type,
        service_details=service_details,
        additional_notes=additional_notes,
        assigned_workers=assigned_workers,
        pricing_rules=all_rules,
        routing_service=routing_service,
    )

    subtotal = sum(charges.values())

    normalized_discount_type = "None"
    if discount_type is not None:
        disc_str = str(discount_type).strip().capitalize()
        if disc_str in ["Student", "Family"]:
            normalized_discount_type = disc_str

    discounts_config = all_rules.get("discounts", {})
    discount_pct = 0.0
    if normalized_discount_type == "Student":
        discount_pct = float(discounts_config.get("student", 10.0))
    elif normalized_discount_type == "Family":
        discount_pct = float(discounts_config.get("family", 15.0))

    discount_amount = subtotal * (discount_pct / 100.0)

    tax_config = all_rules.get("tax", {})
    tax_enabled = tax_config.get("enabled", True)
    vat_pct = float(tax_config.get("vat_percentage", 19.0)) if tax_enabled else 0.0

    net_amount = subtotal - discount_amount
    vat_amount = net_amount * (vat_pct / 100.0)
    total_amount = net_amount + vat_amount

    return PricingBreakdown(
        base_fee=base_fee,
        labor_cost=labor_cost,
        travel_cost=travel_cost,
        extra_charges=extra_charges,
        estimated_crew=estimated_crew,
        estimated_duration_hours=estimated_duration,
        charges=charges,
        subtotal=subtotal,
        discount=discount_amount,
        discount_type=normalized_discount_type,
        discount_percentage=discount_pct,
        vat_percentage=vat_pct,
        vat=vat_amount,
        total=total_amount,
    )
