"""Load protocol, tls and hub without Home Assistant installed."""
import importlib.util
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).parent.parent / "custom_components" / "jelly_coway"
package = types.ModuleType("jelly_coway_core")
package.__path__ = [str(ROOT)]
sys.modules["jelly_coway_core"] = package
for name in ("protocol", "tls", "hub"):
    spec = importlib.util.spec_from_file_location(f"jelly_coway_core.{name}", ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

import pytest


@pytest.fixture(autouse=True)
def _our_custom_components():
    """The HA test kit ships its own custom_components package; add ours to it."""
    try:
        import custom_components
    except ImportError:
        yield
        return
    ours = str(ROOT.parent)
    if ours not in custom_components.__path__:
        custom_components.__path__.append(ours)
    yield
