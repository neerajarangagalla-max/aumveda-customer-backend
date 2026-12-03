
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ValidationError
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.orders import (
    get_current_customer_id,
)
from app.services.customer.reviews_service import (
    ReviewServiceError,
    create_review as save_customer_review,
    get_order_reviews,
    get_product_reviews as load_product_reviews,
)
from app.services.vendor.product_image_service import (
    ALLOWED_IMAGE_TYPES,
    MAX_IMAGE_SIZE_BYTES,
)

router = APIRouter(
    prefix="/reviews",
    tags=["Product Reviews"],
)

logger = logging.getLogger(__name__)

REVIEW_IMAGE_TYPES = {
    "image/jpeg": (".jpg", b"\xff\xd8\xff"),
    "image/jpg": (".jpg", b"\xff\xd8\xff"),
    "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
    "image/webp": (".webp", None),
}


class CreateReviewRequest(BaseModel):
    product_id: UUID
    rating: int = Field(ge=1, le=5)
    title: str | None = Field(default=None, max_length=150)
    review_text: str | None = Field(default=None, max_length=3000)
    order_item_id: UUID | None = None


async def _parse_review_request(
    request: Request,
) -> tuple[CreateReviewRequest, StarletteUploadFile | None]:
    content_type = request.headers.get("content-type", "").lower()
    image_file = None

    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        payload_data = {
            "product_id": form.get("product_id"),
            "rating": form.get("rating"),
            "title": form.get("title"),
            "review_text": form.get("review_text"),
            "order_item_id": form.get("order_item_id"),
        }
        image_file = form.get("image")
        if image_file is not None and not isinstance(
            image_file,
            StarletteUploadFile,
        ):
            raise HTTPException(
                status_code=422,
                detail="The review image upload is invalid.",
            )
    else:
        try:
            payload_data = await request.json()
        except ValueError as exc:
            raise RequestValidationError(
                [
                    {
                        "type": "json_invalid",
                        "loc": ("body",),
                        "msg": "Invalid JSON body.",
                        "input": None,
                    }
                ]
            ) from exc

    try:
        payload = CreateReviewRequest.model_validate(payload_data)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc

    return payload, image_file


async def _read_review_image(
    image_file: StarletteUploadFile,
) -> tuple[bytes, str, str]:
    content_type = str(image_file.content_type or "").lower()
    image_type = REVIEW_IMAGE_TYPES.get(content_type)
    if content_type not in ALLOWED_IMAGE_TYPES or image_type is None:
        raise HTTPException(
            status_code=415,
            detail="Choose a JPEG, PNG, or WebP image.",
        )

    image_bytes = await image_file.read(
        MAX_IMAGE_SIZE_BYTES + 1
    )
    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="The selected review image is empty.",
        )
    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                "Review images must be no larger than "
                f"{MAX_IMAGE_SIZE_BYTES // (1024 * 1024)} MB."
            ),
        )

    extension, signature = image_type
    if signature is not None and not image_bytes.startswith(signature):
        raise HTTPException(
            status_code=415,
            detail="The selected file is not a valid image.",
        )
    if content_type == "image/webp" and (
        len(image_bytes) < 12
        or image_bytes[:4] != b"RIFF"
        or image_bytes[8:12] != b"WEBP"
    ):
        raise HTTPException(
            status_code=415,
            detail="The selected file is not a valid image.",
        )

    return image_bytes, content_type, extension


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_review(
    request: Request,
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        payload, image_file = await _parse_review_request(request)

        if not payload.title and not payload.review_text:
            raise HTTPException(
                status_code=400,
                detail="Please provide a review title or written feedback.",
            )

        image_data = None
        if image_file:
            image_data = await _read_review_image(image_file)

        try:
            review = save_customer_review(
                customer_id,
                payload.model_dump(),
                image_data,
            )
        except ReviewServiceError as exc:
            errors = {
                "product_not_found": (404, "Product not found."),
                "purchase_required": (
                    403, "You must purchase this product before reviewing it."
                ),
                "matching_purchase_required": (
                    403, "No matching purchase was found for this product."
                ),
                "duplicate_review": (
                    409, "You have already reviewed this purchased item."
                ),
                "image_upload_failed": (
                    500, "Unable to upload the review image."
                ),
                "review_save_failed": (500, "The review could not be saved."),
            }
            code, detail = errors[exc.code]
            raise HTTPException(status_code=code, detail=detail) from exc
        return {
            "status": "success",
            "message": "Your review is published and now visible.",
            "data": review,
        }

    except HTTPException:
        raise
    except RequestValidationError:
        raise
    except Exception as exc:
        logger.exception("Failed to submit product review")
        raise HTTPException(
            status_code=500,
            detail="Unable to submit review. Please try again.",
        ) from exc


@router.get("/product/{product_id}")
def get_product_reviews(product_id: UUID):
    try:
        data = load_product_reviews(str(product_id))

        return {
            "status": "success",
            "count": len(data),
            "data": data,
        }

    except Exception as exc:
        logger.exception("Failed to retrieve product reviews")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve product reviews.",
        ) from exc


@router.get("/order/{order_id}")
def get_customer_order_reviews(
    order_id: UUID,
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        reviews = get_order_reviews(customer_id, str(order_id))
        if reviews is None:
            raise HTTPException(
                status_code=404,
                detail="Order not found.",
            )

        return {
            "status": "success",
            "count": len(reviews),
            "data": reviews,
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to retrieve customer order reviews")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve order reviews.",
        ) from exc
