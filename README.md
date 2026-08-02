# NR Property Services — Multi-Agent AI Operations Platform

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Framework](https://img.shields.io/badge/AI_Framework-Google_ADK_v2-4285F4.svg)](https://github.com/google-genai/adk-docs)
[![LLM](https://img.shields.io/badge/LLM-Gemini_2.5_%2F_3.5_Flash-8E75B5.svg)](https://deepmind.google/technologies/gemini/)
[![FastAPI](https://img.shields.io/badge/Web_Server-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![Tests](https://img.shields.io/badge/Tests-146%20Passed-brightgreen.svg)](tests/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

AI-powered multi-agent business management platform for moving and home services, built with Google ADK, FastAPI, Gemini, RAG, and Google Cloud Run.

## Live Demo

The system combines **Google ADK multi-agent orchestration**, **FastAPI web services**, **ChromaDB vector retrieval (RAG)**, **ReportLab document generation**, and **Google Maps API distance routing** into a cohesive solution for both customers and business executives.

---

## Application Screenshots

### Customer Portal

![Customer Portal](assets/screenshots/customer-portal.png)

### Owner Dashboard

![Owner Dashboard](assets/screenshots/owner-dashboard.png)

### Booking Management

![Booking Management](assets/screenshots/bookings.png)

### Booking Details

![Booking Details](assets/screenshots/booking-details.png)

### Generated Documents

![Generated Documents](assets/screenshots/generated-documents.png)

### Analytics

![Analytics](assets/screenshots/analytics.png)

---

## Table of Contents

- [Overview](#overview)
- [Live Demo](#live-demo)
- [Key Features](#key-features)
- [Architecture Overview](#architecture-overview)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [AI Agent Architecture](#ai-agent-architecture)
- [RAG Pipeline](#rag-pipeline)
- [Installation](#installation)
- [Environment Setup & Variables](#environment-setup--variables)
- [Running the Application](#running-the-application)
- [Running Tests](#running-tests)
- [Deployment Guide](#deployment-guide)
- [Security Notice](#security-notice)
- [Future Improvements](#future-improvements)
- [Contributors](#contributors)
- [License](#license)

---

## Overview

NR Property Services is a multi-agent AI platform built with Google ADK, FastAPI, and Gemini models to automate customer intake, quotation generation, operations management, billing, analytics, and knowledge-based customer support for a home services business.

The platform combines conversational AI with operational workflows, enabling customers to request services while providing business owners with tools for scheduling, invoicing, analytics, and multilingual customer support.

---

## Key Features

### 🛒 Customer-Facing Capabilities
- **Multi-Service Conversational Intake**: Interactive step-by-step AI intake agent that validates phone numbers, addresses, room counts, dates, and service specifics.
- **Instant Quotation Engine**: Live pricing calculator based on base rates, labor hours, property sizes, distance, and optional add-ons.
- **Geographic Distance Routing**: Integration with Google Maps Places Autocomplete and Google Routes API with built-in fallback estimation (`app/routing_service.py`).
- **Bilingual Support (i18n)**: Seamless English (`en`) and German (`de`) localization across UI templates and agent responses via locale cookies (`locales/en.json`, `locales/de.json`).

### 📊 Executive Owner Dashboard
- **Executive Overview**: High-level KPIs displaying total revenue, active jobs, unpaid invoices, and real-time **Business Health** status (`Healthy`, `Attention`, `Critical`).
- **Resource Allocation**: Worker assignment and vehicle dispatch management for confirmed bookings.
- **Operational Task Checklist**: 8-step lifecycle tracking (`workers_assigned`, `vehicle_assigned`, `customer_confirmed`, `materials_prepared`, `team_dispatched`, `work_started`, `work_completed`, `invoice_generated`).
- **Invoicing & German VAT**: Automated invoice generation with discount rules (Student 10%, Family 15%), 19% VAT calculation, and payment status updates.
- **PDF Document Engine**: ReportLab-powered generation of official PDF Quotations and Invoices saved in `generated_documents/`.
- **Business Intelligence & Analytics**: Visual revenue analytics, monthly trend tracking, service popularity metrics, and payment collection rates.

### 📚 Knowledge Base & Customer Support (RAG)
- **Policy & Guideline Q&A**: RAG-backed retrieval of company policies, cancellation terms, insurance coverage, service preparation guidelines, and FAQs.

---

## Architecture Overview

The system uses a layered architecture separating web presentation, agent orchestration, domain services, and data persistence.

```mermaid
flowchart TD
    subgraph Presentation ["Presentation Layer"]
        CustomerUI["Customer UI (Jinja2 / HTMX)"]
        OwnerUI["Owner Dashboard UI (FastAPI)"]
    end

    subgraph Agents ["Google ADK Multi-Agent Layer"]
        RootAgent["Root: customer_intake_agent"]
        OpAgent["operations_agent"]
        QuoteAgent["quotation_agent"]
        BillAgent["billing_agent"]
        SuppAgent["customer_support_agent"]
        
        RootAgent --> OpAgent
        RootAgent --> QuoteAgent
        RootAgent --> BillAgent
        RootAgent --> SuppAgent
    end

    subgraph Domain ["Domain & Business Logic Layer"]
        OwnerDashboard["OwnerDashboard Service"]
        PricingEngine["Pricing Breakdown Engine"]
        RoutingService["Routing & Distance Service"]
        PDFGen["ReportLab PDF Generator"]
        i18n["i18n Translation Engine"]
    end

    subgraph RAG ["RAG Knowledge Subsystem"]
        KnowledgeRetriever["Knowledge Retriever"]
        VertexEmbed["Vertex AI text-embedding-004"]
        ChromaStore[("ChromaDB Vector Store")]
        
        SuppAgent --> KnowledgeRetriever
        KnowledgeRetriever --> VertexEmbed
        KnowledgeRetriever --> ChromaStore
    end

    subgraph Storage ["Data Storage Layer"]
        SQLiteDB[("SQLite Database: bookings.db")]
    end

    CustomerUI --> RootAgent
    OwnerUI --> OwnerDashboard
    OwnerDashboard --> PricingEngine
    OwnerDashboard --> PDFGen
    OwnerDashboard --> RoutingService
    Agents --> SQLiteDB
    OwnerDashboard --> SQLiteDB
```

---

## Technology Stack

| Category | Technology | Usage |
| :--- | :--- | :--- |
| **Language & Environment** | Python 3.11 - 3.13 | Core runtime managed via `uv` |
| **AI Framework** | Google ADK (`google-adk[gcp]>=2.0.0`) | Agent definitions, tools, and app orchestration |
| **LLM & Embeddings** | Gemini 2.5 Flash / 3.5 Flash, Vertex AI `text-embedding-004` | Conversational logic, sub-agent execution, and 768-dim vector embeddings |
| **Web Framework** | FastAPI, Uvicorn, Jinja2, HTMX | Asynchronous web server, REST endpoints, HTML rendering, and dynamic updates |
| **Relational Database** | SQLite (`bookings.db`) | Local ACID-compliant persistence for bookings and invoices |
| **Vector Database** | ChromaDB (`chromadb>=0.5.0`) | Disk-persistent vector store in `.chroma_db/` for knowledge base passages |
| **Document Processing** | ReportLab | PDF generation for quotations and invoices |
| **External APIs** | Google Maps Routes API | Address geocoding and driving distance calculation |
| **Telemetry & Quality** | OpenTelemetry, Pytest, Ruff, Ty | Distributed tracing, unit/integration testing, linting, and type checking |

---

## Project Structure

```
everhome-experts-ai-platform/
├── app/                      # Core application package
│   ├── agent.py              # Root ADK Customer Intake Agent & Sub-Agent delegation
│   ├── customer_ui.py        # Customer-facing website FastAPI router
│   ├── fast_api_app.py       # Main FastAPI app initialization & middleware
│   ├── i18n.py               # Internationalization engine (EN/DE)
│   ├── owner_dashboard.py    # Business management service layer
│   ├── pdf_generator.py      # ReportLab PDF engine for quotations & invoices
│   ├── pricing.py            # Itemized pricing calculation engine
│   ├── routing_service.py    # Distance estimation & Google Maps provider
│   ├── tools.py              # Core SQLite database access & ADK function tools
│   ├── validation.py         # Form input & data validation helpers
│   ├── web_ui.py             # Executive Owner Dashboard FastAPI router
│   ├── app_utils/            # Telemetry & typing helper utilities
│   └── rag/                  # Retrieval-Augmented Generation subsystem
│       ├── config.py         # RAG hyperparameters (chunk size, top_k, model)
│       ├── document_loader.py# Markdown parser & semantic chunker
│       ├── embeddings.py     # Vertex AI text-embedding-004 wrapper with retries
│       ├── retriever.py      # Similarity search & metadata filtering
│       ├── tools.py          # search_knowledge_base ADK function tool
│       └── vector_store/     # Base, ChromaDB, and Vertex vector store drivers
├── knowledge_base/           # Company policy & guideline Markdown files
│   ├── cancellation_refund_policy.md
│   ├── insurance_and_liability.md
│   ├── service_faqs.md
│   ├── service_preparation_guides.md
│   └── terms_of_service.md
├── locales/                  # Translation JSON files
│   ├── de.json               # German translations
│   └── en.json               # English translations
├── templates/                # Jinja2 HTML templates
│   ├── base.html             # Owner UI base layout
│   ├── customer_base.html    # Customer UI base layout
│   ├── index.html            # Landing page & intake chatbot
│   ├── instant_quote.html    # Instant price calculator
│   ├── dashboard.html        # Owner executive dashboard
│   ├── bookings.html         # Bookings list with filtering
│   ├── booking_details.html  # Single booking management page
│   ├── analytics.html        # Analytics & BI view
│   ├── documents.html        # PDF documents repository
│   └── login.html            # Owner login page
├── scripts/                  # Management scripts
│   └── ingest_kb.py          # Knowledge base ingestion CLI script
├── tests/                    # Comprehensive test suite
│   ├── unit/                 # 21 unit test files
│   ├── integration/          # 6 integration & E2E test files
│   └── eval/                 # ADK LLM evaluation configs & datasets
├── analytics_app/            # Analytics standalone ADK Agent
├── billing_app/              # Billing standalone ADK Agent
├── operations_app/           # Operations standalone ADK Agent
├── owner_app/                # Owner standalone ADK Agent
├── quotation_app/            # Quotation standalone ADK Agent
├── support_app/              # Support standalone ADK Agent
├── agents-cli-manifest.yaml # ADK project metadata manifest
├── pyproject.toml            # Dependencies, Ruff, Pytest & project metadata
└── DEVELOPMENT.md            # DB safety guidelines & developer documentation
```

---

## AI Agent Architecture

The system utilizes Google ADK to define specialized agents with targeted tools and clear system instructions.

```mermaid
sequenceDiagram
    autonumber
    actor Customer
    participant Root as customer_intake_agent
    participant DB as SQLite (bookings.db)
    participant Op as operations_agent
    participant Bill as billing_agent
    participant Supp as customer_support_agent
    participant RAG as KnowledgeRetriever

    Customer->>Root: "I need to book a move in Berlin"
    Root->>Customer: Asks step-by-step questions (addresses, floors, date)
    Customer->>Root: Provides details
    Root->>DB: Calls save_booking()
    DB-->>Root: Returns Booking ID (e.g., ID 7)
    Root-->>Customer: Confirms creation with Booking ID

    Customer->>Supp: "What is your cancellation policy for Booking 7?"
    Supp->>RAG: Calls search_knowledge_base("cancellation policy")
    RAG-->>Supp: Returns relevant policy passages
    Supp-->>Customer: Synthesizes official cancellation terms
```

### Agent Roles & Delegations

1. **`customer_intake_agent` (Root Agent)**
   - **Model**: `gemini-2.5-flash`
   - **Role**: Main intake assistant. Guides customers through service selection and phone/address validation before saving bookings.
   - **Delegates to**: Operations, Quotation, Billing, and Support sub-agents.

2. **`operations_agent`**
   - **Model**: `gemini-3.5-flash`
   - **Role**: Helps managers view daily bookings, assign workers/vehicles, update lifecycle statuses, and manage the 8-step task checklist.

3. **`quotation_agent`**
   - **Model**: `gemini-2.5-flash`
   - **Role**: Generates non-binding quotations with itemized price breakdowns, recommended team sizes, and service preparations.

4. **`billing_agent`**
   - **Model**: `gemini-2.5-flash`
   - **Role**: Generates invoices (`generate_invoice`), handles student/family discounts, formats mono-spaced invoice summary blocks, and tracks payments.

5. **`customer_support_agent`**
   - **Model**: `gemini-2.5-flash`
   - **Role**: Assists existing customers with checking booking status, modifying booking details, cancelling bookings, and retrieving official policy answers via RAG.

---

## RAG Pipeline

The RAG subsystem enables AI agents to query official company documentation without making up terms or policies.

```mermaid
flowchart LR
    Docs["knowledge_base/*.md"] --> Loader["DocumentLoader (500 char chunk / 100 overlap)"]
    Loader --> Embedder["EmbeddingService (Vertex AI text-embedding-004)"]
    Embedder --> VectorDB["ChromaVectorStore (.chroma_db/)"]
    
    Query["Agent Query"] --> Embedder
    VectorDB --> Retriever["KnowledgeRetriever (Cosine Similarity & Filtering)"]
    Retriever --> Tool["search_knowledge_base Tool"]
    Tool --> SupportAgent["customer_support_agent Response"]
```

### Pipeline Details
- **Document Store**: Markdown policy files in `knowledge_base/` covering cancellation, insurance, preparation guidelines, terms of service, and FAQs.
- **Chunking**: `DocumentLoader` extracts section titles and creates structured chunks (500 characters, 100-character overlap) preserving metadata (`source_file`, `category`, `section_title`, `chunk_id`).
- **Embedding Generation**: `EmbeddingService` connects to Vertex AI `text-embedding-004` (768 dimensions) with batching and exponential backoff retries.
- **Vector Storage**: `ChromaVectorStore` persists vectors locally in `.chroma_db/` using cosine similarity (`hnsw:space: cosine`).
- **Ingestion Command**: Run `uv run python scripts/ingest_kb.py` to index or re-index the knowledge base.

---

## Installation

### Prerequisites
- **Python**: Version 3.11, 3.12, or 3.13
- **Package Manager**: [`uv`](https://github.com/astral-sh/uv) (recommended) or standard `pip`

### Setup Instructions

1. **Clone the Repository**:
   ```bash
   git clone https://github.com/meghanareddy1970/everhome-experts.git
   cd everhome-experts
   ```

2. **Create Virtual Environment & Install Dependencies**:
   ```bash
   uv sync
   ```
   *(Or using pip: `python -m venv .venv && source .venv/bin/activate && pip install -e .`)*

3. **Ingest Knowledge Base into ChromaDB**:
   ```bash
   uv run python scripts/ingest_kb.py
   ```

---

## Environment Setup & Variables

A template configuration file `.env.example` is provided in the repository root. Copy it to `.env` to configure your environment variables:

```bash
cp .env.example .env
```

Open `.env` and populate your required credentials:

```ini
# Google Gemini & Vertex AI Credentials
GEMINI_API_KEY=your_gemini_api_key_here
GOOGLE_API_KEY=your_google_api_key_here
GOOGLE_GENAI_USE_VERTEXAI=False
GOOGLE_CLOUD_PROJECT=your_gcp_project_id_here
GOOGLE_CLOUD_LOCATION=global

# Google Maps Routes & Places API (For distance calculation)
GOOGLE_MAPS_API_KEY=your_google_maps_api_key_here

# Email Notification Configuration (Resend API)
RESEND_API_KEY=your_resend_api_key_here
BOOKING_NOTIFICATION_EMAIL=bookings@example.com
SENDER_EMAIL=notifications@example.com

# Owner Executive Dashboard Authentication
OWNER_USERNAME=admin
OWNER_PASSWORD=your_secure_password_here

# Optional: Server Configuration
ALLOW_ORIGINS=http://localhost:8000,http://127.0.0.1:8000
LOGS_BUCKET_NAME=your_gcs_logs_bucket_name
```

> [!IMPORTANT]
> **Production Credentials**: Live API keys, passwords, and private tokens are strictly isolated in `.env` and are **never committed** to version control.

---

## Running the Application

Start the FastAPI server using `uvicorn`:

```bash
uv run uvicorn app.fast_api_app:app --reload
```

Once started, access the web interfaces:

- **Customer Landing Page & Intake Chatbot:** http://127.0.0.1:8000/
- **Instant Quote Calculator:** http://127.0.0.1:8000/quote
- **Executive Owner Dashboard:** http://127.0.0.1:8000/dashboard
- **Interactive API Documentation (Swagger):** http://127.0.0.1:8000/docs

---

## Running Tests

The repository includes a comprehensive unit and integration test suite with **100% test isolation** (tests run against isolated temporary databases and never alter production data).

Run the full test suite with Pytest:

```bash
uv run pytest
```

To run unit or integration tests separately:
```bash
# Run unit tests
uv run pytest tests/unit

# Run integration tests
uv run pytest tests/integration
```

---

## Deployment Guide

### Local Container Deployment (Docker)

1. **Build the Docker Image**:
   ```bash
   docker build -t everhome-experts .
   ```

2. **Run the Container**:
   ```bash
   docker run -d -p 8000:8000 --env-file .env everhome-experts
   ```

3. **Verify Deployment**:
   Access http://localhost:8000/ to view the running application.

### Google Cloud Run Deployment

The platform is designed for containerized serverless deployment on Google Cloud Run:

1. **Submit Build to Container Registry**:
   ```bash
   gcloud builds submit --tag gcr.io/YOUR_GCP_PROJECT_ID/everhome-experts
   ```

2. **Deploy Service to Cloud Run**:
   ```bash
   gcloud run deploy everhome-experts \
     --image gcr.io/YOUR_GCP_PROJECT_ID/everhome-experts \
     --platform managed \
     --region europe-west3 \
     --allow-unauthenticated \
     --set-env-vars "GOOGLE_CLOUD_PROJECT=YOUR_GCP_PROJECT_ID,GOOGLE_CLOUD_LOCATION=global"
   ```

3. **Configure Environment Secrets**:
   Mount environment secrets securely using Google Secret Manager or Cloud Run secret environment variables.

---

## Security Notice

- **Secret Isolation**: Live credentials, API keys, and production tokens are strictly excluded from version control via `.gitignore`.
- **Environment Template**: A `.env.example` template is provided in the repository root. Developers must instantiate their own local `.env` file prior to running the application.
- **No Production Data**: All database instances and generated PDF artifacts in this repository use transient test fixtures and synthetic data.

---

## Future Improvements

- **Authentication & Multi-Tenancy**: Upgrade owner login from session cookie verification to password hashing (Argon2/Bcrypt) and role-based multi-tenant authentication.
- **Live Payment Gateway**: Integrate Stripe or PayPal webhooks for direct online customer invoice settlement.
- **Cloud Vector Indexing**: Expand `VertexVectorStore` implementation for managed Vertex AI Vector Search cloud sync.
- **Session Persistence**: Configure persistent session storage backend (Redis / Firestore) for ADK agent state persistence across application restarts.

---

## Contributors

- **Meghana Annapureddy** — *AI & Software Engineer* — [GitHub](https://github.com/meghanareddy1970)

---

## License

This project is licensed under the Apache License 2.0. See the [LICENSE](LICENSE) file for details.
