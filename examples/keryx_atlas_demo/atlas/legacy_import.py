from .pricing import compute_shipping

SHIPPING_MODE = "flat"


def shipping_label() -> str:
    return f"{SHIPPING_MODE}:{compute_shipping(1)}"
