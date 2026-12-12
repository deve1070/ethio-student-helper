"""What identifies an exam paper, and the names derived from that identity.

One paper is one (subject, stream, year_ec, exam_kind, provider, round, region, delivery_mode). Every place that finds a
paper, names its extract folder or shows it to a student uses the helpers here, so a new qualifier is added once.

exam_kind: "national" (the EAES ESSLCE sitting) | "pilot" (EAES trial exam before the national sitting) | "model" (a mock
exam set by an education bureau or a school). provider: "" for the national exam, "eaes" for pilots, otherwise the
publisher code from PROVIDERS. form: a pilot's booklet code ("016"). Pilot booklets with different codes trial different
items, so each form is its own paper; national and model booklets are shuffled copies of one paper, so form is "" there
and the photographed copy's code is only recorded in booklet_code.
"""

EXAM_KINDS = ("national", "pilot", "model")

# Every qualifier column of esslce_papers that is part of a paper's identity, in folder-name order.
QUALIFIERS = ("stream", "exam_kind", "provider", "form", "round", "region", "delivery_mode")

PROVIDERS = {
    # codes are what the cover page names, not the channel a file was shared through (e.g. "Qesem Academy" files
    # are Oromia Education Bureau papers with a redistribution watermark)
    "eaes": "Educational Assessment and Examinations Service",
    "aaeb": "Addis Ababa Education Bureau",
    "oromia_eb": "Oromia Education Bureau",
    "arada": "Arada Sub-City Education Office",
    "lideta": "Lideta Sub-City Education Office",
    "dessie": "Dessie City Education Department",
    "haramaya": "Haramaya Sub-City Education Office",
    "mass": "Memhir Akalewold Secondary School",
    "entrance_tricks": "Entrance Tricks Private School",
}

_SUBJECT_NAMES = {"scholastic_aptitude_test": "Scholastic Aptitude Test (SAT)"}
_STREAM_NAMES = {"natural_science": "Natural Science", "social_science": "Social Science"}
_ROUND_NAMES = {"tikmt": "Tikimt re-sit", "meskerem": "Meskerem sitting", "round2": "second round", "first": "first round",
                "second": "second round",
                "third": "third round"}
_KIND_NAMES = {"national": "National Exam", "pilot": "Pilot Exam", "model": "Model Exam"}


def paper_key(meta: dict) -> dict:
    """The identity columns of a paper from an extract meta dict (paper.json), with "" for absent qualifiers."""
    key = {"subject": meta["subject"], "year_ec": int(meta["year_ec"])}
    for col in QUALIFIERS:
        key[col] = meta.get(col) or ""
    key["exam_kind"] = key["exam_kind"] or "national"
    if key["exam_kind"] not in EXAM_KINDS:
        raise ValueError(f"exam_kind must be one of {EXAM_KINDS}, not {key['exam_kind']!r}")
    if key["exam_kind"] == "national" and key["provider"]:
        raise ValueError("a national paper has no provider (EAES sets it)")
    if key["exam_kind"] != "national" and not key["provider"]:
        raise ValueError(f"a {key['exam_kind']} paper needs a provider, e.g. one of {sorted(PROVIDERS)}")
    if key["form"] and key["exam_kind"] != "pilot":
        raise ValueError("only a pilot paper has a form (its booklets trial different items)")
    return key


def paper_dirname(meta: dict) -> str:
    """The extract output folder name: subject_year then every non-empty qualifier (the national kind is implied),
    e.g. chemistry_2016_pilot_eaes_016."""
    key = paper_key(meta)
    parts = [key["subject"], str(key["year_ec"])]
    for col in QUALIFIERS:
        value = key[col]
        if value and not (col == "exam_kind" and value == "national"):
            parts.append(value)
    return "_".join(parts)


def paper_title(meta: dict) -> str:
    """The name students see, e.g. "Mathematics (Natural Science) Model Exam 2015 E.C. (Addis Ababa Education Bureau)"."""
    key = paper_key(meta)
    subject = _SUBJECT_NAMES.get(key["subject"], key["subject"].replace("_", " ").title())
    if key["stream"]:
        subject += f" ({_STREAM_NAMES.get(key['stream'], key['stream'].replace('_', ' ').title())})"
    title = f"{subject} {_KIND_NAMES[key['exam_kind']]} {key['year_ec']} E.C."
    extras = []
    if key["exam_kind"] == "model":
        extras.append(PROVIDERS.get(key["provider"], key["provider"].replace("_", " ").title()))
    if key["form"]:
        extras.append(f"booklet {key['form']}")
    if key["round"]:
        extras.append(_ROUND_NAMES.get(key["round"], key["round"].replace("_", " ")))
    if key["region"]:
        extras.append(f"{key['region'].title()} sitting")
    if key["delivery_mode"]:
        extras.append(key["delivery_mode"])
    return title + (f" ({', '.join(extras)})" if extras else "")
