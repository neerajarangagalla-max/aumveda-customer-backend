
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.api.router import api_router
from app.core.config import settings
from app.services.activity_service import record_vendor_activity


logger = logging.getLogger(__name__)


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Backend API for AUMVEDA Customer Web and Customer Mobile",
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _vendor_action_audit_config(
    route_path: str,
) -> tuple[str, str] | None:
    api_prefix = settings.api_v1_prefix.rstrip("/")
    if route_path.startswith(api_prefix):
        route_path = route_path[len(api_prefix):] or "/"

    if route_path in {
        "/vendor/notifications/device-token",
        "/vendor/notifications/web-subscription",
    }:
        return None

    route_groups = (
        (
            "/vendor/profile/change-requests",
            "vendor_business_action",
            "business_profile_change",
        ),
        (
            "/vendor/profile",
            "vendor_business_action",
            "vendor_profile",
        ),
        (
            "/vendor/branding",
            "vendor_business_action",
            "vendor_branding",
        ),
        (
            "/vendor/products",
            "vendor_product_action",
            "product_action",
        ),
        (
            "/vendor/inventory",
            "vendor_inventory_action",
            "inventory_action",
        ),
        (
            "/vendor/orders",
            "vendor_order_action",
            "order_action",
        ),
        (
            "/vendor/shipping",
            "vendor_shipping_action",
            "shipment_action",
        ),
        (
            "/vendor/returns",
            "vendor_return_action",
            "return_action",
        ),
        (
            "/vendor/team",
            "vendor_team_action",
            "team_action",
        ),
        (
            "/vendor/auth",
            "vendor_security_action",
            "team_security",
        ),
        (
            "/vendor/notifications",
            "vendor_notification_action",
            "notification",
        ),
    )
    for prefix, activity_type, entity_type in route_groups:
        if route_path == prefix or route_path.startswith(f"{prefix}/"):
            return activity_type, entity_type
    return None


@app.middleware("http")
async def audit_vendor_mutations(request: Request, call_next):
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return await call_next(request)

    response = await call_next(request)
    if response.status_code >= 400:
        return response

    vendor_context = getattr(request.state, "vendor_context", None)
    if (
        not isinstance(vendor_context, dict)
        or vendor_context.get("_activity_logged_for_request")
    ):
        return response

    route = request.scope.get("route")
    route_path = getattr(route, "path", request.url.path)
    audit_config = _vendor_action_audit_config(route_path)
    if not audit_config:
        return response

    activity_type, entity_type = audit_config
    endpoint_name = getattr(route, "name", None) or request.method.lower()
    entity_id = next(
        (
            str(request.path_params[key])
            for key in (
                "product_id",
                "variant_id",
                "order_id",
                "order_item_id",
                "shipment_id",
                "return_id",
                "user_id",
                "role_id",
                "request_id",
            )
            if request.path_params.get(key) is not None
        ),
        None,
    )

    try:
        await run_in_threadpool(
            record_vendor_activity,
            vendor_context,
            activity_type=activity_type,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata={
                "entity_name": endpoint_name.replace("_", " ").title(),
                "method": request.method.lower(),
                "route": route_path,
            },
            notify_admins=activity_type != "vendor_notification_action",
        )
    except HTTPException as exc:
        logger.exception(
            "Vendor action completed but its audit record failed"
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )

    return response


# API routes
app.include_router(
    api_router,
    prefix=settings.api_v1_prefix,
)


@app.get("/")
async def root():
    return {
        "application": settings.app_name,
        "environment": settings.app_env,
        "api": settings.api_v1_prefix,
        "status": "running",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.app_env == "development",
    )
