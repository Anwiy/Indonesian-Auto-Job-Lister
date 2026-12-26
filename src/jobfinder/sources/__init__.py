"""All available job sources, and building the ones enabled in config.yaml."""

import logging
from collections.abc import Callable, Mapping

from jobfinder.config import SourceConfig
from jobfinder.sources.base import BaseSource, PoliteClient
from jobfinder.sources.greenhouse import GreenhouseSource
from jobfinder.sources.lever import LeverSource

SourceFactory = Callable[[SourceConfig, PoliteClient], BaseSource]

AVAILABLE: dict[str, SourceFactory] = {
    "greenhouse": lambda config, client: GreenhouseSource(config.companies, client),
    "lever": lambda config, client: LeverSource(config.companies, client),
}

log = logging.getLogger(__name__)


def build_sources(configs: Mapping[str, SourceConfig], client: PoliteClient) -> list[BaseSource]:
    """Create each enabled source; warn about names that don't exist (yet)."""
    sources = []
    for name, config in configs.items():
        if not config.enabled:
            continue
        factory = AVAILABLE.get(name)
        if factory is None:
            log.warning(
                "Source %r in config.yaml isn't available. Available: %s",
                name,
                ", ".join(AVAILABLE),
            )
            continue
        sources.append(factory(config, client))
    return sources
