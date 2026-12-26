from pathlib import Path
from pypdf import PdfReader
from pypdf.errors import PdfReadError
class InvalidPdfError(ValueError):
    pass
def extract_pages(path: Path) -> list[str]:
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise InvalidPdfError("Encrypted PDFs are not supported.")
        return [(page.extract_text() or "").strip() for page in reader.pages]
    except InvalidPdfError:
        raise
    except (PdfReadError, OSError, ValueError) as exc:
        raise InvalidPdfError("Could not read this PDF.") from exc
