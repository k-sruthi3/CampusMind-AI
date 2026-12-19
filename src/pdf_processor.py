import pymupdf

from pathlib import Path


MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_PAGES = 100
MAX_TEXT_LENGTH = 200000


class PDFProcessingError(ValueError):
    pass


def read_pdf_bytes(source):

    if isinstance(source, bytes):
        data = source

    elif isinstance(source, (str, Path)):

        with open(source, "rb") as file:
            data = file.read(MAX_FILE_SIZE + 1)

    else:
        source.seek(0)
        data = source.read(MAX_FILE_SIZE + 1)

    if not data:
        raise PDFProcessingError("PDF file is empty.")

    if len(data) > MAX_FILE_SIZE:
        raise PDFProcessingError("PDF exceeds the 10 MB limit.")

    if b"%PDF-" not in data[:1024]:
        raise PDFProcessingError("Invalid PDF file.")

    return data


def extract_pdf_text(source):

    data = read_pdf_bytes(source)

    pages = []
    empty_pages = []
    total_characters = 0

    try:

        with pymupdf.open(
            stream=data,
            filetype="pdf"
        ) as document:

            if not document.is_pdf:
                raise PDFProcessingError("Invalid PDF document.")

            if document.needs_pass:
                raise PDFProcessingError(
                    "Password-protected PDFs are not supported."
                )

            page_count = len(document)

            if page_count > MAX_PAGES:
                raise PDFProcessingError(
                    "PDF exceeds the 100-page limit."
                )

            for page_number, page in enumerate(
                document, start=1
            ):

                text = page.get_text(
                    "text", sort=True
                ).strip()

                total_characters += len(text)

                if total_characters > MAX_TEXT_LENGTH:
                    raise PDFProcessingError(
                        "Extracted text exceeds the allowed limit."
                    )

                if not text:
                    empty_pages.append(page_number)

                pages.append({
                    "page_number": page_number,
                    "text": text
                })

    except (pymupdf.FileDataError, RuntimeError) as error:

        raise PDFProcessingError(
            "Unable to process the PDF document."
        ) from error

    combined_text = "\n\n".join(
        page["text"]
        for page in pages
        if page["text"]
    )

    return {
        "page_count": page_count,
        "pages": pages,
        "extracted_text": combined_text,
        "total_characters": total_characters,
        "empty_pages": empty_pages,
        "needs_ocr_or_review": bool(
            empty_pages or not combined_text
        )
    }