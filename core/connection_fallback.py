"""Safe fallback detection for transient VPN location API failures."""

def should_offer_automatic_fallback(city: str | None, code: int, output: str) -> bool:
    """Offer automatic/last-server connection only after a location-fetch failure.

    This deliberately does not retry silently: automatic selection may choose a
    different city from the one the user requested.
    """
    if not city or code == 0:
        return False
    message = (output or "").casefold()
    markers = (
        "unable to fetch locations",
        "failed to fetch locations",
        "не удалось получить список локаций",
        "не удалось загрузить список локаций",
    )
    return any(marker in message for marker in markers)
