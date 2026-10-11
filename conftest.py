import os
import pytest
pytest_plugins = "pytest_homeassistant_custom_component"

@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    import custom_components
    nuestro = os.path.join(os.path.dirname(__file__), "custom_components")
    if nuestro not in custom_components.__path__:
        custom_components.__path__.insert(0, nuestro)
    yield
