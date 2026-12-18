"""Build the Director's report from the PO/CA and NOVA registers."""
from collections import Counter, defaultdict
from datetime import date

from .models import Alert, Circle, Record, SheetRow
from .sheet_engine import missing, norm, yes

CATEGORIES = Record.Category.values
SOURCES = ("NOVA", "Police", "Circle")
REPORTS = {
    "at-large": "At large & missing CNIC",
    "arrests": "Total arrests",
    "nova": "NOVA arrests",
    "police": "Police arrests",
    "circle": "Circle arrests",
}
REMAND = ("Nil", "2–4 days", "5–6 days", "7–8 days", "More than 8 days")
REPORT_FIELDS = (
    ("arrest_source", "Arrest source", SOURCES),
    ("arrest_type", "Arrest type", ("Pre-arrest", "Physical arrest")),
    ("outcome", "Case outcome", ("Acquitted", "Convicted", "Died")),
    ("airport_hit", "Hit at airport", ("Yes", "No")),
    ("remand", "Remand", REMAND),
    ("post_arrest_bail", "Post-arrest bail", ("Yes", "No")),
    ("challan", "Case challaned", ("Pre-arrest bail", "Physical arrest")),
)


def as_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def case_identity(name, fir):
    name = " ".join(norm(name).split())
    fir = "".join(norm(fir).split())
    return (name, fir) if name and fir else None


def identity(row, values, name_key, cnic_key, fir_key, year_key):
    cnic = norm(values.get(cnic_key)).replace("-", "")
    if len(cnic) == 13 and cnic.isascii() and cnic.isdigit():
        return ("cnic", cnic)
    case = case_identity(values.get(name_key), values.get(fir_key))
    if case:
        return ("case", *case, norm(values.get(year_key)))
    return ("row", row["id"])


def arrest_source(register, values):
    source = values.get("arrest_source")
    if source in SOURCES:
        return source, 4
    agency = norm(values.get("AA")) if register == "poca" else ""
    if "police" in agency:
        return "Police", 3
    if register == "nova" or yes(values.get("AB")):
        return "NOVA", 2
    if "fia" in agency or "circle" in agency:
        return "Circle", 1
    return None, 0


def section(key, groups, tally):
    return {
        "key": key, "title": REPORTS[key], "groups": groups,
        "columns": [label for group, labels in groups for label in labels],
        "rows": [(category, *(tally[key, category, label] for _, labels in groups for label in labels))
                 for category in CATEGORIES],
    }


def build_report(circle, start=None, end=None, *, selected_circle=None):
    rows = SheetRow.objects.filter(deleted=False, sheet__in=("poca", "nova"))
    if circle:
        rows = rows.filter(circle=circle)
    tallies = defaultdict(Counter)
    alerts_seen = set()
    registered_alerts = set()
    registered_cases = set()
    arrests = {}
    undated = Counter()
    limited = start is not None or end is not None

    def in_range(day):
        return not limited or (day is not None and (not start or day >= start) and (not end or day <= end))

    for row in rows.values("id", "sheet", "circle", "values").iterator(chunk_size=500):
        values = row["values"]
        is_nova = row["sheet"] == "nova"
        category = norm(values.get("E" if is_nova else "C")).upper()
        if category not in CATEGORIES:
            continue
        keys = ("D", "G", "I", "J") if is_nova else ("B", "F", "M", "N")
        row_circle = row["circle"]
        person = (row_circle, category, identity(row, values, *keys))
        tally = tallies[row_circle]
        if not is_nova and (case := case_identity(values.get("B"), values.get("M"))):
            registered_cases.add((row["circle"], category, case))
        if is_nova:
            if number := norm(values.get("B")):
                registered_alerts.add((row["circle"], number))
            if in_range(as_date(values.get("C"))) and person not in alerts_seen:
                alerts_seen.add(person)
                tally["nova", category, "Net alerts"] += 1
        elif (
            norm(values.get("T")) == "at large"
            and not any(yes(values.get(key)) for key in ("W", "AH", "AK"))
        ):
            tally["at-large", category, "At large"] += 1
            tally["at-large", category, "Missing CNIC"] += int(missing(values.get("F")))
        status = norm(values.get("P" if is_nova else "T"))
        if not yes(values.get("Q" if is_nova else "W")) and status != "arrested":
            continue
        day = as_date(values.get("S" if is_nova else "Y"))
        source, priority = arrest_source(row["sheet"], values)
        event = arrests.setdefault((*person, day), {"source": None, "priority": -1, "details": {}})
        if priority > event["priority"]:
            event.update(source=source, priority=priority)
        for key, _, options in REPORT_FIELDS[1:]:
            value = values.get(key)
            if value in options and (key not in event["details"] or priority > event["details"][key][1]):
                event["details"][key] = (value, priority)
        if status in ("acquitted by court", "acquitted", "convicted", "died"):
            event["details"].setdefault("outcome", (status.split()[0].capitalize(), -1))

    legacy_alerts = Alert.objects.filter(duplicate=False, record__approval=Record.Approval.APPROVED)
    if circle:
        legacy_alerts = legacy_alerts.filter(record__case__circle=circle)
    if start:
        legacy_alerts = legacy_alerts.filter(date__gte=start)
    if end:
        legacy_alerts = legacy_alerts.filter(date__lte=end)
    for number, alert_circle, category in legacy_alerts.values_list(
        "number", "record__case__circle", "record__category"
    ).iterator(chunk_size=500):
        if category in CATEGORIES and (alert_circle, norm(number)) not in registered_alerts:
            tallies[alert_circle]["nova", category, "Net alerts"] += 1

    approved = Record.objects.filter(approval=Record.Approval.APPROVED,
                                     status__in=(Record.Status.LARGE, Record.Status.ARRESTED))
    if circle:
        approved = approved.filter(case__circle=circle)
    for record in approved.select_related("case").order_by("-id").iterator(chunk_size=500):
        case = case_identity(record.name, record.case.fir)
        key = (record.case.circle, record.category, case)
        if record.category not in CATEGORIES or (case and key in registered_cases):
            continue
        if case:
            registered_cases.add(key)
        category = record.category
        tally = tallies[record.case.circle]
        if record.status == Record.Status.LARGE:
            tally["at-large", category, "At large"] += 1
            tally["at-large", category, "Missing CNIC"] += int(not record.has_cnic)
        elif limited:
            undated[record.case.circle] += 1
        else:
            tally["arrests", category, "Source unrecorded"] += 1
            tally["arrests", category, "Total arrests"] += 1

    for (row_circle, category, _, day), event in arrests.items():
        if not in_range(day):
            undated[row_circle] += int(day is None)
            continue
        tally = tallies[row_circle]
        source = event["source"]
        tally["arrests", category, source or "Source unrecorded"] += 1
        tally["arrests", category, "Total arrests"] += 1
        info = {key: item[0] for key, item in event["details"].items()}
        outcome = info.get("outcome")
        airport = info.get("airport_hit") == "Yes"
        if outcome:
            tally["arrests", category, outcome] += 1
        if airport:
            tally["arrests", category, "Hit at airport"] += 1
        if source is None:
            continue
        report_key = source.lower()
        tally[report_key, category, "Arrested"] += 1
        for key in ("outcome", "arrest_type", "remand"):
            if key in info:
                tally[report_key, category, info[key]] += 1
        tally[report_key, category, "Hit at airport"] += int(airport)
        tally[report_key, category, "Post-arrest bail"] += int(info.get("post_arrest_bail") == "Yes")
        if "challan" in info:
            tally[report_key, category, "Cases challaned"] += 1
            tally[report_key, category, "Challan " + info["challan"]] += 1

    status_rows = [
        ("At large", "at-large", "At large", "large"),
        ("Arrests", "arrests", "Total arrests", "arrested"),
        ("Missing CNIC", "at-large", "Missing CNIC", "missing"),
        ("NOVA alerts", "nova", "Net alerts", "alerts"),
    ]
    cards = [
        (name, [
            (label, key, style, *(tallies[name][key, category, metric] for category in CATEGORIES))
            for label, key, metric, style in status_rows
        ])
        for name in ([circle] if circle else Circle.values)
    ]

    if selected_circle:
        tally = tallies[selected_circle]
        undated_count = undated[selected_circle]
    else:
        tally = Counter()
        for counts in tallies.values():
            tally.update(counts)
        undated_count = sum(undated.values())

    breakdown = (*SOURCES, "Convicted", "Acquitted", "Died", "Hit at airport", "Total arrests")
    if any(tally["arrests", category, "Source unrecorded"] for category in CATEGORIES):
        breakdown = (*breakdown[:-1], "Source unrecorded", breakdown[-1])
    remand = ("Remand", REMAND)
    bail = ("", ("Post-arrest bail",))
    challans = ("Cases challaned", ("Challan Pre-arrest bail", "Challan Physical arrest"))
    arrest_types = ("Pre-arrest", "Physical arrest", "Acquitted", "Convicted", "Died", "Hit at airport")
    return [
        section("at-large", [("", ("At large", "Missing CNIC"))], tally),
        section("arrests", [("", breakdown)], tally),
        section("nova", [("", ("Net alerts", *arrest_types)), remand, bail, challans], tally),
        section("police", [("", ("Arrested", "Acquitted", "Convicted")), remand, bail,
                                         ("", ("Cases challaned",))], tally),
        section("circle", [("", arrest_types), remand, bail, challans], tally),
    ], undated_count, cards


def overview(report):
    sections = {
        table["key"]: dict(zip(table["columns"], zip(*(row[1:] for row in table["rows"]))))
        for table in report
    }
    population = sections["at-large"]
    arrests = sections["arrests"]
    population_total = sum(population["At large"])
    missing_total = sum(population["Missing CNIC"])
    sources = [
        (label, sum(arrests[label]), key)
        for label, key in [("NOVA", "nova"), ("Police", "police"), ("Circle", "circle"),
                           ("Source unrecorded", "arrests")]
        if label in arrests
    ]
    return {
        "kpis": [
            ("Total arrests", sum(arrests["Total arrests"]), "arrests"),
            ("At large", population_total, "at-large"),
            ("Missing CNIC", missing_total, "at-large"),
            ("Net NOVA alerts", sum(sections["nova"]["Net alerts"]), "nova"),
        ],
        "sources": sources,
        "source_scale": max(1, *(count for _, count, _ in sources)),
        "population_total": population_total,
        "population": list(zip(CATEGORIES, population["At large"], population["Missing CNIC"])),
        "po_share": round(100 * population["At large"][0] / population_total, 4) if population_total else 0,
    }


def detail_groups(table):
    counts = dict(zip(table["columns"], zip(*(row[1:] for row in table["rows"]))))
    groups = []
    indicators = []
    for heading, labels in table["groups"]:
        rows = [(label.removeprefix("Challan "), *counts[label]) for label in labels]
        if heading:
            groups.append((heading, rows))
        else:
            indicators.extend(rows)
    return [("Indicators", indicators), *groups]
