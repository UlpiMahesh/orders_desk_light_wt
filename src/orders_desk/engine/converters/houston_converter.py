"""Convert the six-dealer Houston phone-order workbook to the standard Orders format.

Allocation is read from Allocation!C (Actual Allocation) at 100%.
Aqeel's sheet is included in Houston; its source heading may say Louisiana.
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L
from ...ordering import store_shipping_sort_key


# Explicit aliases for labels that are not unique by street-name alone. These map
# workbook labels to the suffix of the corresponding MarketDetails RefName.
STORE_REF_ALIASES = {
    ("NOOR", "NOORNEWANTOINE"): "NANTOINE",
    ("NOOR", "NOOR1424CYPRESS"): "CYPRES1424",
    ("NOOR", "NOORALDINEWESTFIELD"): "23221WESTFIELD",
    ("SHAFQAAT AHMED", "SHAFQAATAHMEDTIDWELL"): "TIDWEL",
    ("SHAFQAAT AHMED", "SHAFQAATAHMEDNEWTIDWELL"): "NEWTIDWEL",
    ("ALNAWAZ", "6078KATY"): "KATY6078",
    ("ALNAWAZ", "1793KATY"): "KATY1793",
}

DEALER_SHEETS = (
    "Noor", "Shafqaat Ahmed", "Alnawaz", "Amirali Charania", "Asad", "Aqeel"
)


def clean(value):
    return str(value).replace("\xa0", " ").strip() if value is not None else ""


def norm(value):
    return re.sub(r"[^A-Z0-9]", "", clean(value).upper())


def tokens(value):
    return set(re.findall(r"[A-Z0-9]+", clean(value).upper()))


def load_pack_table(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        if "current devices" not in wb.sheetnames:
            raise ValueError("Devices master is missing the 'current devices' sheet")
        ws = wb["current devices"]
        pack = {}
        for sku, _name, per in ws.iter_rows(min_row=2, max_col=3, values_only=True):
            if sku in (None, "") or per in (None, ""):
                continue
            try:
                pack[clean(sku)] = int(round(float(per)))
            except (TypeError, ValueError):
                continue
        return pack
    finally:
        wb.close()


def load_houston_stores(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        if "Sheet1" not in wb.sheetnames:
            raise ValueError("MarketDetails master is missing Sheet1")
        stores = []
        for market, name, address, ref, *_ in wb["Sheet1"].iter_rows(min_row=2, max_col=5, values_only=True):
            if clean(market).upper() != "HOUSTON":
                continue
            ref = clean(ref)
            stores.append({
                "name": clean(name),
                "address": clean(address),
                "ident": ref[7:].upper() if len(ref) > 7 else ref.upper(),
                "ref_raw": ref,
            })
        if not stores:
            raise ValueError("No HOUSTON stores found in MarketDetails.xlsx")
        return stores
    finally:
        wb.close()


def _label_variants(label, dealer):
    value = clean(label)
    # Dealer names are prefixes in most tabs; remove them before matching.
    if norm(value).startswith(norm(dealer)):
        value = value[len(dealer):].strip(" -_")
    value = re.sub(r"\b(ROCKON|FOODTOWN)\b", " ", value, flags=re.I)
    return value.strip()


def match_store(label, dealer, stores):
    """Match a dealer's short store label against Houston address/RefName fields."""
    alias_key = (dealer.upper(), norm(label))
    alias_suffix = STORE_REF_ALIASES.get(alias_key)
    if alias_suffix:
        exact = [s for s in stores if norm(s["ident"]) == norm(alias_suffix)]
        if len(exact) == 1:
            return exact[0], None
    short = _label_variants(label, dealer)
    qnorm, qtoks = norm(short), tokens(short)
    scored = []
    for store in stores:
        ref = store["ident"]
        addr = store["address"]
        rn = norm(ref)
        an = norm(addr)
        rtoks, atoks = tokens(ref), tokens(addr)
        score = 0.0
        # RefName suffixes are curated store identifiers and outrank generic
        # address-word matches (e.g. "MAIN" or "MEMORIAL").
        if qnorm and qnorm == rn:
            score = max(score, 1.25)
        elif qnorm and (qnorm in rn or rn in qnorm):
            score = max(score, 1.05)
        if qnorm and qnorm in an:
            score = max(score, 0.98)
        # Ignore generic manager/dealer words; use meaningful label tokens.
        meaningful = {t for t in qtoks if t not in {"NEW", "THE", "STORE", "ROCKON"}}
        if meaningful:
            overlap = meaningful & (rtoks | atoks)
            # Prefix matching tolerates truncated labels such as TIDWEL/TIDWELL.
            prefix_hits = sum(1 for t in meaningful if any(x.startswith(t) or t.startswith(x)
                              for x in (rtoks | atoks)))
            coverage = max(len(overlap), prefix_hits * 0.92) / len(meaningful)
            # A street number is a strong discriminator when the label contains one.
            number_hits = sum(1 for t in meaningful if t.isdigit() and t in atoks)
            compact_match = any(norm(t) in rn or norm(t) in an for t in meaningful if len(t) >= 4)
            score = max(score, coverage * 0.88 + (0.25 if number_hits else 0),
                        0.82 if compact_match else 0.0)
        if score:
            scored.append((score, store))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return None, "no candidate matched"
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.08:
        return None, "ambiguous: " + ", ".join(s["address"] for _, s in scored[:3])
    return scored[0][1], None


def find_order_block(ws):
    """Find the paired Overnight/Ground block using row 3 headers and row 2 labels."""
    cols = []
    for c in range(1, ws.max_column + 1):
        v = clean(ws.cell(3, c).value).lower()
        if v.startswith("overnight") or v.startswith("ground"):
            label = clean(ws.cell(2, c).value)
            if not label:
                # Ground is normally the next column after Overnight; row 2 repeats labels,
                # but handle merged/blank labels by borrowing the preceding label.
                label = clean(ws.cell(2, c - 1).value) if c > 1 else ""
            cols.append((c, "overnight" if v.startswith("overnight") else "ground", label))
    if not cols:
        raise ValueError(f"{ws.title}: no Overnight/Ground order block found on row 3")
    return cols


def load_allocations(wb, checks):
    if "Allocation" not in wb.sheetnames:
        raise ValueError("Source workbook is missing the required 'Allocation' sheet")
    ws = wb["Allocation"]
    # Validate the expected column so a changed workbook layout cannot silently use 90%.
    header = clean(ws.cell(2, 3).value).lower()
    if "actual allocation" not in header:
        raise ValueError(f"Allocation!C2 should be 'Actual Allocation'; found {header!r}")
    allocation = {}
    for r in range(3, ws.max_row + 1):
        sku = clean(ws.cell(r, 1).value)
        value = ws.cell(r, 3).value  # Full allocation, exactly as supplied; never column D.
        if not sku:
            continue
        if value in (None, ""):
            continue
        try:
            allocation[sku] = float(value)
        except (TypeError, ValueError):
            checks.append(("INVALID ALLOCATION", f"Allocation row {r}, SKU {sku}: column C={value!r}"))
    return allocation


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("order_file")
    ap.add_argument("--market-details", default="MarketDetails.xlsx")
    ap.add_argument("--devices", default="Devices.xlsx")
    ap.add_argument("--date", help="Order date YYYY-MM-DD (defaults to today)")
    ap.add_argument("--out", default="orders_standard_Houston.xlsx")
    args = ap.parse_args()

    order_date = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else date.today()
    date_tag = order_date.strftime("%d%b%y").upper()
    pack = load_pack_table(args.devices)
    stores = load_houston_stores(args.market_details)
    in_wb = openpyxl.load_workbook(args.order_file, data_only=True, read_only=False)
    checks = []
    try:
        missing_sheets = [s for s in DEALER_SHEETS if s not in in_wb.sheetnames]
        if missing_sheets:
            raise ValueError("Missing dealer sheet(s): " + ", ".join(missing_sheets))
        allocations = load_allocations(in_wb, checks)
        # Collect all dealer quantities first; allocation is shared across all six dealers.
        candidates = []
        duplicate_skus = set()
        matched_store_keys = set()
        store_order = {}
        for dealer in DEALER_SHEETS:
            ws = in_wb[dealer]
            block = find_order_block(ws)
            col_map = {}
            for c, shipping, label in block:
                store, issue = match_store(label, dealer, stores)
                if store is None:
                    checks.append(("STORE NOT MATCHED", f"{dealer}!{L(c)} label {label!r}: {issue}"))
                    continue
                col_map[c] = (store, shipping)
                store_order.setdefault(store["ident"], len(store_order))
                matched_store_keys.add(store["ident"])
            seen = {}
            for r in range(4, ws.max_row + 1):
                sku = clean(ws.cell(r, 1).value)
                if not sku:
                    continue
                name = clean(ws.cell(r, 2).value)
                row_has_qty = False
                for c, (store, shipping) in col_map.items():
                    raw = ws.cell(r, c).value
                    if raw in (None, "", 0, "0"):
                        continue
                    try:
                        qty = float(raw)
                    except (TypeError, ValueError):
                        checks.append(("NON-NUMERIC QTY", f"{dealer} row {r} {sku} col {L(c)}: {raw!r}"))
                        continue
                    if qty <= 0:
                        continue
                    row_has_qty = True
                    candidates.append({"dealer": dealer, "row": r, "sku": sku, "name": name,
                                       "qty": qty, "store": store, "shipping": shipping})
                if row_has_qty:
                    if sku in seen:
                        duplicate_skus.add(sku)
                        checks.append(("DUPLICATE SKU ROW - SKU HELD",
                                       f"{dealer}: SKU {sku} in rows {seen[sku]} and {r}"))
                    else:
                        seen[sku] = r

        for store in stores:
            if store["ident"] not in matched_store_keys:
                checks.append(("HOUSTON STORE NOT IN ORDER BLOCK", store["address"]))

        qty_by_sku = defaultdict(float)
        for item in candidates:
            qty_by_sku[item["sku"]] += item["qty"]
        held_skus = set(duplicate_skus)
        for sku, total in qty_by_sku.items():
            alloc = allocations.get(sku)
            if alloc is None or alloc <= 0:
                held_skus.add(sku)
                checks.append(("NO FULL ALLOCATION - SKU HELD",
                               f"{sku}: ordered {total:g}; Allocation!C (Actual Allocation) is blank or zero"))
            elif total > alloc + 1e-9:
                held_skus.add(sku)
                checks.append(("OVER FULL ALLOCATION - SKU HELD",
                               f"{sku}: combined six-dealer quantity {total:g} exceeds full Allocation!C {alloc:g}"))
            if sku not in pack:
                held_skus.add(sku)
                checks.append(("SKU NOT IN PACK TABLE", f"{sku}: missing from Devices master"))

        # Quantities can contain halves. Round at SKU level, then distribute the
        # rounded total across dealer/store cells by largest fractional remainder.
        for sku, total in qty_by_sku.items():
            if sku in held_skus:
                continue
            alloc = allocations[sku]
            target = int(total // 1)
            if total - target >= 0.5 and target + 1 <= alloc:
                target += 1
            sku_items = [x for x in candidates if x["sku"] == sku]
            for item in sku_items:
                item["final_qty"] = int(item["qty"] // 1)
            remainder = target - sum(x["final_qty"] for x in sku_items)
            for item in sorted(sku_items, key=lambda x: (-(x["qty"] - int(x["qty"])), x["dealer"], x["row"])):
                if remainder <= 0:
                    break
                if item["qty"] - int(item["qty"]) > 1e-9:
                    item["final_qty"] += 1
                    remainder -= 1
            if any(abs(x["qty"] - x["final_qty"]) > 1e-9 for x in sku_items):
                checks.append(("FRACTIONAL QUANTITY ROUNDED",
                               f"{sku}: source total {total:g} rounded to {target} across six dealer sheets"))

        grouped = defaultdict(list)
        for item in candidates:
            sku = item["sku"]
            if sku in held_skus or item.get("final_qty", 0) <= 0:
                continue
            grouped[(item["store"]["ident"], item["shipping"])].append(item)

        rows = []
        held_groups = set()
        for (ident, shipping), items in sorted(grouped.items(), key=lambda kv: store_shipping_sort_key(kv[0], store_order)):
            if any(i["sku"] not in pack for i in items):
                held_groups.add((ident, shipping))
                continue
            ref = f"{date_tag}{ident}{'O' if shipping == 'overnight' else 'G'}"
            for item in sorted(items, key=lambda x: x["sku"]):
                qty = int(item["final_qty"])
                per = pack[item["sku"]]
                pac, ea = (0, qty) if per <= 1 else divmod(qty, per)
                base = ("HOUSTON", item["sku"], item["name"])
                tail = (item["store"]["name"] or item["store"]["address"],
                        item["store"]["address"], shipping.title(), ref)
                if pac:
                    rows.append((*base, pac * per, "PAC", pac, *tail))
                if ea:
                    rows.append((*base, ea, "EA", ea, *tail))

        out = openpyxl.Workbook()
        wo = out.active
        wo.title = "Orders"
        headers = ["Market", "SKU", "Device Name", "Devices", "Unit", "Unit Qty",
                   "Store Name", "Store Address", "Shipping", "RefName"]
        wo.append(headers)
        for row in rows:
            wo.append(row)
        for cell in wo[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="305496")
        for r in range(2, wo.max_row + 1):
            wo.cell(r, 2).number_format = "@"
        wo.freeze_panes = "A2"
        wo.auto_filter.ref = wo.dimensions
        for i, width in enumerate([10, 16, 40, 10, 8, 10, 24, 58, 12, 24], 1):
            wo.column_dimensions[L(i)].width = width
        wc = out.create_sheet("Checks")
        wc.append(["Type", "Detail"])
        for kind, detail in checks:
            wc.append([kind, detail])
        wc.append(["SUMMARY", f"{len(rows)} order lines | {len({r[9] for r in rows})} refnames | "
                              f"{sum(r[3] for r in rows)} devices | held SKUs: {sorted(held_skus) or 'none'}"])
        for cell in wc[1]:
            cell.font = Font(bold=True)
        wc.column_dimensions["A"].width = 38
        wc.column_dimensions["B"].width = 130
        out.save(args.out)
        print(f"{len(rows)} order lines, {len({r[9] for r in rows})} refnames, "
              f"{sum(r[3] for r in rows)} devices -> {args.out}")
        for kind, detail in checks:
            print(f"[{kind}] {detail}")
    finally:
        in_wb.close()


if __name__ == "__main__":
    main()
