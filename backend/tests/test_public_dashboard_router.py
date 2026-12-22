"""Every endpoint here is a one-line delegation to a controller or repository
method, wrapped in `@cache(...)`. None were exercised by TestClient before.
Rather than one near-identical test per endpoint, this patches each
endpoint's one call site to return `[]` (valid for every `response_model`
here, since they are all `list[...]`) and drives the whole set through one
parametrized table -- same line coverage, far less repetition.

Functions imported directly into `app.routers.public.dashboard`'s namespace
(`from x import y`) are patched on the `dashboard` module itself: the router
captured its own reference to `y` at import time, so patching the origin
module would not affect what the route actually calls.
"""

import pytest
from fastapi.testclient import TestClient
from fastapi_cache import FastAPICache
from fastapi_cache.backends.inmemory import InMemoryBackend

from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.main import app
from app.routers.public import dashboard

client = TestClient(app)


@pytest.fixture(autouse=True, scope="module")
def _init_cache():
    # `@cache(...)` needs `FastAPICache.init()`, normally run from a
    # fire-and-forget task in the app's lifespan -- too racy to rely on with
    # a bare TestClient request, so it's done explicitly here instead.
    FastAPICache.init(InMemoryBackend())


ENDPOINTS = [
    ("/api/organisation/top-20/NLD", OrganisationRepository, "get_top_20"),
    (
        "/api/organisation/joined-permonth",
        dashboard,
        "get_all_organisations_joined_date",
    ),
    (
        "/api/algorithm/published-permonth",
        AlgoritmeVersionRepository,
        "get_all_published_first_version",
    ),
    (
        "/api/algorithm/status-permonth/NLD",
        AlgoritmeVersionRepository,
        "get_status_counts_permonth",
    ),
    (
        "/api/algorithm/publication-categories-permonth/NLD",
        AlgoritmeVersionRepository,
        "get_pubcat_counts_permonth",
    ),
    (
        "/api/organisation/publishing-permonth",
        dashboard,
        "build_publishing_organisations_permonth",
    ),
    (
        "/api/algorithm/publication-categories/NLD",
        AlgoritmeVersionRepository,
        "get_all_published_by_pubcat",
    ),
    ("/api/organisation/municipalities", dashboard, "get_governmental_organisations"),
    ("/api/organisation/provinces", dashboard, "get_governmental_organisations"),
    (
        "/api/organisation/water-authorities",
        dashboard,
        "get_governmental_organisations",
    ),
    ("/api/organisation/safety-regions", dashboard, "get_governmental_organisations"),
    (
        "/api/organisation/environmental-services",
        dashboard,
        "get_governmental_organisations",
    ),
    ("/api/organisation/zbo", dashboard, "get_zbo_organisations"),
    ("/api/organisation/ggd-regions", dashboard, "get_governmental_organisations"),
    ("/api/organisation/tax-collaborations", dashboard, "get_tax_collaborations"),
    ("/api/organisation/jeugdzorgregios", dashboard, "get_jeugdzorgregios"),
    (
        "/api/algorithm/national-organisations/NLD",
        OrganisationRepository,
        "get_overview_published_nat_org_public",
    ),
    (
        "/api/algorithm/publication-categories-per-ministry/NLD",
        OrganisationRepository,
        "get_overview_published_by_pubcat_per_ministry",
    ),
]


@pytest.mark.parametrize("url,target,attr", ENDPOINTS)
def test_dashboard_endpoint_returns_the_repository_result(url, target, attr, monkeypatch):
    def fake(*_args, **_kwargs):
        return []

    monkeypatch.setattr(target, attr, fake)

    response = client.get(url)

    assert response.status_code == 200
    assert response.json() == []
