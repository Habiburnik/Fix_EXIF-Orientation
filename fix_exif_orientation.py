from flask import Flask, render_template_string, request, redirect
from pathlib import Path
from PIL import Image
import piexif
import shutil
import tempfile
import os

app = Flask(__name__)

SUPPORTED_EXTS = {".jpg", ".jpeg"}

# HTML page
HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
<title>EXIF Rotation Tool</title>
</head>
<body>
<h2>EXIF Rotation Tool</h2>
<form method="post">
<label for="folder">Enter folder path:</label>
<input type="text" id="folder" name="folder" size="60" value="{{ folder }}">
<br><br>
<button name="action" value="check">Check Rotation Needed</button>
<button name="action" value="rotate">Rotate Images</button>
</form>
<pre>{{ output }}</pre>
</body>
</html>
"""

def walk_images(folder: Path):
    for p in folder.rglob("*"):
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS:
            yield p

def process_image(path: Path, dry_run: bool):
    try:
        with Image.open(path) as img:
            exif_bytes = img.info.get("exif")
            exif_dict = (
                piexif.load(exif_bytes)
                if exif_bytes
                else {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}
            )
            orientation = exif_dict["0th"].get(piexif.ImageIFD.Orientation, 1)
            if orientation == 1:
                return False, f"OK (no change): {path}"
            if dry_run:
                return True, f"WOULD FIX (orientation={orientation}): {path}"

            # Rotate/flip pixels manually
            if orientation == 2:
                img = img.transpose(Image.FLIP_LEFT_RIGHT)
            elif orientation == 3:
                img = img.rotate(180, expand=True)
            elif orientation == 4:
                img = img.transpose(Image.FLIP_TOP_BOTTOM)
            elif orientation == 5:
                img = img.transpose(Image.FLIP_LEFT_RIGHT).rotate(90, expand=True)
            elif orientation == 6:
                img = img.rotate(270, expand=True)
            elif orientation == 7:
                img = img.transpose(Image.FLIP_LEFT_RIGHT).rotate(270, expand=True)
            elif orientation == 8:
                img = img.rotate(90, expand=True)

            # Reset EXIF orientation
            exif_dict["0th"][piexif.ImageIFD.Orientation] = 1
            new_exif = piexif.dump(exif_dict)

            # Save safely via temp file
            with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
                temp_path = Path(tmp.name)
            save_kwargs = {"format": "JPEG", "quality": 95, "optimize": True, "exif": new_exif}
            icc = img.info.get("icc_profile")
            if icc:
                save_kwargs["icc_profile"] = icc
            img.save(temp_path, **save_kwargs)
            shutil.move(str(temp_path), str(path))
            return True, f"FIXED (was orientation={orientation}): {path}"

    except Exception as e:
        return False, f"ERROR: {path} -> {e}"

def run_folder(folder: str, dry_run: bool):
    folder_path = Path(folder)
    if not folder_path.exists():
        return ["Folder does not exist!"]

    output = []
    total = 0
    changed = 0
    for img_path in walk_images(folder_path):
        total += 1
        fixed, msg = process_image(img_path, dry_run)
        output.append(msg)
        if fixed:
            changed += 1
    output.append(f"\nSummary: {changed}/{total} images {'would be ' if dry_run else ''}fixed.")
    return output

@app.route("/", methods=["GET", "POST"])
def index():
    folder = ""
    output = ""
    if request.method == "POST":
        folder = request.form.get("folder", "")
        action = request.form.get("action")
        if folder:
            dry_run = action == "check"
            results = run_folder(folder, dry_run)
            output = "\n".join(results)
    return render_template_string(HTML_PAGE, folder=folder, output=output)

if __name__ == "__main__":
    print("Open your browser and go to http://127.0.0.1:5000")
    app.run(debug=False)
