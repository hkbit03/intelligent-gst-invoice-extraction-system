"""Deterministic three-outcome checks. Missing values never count as a pass."""
import re
from schemas import MONEY_FIELDS, CheckResult, InvoiceData, Status

PASS, FAIL, SKIP = Status.PASS, Status.FAIL, Status.COULD_NOT_CHECK
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
TOLERANCE = 1.00
NAMES = ("jammu and kashmir,himachal pradesh,punjab,chandigarh,uttarakhand,haryana,delhi,rajasthan,"
        "uttar pradesh,bihar,sikkim,arunachal pradesh,nagaland,manipur,mizoram,tripura,meghalaya,assam,"
        "west bengal,jharkhand,odisha,chhattisgarh,madhya pradesh,gujarat,daman and diu,"
        "dadra and nagar haveli and daman and diu,maharashtra,andhra pradesh (old),karnataka,goa,"
        "lakshadweep,kerala,tamil nadu,puducherry,andaman and nicobar islands,telangana,"
        "andhra pradesh,ladakh").split(",")
STATES = {f"{i:02d}": name for i, name in enumerate(NAMES, 1)} | {"97": "other territory"}


def state_code(value: str | None) -> str | None:
    """Turn '32', 'Kerala' or 'Kerala (32)' into '32'. Conflicts give None."""
    text = (value or "").lower().replace("&", "and").strip()
    digits = set(re.findall(r"\b\d{2}\b", text))
    name = re.sub(r"[\d()\-:,]+", " ", text).strip()
    named = next((code for code, state in STATES.items() if state == name), None)
    found = digits | ({named} if named else set())
    if len(found) != 1 or (name and not named):
        return None
    code = found.pop()
    return code if code in STATES else None


def gstin_problem(gstin: str) -> str | None:
    """Return why a GSTIN is invalid, or None."""
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", gstin):
        return "wrong format"
    if gstin[:2] not in STATES:
        return "unknown state code"
    total = 0
    for i, char in enumerate(gstin[:14]):
        product = CHARS.index(char) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return None if gstin[14] == CHARS[(36 - total % 36) % 36] else "check digit does not match"


def check_gstin_format_and_state(inv: InvoiceData) -> list[CheckResult]:
    results = []
    for field in ["supplier_gstin", "buyer_gstin"]:
        value = (getattr(inv, field) or "").strip().upper()
        problem = gstin_problem(value) if value else None
        status = SKIP if not value else FAIL if problem else PASS
        message = "Missing" if not value else problem or "Valid (not checked with the GST portal)"
        results.append(CheckResult(name=field, status=status, message=message, fields=[field]))
    return results


def check_tax_type(inv: InvoiceData) -> CheckResult:
    def result(status: Status, message: str) -> CheckResult:
        return CheckResult(name="tax_type", status=status, message=message,
                        fields=["place_of_supply_state", "cgst", "sgst", "igst"])

    supplier = (inv.supplier_gstin or "").strip().upper()
    place = state_code(inv.place_of_supply_state)
    if not supplier or gstin_problem(supplier):
        return result(SKIP, "Supplier state unknown: supplier GSTIN is missing or invalid")
    if place is None:
        return result(SKIP, "Place of supply is missing or ambiguous")
    inter = bool(inv.is_sez) or supplier[:2] != place
    needed, unused = (["igst"], ["cgst", "sgst"]) if inter else (["cgst", "sgst"], ["igst"])
    kind = "Inter-state/SEZ" if inter else "Intra-state"
    wrong = [f for f in unused if getattr(inv, f)]
    if wrong:
        return result(FAIL, f"{kind} supply should not charge {', '.join(wrong)}")
    unknown = [f for f in needed if getattr(inv, f) is None]
    unknown += [f for f in unused if f in inv.unreadable_fields]
    if unknown:
        return result(SKIP, f"{kind}: cannot confirm {', '.join(unknown)}")
    if not inter and abs(inv.cgst - inv.sgst) > TOLERANCE:
        return result(FAIL, "CGST and SGST should be equal")
    return result(PASS, f"{kind} tax heads are correct")


def check_totals_math(inv: InvoiceData) -> CheckResult:
    def result(status: Status, message: str, diff: float | None = None) -> CheckResult:
        return CheckResult(name="totals_math", status=status, message=message, fields=MONEY_FIELDS, diff=diff)

    unknown = [f for f in MONEY_FIELDS if f in inv.unreadable_fields]
    unknown += [f for f in ["taxable_value", "grand_total"] if getattr(inv, f) is None]
    if unknown or all(getattr(inv, f) is None for f in ["cgst", "sgst", "igst"]):
        return result(SKIP, f"Missing or unreadable: {', '.join(dict.fromkeys(unknown)) or 'all tax values'}")
    # Values not printed on the invoice add nothing
    expected = sum(getattr(inv, f) or 0 for f in MONEY_FIELDS[:-1])
    diff = round(inv.grand_total - expected, 2)
    status = PASS if abs(diff) <= TOLERANCE else FAIL
    return result(status, f"Expected {expected:.2f}, invoice says {inv.grand_total:.2f}", diff)


def run_checks(inv: InvoiceData) -> list[CheckResult]:
    return [*check_gstin_format_and_state(inv), check_tax_type(inv), check_totals_math(inv)]


def overall_status(inv: InvoiceData, results: list[CheckResult]) -> str:
    clean = (all(r.status == PASS for r in results) and inv.invoice_number and inv.invoice_date
            and not inv.unreadable_fields and not inv.extraction_notes)
    return "AUTO_VERIFIED" if clean else "NEEDS_REVIEW"
