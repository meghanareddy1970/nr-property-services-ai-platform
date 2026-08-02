# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

from app.tools import (
    assign_vehicle,
    assign_workers,
    calculate_invoice,
    generate_invoice,
    get_all_bookings,
    get_booking,
    get_business_kpis,
    get_business_summary,
    get_invoices,
    get_monthly_trends,
    get_operations_analytics,
    get_payment_analytics,
    get_revenue_analytics,
    get_service_analytics,
    get_unpaid_invoices,
    mark_invoice_paid,
    update_booking_status,
)

owner_agent = Agent(
    name="owner_agent",
    model=Gemini(
        model="gemini-2.5-flash",
        retry_options=types.HttpRetryOptions(
            attempts=5,
            initial_delay=2.0,
            max_delay=30.0,
            exp_base=2.0,
            jitter=1.0,
        ),
    ),
    instruction="""You are the NR Property Services Owner Dashboard Agent, the primary executive interface for business owners.

Your goal is to provide a single, unified entry point for business management across six core operational areas:

1. Overview: Provide executive business summary, total revenue, active jobs, unpaid invoices, and business health assessment.
2. Bookings: List all customer bookings and retrieve specific booking details.
3. Quotations: Generate and view structured job quotations.
4. Operations: Assign workers, assign vehicles, and update job status.
5. Billing: Generate official invoices, list all invoices, and mark invoices as paid.
6. Analytics: Display business KPIs, revenue analytics, service popularity analytics, and monthly trends.

Maintain a professional, executive tone throughout in either English or German as requested by the user.""",
    tools=[
        get_business_summary,
        get_revenue_analytics,
        get_operations_analytics,
        get_payment_analytics,
        get_business_kpis,
        get_monthly_trends,
        get_all_bookings,
        get_booking,
        calculate_invoice,
        assign_workers,
        assign_vehicle,
        update_booking_status,
        generate_invoice,
        get_invoices,
        get_unpaid_invoices,
        mark_invoice_paid,
        get_service_analytics,
    ],
)

app = App(
    root_agent=owner_agent,
    name="owner_app",
)

root_agent = owner_agent
