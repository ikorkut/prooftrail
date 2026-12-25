"""Plugin Manager: load plugins from dotted paths and check the interface (K-39).

Paths are sorted before loading; plugins are returned sorted by name, so results never
depend on the order in config.toml (T-13). Any problem stops startup with a clear message.
"""

import importlib
from collections.abc import Sequence

from prooftrail.plugins.base import AnalysisPlugin


class PluginLoadError(Exception):
    """A configured plugin cannot be loaded or does not follow the interface."""


def load_plugins(paths: Sequence[str]) -> tuple[AnalysisPlugin, ...]:
    plugins: list[AnalysisPlugin] = []
    for path in sorted(paths):
        plugin = _check_interface(path, _instantiate(path))
        if any(p.name == plugin.name for p in plugins):
            raise PluginLoadError(f"Aynı adlı iki eklenti: {plugin.name} ({path})")
        plugins.append(plugin)
    return tuple(sorted(plugins, key=lambda p: p.name))


def rule_set_version(plugins: Sequence[AnalysisPlugin]) -> str:
    """K-80: the loaded plugins as sorted "name@version" items."""
    return ",".join(sorted(f"{p.name}@{p.version}" for p in plugins))


def _instantiate(path: str) -> object:
    module_name, _, class_name = path.partition(":")
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        raise PluginLoadError(
            f"Eklenti modülü yüklenemedi: {module_name} ({type(exc).__name__})"
        ) from None
    cls = getattr(module, class_name, None)
    if not isinstance(cls, type):
        raise PluginLoadError(f"Eklenti sınıfı bulunamadı: {path}")
    try:
        return cls()
    except Exception as exc:
        raise PluginLoadError(f"Eklenti oluşturulamadı: {path} ({type(exc).__name__})") from None


def _check_interface(path: str, plugin: object) -> AnalysisPlugin:
    name = getattr(plugin, "name", None)
    version = getattr(plugin, "version", None)
    missing = getattr(plugin, "missing_context", None)
    importance = getattr(plugin, "importance", None)
    problems = []
    if not isinstance(name, str) or not name.strip():
        problems.append("name boş olmayan bir metin olmalı")
    if not isinstance(version, str) or not version.strip():
        problems.append("version boş olmayan bir metin olmalı")
    if not isinstance(missing, tuple) or not all(isinstance(m, str) for m in missing):
        problems.append("missing_context bir metin demeti (tuple[str, ...]) olmalı")
    if not isinstance(importance, str) or not importance.strip():
        problems.append("importance boş olmayan bir metin olmalı (K-114)")
    if not callable(getattr(plugin, "analyze", None)):
        problems.append("analyze(events, config) metodu yok")
    if problems or not isinstance(plugin, AnalysisPlugin):
        raise PluginLoadError(f"Eklenti arayüze uymuyor: {path}: {'; '.join(problems)}")
    return plugin
