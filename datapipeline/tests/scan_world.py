"""A scanned work's frozen text, as `ocr/texts/<work>.json` holds it, for the scan adapters' tests."""


def frozen_text(*passages: list[str], work: str, continues=()) -> dict:
    """One passage per group of paragraphs, a page to a passage; those numbered in
    `continues` open inside the paragraph before them."""
    return {"work": work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(passages, 1)]}
