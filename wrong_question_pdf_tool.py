#!/usr/bin/env python3
"""Local, deterministic PDF analysis and vector-preserving crop/export helper."""

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import pdfplumber
from pypdf import PdfReader, PdfWriter
from pypdf._page import PageObject


QUESTION_RE = re.compile(r"^(?:第)?(\d{1,3})(?:题|[、.．)）:])(?=[\s\u4e00-\u9fffA-Za-z0-9①②③④⑤⑥⑦⑧⑨⑩(（]|$)")
SOLUTION_MARKERS = ("参考答案", "答案解析", "答案及解析", "参考解答", "评分标准")


def read_request() -> dict:
    raw = sys.stdin.read()
    return json.loads(raw or "{}")


def pdf_fingerprint(pdf_path: str) -> str:
    digest = hashlib.sha256()
    with open(pdf_path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def number_from_text(text: str):
    match = QUESTION_RE.match((text or "").strip())
    return int(match.group(1)) if match else None


def collect_anchors(page):
    anchors = []
    for word in page.extract_words(use_text_flow=True, keep_blank_chars=False):
        number = number_from_text(word.get("text", ""))
        if number is None or number > 200:
            continue
        if float(word.get("x0", 9999)) > page.width * 0.42:
            continue
        anchors.append({
            "number": number,
            "x0": float(word["x0"]),
            "top": float(word["top"]),
            "bottom": float(word["bottom"]),
        })
    anchors.sort(key=lambda item: (item["top"], item["x0"]))
    deduped = []
    for anchor in anchors:
        if deduped and deduped[-1]["number"] == anchor["number"] and abs(deduped[-1]["top"] - anchor["top"]) < 12:
            continue
        deduped.append(anchor)
    return deduped


def rectangle(page, top: float, bottom: float):
    margin_x = min(28.0, page.width * 0.05)
    y_top = max(0.0, min(page.height, top - 6.0))
    y_bottom = max(0.0, min(page.height, bottom + 8.0))
    if y_bottom <= y_top:
        y_bottom = min(page.height, y_top + 20)
    return {
        "page": int(page.page_number - 1),
        "x": round(margin_x, 2),
        "y": round(page.height - y_bottom, 2),
        "width": round(page.width - 2 * margin_x, 2),
        "height": round(y_bottom - y_top, 2),
    }


def build_regions(pages, anchors_by_page, requested_numbers):
    found = {}
    all_anchors = []
    for page_index, anchors in enumerate(anchors_by_page):
        for anchor in anchors:
            if anchor["number"] in requested_numbers:
                all_anchors.append((page_index, anchor))
    all_anchors.sort(key=lambda pair: (pair[0], pair[1]["top"]))
    # Formula numerals can look like question numbers. Keep the monotonically
    # increasing question sequence and discard a later number that goes back.
    ordered_anchors = []
    last_number = 0
    for pair in all_anchors:
        if pair[1]["number"] < last_number:
            continue
        if pair[1]["number"] == last_number:
            continue
        ordered_anchors.append(pair)
        last_number = pair[1]["number"]
    all_anchors = ordered_anchors

    for index, (page_index, anchor) in enumerate(all_anchors):
        number = anchor["number"]
        if number in found:
            continue
        next_anchor = all_anchors[index + 1] if index + 1 < len(all_anchors) else None
        end_page = next_anchor[0] if next_anchor else len(pages) - 1
        regions = []
        for current_page in range(page_index, end_page + 1):
            page = pages[current_page]
            start_top = anchor["top"] if current_page == page_index else 0.0
            if next_anchor and current_page == end_page:
                end_top = next_anchor[1]["top"]
                if end_page == page_index and end_top <= start_top + 5:
                    continue
            else:
                end_top = page.height
            regions.append(rectangle(page, start_top, end_top))
        if regions:
            found[number] = regions
    return found


def analyze(pdf_path: str, question_count: int):
    with pdfplumber.open(pdf_path) as pdf:
        pages = list(pdf.pages)
        texts = [(page.extract_text() or "") for page in pages]
        solution_start = None
        for index, text in enumerate(texts):
            if index >= 2 and any(marker in text for marker in SOLUTION_MARKERS):
                solution_start = index
                break
        if solution_start is None:
            solution_start = max(1, len(pages) // 2)

        question_pages = pages[:solution_start]
        solution_pages = pages[solution_start:]
        question_anchors = [collect_anchors(page) for page in question_pages]
        solution_anchors = [collect_anchors(page) for page in solution_pages]
        numbers = list(range(1, max(question_count, 1) + 1))
        question_regions = build_regions(question_pages, question_anchors, numbers)
        solution_regions_local = build_regions(solution_pages, solution_anchors, numbers)
        solution_regions = solution_regions_local

        maps = []
        for number in numbers:
            maps.append({
                "questionNumber": number,
                "questionRegions": question_regions.get(number, []),
                "solutionRegions": solution_regions.get(number, []),
                "status": "draft",
            })
        return {
            "pageCount": len(pages),
            "questionPageCount": solution_start,
            "solutionPageStart": solution_start,
            "fingerprint": pdf_fingerprint(pdf_path),
            "maps": maps,
        }


def as_rect(value, page):
    x = max(0.0, float(value.get("x", 0)))
    y = max(0.0, float(value.get("y", 0)))
    width = max(1.0, float(value.get("width", page.mediabox.width)))
    height = max(1.0, float(value.get("height", page.mediabox.height)))
    x = min(x, float(page.mediabox.width) - 1)
    y = min(y, float(page.mediabox.height) - 1)
    width = min(width, float(page.mediabox.width) - x)
    height = min(height, float(page.mediabox.height) - y)
    return x, y, width, height


def add_region(writer, reader, region):
    page_index = int(region["page"])
    if page_index < 0 or page_index >= len(reader.pages):
        raise ValueError(f"PDF page out of range: {page_index}")
    source = reader.pages[page_index]
    x, y, width, height = as_rect(region, source)
    target = PageObject.create_blank_page(width=width, height=height)
    source_copy = copy.copy(source)
    target.merge_translated_page(source_copy, -x, -y, expand=False)
    writer.add_page(target)


def export_pdf(pdf_path: str, maps: list, question_numbers: list, output_path: str):
    reader = PdfReader(pdf_path)
    writer = PdfWriter()
    by_number = {int(item["questionNumber"]): item for item in maps}
    for number in question_numbers:
        item = by_number.get(int(number))
        if not item:
            continue
        for region in item.get("questionRegions", []):
            add_region(writer, reader, region)
    answer_start = len(writer.pages)
    for number in question_numbers:
        item = by_number.get(int(number))
        if not item:
            continue
        for region in item.get("solutionRegions", []):
            add_region(writer, reader, region)
    if len(writer.pages) == 0:
        raise ValueError("No valid crop regions were supplied")
    writer.add_metadata({"/Title": "个人错题重练卷", "/Subject": "题目在前，答案解析集中在后"})
    with open(output_path, "wb") as stream:
        writer.write(stream)
    return {"pageCount": len(writer.pages), "answerStartPage": answer_start}


def main():
    request = read_request()
    command = request.get("command")
    if command == "analyze":
        print(json.dumps(analyze(request["pdfPath"], int(request.get("questionCount") or 1)), ensure_ascii=False))
    elif command == "export":
        result = export_pdf(request["pdfPath"], request.get("maps", []), request.get("questionNumbers", []), request["outputPath"])
        print(json.dumps(result, ensure_ascii=False))
    else:
        raise ValueError("Unsupported command")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        sys.exit(1)
