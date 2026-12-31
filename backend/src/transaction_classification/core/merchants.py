"""The merchant types that a payee can have (Taxonomy Design, section 3.1)."""

from enum import StrEnum


class MerchantType(StrEnum):
    """What sort of store or service a payee is. Optional, and only used by rules.

    The key is saved and never changes its meaning. The page has the names.
    """

    GROCERIES = "groceries"
    CONVENIENCE_STORE = "convenience_store"
    RESTAURANT = "restaurant"
    CAFE = "cafe"
    LIQUOR_STORE = "liquor_store"
    GAS_STATION = "gas_station"
    PARKING_AND_TOLLS = "parking_and_tolls"
    PUBLIC_TRANSPORT = "public_transport"
    DRUGSTORE = "drugstore"
    HEALTH_CARE = "health_care"
    BEAUTY_SUPPLIES = "beauty_supplies"
    PERSONAL_CARE = "personal_care"
    CLOTHING = "clothing"
    HARDWARE_STORE = "hardware_store"
    FURNITURE = "furniture"
    ELECTRONICS = "electronics"
    BOOKS_AND_HOBBIES = "books_and_hobbies"
    SPORTS = "sports"
    PET_STORE = "pet_store"
    DEPARTMENT_STORE = "department_store"
    ONLINE_STORE = "online_store"
    TRAVEL = "travel"
    ENTERTAINMENT = "entertainment"
    UTILITIES = "utilities"
