from fastapi import APIRouter, File, Form, Request, Response, UploadFile

from app.core.dependencies import CurrentUser, DbSession
from app.core.errors import NotFoundError, ValidationError
from app.core.rate_limit import imports_limit
from app.models.models import BankEnum
from app.schemas.schemas import ImportResultOut
from app.services import accounts as account_service
from app.services.import_service import MAX_IMPORT_BYTES, import_bca_statement

router = APIRouter(prefix="/import", tags=["import"])


@router.post("", response_model=ImportResultOut, status_code=201)
@imports_limit
async def import_statement(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    account_id: int = Form(...),
    bank: BankEnum = Form(...),
    file: UploadFile = File(...),
):
    account = account_service.get_account(db, current_user.id, account_id)
    if not account.is_active:
        raise NotFoundError("Account not found")
    if account.bank != bank:
        raise ValidationError("Selected bank does not match the target account")

    try:
        file_bytes = await file.read(MAX_IMPORT_BYTES + 1)
    finally:
        await file.close()

    result = import_bca_statement(
        db,
        current_user.id,
        account_id,
        file_bytes,
        content_type=file.content_type or "",
    )
    return ImportResultOut.model_validate(result)
