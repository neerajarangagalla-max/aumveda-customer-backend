import logging

from fastapi import APIRouter, HTTPException, status

from app.services.customer.database_service import (
    check_database_connection,
)


router = APIRouter(
    tags=["Database"],
)

logger = logging.getLogger(__name__)


@router.get("/database-test")
async def database_test():
    try:
        records_returned = check_database_connection()

        return {
            "status": "ok",
            "database": "connected",
            "provider": "Supabase PostgreSQL",
            "test_table": "categories",
            "records_returned": records_returned,
        }

    except Exception:
        logger.exception("Supabase database connectivity test failed")

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Database connectivity test failed.",
    )