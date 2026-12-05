"""Naprawa X-Forwarded-For: parser zaufanego lancucha proxy."""

import ipaddress
from typing import List, Optional


def _valid_ip(value: str) -> Optional[str]:
    """Zwroc znormalizowany adres IP albo None, jesli wartosc jest niepoprawna."""
    text = (value or "").strip()
    if not text:
        return None
    if text.startswith("[") and "]" in text:
        text = text[1:text.index("]")]
    if text.count(":") == 1 and "." in text:
        text = text.split(":")[0]
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return None


def resolve_client_ip(
    peer_host: Optional[str],
    forwarded_for: Optional[str],
    trusted_proxy: bool,
    trusted_hops: int = 1,
) -> str:
    """Ustal tozsamosci klienta do rate-limitu.

    - Bez zaufanego proxy naglowek jest CALKOWICIE ignorowany (nie da sie go podrobic).
    - Z zaufanym proxy bierzemy wpis `trusted_hops` od PRAWEJ strony, bo tylko
      tyle ostatnich wpisow dolozyl nasz wlasny, zaufany lancuch. Wszystko
      na lewo od tego pochodzi od klienta i jest nieufne.
    - Niepoprawne wpisy sa odrzucane; przy braku sensownego wyniku wracamy
      do adresu peera.
    """
    peer = _valid_ip(peer_host or "") or "unknown"
    if not trusted_proxy:
        return peer
    chain: List[str] = []
    for part in (forwarded_for or "").split(","):
        candidate = _valid_ip(part)
        if candidate:
            chain.append(candidate)
    if not chain:
        return peer
    hops = max(1, int(trusted_hops or 1))
    index = len(chain) - hops
    if index < 0:
        return peer
    return chain[index]
