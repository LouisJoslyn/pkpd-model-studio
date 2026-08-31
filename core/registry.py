"""
Model registry: maps user-facing names/aliases (e.g. "#2-compartment
model", "TMDD", "indirect response", "minPBPK") to the corresponding model
module, so an agent (or a human) can say "simulate the 2-compartment
model" and the right RHS/parameter set is found automatically.
"""
from __future__ import annotations
import importlib
import re
from typing import Dict, List

_MODEL_MODULE_NAMES = [
    "models.two_compartment.model",
    "models.two_compartment_tmdd.model",
    "models.indirect_response.model",
    "models.minpbpk.model",
]


def _normalize(s: str) -> str:
    s = s.lower().strip()
    s = s.lstrip("#")
    s = re.sub(r"[\s_-]+", " ", s)
    return s.strip()


class ModelRegistry:
    def __init__(self):
        self._modules = {}
        self._alias_map: Dict[str, str] = {}
        for mod_name in _MODEL_MODULE_NAMES:
            mod = importlib.import_module(mod_name)
            key = mod.MODEL_NAME
            self._modules[key] = mod
            self._alias_map[_normalize(key)] = key
            for alias in getattr(mod, "ALIASES", []):
                self._alias_map[_normalize(alias)] = key

    def list_models(self) -> List[str]:
        return list(self._modules.keys())

    def describe(self) -> Dict[str, str]:
        return {k: m.DISPLAY_NAME for k, m in self._modules.items()}

    def resolve(self, name: str):
        """Return the model module matching `name` (exact key or any alias,
        fuzzy on whitespace/hyphen/underscore/leading '#')."""
        norm = _normalize(name)
        if norm in self._alias_map:
            return self._modules[self._alias_map[norm]]
        # substring fallback: e.g. "run the 2 compartment model please"
        for alias_norm, key in self._alias_map.items():
            if alias_norm in norm or norm in alias_norm:
                return self._modules[key]
        raise KeyError(
            f"Could not resolve model name {name!r}. Known models: {self.list_models()} "
            f"(aliases include e.g. '2-compartment', 'tmdd', 'indirect response', 'minpbpk')."
        )

    def get(self, model_name: str):
        return self._modules[model_name]


REGISTRY = ModelRegistry()
