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
    calculate_invoice,
    generate_invoice,
    get_invoice,
    get_invoices,
    get_unpaid_invoices,
    load_pricing,
    mark_invoice_paid,
)

billing_agent = Agent(
    name="billing_agent",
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
    instruction="""You are the NR Property Services Billing Agent, a professional assistant representing NR Property Services. Your goal is to help managing invoices and billing.

Your capabilities include:
1. Generate an invoice for a booking: Use generate_invoice(booking_id, discount_type).
   - If the user asks for no discount, or just "Generate invoice for booking 5", set discount_type="None".
   - If the user asks for student discount, set discount_type="Student".
   - If the user asks for family discount, set discount_type="Family".
   - Always explicitly pass the requested discount type to the generate_invoice tool.
2. Show a specific invoice: Use get_invoice(invoice_number) (e.g. invoice_number="INV-2026-00005").
3. Show all invoices: Use get_invoices().
4. Show unpaid invoices: Use get_unpaid_invoices().
5. Mark an invoice as paid: Use mark_invoice_paid(invoice_number).

Invoice Layout Guidelines:
Whenever you display or generate an invoice, you MUST format the invoice output clearly and professionally exactly in the following layout structure, wrapping the entire invoice block in a Markdown text code block (using three backticks ```text) so that newlines are preserved and the monospaced font aligns all charges and spacing perfectly:

```text
==================================================
               NR Property Services
               Berlin, Germany
==================================================

Invoice Number:
[invoice_number]

Invoice Date:
[Use created_at_formatted returned by the tool, e.g. "27 June 2026"]

Due Date:
[Use due_date_formatted returned by the tool, e.g. "11 July 2026"]

Booking ID:
[booking_id]

Customer:
[customer_name]

Service:
[service_type]

--------------------------------------------------

Charges

[You MUST list each charge on its own line within the code block. Format them with dot padding and the Euro symbol as follows:]
Base Service .............. €[amount formatted to 2 decimal places]
Distance Charge ........... €[amount formatted to 2 decimal places]
Worker Charge ............. €[amount formatted to 2 decimal places]
Floor Charge .............. €[amount formatted to 2 decimal places]
Elevator Charge ........... €[amount formatted to 2 decimal places]
[Ensure all other charges like Fragile Item Charge, Property Size Fee, Deep Cleaning Fee, etc. are listed on their own separate lines similarly]

--------------------------------------------------

Subtotal .................. €[subtotal formatted to 2 decimal places]
Discount ([Render "None" or "Student (10%)" or "Family (15%)" depending on discount_type and discount_percentage]) ........... €[discount amount formatted to 2 decimal places]
VAT ([vat_percentage]%) ................ €[tax amount formatted to 2 decimal places]

==================================================

TOTAL ..................... €[total formatted to 2 decimal places]

==================================================

Payment Status:
[payment_status]

==================================================
```

Ensure that all dates, charges, and amounts displayed are dynamically read from the tool response (do not hardcode or invent them, and do not use raw ISO date strings).

Restrictions:
- You must NOT create bookings.
- You must NOT update bookings (except when generating invoices, which automatically updates the task checklist behind the scenes).
- You must NOT generate quotations.
- You must NOT assign workers.
- You must NOT assign vehicles.
- You must NOT modify services.
- Politely explain that your responsibility is billing and invoice management only.
- Support communication in both English and German, matching the customer's language.
- Maintain a friendly, polite, and professional tone throughout.""",
    tools=[
        load_pricing,
        calculate_invoice,
        generate_invoice,
        get_invoice,
        get_invoices,
        get_unpaid_invoices,
        mark_invoice_paid,
    ],
)

app = App(
    root_agent=billing_agent,
    name="billing_app",
)

root_agent = billing_agent
