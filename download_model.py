"""Download the optional assessment model into the local app data directory."""
from pathlib import Path
from tempfile import TemporaryDirectory

DRIVE_FILE_ID = "178F5pScTclg8bQm1Y_a03WP6t2LsO_wW"
HDF5_SIGNATURE = b"\x89HDF\r\n\x1a\n"


def is_hdf5(path):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return stream.read(len(HDF5_SIGNATURE)) == HDF5_SIGNATURE


def download_model(destination):
    import gdown

    if is_hdf5(destination):
        print(f"Using cached model at {destination}")
        return

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as directory:
        candidate = Path(directory) / destination.name
        print("Downloading the assessment model from Google Drive...")
        try:
            downloaded = gdown.download(id=DRIVE_FILE_ID, output=str(candidate), use_cookies=False)
        except gdown.exceptions.FileURLRetrievalError as error:
            raise ValueError("Check that the Drive file is shared with Anyone with the link.") from error
        if not downloaded or not is_hdf5(candidate):
            raise ValueError("Google Drive did not return a Keras HDF5 model file.")
        candidate.replace(destination)


if __name__ == "__main__":
    import sys

    try:
        download_model(Path(sys.argv[1]))
    except (IndexError, OSError, ValueError) as error:
        raise SystemExit(f"Model download failed: {error}") from None
