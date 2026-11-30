# file manager

from __future__ import annotations
from pathlib import Path
import re
import shutil

class FileManager:
    """
    Manages the webscraper's output folder.

    Files are stored as <root>/<class>/<folder...>/<file>, mirroring Blackboard.
    All paths passed in should be relative to the root, example: "class1/week1/assignment1.pdf".

    Run every Blackboard folder/file name through clean_filename() before building
    a path, since Blackboard folder & file names can contain characters that filepaths cannot contain.
    """

    root_path: Path


    def __init__(self, root_path: str):
        """
        Creates the output folder if it doesn't exist.

        Args:
            root_path: Output folder. Relative paths are resolved from this directory.
        """
        self.root_path = Path(root_path).resolve()
        self.root_path.mkdir(parents=True, exist_ok=True)


    def absolute_path(self, rel_path: str) -> Path:
        """
        Converts a path relative to root into an absolute path on the filesystem.
        """
        return self.root_path / rel_path


    def exists(self, rel_path: str) -> bool:
        """
        Checks if a file or folder exists under root.

        Args:
            rel_path: Path relative to root, example: "class1/week1/assignment1.pdf".
        """
        return self.absolute_path(rel_path).exists()


    def add_folder(self, rel_path: str) -> Path:
        """
        Creates the folder at rel_path, including any missing parents.
        Does nothing if it already exists.

        Args:
            rel_path: Folder path relative to root, example: "class1/week1".

        Returns:
            Absolute path to the folder.
        """
        path = self.absolute_path(rel_path)
        path.mkdir(parents=True, exist_ok=True)
        return path


    def add_file(self, src: Path, rel_folder: str) -> Path:
        """
        Moves a file into rel_folder, creating the folder if needed.
        Overwrites any existing file with the same name.

        Args:
            src: File to move, example: a finished download in Firefox's download folder.
            rel_folder: Destination folder relative to root, example: "class1/week1".

        Returns:
            Absolute path to the moved file.
        """
        dest = self.add_folder(rel_folder) / src.name
        dest.unlink(missing_ok=True) # removes the existing file
        shutil.move(src, dest) # move file to dest
        return dest


    @staticmethod
    def clean_filename(name: str) -> str:
        """
        Makes a Blackboard title safe to use as a file or folder name.
        Replaces invalid characters with underscores and strips trailing spaces and dots.

        Example: "Week 1/2: Intro." -> "Week 1_2_ Intro"
        """
        return re.sub(r'[<>:"/\\|?*]', "_", name).strip().strip(".")