"""Database addresses such as postgresql://user:password@host:5432/name?sslmode=require"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from urllib.parse import unquote

from . import SourceError


@dataclass
class Address:
    scheme: str
    host: str
    port: int
    user: str
    password: str
    database: str
    options: dict[str, str] = field(default_factory=dict)

    @property
    def local(self) -> bool:
        """This PC or the home or office network, where databases often have no encryption."""
        if self.host == "localhost" or "." not in self.host and ":" not in self.host:
            return True
        try:
            return ipaddress.ip_address(self.host).is_private
        except ValueError:
            return False

    def hide(self, text: str) -> str:
        return text.replace(self.password, "***") if self.password else text


def parse(url: str, schemes: tuple[str, ...], port: int) -> Address:
    """Split an address by hand: urlparse() breaks on passwords that contain [ or ]."""
    url = url.strip()
    scheme, found, rest = url.partition("://")
    if not found or scheme.lower() not in schemes:
        raise SourceError(f"The database address should start with {schemes[0]}://")
    if "[YOUR-PASSWORD]" in rest:
        raise SourceError("Replace [YOUR-PASSWORD] in the database address with your database password.")
    userinfo, _, hostpart = rest.rpartition("@")
    user, _, password = userinfo.partition(":")
    hostport, _, path = hostpart.partition("/")
    if hostport.startswith("["):  # IPv6
        host, _, after = hostport[1:].partition("]")
        number = after.removeprefix(":")
    else:
        host, _, number = hostport.partition(":")
    database, _, query = path.partition("?")
    if not host or not user:
        raise SourceError("The database address is missing its host or user.")
    if number and not number.isdigit():
        raise SourceError("The port in the database address is not a number.")
    options = dict(part.split("=", 1) for part in query.split("&") if "=" in part)
    return Address(scheme.lower(), host, int(number or port), unquote(user), unquote(password), unquote(database),
                   {k.lower(): unquote(v) for k, v in options.items()})
