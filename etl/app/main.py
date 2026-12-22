from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError

from app.database.config import engine
from app.services import Extractor, Transformer, Loader

app = FastAPI(
    docs_url="/api-docs",
    title="ETL Algoritmeregister",
    swagger_ui_parameters={
        "displayRequestDuration": True,
        "defaultModelsExpandDepth": -1,
    },
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")

DATABASE_NOT_READY = (
    "De database is nog niet klaar: de backend voert de databasemigraties nog uit. "
    "Wacht tot http://localhost:8000/api-docs bereikbaar is en probeer het opnieuw."
)


def _missing_columns(dataframes: dict) -> list[str]:
    """Columns the load would write that the database does not have yet. The
    backend creates the schema with Alembic on start; until it has finished,
    tables or columns are missing and the load would fail halfway.
    """
    inspector = inspect(engine)
    missing = []
    for table, df in dataframes.items():
        if not inspector.has_table(table):
            missing.append(table)
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        missing += [f"{table}.{column}" for column in df.columns if column not in existing]
    return missing


@app.get("/")
async def read_index():
    return FileResponse("app/static/index.html")


@app.get("/load", response_model=dict[str, str])
async def load():
    json = Extractor().get_json()

    transformer = Transformer(json)
    dataframes = {
        table: transformer.json_to_df(table_name=table)
        for table in (
            "organisation",
            "organisation_details",
            "algoritme",
            "algoritme_version",
            "action_history",
        )
    }

    try:
        missing = _missing_columns(dataframes)
    except OperationalError:
        missing = ["database unreachable"]
    if missing:
        return JSONResponse(
            status_code=503,
            content={"message": DATABASE_NOT_READY, "missing": ", ".join(missing)},
        )

    Loader().update_database(*dataframes.values())

    return {"message": "Update gelukt!"}
