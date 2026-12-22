"""Both `app/routers/public/templates.py` and `app/routers/templates.py` guard
their logic behind an identical "version >= 1.0" check before delegating to
the same controller functions. Neither view function takes the request/auth
object as a parameter (auth is enforced at the router-decorator level via
`dependencies=`), so calling them directly is a precise, auth-free unit test
of that shared logic -- no TestClient or Authoriser override needed.
"""

import pytest
from fastapi import HTTPException

from app.routers import templates as aanleverapi_templates
from app.routers.public import templates as public_templates
from app.schemas.misc import Language

KNOWN_SUPPLIER_ID = "brickyard-zero-emissie-zone"


@pytest.mark.parametrize("templates_module", [public_templates, aanleverapi_templates])
class TestTemplateEndpoints:
    def test_get_template_list_rejects_versions_below_1_0(self, templates_module):
        with pytest.raises(HTTPException) as exc_info:
            templates_module.get_template_list("0.4", Language.NLD)
        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "ONLY_VERSION_1.0_AND_HIGHER_IS_AVAILABLE"

    def test_get_template_list_returns_suppliers_for_1_0(self, templates_module):
        suppliers = templates_module.get_template_list("1.0", Language.NLD)

        assert len(suppliers) > 0
        names = [s.name for s in suppliers]
        assert names == sorted(names, key=str.lower)
        assert "Brickyard" in names

    def test_get_one_template_rejects_versions_below_1_0(self, templates_module):
        with pytest.raises(HTTPException) as exc_info:
            templates_module.get_one_template("0.4", Language.NLD, KNOWN_SUPPLIER_ID)
        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "ONLY_VERSION_1.0_AND_HIGHER_IS_AVAILABLE"

    def test_get_one_template_returns_the_matching_template(self, templates_module):
        template = templates_module.get_one_template("1.0", Language.NLD, KNOWN_SUPPLIER_ID)

        assert template is not None
        assert template.id == KNOWN_SUPPLIER_ID

    def test_get_one_template_returns_none_for_an_unknown_id(self, templates_module):
        assert templates_module.get_one_template("1.0", Language.NLD, "does-not-exist") is None
