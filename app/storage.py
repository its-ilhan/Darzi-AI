"""Where files live inside the data folder, and how they're turned into URLs.

data/
  app.db            database (never served)
  settings.json     runtime settings incl. the model server key (never served)
  catalogue/        clothing photos of the shop's catalogue
  people/           saved photos of people
  jobs/<job_id>/    everything for one try-on: inputs (copies) and results
"""
import re
import shutil
from pathlib import Path

ID_RE = re.compile(r"^(?:[a-f0-9]{12}|[a-f0-9]{24})$")     # 12 in databases from before version 0.6
MEDIA_FOLDERS = ("catalogue", "people", "jobs")


class Storage:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir)
        self.catalogue = self.root / "catalogue"
        self.people = self.root / "people"
        self.jobs = self.root / "jobs"
        for d in (self.root, self.catalogue, self.people, self.jobs):
            d.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self) -> Path:
        return self.root / "app.db"

    def job_dir(self, job_id: str) -> Path:
        if not ID_RE.match(job_id):
            raise ValueError(f"bad job id {job_id!r}")
        return self.jobs / job_id

    def url(self, path: Path | str | None) -> str | None:
        """Public URL for a file under catalogue/, people/ or jobs/."""
        if not path:
            return None
        rel = Path(path)
        if rel.is_absolute():
            rel = rel.relative_to(self.root)
        parts = rel.parts
        if not parts or parts[0] not in MEDIA_FOLDERS:
            raise ValueError(f"{path} is not a media file")
        return "/media/" + "/".join(parts)

    def rel(self, path: Path) -> str:
        """Path relative to the data folder, as stored in the database."""
        return Path(path).relative_to(self.root).as_posix()

    def abs(self, rel: str | None) -> Path | None:
        return self.root / rel if rel else None

    def delete_files(self, *rels: str | None) -> None:
        for rel in rels:
            if rel:
                try:
                    (self.root / rel).unlink(missing_ok=True)
                except OSError:
                    pass   # e.g. Windows still has it open; it's no longer referenced anyway

    def delete_job_dir(self, job_id: str) -> None:
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
