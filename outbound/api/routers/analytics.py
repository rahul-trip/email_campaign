"""Staff analytics (ADR 0057): vendor, waterfall, discovery-source, model and key statistics,
across workspaces, as daily series. Platform staff only; customers never see any of it."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from outbound.api.deps import require_platform
from outbound.api.schemas import (
    AnalyticsCostsOut,
    AnalyticsKeysOut,
    AnalyticsModelsOut,
    AnalyticsSourcesOut,
    AnalyticsVendorsOut,
    AnalyticsWaterfallOut,
)
from outbound.domain.enums import WorkspaceKind
from outbound.domain.permissions import Permission as P
from outbound.services.analytics import AnalyticsService
from outbound.services.identity import CurrentUser

router = APIRouter(prefix="/api/admin/analytics", tags=["admin"])
Reader = Annotated[CurrentUser, Depends(require_platform(P.ADMIN_READ))]


def analytics_service(request: Request) -> AnalyticsService:
    service: AnalyticsService = request.app.state.analytics
    return service


Analytics = Annotated[AnalyticsService, Depends(analytics_service)]
Days = Annotated[int, Query(ge=1, le=365)]
Workspace = Annotated[str | None, Query(max_length=36)]
Kind = Annotated[WorkspaceKind | None, Query()]


@router.get("/vendors", response_model=AnalyticsVendorsOut)
def vendors(
    _: Reader,
    service: Analytics,
    days: Days = 30,
    workspace_id: Workspace = None,
    kind: Kind = None,
) -> AnalyticsVendorsOut:
    return AnalyticsVendorsOut.model_validate(service.vendors(days, workspace_id, kind))


@router.get("/waterfall", response_model=AnalyticsWaterfallOut)
def waterfall(
    _: Reader,
    service: Analytics,
    days: Days = 30,
    workspace_id: Workspace = None,
    kind: Kind = None,
) -> AnalyticsWaterfallOut:
    return AnalyticsWaterfallOut.model_validate(service.waterfall(days, workspace_id, kind))


@router.get("/sources", response_model=AnalyticsSourcesOut)
def sources(
    _: Reader,
    service: Analytics,
    days: Days = 30,
    workspace_id: Workspace = None,
    kind: Kind = None,
) -> AnalyticsSourcesOut:
    return AnalyticsSourcesOut.model_validate(service.sources(days, workspace_id, kind))


@router.get("/models", response_model=AnalyticsModelsOut)
def models(
    _: Reader,
    service: Analytics,
    days: Days = 30,
    workspace_id: Workspace = None,
    kind: Kind = None,
) -> AnalyticsModelsOut:
    return AnalyticsModelsOut.model_validate(service.models(days, workspace_id, kind))


@router.get("/keys", response_model=AnalyticsKeysOut)
def keys(
    _: Reader,
    service: Analytics,
    days: Days = 30,
    workspace_id: Workspace = None,
    kind: Kind = None,
) -> AnalyticsKeysOut:
    return AnalyticsKeysOut.model_validate(service.keys(days, workspace_id, kind))


@router.get("/costs", response_model=AnalyticsCostsOut)
def costs(
    _: Reader,
    service: Analytics,
    days: Days = 30,
    workspace_id: Workspace = None,
    kind: Kind = None,
) -> AnalyticsCostsOut:
    return AnalyticsCostsOut.model_validate(service.costs(days, workspace_id, kind))
