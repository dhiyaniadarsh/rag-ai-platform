from pathlib import Path
import docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.core.config import settings
from app.core.exceptions import DocumentValidationError, ResourceNotFoundError
from app.core.logger import logger
from app.models import Document, PageContent


def _iter_block_items(parent):
    """Yield Paragraph and Table instances in document body order."""
    body = parent.element.body
    for child in body.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, parent)
        elif child.tag.endswith("}tbl"):
            yield Table(child, parent)


def _has_page_break(paragraph: Paragraph) -> bool:
    xml_el = paragraph._element
    for br in xml_el.iter(qn("w:br")):
        if br.get(qn("w:type")) == "page":
            return True
    for _ in xml_el.iter(qn("w:lastRenderedPageBreak")):
        return True
    return False


def _format_table(table: Table) -> str:
    rows_out: list[str] = []
    for row in table.rows:
        cells = [" ".join(cell.text.split()) for cell in row.cells]
        if any(cells):
            rows_out.append(" | ".join(cells))
    return "\n".join(rows_out)


class DocxLoader:
    """Extracts section- and page-aware text and tables from DOCX manuals."""

    def load(self, docx_path: Path) -> Document:
        if not docx_path.exists():
            raise ResourceNotFoundError(f"DOCX not found: {docx_path}")

        logger.info(f"Reading DOCX: {docx_path.name}")

        try:
            doc = docx.Document(docx_path)
        except Exception as exc:
            raise DocumentValidationError(
                f"Failed to open DOCX '{docx_path.name}': {exc}"
            ) from exc

        blocks: list[tuple[str, str | None, bool]] = []
        doc_title: str | None = None
        current_section: str | None = None
        has_explicit_breaks = False

        for item in _iter_block_items(doc):
            if isinstance(item, Paragraph):
                page_break = _has_page_break(item)
                if page_break:
                    has_explicit_breaks = True
                text = " ".join(item.text.split()).strip()
                style_name = (item.style.name if item.style else "") or ""
                lower_style = style_name.lower()

                if text:
                    if lower_style == "title" and not doc_title:
                        doc_title = text[:200]
                        current_section = text[:160]
                    elif lower_style.startswith("heading"):
                        current_section = text[:160]
                        if not doc_title:
                            doc_title = text[:200]

                    blocks.append((text, current_section, page_break))
                elif page_break:
                    blocks.append(("", current_section, True))
            elif isinstance(item, Table):
                table_text = _format_table(item)
                if table_text.strip():
                    blocks.append((table_text, current_section, False))

        full_text = "\n\n".join(text for text, _, _ in blocks if text.strip())
        if not full_text.strip():
            raise DocumentValidationError(
                f"DOCX '{docx_path.name}' contains no extractable text."
            )

        pages = self._build_pages(blocks, has_explicit_breaks)
        logger.info(
            f"DOCX Loaded Successfully ({len(full_text)} characters, {len(pages)} section/page blocks)"
        )

        return Document(
            text=full_text,
            source=docx_path.name,
            pages=pages,
            file_type="docx",
            title=doc_title or docx_path.stem,
        )

    def _build_pages(
        self,
        blocks: list[tuple[str, str | None, bool]],
        has_explicit_breaks: bool,
    ) -> list[PageContent]:
        pages: list[PageContent] = []
        buffer: list[str] = []
        buffer_chars = 0
        page_num = 1
        page_section: str | None = None
        max_page_chars = max(800, settings.DOCX_LOGICAL_PAGE_CHARS)

        def flush_page():
            nonlocal buffer, buffer_chars, page_num, page_section
            joined = "\n\n".join(part for part in buffer if part.strip()).strip()
            if joined:
                pages.append(PageContent(page=page_num, text=joined, section=page_section))
                page_num += 1
            buffer = []
            buffer_chars = 0
            page_section = None

        for text, section, page_break in blocks:
            if has_explicit_breaks and page_break and buffer:
                flush_page()

            if not text.strip():
                continue

            if (
                not has_explicit_breaks
                and buffer
                and (
                    buffer_chars + len(text) > max_page_chars
                    or (section and page_section and section != page_section and buffer_chars > 600)
                )
            ):
                flush_page()

            if section and page_section is None:
                page_section = section

            buffer.append(text)
            buffer_chars += len(text)

        if buffer:
            flush_page()

        return pages
