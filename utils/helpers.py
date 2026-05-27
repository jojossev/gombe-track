import os
from pathlib import Path
from uuid import uuid4


ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "bmp", "webp"}


def allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    extension = filename.rsplit(".", 1)[1].lower()
    return extension in ALLOWED_EXTENSIONS


def ensure_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def unique_upload_name(original_filename: str) -> str:
    extension = original_filename.rsplit(".", 1)[1].lower()
    return f"{uuid4().hex}.{extension}"


def relpath_from_root(path: str, root: str) -> str:
    return os.path.relpath(path, root).replace("\\", "/")
