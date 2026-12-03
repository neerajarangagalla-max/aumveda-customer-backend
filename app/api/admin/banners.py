from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from uuid import UUID

from app.core.security import get_current_admin
from app.services.admin import banners_service


router = APIRouter(
    prefix="/admin/banners",
    tags=["Admin Banners"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("/storage/folders")
def list_banner_storage_folders():
    return banners_service.list_banner_storage_folders()


@router.get("/storage/files")
def list_banner_storage_files(
    path: str = Query(default=""),
):
    return banners_service.list_banner_storage_files(path=path)


@router.get("")
def list_banners(
    publish_status: str | None = Query(default=None),
    platform: str | None = Query(default=None),
    placement: str | None = Query(default=None),
):
    return banners_service.list_banners(
        publish_status=publish_status,
        platform=platform,
        placement=placement,
    )


@router.post("")
async def create_banner(
    image: UploadFile | None = File(default=None),
    display_location: str | None = Form(None),
    display_order: int | None = Form(None),
    publish_status: str = Form("draft"),
    starts_at: str | None = Form(None),
    ends_at: str | None = Form(None),
    platform: str = Form(default="app"),
    placement: str = Form(default="home"),
    title: str | None = Form(None),
    subtitle: str | None = Form(None),
    description: str | None = Form(None),
    eyebrow: str | None = Form(None),
    heading_line2: str | None = Form(None),
    primary_cta_text: str | None = Form(None),
    benefit_one: str | None = Form(None),
    benefit_two: str | None = Form(None),
    target_url: str | None = Form(None),
    sort_order: int | None = Form(None),
):
    return await banners_service.create_banner(
        image=image,
        display_location=display_location,
        display_order=display_order,
        publish_status=publish_status,
        starts_at=starts_at,
        ends_at=ends_at,
        platform=platform,
        placement=placement,
        title=title,
        subtitle=subtitle,
        description=description,
        eyebrow=eyebrow,
        heading_line2=heading_line2,
        primary_cta_text=primary_cta_text,
        benefit_one=benefit_one,
        benefit_two=benefit_two,
        target_url=target_url,
        sort_order=sort_order,
    )


@router.patch("/{banner_id}")
async def update_banner(
    banner_id: str,
    title: str | None = Form(default=None),
    subtitle: str | None = Form(default=None),
    description: str | None = Form(default=None),
    eyebrow: str | None = Form(default=None),
    heading_line2: str | None = Form(default=None),
    primary_cta_text: str | None = Form(default=None),
    benefit_one: str | None = Form(default=None),
    benefit_two: str | None = Form(default=None),
    target_type: str | None = Form(default=None),
    target_id: str | None = Form(default=None),
    target_url: str | None = Form(default=None),
    category_id: str | None = Form(default=None),
    display_location: str | None = Form(default=None),
    sort_order: int | None = Form(default=None),
    is_visible: bool | None = Form(default=None),
    publish_status: str | None = Form(default=None),
    starts_at: str | None = Form(default=None),
    ends_at: str | None = Form(default=None),
    image: UploadFile | None = File(default=None),
    remove_image: bool = Form(default=False),
):
    return await banners_service.update_banner(
        banner_id=banner_id,
        title=title,
        subtitle=subtitle,
        description=description,
        eyebrow=eyebrow,
        heading_line2=heading_line2,
        primary_cta_text=primary_cta_text,
        benefit_one=benefit_one,
        benefit_two=benefit_two,
        target_type=target_type,
        target_id=target_id,
        target_url=target_url,
        category_id=category_id,
        display_location=display_location,
        sort_order=sort_order,
        is_visible=is_visible,
        publish_status=publish_status,
        starts_at=starts_at,
        ends_at=ends_at,
        image=image,
        remove_image=remove_image,
    )


@router.delete("/{banner_id}")
def delete_banner(
    banner_id: str,
):
    return banners_service.delete_banner(banner_id=banner_id)


@router.get("/category")
def list_category_banners(
    category_id: str | None = Query(default=None),
    publish_status: str | None = Query(default=None),
):
    return banners_service.list_category_banners(
        category_id=category_id,
        publish_status=publish_status,
    )


@router.post("/category")
async def create_category_banner(
    category_id: str = Form(...),
    image: UploadFile = File(...),
    display_order: int = Form(0),
    publish_status: str = Form("draft"),
    starts_at: str | None = Form(None),
    ends_at: str | None = Form(None),
):
    return await banners_service.create_category_banner(
        category_id=category_id,
        image=image,
        display_order=display_order,
        publish_status=publish_status,
        starts_at=starts_at,
        ends_at=ends_at,
    )


@router.get("/category-campaigns")
def list_category_campaigns(
    platform: str = Query(...),
    category_id: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
):
    return banners_service.list_category_campaigns(
        platform=platform,
        category_id=category_id,
        is_active=is_active,
    )


@router.post("/category-campaigns")
async def create_category_campaign(
    platform: str = Form(...),
    category_id: str = Form(...),
    title: str = Form(...),
    image: UploadFile = File(...),
    display_order: int = Form(0),
    is_active: bool = Form(True),
):
    return await banners_service.create_category_campaign(
        platform=platform,
        category_id=category_id,
        title=title,
        image=image,
        display_order=display_order,
        is_active=is_active,
    )


@router.patch("/category-campaigns/{campaign_id}")
async def update_category_campaign(
    campaign_id: UUID,
    platform: str = Form(...),
    category_id: str | None = Form(None),
    title: str | None = Form(None),
    image: UploadFile | None = File(None),
    display_order: int | None = Form(None),
    is_active: bool | None = Form(None),
):
    return await banners_service.update_category_campaign(
        campaign_id=campaign_id,
        platform=platform,
        category_id=category_id,
        title=title,
        image=image,
        display_order=display_order,
        is_active=is_active,
    )


@router.delete("/category-campaigns/{campaign_id}")
def delete_category_campaign(
    campaign_id: UUID,
    platform: str = Query(...),
):
    return banners_service.delete_category_campaign(campaign_id=campaign_id, platform=platform)


@router.post("/storage/sync-web-hero")
def sync_web_hero_banners():
    return banners_service.sync_web_hero_banners()


@router.get("/storage/shop-by-need")
def list_shop_by_need_files():
    return banners_service.list_shop_by_need_files()


@router.post("/storage/sync-shop-by-need")
def sync_shop_by_need():
    return banners_service.sync_shop_by_need()


@router.get("/storage/main-promo-banner")
def list_main_promo_banner_files():
    return banners_service.list_main_promo_banner_files()


@router.post("/storage/sync-main-promo-banner")
def sync_main_promo_banner():
    return banners_service.sync_main_promo_banner()


@router.post("/storage/sync-category-campaigns")
def sync_category_campaigns():
    return banners_service.sync_category_campaigns()
