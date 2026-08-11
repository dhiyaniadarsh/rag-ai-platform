import hashlib

from pathlib import Path

from app.core.logger import logger


def calculate_file_hash(
    file_path: Path
) -> str:

    logger.info(
        f"Calculating file hash: {file_path.name}"
    )

    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:

        while chunk := file.read(1024 * 1024):
            sha256.update(chunk)

    file_hash = sha256.hexdigest()

    logger.info(
        f"File hash generated: {file_hash}"
    )

    return file_hash