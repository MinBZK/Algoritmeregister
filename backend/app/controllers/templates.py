import json
import os
from functools import lru_cache
from pathlib import Path

from app import schemas
from app.schemas.misc import Language


def get_supplier_names(language: Language, standard_version: str) -> list[str]:
    filenames = os.listdir(f"app/data/templates/{standard_version}/{language.value}")
    return [filename[:-5] for filename in filenames]


@lru_cache(maxsize=3)
def get_supplier_templates(
    supplier: str, standard_version: str, language: Language
) -> tuple[str, list[schemas.AlgoritmeVersionTemplate]]:
    file_path = Path(f"app/data/templates/{standard_version}/{language.value}/{supplier}.json")
    with open(file_path, encoding="utf-8") as filehandler:
        json_obj = json.load(filehandler)
        if isinstance(json_obj, dict):
            display_name = json_obj.get("supplier_name", supplier)
            templates = [schemas.AlgoritmeVersionTemplate(**t) for t in json_obj["templates"]]
        else:
            display_name = supplier
            templates = [schemas.AlgoritmeVersionTemplate(**t) for t in json_obj]
        return display_name, templates


@lru_cache(maxsize=1)
def get_template_summary(
    language: Language, standard_version: str
) -> list[schemas.StandardSupplier]:
    suppliers = get_supplier_names(language, standard_version)

    suppliers_summary: list[schemas.StandardSupplier] = []
    for supplier in suppliers:
        display_name, templates = get_supplier_templates(supplier, standard_version, language)

        templates_summary = []
        for template in templates:
            templates_summary.append(schemas.TemplateSummary(name=template.name, id=template.id))
        templates_summary.sort(key=lambda t: t.name.lower())

        supplier_summary = schemas.StandardSupplier(
            name=display_name, algorithm_descriptions=templates_summary
        )
        suppliers_summary.append(supplier_summary)
    suppliers_summary.sort(key=lambda s: s.name.lower())
    return suppliers_summary


def get_template_by_id(
    standard_version: str, id: str, language: Language
) -> schemas.AlgoritmeVersionTemplate | None:
    suppliers = get_supplier_names(language, standard_version)

    templates: list[schemas.AlgoritmeVersionTemplate] = []
    for supplier in suppliers:
        _, supplier_templates = get_supplier_templates(supplier, standard_version, language)
        templates.extend(supplier_templates)

    for template in templates:
        if id == template.id:
            return template
