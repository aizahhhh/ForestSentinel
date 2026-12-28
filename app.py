"""
ForestSentinel Localhost & Production Web Dashboard Server.

Serves an interactive executive and scientific console on http://localhost:8000
or Vercel Serverless Production with embedded Folium geospatial maps, live analytics charts,
PDF report generator, and pipeline runners.
"""

from __future__ import annotations

import glob
import hmac
import json
import logging
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from flask import Flask, Response, jsonify, render_template, send_file, send_from_directory, request  # pyright: ignore[reportMissingImports]

logger = logging.getLogger("forestsentinel.web")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# Resolve base directory (handles both root execution and api/ serverless execution)
BASE_DIR = Path(__file__).resolve().parent
if not (BASE_DIR / "templates").exists() and (BASE_DIR.parent / "templates").exists():
    BASE_DIR = BASE_DIR.parent

src_dir = BASE_DIR / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)


def get_latest_file(pattern: str) -> Optional[Path]:
    """Find the most recent file matching a glob pattern relative to BASE_DIR."""
    matches = glob.glob(str(BASE_DIR / pattern))
    if not matches:
        return None
    matches.sort(key=lambda p: (os.path.getmtime(p), str(p)), reverse=True)
    return Path(matches[0])


@app.route("/")
def index():
    """Render the ForestSentinel Dashboard."""
    return render_template("dashboard.html")


@app.route("/favicon.ico")
def favicon():
    """Serve the ForestSentinel SVG favicon for browsers requesting /favicon.ico."""
    return send_from_directory(str(BASE_DIR / "static"), "favicon.svg", mimetype="image/svg+xml")


@app.route("/map/fire")
def map_fire():
    """Serve the latest interactive Folium Fire Activity & Priority Map."""
    map_path = get_latest_file("reports/charts/*/fire_activity_map.html")
    if map_path and map_path.exists():
        return send_file(map_path, mimetype="text/html")

    # Fallback to static pre-bundled map
    static_map = BASE_DIR / "static" / "maps" / "fire_activity_map.html"
    if static_map.exists():
        return send_file(static_map, mimetype="text/html")

    return "<h3>Fire activity map not generated yet. Run Part 2 analysis.</h3>", 404


@app.route("/map/conservation")
def map_conservation():
    """Serve the latest interactive Folium Conservation Exposure Map."""
    map_path = get_latest_file("reports/conservation/*/conservation_exposure_map.html")
    if map_path and map_path.exists():
        return send_file(map_path, mimetype="text/html")

    # Fallback to static pre-bundled map
    static_map = BASE_DIR / "static" / "maps" / "conservation_exposure_map.html"
    if static_map.exists():
        return send_file(static_map, mimetype="text/html")

    return "<h3>Conservation exposure map not generated yet. Run Part 3 analysis.</h3>", 404


@app.route("/static/assets/<path:filename>")
def serve_docs_assets(filename: str):
    """Serve documentation and report assets."""
    static_assets = BASE_DIR / "static" / "assets"
    if (static_assets / filename).exists():
        return send_from_directory(static_assets, filename)

    assets_dir = BASE_DIR / "docs" / "assets"
    file_path = assets_dir / filename
    if file_path.exists():
        return send_from_directory(assets_dir, filename)

    # Check reports/proofs
    proofs_dir = BASE_DIR / "reports" / "proofs"
    if (proofs_dir / filename).exists():
        return send_from_directory(proofs_dir, filename)

    return "Asset not found", 404


def latest_run_dir(pattern: str) -> Optional[Path]:
    """Return the most recent timestamped run directory matching a glob pattern."""
    dirs = [Path(p) for p in glob.glob(str(BASE_DIR / pattern)) if Path(p).is_dir()]
    return max(dirs, key=lambda d: d.name) if dirs else None


def load_json(path: Optional[Path]) -> Optional[Dict[str, Any]]:
    """Read a JSON report, returning None if it is missing or unreadable."""
    if not path or not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        logger.warning(f"Could not read report {path.name}: {exc}")
        return None


@app.route("/figures/<group>/<path:filename>")
def serve_figure(group: str, filename: str):
    """Serve a matplotlib/seaborn figure from the latest analysis or conservation run."""
    patterns = {"analysis": "reports/charts/*", "conservation": "reports/conservation/*"}
    if group not in patterns or not filename.endswith(".png"):
        return "Figure not found", 404
    run_dir = latest_run_dir(patterns[group])
    if run_dir and (run_dir / filename).exists():
        return send_from_directory(run_dir, filename)

    # Fallback to static/assets
    static_assets = BASE_DIR / "static" / "assets"
    if (static_assets / filename).exists():
        return send_from_directory(static_assets, filename)

    return "Figure not found", 404


def latest_reports() -> Dict[str, Any]:
    """Locate the newest ETL, analysis and conservation reports and their chart folders."""
    etl_path = get_latest_file("reports/etl_report_*.json")
    analysis_path = get_latest_file("reports/analysis_report_*.json")
    conservation_dir = latest_run_dir("reports/conservation/*")
    analysis = load_json(analysis_path)
    conservation = load_json(conservation_dir / "conservation_report.json" if conservation_dir else None)

    # GBIF results were computed against a set of hotspot cells; flag when the
    # current analysis ranks a different set of Medium/High cells.
    conservation_stale = False
    if analysis and conservation:
        current = {
            c["grid_id"] for c in analysis.get("top_hotspot_cells", [])
            if c.get("priority_label") in ("High Priority", "Medium Priority")
        }
        queried = {c["grid_id"] for c in conservation.get("cell_conservation_summaries", [])}
        conservation_stale = current != queried

    return {
        "etl_path": etl_path,
        "analysis_path": analysis_path,
        "etl": load_json(etl_path),
        "analysis": analysis,
        "conservation": conservation,
        "conservation_dir": conservation_dir,
        "charts_dir": latest_run_dir("reports/charts/*"),
        "conservation_stale": conservation_stale,
    }


@app.route("/api/dashboard")
def api_dashboard():
    """Return the latest ETL, EDA and GBIF results, read directly from generated reports."""
    r = latest_reports()
    charts_dir, conservation_dir = r["charts_dir"], r["conservation_dir"]
    figures = {
        "analysis": sorted(p.name for p in charts_dir.glob("*.png")) if charts_dir else [],
        "conservation": sorted(p.name for p in conservation_dir.glob("*.png")) if conservation_dir else [],
    }
    return jsonify({
        "etl": r["etl"],
        "analysis": r["analysis"],
        "conservation": r["conservation"],
        "conservation_stale": r["conservation_stale"],
        "figures": figures,
        "sources": {
            "etl": r["etl_path"].name if r["etl_path"] else None,
            "analysis": r["analysis_path"].name if r["analysis_path"] else None,
            "conservation": conservation_dir.name if conservation_dir else None,
        },
    })


PDF_KINDS = {
    "project": "Project Report",
    "etl": "ETL Report",
    "analysis": "Analysis Report",
    "biodiversity": "Biodiversity Report",
}


@app.route("/reports/<kind>.pdf")
def report_pdf(kind: str):
    """Build a PDF report from the latest JSON reports and serve it (inline, or ?download=1)."""
    from forestsentinel import pdf_report

    if kind not in PDF_KINDS:
        return "Unknown report", 404
    r = latest_reports()
    etl, analysis, cons = r["etl"], r["analysis"], r["conservation"]
    needed = {"etl": etl, "analysis": analysis, "biodiversity": cons, "project": analysis}[kind]
    if not needed:
        return f"No data for the {PDF_KINDS[kind].lower()} yet. Run the pipeline first.", 404

    # Use /tmp in serverless environments (Vercel, AWS Lambda) to prevent read-only filesystem errors
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        pdf_dir = Path(tempfile.gettempdir()) / "forestsentinel_pdf"
    else:
        pdf_dir = BASE_DIR / "reports" / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    out = pdf_dir / f"ForestSentinel_{PDF_KINDS[kind].replace(' ', '_')}.pdf"

    try:
        if kind == "etl":
            pdf_report.build_etl_pdf(etl, out)
        elif kind == "analysis":
            pdf_report.build_analysis_pdf(analysis, r["charts_dir"], out, etl=etl)
        elif kind == "biodiversity":
            pdf_report.build_conservation_pdf(cons, r["conservation_dir"], out)
        else:
            pdf_report.build_project_pdf(etl, analysis, r["charts_dir"], cons, r["conservation_dir"], out,
                                         cons_stale=r["conservation_stale"])
    except Exception as exc:
        logger.exception("PDF generation failed")
        return f"Could not build the PDF: {exc}", 500

    stamp = (analysis or etl or {}).get("generated_at") or (etl or {}).get("started_at") or ""
    download_name = f"ForestSentinel_{PDF_KINDS[kind].replace(' ', '_')}_{stamp[:10] or 'latest'}.pdf"
    return send_file(out, mimetype="application/pdf", as_attachment=request.args.get("download") == "1",
                     download_name=download_name, max_age=0)


@app.route("/reports/<kind>.csv")
def report_csv(kind: str):
    """Build a downloadable CSV summary report from the latest JSON reports.

    Preserved for both localhost and Vercel production; note that the full cleaned
    detection dataset (data/processed/cleaned_fire_detections.csv) is generated
    locally by `python run_pipeline.py` and is not persistently stored on Vercel.
    """
    from forestsentinel import csv_export

    if kind not in PDF_KINDS:
        return "Unknown report", 404
    r = latest_reports()
    etl, analysis, cons = r["etl"], r["analysis"], r["conservation"]
    needed = {"etl": etl, "analysis": analysis, "biodiversity": cons, "project": analysis}[kind]
    if not needed:
        return f"No data for the {PDF_KINDS[kind].lower()} yet. Run the pipeline first.", 404

    if kind == "etl":
        csv_text = csv_export.build_etl_csv(etl)
    elif kind == "analysis":
        csv_text = csv_export.build_analysis_csv(analysis)
    elif kind == "biodiversity":
        csv_text = csv_export.build_biodiversity_csv(cons)
    else:
        csv_text = csv_export.build_project_csv(etl, analysis, cons)

    stamp = (analysis or etl or {}).get("generated_at") or (etl or {}).get("started_at") or ""
    download_name = f"ForestSentinel_{PDF_KINDS[kind].replace(' ', '_')}_{stamp[:10] or 'latest'}.csv"
    return Response(
        csv_text,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


@app.route("/api/metrics")
def api_metrics():
    """Return headline metrics from the latest reports and optional live Supabase check."""
    analysis = load_json(get_latest_file("reports/analysis_report_*.json")) or {}
    etl = load_json(get_latest_file("reports/etl_report_*.json")) or {}
    grid = analysis.get("grid_metadata", {})
    overview = analysis.get("eda_results", {}).get("overview", {})
    sb_url = os.environ.get("SUPABASE_URL", "").strip()
    sb_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    payload: Dict[str, Any] = {
        "status": "ok" if analysis else "no_analysis",
        "database_project": etl.get("database_project") or etl.get("firebase_project_id"),
        "supabase_configured": bool(sb_url and sb_key),
        "raw_rows_extracted": etl.get("counts", {}).get("raw_rows_extracted"),
        "fire_detections": overview.get("total_records"),
        "populated_grid_cells": grid.get("total_populated_cells"),
        "high_priority_hotspots": grid.get("high_priority_count"),
        "medium_priority_hotspots": grid.get("medium_priority_count"),
        "low_priority_hotspots": grid.get("low_priority_count"),
    }
    if request.args.get("live") == "1" and sb_url and sb_key:
        try:
            from forestsentinel.supabase_client import SupabaseClient
            client = SupabaseClient(sb_url, sb_key, timeout_seconds=10)
            runs = client.select("etl_runs", limit=1)
            payload["supabase_live_connection"] = "connected"
            payload["supabase_project_ref"] = client.project_ref
            payload["supabase_sample_run_present"] = len(runs) > 0
        except Exception as exc:
            payload["supabase_live_connection"] = f"error: {exc}"
    return jsonify(payload)


PIPELINE_SCRIPTS = {
    "etl": "run_pipeline.py",
    "analysis": "run_analysis.py",
    "conservation": "run_conservation_analysis.py",
}
ACTIVE_GH_STATUSES = {"queued", "in_progress", "waiting", "pending", "requested"}


def _is_serverless() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))


def _gh_config() -> Tuple[str, str, str, str]:
    repo = os.environ.get("GITHUB_REPO", "aizahhhh/ForestSentinel").strip()
    workflow = os.environ.get("GITHUB_WORKFLOW_FILE", "pipeline.yml").strip()
    gh_token = os.environ.get("GH_TOKEN", "").strip()
    run_password = os.environ.get("RUN_PASSWORD", "").strip()
    return repo, workflow, gh_token, run_password


def _require_run_auth(gh_token: str, run_password: str):
    if not run_password or not gh_token:
        return jsonify({"error": "Server is missing RUN_PASSWORD or GH_TOKEN configuration."}), 503
    provided = request.headers.get("X-Run-Password", "")
    if not provided or not hmac.compare_digest(provided, run_password):
        return jsonify({"error": "Unauthorized: invalid or missing X-Run-Password header."}), 401
    return None


def _gh_headers(gh_token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _fetch_workflow_runs(repo: str, workflow: str, gh_token: str, per_page: int = 10) -> List[Dict[str, Any]]:
    url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/runs"
    resp = requests.get(url, headers=_gh_headers(gh_token), params={"per_page": per_page}, timeout=15)
    if resp.status_code != 200:
        raise RuntimeError(f"GitHub Actions status check failed (HTTP {resp.status_code}).")
    return resp.json().get("workflow_runs", [])


def _map_run_state(gh_status: Optional[str], gh_conclusion: Optional[str]) -> str:
    if gh_status == "completed":
        return "succeeded" if gh_conclusion == "success" else "failed"
    if gh_status == "in_progress":
        return "running"
    return "queued"


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


@app.route("/api/run/status", methods=["GET"])
def run_status():
    """Return actual GitHub Actions status for pipeline.yml in serverless mode."""
    if not _is_serverless():
        return jsonify({"mode": "local", "status": "idle", "found": False})

    repo, workflow, gh_token, run_password = _gh_config()
    auth_err = _require_run_auth(gh_token, run_password)
    if auth_err:
        return auth_err

    try:
        runs = _fetch_workflow_runs(repo, workflow, gh_token, per_page=15)
    except Exception as exc:
        logger.warning("Failed to fetch GitHub Actions runs: %s", exc)
        return jsonify({"error": str(exc)}), 502

    run_id_param = request.args.get("run_id", "").strip()
    since_dt = _parse_iso(request.args.get("since"))
    matched = None

    if run_id_param:
        matched = next((r for r in runs if str(r.get("id")) == run_id_param), None)
    elif since_dt is not None:
        for r in runs:
            created_dt = _parse_iso(r.get("created_at"))
            if r.get("event") == "workflow_dispatch" and created_dt and (created_dt - since_dt).total_seconds() >= -5:
                matched = r
                break
    elif runs:
        matched = runs[0]

    if not matched:
        return jsonify({
            "found": False,
            "status": "queued",
            "github_status": None,
            "conclusion": None,
            "run_id": None,
            "html_url": None,
        })

    return jsonify({
        "found": True,
        "status": _map_run_state(matched.get("status"), matched.get("conclusion")),
        "github_status": matched.get("status"),
        "conclusion": matched.get("conclusion"),
        "run_id": matched.get("id"),
        "html_url": matched.get("html_url"),
        "created_at": matched.get("created_at"),
        "updated_at": matched.get("updated_at"),
        "head_sha": matched.get("head_sha"),
    })


@app.route("/api/run/<stage>", methods=["POST"])
def run_stage(stage: str):
    """Execute pipeline scripts locally or dispatch GitHub Actions on Vercel."""
    if stage not in PIPELINE_SCRIPTS:
        return jsonify({"error": f"Invalid stage '{stage}'. Choose from {list(PIPELINE_SCRIPTS.keys())}"}), 400

    script_name = PIPELINE_SCRIPTS[stage]

    if _is_serverless():
        repo, workflow, gh_token, run_password = _gh_config()
        auth_err = _require_run_auth(gh_token, run_password)
        if auth_err:
            return auth_err

        try:
            runs = _fetch_workflow_runs(repo, workflow, gh_token, per_page=10)
        except Exception as exc:
            logger.warning("Failed to check active GitHub Actions runs: %s", exc)
            return jsonify({"error": str(exc)}), 502

        active = next((r for r in runs if r.get("status") in ACTIVE_GH_STATUSES), None)
        if active:
            return jsonify({
                "error": "A pipeline workflow run is already active.",
                "status": _map_run_state(active.get("status"), active.get("conclusion")),
                "run_id": active.get("id"),
                "html_url": active.get("html_url"),
            }), 409

        dispatched_at = datetime.now(timezone.utc).isoformat()
        dispatch_url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches"
        try:
            resp = requests.post(
                dispatch_url,
                headers=_gh_headers(gh_token),
                json={"ref": "main", "inputs": {"stage": stage}},
                timeout=15,
            )
        except Exception as exc:
            logger.warning("GitHub dispatch request failed: %s", exc)
            return jsonify({"error": f"GitHub dispatch request failed: {exc}"}), 502

        if resp.status_code not in (200, 204):
            return jsonify({"error": f"GitHub dispatch failed (HTTP {resp.status_code})."}), 502

        return jsonify({
            "status": "queued",
            "stage": stage,
            "script": script_name,
            "dispatched_at": dispatched_at,
            "message": f"Dispatched {script_name} to GitHub Actions.",
        }), 202

    script_path = BASE_DIR / script_name
    if not script_path.exists():
        return jsonify({"error": f"Script {script_name} not found."}), 404

    try:
        logger.info(f"Triggering {script_name} via web interface...")
        result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=180,
        )

        output = result.stdout or result.stderr
        success = result.returncode == 0

        return jsonify({
            "success": success,
            "stage": stage,
            "script": script_name,
            "returncode": result.returncode,
            "output": output[-1500:],
            "map_updated": stage in ("analysis", "conservation") and success,
        })
    except subprocess.TimeoutExpired:
        return jsonify({"error": f"{script_name} timed out after 180 seconds."}), 504
    except Exception as exc:
        logger.exception("Pipeline execution failed")
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"================================================================")
    print(f" ForestSentinel Web Dashboard")
    print(f" URL: http://localhost:{port}")
    print(f" Press Ctrl+C to terminate.")
    print(f"================================================================")
    app.run(host="0.0.0.0", port=port, debug=False)
