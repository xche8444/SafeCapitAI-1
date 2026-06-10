from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from .schemas import CompanyInsightInput, CompanyInsightOutput
from .report_generation import (
    CompanyNotFoundError,
    ExternalEnrichmentError,
    ReportGenerationError,
    ensure_company_report_pdf_for_company_id,
)
from .service import enrich_company_insight

router = APIRouter(prefix="/m5", tags=["M5 Artifact & Explanation"])


@router.post("/explain", response_model=CompanyInsightOutput)
def explain_company_insight(
    payload: CompanyInsightInput,
    rewrite: bool = Query(default=False, description="Enable optional OpenAI or local Ollama rewrite")
):
    return enrich_company_insight(payload, enable_rewrite=rewrite)


@router.get("/reports/company", response_class=FileResponse)
def download_latest_company_report(
    company_id: str = Query(..., alias="companyId", min_length=1),
    lookback_days: int = Query(default=365, alias="lookbackDays", ge=30, le=1825),
) -> FileResponse:
    try:
        report = ensure_company_report_pdf_for_company_id(
            company_id,
            fiscal_year=None,
            lookback_days=lookback_days,
        )
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ExternalEnrichmentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ReportGenerationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    response = FileResponse(
        path=str(report["pdf_path"]),
        media_type="application/pdf",
        filename=str(report["download_filename"]),
    )
    response.headers["X-Report-Cache"] = "miss" if report["created"] else "hit"
    response.headers["X-Report-Fiscal-Year"] = str(report["company"].fiscal_year)
    return response
