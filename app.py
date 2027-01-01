"""Streamlit verification workbench."""
import hashlib

import streamlit as st
from dotenv import load_dotenv

import storage
from extractors import BACKENDS, MAX_PAGES, ExtractionError, to_pages
from schemas import MONEY_FIELDS, TEXT_FIELDS, InvoiceData, Status
from validators import overall_status, run_checks

load_dotenv()
st.set_page_config(page_title="GST Verification Workbench", layout="wide")
st.title("GST Invoice Verification Workbench")
PILLS = {Status.PASS: ":green-badge[Pass]", Status.FAIL: ":red-badge[Fail]",
        Status.COULD_NOT_CHECK: ":orange-badge[Couldn't Check]"}

top = st.columns([3, 2, 1, 1])
upload = top[0].file_uploader("Invoice", type=["pdf", "png", "jpg", "jpeg"])
backend = top[1].selectbox("Backend", list(BACKENDS))
clicked = top[2].button("Extract & Verify", disabled=upload is None, type="primary")
badge = top[3].empty()
if upload is None:
    st.stop()

data = upload.getvalue()
file_id = hashlib.sha256(data).hexdigest()[:12]
try:
    pages = to_pages(data)
except Exception as error:
    st.error(f"Could not open this file: {error}")
    st.stop()

if clicked:
    raw, failure = "", None
    with st.spinner("Reading the invoice..."):
        try:
            if len(pages) > MAX_PAGES:
                raise ExtractionError(f"More than {MAX_PAGES} pages: review by hand")
            invoice, raw = BACKENDS[backend]().extract_invoice(pages)
        except ExtractionError as error:
            failure, raw = str(error), error.raw
            invoice = InvoiceData.blank(failure)
    run = st.session_state.get("run", 0) + 1
    st.session_state.update(run=run, result=dict(
        file_id=file_id, invoice=invoice, raw=raw, failure=failure, backend=backend))

left, right = st.columns([1.1, 1])
with left:
    page = st.number_input("Page", 1, len(pages), 1, key=f"page-{file_id}") if len(pages) > 1 else 1
    st.image(pages[page - 1])

result = st.session_state.get("result")
if not result or result["file_id"] != file_id:
    right.info("Click Extract & Verify.")
    st.stop()

original: InvoiceData = result["invoice"]
run = st.session_state.run
with right:
    if result["failure"]:
        st.error(result["failure"])
    banner = st.empty()
    values, pill_slots, bad = {}, {}, []
    for name in TEXT_FIELDS + MONEY_FIELDS:
        box, pill_slots[name] = st.columns([4, 1], vertical_alignment="bottom")
        old = getattr(original, name)
        text = box.text_input(name.replace("_", " ").title(), "" if old is None else str(old),
                            key=f"{name}-{run}").strip()
        values[name] = text or None
        if text and name in MONEY_FIELDS:
            try:
                values[name] = InvoiceData.__pydantic_validator__.validate_assignment(
                    original.model_copy(), name, text.replace(",", "")).__dict__[name]
            except ValueError:
                values[name] = None
                bad.append(name)
                box.error("Not a number")
    values["is_sez"] = st.checkbox("SEZ supply", bool(original.is_sez), key=f"sez-{run}")
    # A value typed in by the user is no longer unreadable
    still = [f for f in original.unreadable_fields if values.get(f) is None]
    unreadable = st.multiselect("Printed but unreadable", TEXT_FIELDS + MONEY_FIELDS,
                                still, key=f"unread-{run}-{len(still)}")
    invoice = InvoiceData(**values, unreadable_fields=list(dict.fromkeys(unreadable + bad)),
                        extraction_notes=original.extraction_notes)
    checks = run_checks(invoice)
    status = overall_status(invoice, checks)

    for name, slot in pill_slots.items():
        found = [c.status for c in checks if name in c.fields]
        if found:
            worst = next(s for s in [Status.FAIL, Status.COULD_NOT_CHECK, Status.PASS] if s in found)
            slot.markdown(PILLS[worst])
    failed = sum(c.status == Status.FAIL for c in checks)
    skipped = sum(c.status == Status.COULD_NOT_CHECK for c in checks)
    show = banner.success if status == "AUTO_VERIFIED" else banner.error if failed else banner.warning
    show(f"{status}: {failed} checks failed, {skipped} couldn't check")
    badge.markdown(":green-badge[AUTO_VERIFIED]" if status == "AUTO_VERIFIED" else ":orange-badge[NEEDS_REVIEW]")
    for note in invoice.extraction_notes:
        st.warning(f"Model note: {note}")
    st.dataframe([{"check": c.name, "status": c.status.value, "message": c.message, "diff": c.diff}
                for c in checks], hide_index=True)

entry = dict(filename=upload.name, backend=result["backend"], raw_model_output=result["raw"],
            check_results=[c.model_dump(mode="json") for c in checks],
            corrected_values=invoice.model_dump())
st.divider()
confirmed = status == "AUTO_VERIFIED" or st.checkbox("I checked this against the document", key=f"ok-{run}")
flagged = st.session_state.get("flagged") == run
a, b, c = st.columns(3)
if b.button("Save Corrections"):
    storage.log(action="correction", **entry)
    st.success("Saved")
if c.button("Flag as Unreadable"):
    storage.log(action="unreadable", **entry)
    st.session_state.flagged = run
    st.rerun()
if flagged:
    st.warning("Flagged as unreadable: export is off.")
record = {**invoice.model_dump(), "status": status, "approved_by_user": True,
        "failed_or_unchecked": [c.name for c in checks if c.status != Status.PASS]}
with a:
    st.write("Approve & Export")
    off = flagged or not confirmed
    st.download_button("CSV", storage.to_csv(record), "invoice.csv", disabled=off)
    st.download_button("JSON", storage.to_json(record), "invoice.json", disabled=off)
