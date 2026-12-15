"""The ids of the templates this checkout ships, for tests that list or count them (#442:
three tests held their own list or count of ten, and each failed when spec 5's two
templates joined). Read from the folders of ``templates/`` as the loader finds them
(``package_folders``), in id order, as ``/v1/templates`` lists them.
"""

from pathlib import Path

from ithax import strict_json
from ithax.templates import package_folders

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
#: Every template id, sorted.
TEMPLATE_IDS: list[str] = [folder.name for folder in package_folders(TEMPLATES)]
#: Every template's title, as its ``template.json`` gives it and the gallery shows it.
TEMPLATE_TITLES: list[str] = [
    str(strict_json.read_json_object_file(TEMPLATES / name / "template.json")["title"])
    for name in TEMPLATE_IDS
]
