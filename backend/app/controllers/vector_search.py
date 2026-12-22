from fastapi import HTTPException, status
from sqlalchemy.orm import selectinload

from app import models, schemas
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.schemas import State

_ALGORITME_VERSION_LOAD = selectinload(models.AlgoritmeVersion.algoritme).selectinload(
    models.Algoritme.organisation
)


def search_similar(
    lars, db, language, model, min_score: int
) -> schemas.AlgoritmeSimilarQueryResponse:
    if lars[0] == "C":
        current = (
            db.query(models.AlgoritmeVersion)
            .options(_ALGORITME_VERSION_LOAD)
            .join(models.Algoritme)
            .filter(
                models.Algoritme.lars == lars[1:],
                models.AlgoritmeVersion.preview_active,
                models.AlgoritmeVersion.language == language,
            )
            .first()
        )
    else:
        current = (
            db.query(models.AlgoritmeVersion)
            .options(_ALGORITME_VERSION_LOAD)
            .join(models.Algoritme)
            .filter(
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.language == language,
                models.AlgoritmeVersion.state == State.PUBLISHED,
            )
            .first()
        )

    if current is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kan algoritme niet vinden.",
        )

    # pgvector also exposes l2_distance / l1_distance / max_inner_product; cosine
    # is the one that matches how these embeddings are normalised.
    distance_func = model.cosine_distance

    _results = (
        db.query(models.AlgoritmeVersion, distance_func(getattr(current, model.key)))
        .options(_ALGORITME_VERSION_LOAD)
        .order_by(distance_func(getattr(current, model.key)))
        .filter(
            models.AlgoritmeVersion.language == language,
            models.AlgoritmeVersion.id != current.id,
            models.AlgoritmeVersion.state == State.PUBLISHED,
        )
        .limit(5)
    ).all()

    _results = [item for item in _results if (1 - item[1]) * 100 > min_score]
    results = [item[0] for item in _results]
    scores = [(1 - item[1]) * 100 for item in _results]

    # Resolve ancestors before these rows are serialised. Left unresolved they
    # serialise as null and the frontend falls back to the short redirecting
    # link -- correct, but it pays the redirect this change exists to remove.
    # One CTE for the whole block; see OrganisationRepository.get_hierarchy_paths.
    hierarchy_paths = OrganisationRepository(db).get_hierarchy_paths([r.org_id for r in results])
    for row in results:
        row.hierarchy_path = hierarchy_paths.get(row.org_id, "")

    filter_data = schemas.AlgoritmeFilterData(
        organisation=None,
        publicationcategory=None,
        impact_assessment=None,
        organisationtype=None,
    )

    return schemas.AlgoritmeSimilarQueryResponse(
        scores=scores,
        results=results,
        total_count=10,
        filter_data=filter_data,
        selected_filters=[],
    )
