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
import os

import google.auth
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app
from google.cloud import logging as google_cloud_logging

from app.app_utils.telemetry import setup_telemetry
from app.app_utils.typing import Feedback

setup_telemetry()
_, project_id = google.auth.default()
logging_client = google_cloud_logging.Client()
logger = logging_client.logger(__name__)
allow_origins = (
    os.getenv("ALLOW_ORIGINS", "").split(",") if os.getenv("ALLOW_ORIGINS") else None
)

# Artifact bucket for ADK (created by Terraform, passed via env var)
logs_bucket_name = os.environ.get("LOGS_BUCKET_NAME")

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# In-memory session configuration - no persistent storage
session_service_uri = None

artifact_service_uri = f"gs://{logs_bucket_name}" if logs_bucket_name else None

app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    artifact_service_uri=artifact_service_uri,
    allow_origins=allow_origins,
    session_service_uri=session_service_uri,
    otel_to_cloud=True,
)
app.title = "mm-onecore-ai-platform"
app.description = "API for interacting with the Agent mm-onecore-ai-platform"

from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.web_ui import router as web_router
from app.customer_ui import router as customer_router

static_dir = Path(__file__).resolve().parent.parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

import datetime
from pathlib import Path

LOG_FILE = Path("/Users/meghana/.gemini/antigravity-ide/brain/d9bda2b5-1f85-463d-ac51-1fdeaac03d99/request_debug.log")

@app.middleware("http")
async def trace_i18n_requests(request, call_next):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    q_lang = request.query_params.get("lang")
    c_lang = request.cookies.get("lang")
    referer = request.headers.get("referer", "")
    user_agent = request.headers.get("user-agent", "")
    purpose = request.headers.get("purpose") or request.headers.get("sec-purpose") or ""
    
    in_msg = (
        f"[{now}] INCOMING {request.method} {request.url}\n"
        f"  Query lang: {q_lang} | Cookie lang: {c_lang}\n"
        f"  Raw Cookie: {request.headers.get('cookie')}\n"
        f"  Referer: {referer} | Purpose: {purpose}\n"
        f"  User-Agent: {user_agent}\n"
    )
    print(in_msg, end="")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(in_msg)
    except Exception:
        pass

    response = await call_next(request)
    set_cookie_header = response.headers.get("set-cookie")
    out_msg = (
        f"[{now}] OUTGOING {request.method} {request.url.path} -> Status {response.status_code}\n"
        f"  Set-Cookie: {set_cookie_header}\n"
        f"{'-'*80}\n"
    )
    print(out_msg, end="")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(out_msg)
    except Exception:
        pass

    return response


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return FileResponse(static_dir / "robots.txt", media_type="text/plain")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap():
    return FileResponse(static_dir / "sitemap.xml", media_type="application/xml")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(static_dir / "favicon.ico")

@app.get("/google06a2ef07ff4d4c98.html", include_in_schema=False)
def google_verification():
    return FileResponse(static_dir / "google06a2ef07ff4d4c98.html", media_type="text/html")

app.include_router(web_router)
app.include_router(customer_router)

# Move ADK default root redirect route to the end so customer landing page GET / takes priority
dev_ui_routes = [r for r in app.router.routes if getattr(r, "name", None) == "redirect_root_to_dev_ui"]
other_routes = [r for r in app.router.routes if getattr(r, "name", None) != "redirect_root_to_dev_ui"]
app.router.routes = other_routes + dev_ui_routes


@app.post("/feedback")
def collect_feedback(feedback: Feedback) -> dict[str, str]:
    """Collect and log feedback.

    Args:
        feedback: The feedback data to log

    Returns:
        Success message
    """
    logger.log_struct(feedback.model_dump(), severity="INFO")
    return {"status": "success"}


# Main execution
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
