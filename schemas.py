"""Data models shared by the whole app."""
from enum import Enum
from pydantic import BaseModel, ConfigDict

TEXT_FIELDS = ["invoice_number", "invoice_date", "place_of_supply_state", "supplier_gstin", "buyer_gstin"]
MONEY_FIELDS = ["taxable_value", "cgst", "sgst", "igst", "round_off", "other_charges", "grand_total"]


class InvoiceData(BaseModel):
    """Every key is required; null means no value."""
    model_config = ConfigDict(extra="forbid")
    invoice_number: str | None
    invoice_date: str | None
    place_of_supply_state: str | None
    supplier_gstin: str | None
    buyer_gstin: str | None
    taxable_value: float | None
    cgst: float | None
    sgst: float | None
    igst: float | None
    round_off: float | None
    other_charges: float | None
    grand_total: float | None
    is_sez: bool | None
    unreadable_fields: list[str]
    extraction_notes: list[str]

    @classmethod
    def blank(cls, note: str) -> "InvoiceData":
        """Empty invoice used when extraction fails."""
        return cls(**dict.fromkeys(TEXT_FIELDS + MONEY_FIELDS), is_sez=None,
                unreadable_fields=TEXT_FIELDS + MONEY_FIELDS, extraction_notes=[note])


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    COULD_NOT_CHECK = "COULD_NOT_CHECK"


class CheckResult(BaseModel):
    name: str
    status: Status
    message: str
    fields: list[str]
    diff: float | None = None
