"""MacOS System and GUI domain services."""

import logging
import os
from pathlib import Path

from . import launchctl

__all__ = ["Service", "locate"]


logger = logging.getLogger(__name__)


class Service:
    """A LaunchAgent or LaunchDaemon service."""

    def __init__(self, path: Path) -> None:
        """Initialize a service.

        :param path: The path to the service file.
        """
        self._path = path

    @property
    def domain(self) -> str:
        """The service domain."""
        return launchctl.DOMAIN_SYS if os.getenv("SUDO_USER") else f"{launchctl.DOMAIN_GUI}/{os.geteuid()}"

    @property
    def file(self) -> str:
        """The absolute path to the service file."""
        return str(self._path.absolute())

    @property
    def id(self) -> str:
        """The service ID in the system domain."""
        return f"{self.domain}/{self.name}" if os.getenv("SUDO_USER") else ""

    @property
    def name(self) -> str:
        """The service name (service file name without extension)."""
        return self._path.stem

    @property
    def path(self) -> Path:
        """The path to the service file."""
        return self._path

    def validate(self) -> None:
        """Validate the service.

        A service is considered valid if it is part of the active domain and is not a macOS system service.

        :raises RuntimeError: When the service is not valid.
        """
        if self.domain == launchctl.DOMAIN_SYS:
            if self.file.startswith("/System"):
                msg = f"{self.name} is a macOS system service"
                raise RuntimeError(msg)

            if self.file.startswith("/Users"):
                msg = f"{self.name} is not in the {self.domain} domain"
                raise RuntimeError(msg)
        elif not self.file.startswith("/Users"):
            msg = f"{self.name} is not in the {self.domain} domain"
            raise RuntimeError(msg)


def locate(name: str, reverse_domains: list[str]) -> Service:
    """Locate a service.

    If an absolute or relative path is part of `name` that path is used to find the service. If a path is not present
    all directories containing services for the current domain will be searched.

    :param name: The service name, with optional absolute/relative path and file extension.
    :param reverse_domains: A list of reverse domains to prepend to the service name.

    :raises ValueError: When a service is not found or a service name without path and/or domain is provided and there
    no reverse domains are configured.
    """
    logger.debug('Locating service "%s"', name)
    original_name = name
    service_path = None

    if not name.endswith(".plist"):
        name = f"{name}.plist"

    path = Path(name)

    logger.debug("Generating potential file paths")

    # Path normalizes away an explicit "./" prefix.
    if path.name != name:
        file_paths = [path.expanduser().absolute()]
    else:
        if len(path.suffixes) > 1:
            file_names = [path.name]
        elif reverse_domains:
            file_names = [f"{rd}.{path.name}" for rd in reverse_domains]
        else:
            msg = "No reverse domains configured"
            raise ValueError(msg)

        file_paths = [p.joinpath(n) for p in get_paths() for n in file_names]

    for file_path in file_paths:
        logger.debug('Trying "%s"', file_path)

        if file_path.is_file():
            service_path = file_path
            break

    if not service_path:
        msg = f'Service "{original_name}" not found'
        raise ValueError(msg)

    logger.debug('Service found, using "%s"', service_path)
    service = Service(service_path)

    logger.debug("Validating service")
    service.validate()

    return service


def get_paths() -> list[Path]:
    """Get service paths for the active domain.

    :raises ValueError: When no service paths are found.
    """
    logger.debug("Identifying service paths")

    base_paths = ["/", "/System"] if os.getenv("SUDO_USER") else [Path.home()]
    service_paths = []

    for base in base_paths:
        for path in ["Library/LaunchAgents", "Library/LaunchDaemons"]:
            service_path = Path(base, path)

            if service_path.is_dir():
                service_paths.append(service_path)

    if not service_paths:
        msg = "No service paths found"
        raise ValueError(msg)

    return service_paths
