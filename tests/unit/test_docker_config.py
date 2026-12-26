"""K-120: docker/config.toml differs from config.toml only in server.host and database.url."""

import tomllib
from pathlib import Path

from prooftrail.config import load_config
from tests.support import ROOT

REPO = ROOT / "config.toml"
DOCKER = ROOT / "docker" / "config.toml"


def flat(path: Path) -> dict[tuple[str, str], object]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return {(section, key): value for section, keys in data.items() for key, value in keys.items()}


def test_only_host_and_url_differ() -> None:
    repo, docker = flat(REPO), flat(DOCKER)
    assert repo.keys() == docker.keys()
    differ = {key for key in repo if repo[key] != docker[key]}
    assert differ == {("server", "host"), ("database", "url")}
    assert docker[("server", "host")] == "0.0.0.0"
    assert docker[("database", "url")] == "sqlite:////data/prooftrail.db"


def test_config_hash_is_the_same() -> None:
    repo, docker = load_config(REPO), load_config(DOCKER)
    assert docker.config_hash == repo.config_hash
    assert docker.database.path == Path("/data/prooftrail.db")
    assert (docker.analysis, docker.plugins) == (repo.analysis, repo.plugins)
