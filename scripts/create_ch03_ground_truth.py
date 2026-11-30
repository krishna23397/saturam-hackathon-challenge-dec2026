"""Create manually specified reference labels for CH03."""

import json
import hashlib
from pathlib import Path

from desk.schemas import OrderRequest


OUTPUT = Path(
    "evals/ground_truth/ch03_order_requests.json"
)


def line_item(
    sku=None,
    description=None,
    quantity=None,
    unit=None,
    request_type="order",
):
    return {
        "sku": sku,
        "description": description,
        "quantity": quantity,
        "unit": unit,
        "request_type": request_type,
    }


def label(
    number,
    customer,
    intent,
    additional=None,
    other=None,
    items=None,
    references=None,
):
    return {
        "email_id": f"email_{number:02d}",
        "expected": {
            "customer": customer,
            "intent": intent,
            "additional_intents": additional or [],
            "other_request_types": other or [],
            "line_items": items or [],
            "order_references": references or [],
            "requested_date": None,
            "urgency": "unspecified",
        },
    }


labels = [

    label(
        1, "Apex Industries", "order",
        items=[
            line_item(
                sku="MS-PMP-0001",
                quantity=12,
                unit="units",
            )
        ],
    ),

    label(
        2, "Apex Industries", "status",
        references=["MS-10001"],
    ),

    label(
        3, "Apex Industries", "complaint",
        references=["MS-10002"],
    ),

    label(
        4, "Apex Industries", "return",
        references=["MS-10003"],
    ),

    label(
        5, "Apex Industries", "order",
        additional=["status"],
        items=[
            line_item(
                description="2-inch brass valve",
                quantity=3,
            )
        ],
        references=["MS-10004"],
    ),

    label(
        6, "Fictional Industrial Customer 09",
        "status",
        additional=["other"],
        other=["quotation"],
        items=[
            line_item(
                sku="MS-PMP-0006",
                quantity=20,
                unit="units",
                request_type="quotation",
            )
        ],
        references=["MS-99999"],
    ),

    label(
        13, "Fictional Industrial Customer 06",
        "order",
        items=[
            line_item(
                sku="MS-PIP-0013",
                quantity=12,
                unit="units",
            )
        ],
    ),

    label(
        14, "Fictional Industrial Customer 16",
        "status",
        references=["MS-10013"],
    ),

    label(
        15, "Fictional Industrial Customer 09",
        "complaint",
        references=["MS-10014"],
    ),

    label(
        16, "Apex Industries", "return",
        references=["MS-10015"],
    ),

    label(
        17, "Fictional Industrial Customer 20",
        "order",
        additional=["status"],
        items=[
            line_item(
                description="2-inch brass valve",
                quantity=3,
            )
        ],
        references=["MS-10016"],
    ),

    label(
        18, "Fictional Industrial Customer 07",
        "status",
        additional=["other"],
        other=["quotation"],
        items=[
            line_item(
                sku="MS-PIP-0018",
                quantity=20,
                unit="units",
                request_type="quotation",
            )
        ],
        references=["MS-99999"],
    ),

    label(
        25, "Fictional Industrial Customer 16",
        "order",
        items=[
            line_item(
                sku="MS-VLV-0025",
                quantity=12,
                unit="units",
            )
        ],
    ),

    label(
        29, "Fictional Industrial Customer 14",
        "order",
        additional=["status"],
        items=[
            line_item(
                description="2-inch brass valve",
                quantity=3,
            )
        ],
        references=["MS-10028"],
    ),

    label(
        30, "Fictional Industrial Customer 25",
        "status",
        additional=["other"],
        other=["quotation"],
        items=[
            line_item(
                sku="MS-VLV-0030",
                quantity=20,
                unit="units",
                request_type="quotation",
            )
        ],
        references=["MS-99999"],
    ),
]


assert len(labels) == 15

assert len({
    item["email_id"] for item in labels
}) == 15


for item in labels:

    source = Path("data/emails") / (
        item["email_id"] + ".txt"
    )

    assert source.is_file(), source

    # Validate the expected business fields.
    # Confidence is excluded from ground truth.
    OrderRequest.model_validate({
        **item["expected"],
        "confidence": 1.0,
    })

    # Fingerprint source data to detect future changes.
    item["source_sha256"] = hashlib.sha256(
        source.read_bytes()
    ).hexdigest()


dataset = {
    "version": "1.0",
    "challenge": "ch03",
    "label_count": len(labels),
    "label_method": (
        "Source-based reference labels prepared "
        "with assistant support, pending human review"
    ),
    "review_status": "pending",
    "excluded_fields": ["confidence"],
    "records": labels,
}


OUTPUT.parent.mkdir(
    parents=True,
    exist_ok=True,
)

if OUTPUT.exists():
    raise FileExistsError(
        f"Refusing to overwrite {OUTPUT}"
    )

OUTPUT.write_text(
    json.dumps(dataset, indent=2),
    encoding="utf-8",
)

print("PASS: 15 reference labels generated")
print("PASS: All source emails available")
print("PASS: All labels satisfy schema")
print("PASS: Source fingerprints recorded")
print("Human review: PENDING")
print("Output:", OUTPUT)
