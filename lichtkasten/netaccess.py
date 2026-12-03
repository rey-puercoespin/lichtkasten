# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
"""Auswertung von ``bind``: auf welcher Adresse gelauscht wird und wer zugreifen darf.

``bind`` ist eine Adresse oder eine Liste (Kommandozeile: durch Komma getrennt).
Jeder Eintrag ist

* eine Adresse **dieses Computers** (z. B. ``127.0.0.1``, ``192.168.2.5`` oder
  die VPN-Adresse) – dann wird nur auf dieser Netzwerkschnittstelle gelauscht;
* ``0.0.0.0`` bzw. ``::`` – auf allen Schnittstellen lauschen;
* ein **Netz** in CIDR-Schreibweise (``192.168.2.0/24``) oder eine **fremde
  Adresse** (``192.168.2.17``) – nur diese Geräte dürfen zugreifen.

Werden nur Netze/fremde Adressen angegeben, lauscht der Server auf allen
Schnittstellen und lässt außer den erlaubten Geräten nur diesen Computer selbst zu.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass, field

IPAddr = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNet = ipaddress.IPv4Network | ipaddress.IPv6Network


@dataclass
class Access:
    host: str                                   # Adresse für socket.bind
    listen: list[IPAddr] = field(default_factory=list)   # gewünschte Schnittstellen
    allow: list[IPNet] | None = None            # None = jeder, der die Schnittstelle erreicht
    local_only: set[IPAddr] | None = None       # mehrere Schnittstellen: Zieladresse prüfen

    @property
    def family(self) -> int:
        return socket.AF_INET6 if ":" in self.host else socket.AF_INET

    @property
    def wildcard(self) -> bool:
        return self.host in ("0.0.0.0", "::")

    def permits(self, client: str, local: str | None = None) -> bool:
        c = _plain(client)
        if c is None:
            return False
        if self.local_only is not None:
            loc = _plain(local) if local else None
            if loc not in self.local_only:
                return False
        if self.allow is None or c.is_loopback:
            return True
        return any(c in n for n in self.allow if n.version == c.version)

    def describe_allowed(self) -> str:
        if self.allow is None:
            return ""
        return ", ".join(str(n.network_address) if n.num_addresses == 1 else str(n)
                         for n in self.allow)


def _plain(addr) -> IPAddr | None:
    try:
        a = ipaddress.ip_address(str(addr).split("%", 1)[0])
    except ValueError:
        return None
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
        return a.ipv4_mapped
    return a


def is_local_address(a: IPAddr) -> bool:
    """True, wenn die Adresse zu einer Netzwerkschnittstelle dieses Computers gehört."""
    if a.is_loopback:
        return True
    fam = socket.AF_INET6 if a.version == 6 else socket.AF_INET
    try:
        with socket.socket(fam, socket.SOCK_STREAM) as s:
            s.bind((str(a), 0))
        return True
    except OSError:
        return False


def entries(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            out += entries(v)
        return out
    return [e for e in re.split(r"[,\s;]+", str(value).strip()) if e]


def parse(value, is_local=is_local_address) -> Access:
    """Wertet ``bind`` aus. Löst ValueError mit verständlicher Meldung aus."""
    items = entries(value)
    if not items:
        return Access("127.0.0.1", [ipaddress.ip_address("127.0.0.1")])
    listen: list[IPAddr] = []
    allow: list[IPNet] = []
    wildcard6 = wildcard = False
    for raw in items:
        e = raw.strip("[]")
        if e.lower() == "localhost":
            e = "127.0.0.1"
        if e == "*":
            e = "0.0.0.0"
        if "/" in e:
            try:
                net = ipaddress.ip_network(e, strict=False)
            except ValueError:
                raise ValueError(f"bind: “{raw}” is not a valid network (example: 192.168.2.0/24)") from None
            allow.append(net)
            continue
        try:
            a = ipaddress.ip_address(e)
        except ValueError:
            raise ValueError(f"bind: “{raw}” is not an IP address or network "
                             "(examples: 127.0.0.1, 0.0.0.0, 192.168.2.0/24, 192.168.2.17)") from None
        if a.is_unspecified:
            wildcard = True
            wildcard6 |= a.version == 6
        elif is_local(a):
            listen.append(a)
        elif a.version == 4 and str(a).endswith(".0"):
            raise ValueError(f"bind: {a} is not an address of this computer. For a whole network "
                             f"write it with a prefix length, e.g. {a}/24")
        elif a.is_multicast:
            raise ValueError(f"bind: {a} is a multicast address")
        else:
            allow.append(ipaddress.ip_network(a))

    if allow:
        # Dieser Computer darf ohnehin immer – 127.0.0.1 o. Ä. soll Netze nicht aussperren
        listen = [x for x in listen if not x.is_loopback]
    allow_or_none = allow or None
    v6 = wildcard6 or any(n.version == 6 for n in allow) or any(x.version == 6 for x in listen)
    any_host = "::" if v6 else "0.0.0.0"
    if wildcard:
        return Access(any_host, listen, allow_or_none)
    if len(listen) == 1:
        # Nur auf dieser Schnittstelle lauschen; Liste der erlaubten Geräte zusätzlich prüfen
        return Access(str(listen[0]), listen, allow_or_none)
    if listen:
        # Mehrere Schnittstellen: auf allen lauschen, Zieladresse jeder Verbindung prüfen
        return Access(any_host, listen, allow_or_none, set(listen))
    return Access(any_host, [], allow_or_none)


def url_host(a: str) -> str:
    return f"[{a}]" if ":" in a else a
