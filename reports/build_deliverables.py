"""Build bounded-page PDF reports and the class presentation."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = Path(__file__).resolve().parent
PAGE_LIMITS = {
    "design_initial": 3,
    "experiments_analysis": 4,
    "final_report": 2,
}


def _required_program(name: str) -> str:
    program = shutil.which(name)
    if program is None:
        raise FileNotFoundError(f"Required program not found on PATH: {name}")
    return program


def _chrome_program() -> str:
    for candidate in (
        shutil.which("google-chrome"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    raise FileNotFoundError("Google Chrome was not found")


def _page_count(pdf_path: Path) -> int:
    pdf_data = pdf_path.read_bytes()
    pages = re.findall(rb"/Type\s*/Page\b", pdf_data)
    if not pages:
        raise ValueError(f"Could not read page count from {pdf_path}")
    return len(pages)


def _build_pdf(
    pandoc: str,
    chrome: str,
    markdown_path: Path,
    output_path: Path,
    page_limit: int,
) -> int:
    with tempfile.TemporaryDirectory(prefix="ariel-report-") as temp_dir:
        html_path = Path(temp_dir) / f"{markdown_path.stem}.html"
        profile_path = Path(temp_dir) / "chrome-profile"
        subprocess.run(
            [
                pandoc,
                str(markdown_path),
                "--from=markdown+raw_html+tex_math_dollars",
                "--standalone",
                "--embed-resources",
                f"--resource-path={ROOT}",
                f"--css={REPORTS / 'report.css'}",
                "--output",
                str(html_path),
            ],
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            [
                chrome,
                "--headless",
                "--disable-gpu",
                "--no-first-run",
                "--no-pdf-header-footer",
                f"--user-data-dir={profile_path}",
                f"--print-to-pdf={output_path}",
                html_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    page_count = _page_count(output_path)
    if page_count > page_limit:
        raise ValueError(
            f"{output_path.name} has {page_count} pages; limit is {page_limit}"
        )
    return page_count


def main() -> None:
    pandoc = _required_program("pandoc")
    chrome = _chrome_program()
    REPORTS.mkdir(exist_ok=True)

    for stem, page_limit in PAGE_LIMITS.items():
        markdown_path = REPORTS / f"{stem}.md"
        output_path = REPORTS / f"{stem}.pdf"
        page_count = _build_pdf(
            pandoc, chrome, markdown_path, output_path, page_limit
        )
        print(f"{output_path.relative_to(ROOT)}: {page_count}/{page_limit} pages")

    presentation_path = REPORTS / "class_presentation.pptx"
    subprocess.run(
        [
            pandoc,
            str(REPORTS / "class_presentation.md"),
            "--from=markdown+raw_html+tex_math_dollars",
            "--to=pptx",
            "--slide-level=1",
            f"--resource-path={ROOT}",
            "--output",
            str(presentation_path),
        ],
        cwd=ROOT,
        check=True,
    )
    with zipfile.ZipFile(presentation_path) as presentation:
        slide_count = sum(
            1
            for name in presentation.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        )
        image_count = sum(
            1
            for name in presentation.namelist()
            if name.startswith("ppt/media/")
        )
    if slide_count < 8 or image_count < 2:
        raise ValueError(
            f"Presentation seems incomplete: {slide_count} slides, "
            f"{image_count} embedded images"
        )
    print(
        f"{presentation_path.relative_to(ROOT)}: "
        f"{slide_count} slides, {image_count} embedded images"
    )


if __name__ == "__main__":
    main()
