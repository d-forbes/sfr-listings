"""Pydantic models mirroring the American Avenue API response schema."""

from __future__ import annotations

from pydantic import BaseModel, Field

# ── Unit sub-models ──────────────────────────────────────────────────────────


class Address(BaseModel):
    """Physical address information for a unit."""

    address_line1: str = Field(alias="AddressLine1")
    address_line2: str = Field(default="", alias="AddressLine2")
    address_line3: str = Field(default="", alias="AddressLine3")
    city: str = Field(alias="City")
    state: str = Field(alias="State")
    postal_code: str = Field(alias="PostalCode")
    county: str = Field(default="", alias="County")
    country: str = Field(default="UnitedStates", alias="Country")


class FileAsset(BaseModel):
    """File attachment (e.g. image, video) associated with a unit."""

    type: str = Field(alias="Type")
    name: str = Field(alias="Name")
    url: str = Field(alias="Url")


class Unit(BaseModel):
    """Core property details (size, bedrooms, features, files)."""

    unit_number: str = Field(alias="UnitNumber")
    address: Address = Field(alias="Address")
    bedrooms: int = Field(alias="UnitBedrooms")
    bathrooms: float = Field(alias="UnitBathrooms")
    size: int = Field(alias="UnitSize")
    year_built: int | None = Field(default=None, alias="UnitYearBuilt")
    description: str = Field(default="", alias="Description")
    features: list[str] = Field(default_factory=list, alias="Features")
    files: list[FileAsset] = Field(default_factory=list, alias="Files")


# ── Extension ────────────────────────────────────────────────────────────────


class Extension(BaseModel):
    """Additional, dynamic attributes of a unit including amenities and availability."""

    metro: str = Field(alias="Metro")
    lat: float = Field(alias="Lat")
    lon: float = Field(alias="Lon")
    garage_type: str = Field(default="", alias="GarageType")
    garage_spaces: int = Field(default=0, alias="GarageSpaces")
    has_ac: bool = Field(default=False, alias="HasAC")
    heating_fuel: str = Field(default="", alias="HeatingFuel")
    dishwasher: bool = Field(default=False, alias="Dishwasher")
    laundry_hookups: bool = Field(default=False, alias="LaundryHookups")
    refrigerator: bool = Field(default=False, alias="Refrigerator")
    allow_cats: bool = Field(default=False, alias="AllowCats")
    allow_dogs: bool = Field(default=False, alias="AllowDogs")
    is_pending_rfta: bool = Field(default=False, alias="IsPendingRFTA")
    is_newly_renovated: bool = Field(default=False, alias="IsNewlyRenovated")
    has_promotion: bool = Field(default=False, alias="HasPromotion")
    price_drop_amount: float = Field(default=0, alias="PriceDropAmount")
    discount_amount: float = Field(default=0, alias="DiscountAmount")
    photo_date: str | None = Field(default=None, alias="PhotoDate")
    maintenance_eta: str | None = Field(default=None, alias="MaintenanceETA")
    turn_eta: str | None = Field(default=None, alias="TurnETA")
    is_available: bool = Field(default=True, alias="IsAvailable")
    is_showable: bool = Field(default=True, alias="IsShowable")
    is_tourable: bool = Field(default=False, alias="IsTourable")
    is_reserved: bool = Field(default=False, alias="IsReserved")
    is_accepting_application: bool = Field(default=True, alias="IsAcceptingApplication")
    syndicate_to_aapm: bool = Field(default=True, alias="SyndicateToAAPM")
    syndicate_to_zillow: bool = Field(default=True, alias="SyndicateToZillow")
    similar: list[str] = Field(default_factory=list, alias="Similar")


# ── Listing ──────────────────────────────────────────────────────────────────


class Listing(BaseModel):
    """A combined listing object embedding standard Unit data with dynamic Extension data."""

    listing_date: str = Field(alias="ListingDate")
    available_date: str = Field(alias="AvailableDate")
    max_available_date: str | None = Field(default=None, alias="MaxAvailableDate")
    rent: float = Field(alias="Rent")
    unit: Unit = Field(alias="Unit")
    extension: Extension = Field(alias="Extension")

    model_config = {"populate_by_name": True}


# ── Metro ────────────────────────────────────────────────────────────────────


class MetroState(BaseModel):
    """State abbreviation and full name reference."""

    full_name: str
    abbreviation: str


class MetroImage(BaseModel):
    """Hero image mapped to a metro region."""

    url: str
    alt_text: str


class Metro(BaseModel):
    """A metro region containing metadata and its associated rental listings."""

    name: str
    description: str = ""
    state: MetroState
    image: MetroImage
    total: int
    list_total: int
    lat: float
    lon: float
    listings: list[Listing] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


# ── Top-level response ──────────────────────────────────────────────────────

# The API returns dict[str, Metro] where keys are metro codes (e.g. "ags")
AllListingsResponse = dict[str, Metro]
