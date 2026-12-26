"""POST /api/export — download selected invoices as .xlsx or .csv."""
from fastapi import APIRouter, HTTPException, Response

from .. import database
from ..config import get_settings
from ..schemas import ExportRequest
from ..security import Owner
from ..services.exporter import build_csv, build_xlsx, export_filename

router = APIRouter(tags=["export"])

MEDIA_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}


@router.post("/export")
def export_invoices(request: ExportRequest, owner: Owner) -> Response:
    records = database.get_invoices(request.ids, owner)
    if not records:
        raise HTTPException(status_code=404, detail="None of the selected invoices were found.")

    tolerance = get_settings().total_tolerance
    content = build_xlsx(records, tolerance) if request.format == "xlsx" else build_csv(records, tolerance)
    filename = export_filename(request.format)
    return Response(
        content=content,
        media_type=MEDIA_TYPES[request.format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
