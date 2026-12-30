"""Check complete PT-P950NW raster streams at both resolutions without any I/O to a printer."""

from hashlib import file_digest

from PIL import features

from ptouch.jobs import prepare_job
from ptouch.media import TAPE
from ptouch.resources import EXAMPLES, example
from ptouch.templates import simple_document

# SHA-256 of the exact print data, including cuts, order and copies. Keep these
# independent from PNG compression, clocks and the host's installed fonts.
REFERENCE = {
    "text-4": (
        "2ef417c05ac317074e81800fd59b5e7dd115432bd479366b1deea4b1ae2efb9a",
        "903a5354d52e0da30c322e9c0f1e26912957d4a43d14002bc4b98f09fa124f53",
    ),
    "text-6": (
        "b33bd928ea80f05c792a357875f351cfd2d07510cc284f8bc773efb7b24dd9d3",
        "f207063675cab231721ee1c5e22f612d62e23aefc31b61ff24cb02ddfd7444cc",
    ),
    "text-9": (
        "b444df6a934f219c4ef2ff9354b1c5ccb3b452c9203766091264fcd9c0b21a1c",
        "44cffe49249014b3bb0b6c370db2e9920dc759c2319dc5deb013a94399b18734",
    ),
    "text-12": (
        "d6bea4000340815c99ea38b0efaaaa186bd6cad321a04925ed7df2186d7a678e",
        "2d989b0ee124d0e0edc0afa0ae4211182c82682948da5ae58dc45aa1da8c814a",
    ),
    "text-18": (
        "592332cd0805741e83ca704d0dbe07a1a9ec7aeb2b6b6a17200bf4aa970ec26a",
        "1d0a498debc37937c41ff5de92173911127ff782a812136cf242fb7784cbad3c",
    ),
    "text-24": (
        "be8cd86cb363f36f952f98b51a1f644aa5cee0156769e32d830284c68cb06065",
        "a58192b77cd38c49b27be81ec2bd723ebb8a9712b014793adb4f0a43466ec9b2",
    ),
    "text-36": (
        "505693f3d6047bd622c1db73b2f9f28e378faea96a1c883bb80397c74794cffa",
        "1e63f57d44d0c04d01979e3d0f500b8cae5c751caa6337c8a3235bb59bc49b78",
    ),
    "equipment": (
        "a715bebbb5ba1901482c250f511773a234d2165910e7c4704cfd28d5424040ed",
        "3527931b47f3a2b834575ecd78af3fb5ace5c63ead6c9a9e0142447142ec4ca3",
    ),
    "cables": (
        "82634b7d063984324812fb1fb150baecd7388e1190cccec92a6d3d0c9918c917",
        "64ef085b5ddb8d34672cb5dad42d5e591a5f5f0d473587ab2bb25775f850989b",
    ),
    "patch-panel": (
        "33625a6f901d96def60b069457f51a5f78c2c36602e21d3be32ed086c59939b7",
        "403d9170cad48e209ff25c7ebba7f3801b07a0791b0e8691a654c95a1ba175a1",
    ),
    "inventory": (
        "98c95d510f24e411eb26b3806ab6fbc835bc40ab172c58b0fcc3f239d135a13b",
        "377c6e4cd1b93cd0c99389843e61e94b74075ef3b446d5692c9af890887d423a",
    ),
    "asset-tags": (
        "7b59792c6bbb5c05a4551cd2c1c53fc2d4fe6794f31d6e945e8f6a2e26afd6c6",
        "1b1038234c6ad7766e5fff6f4a1bf109db437d654cf85d16ae7d1ad1191a7b4d",
    ),
}


def cases():
    for width in TAPE:
        yield f"text-{width}", width, simple_document("M3 washers")
    for key in EXAMPLES:
        doc = example(key)
        yield key, doc["tapeWidth"], doc


def fingerprints():
    for name, width, doc in cases():
        entry = {"doc": doc, "width": width, "copies": doc.get("copies", 1)}
        digests = []
        for high in (False, True):
            with prepare_job([entry], width, high).stream as stream:
                digests.append(file_digest(stream, "sha256").hexdigest())
        yield name, tuple(digests)


def check_rendering():
    versions = ("freetype2", "raqm", "fribidi", "harfbuzz")
    print("Text layout", *(f"{key}={features.version(key)}" for key in versions), flush=True)
    actual = dict(fingerprints())
    if actual.keys() != REFERENCE.keys():
        raise RuntimeError("Update the reviewed set of tape widths and examples.")
    for name, digests in actual.items():
        for dpi, found, expected in zip((360, 720), digests, REFERENCE[name], strict=True):
            if found != expected:
                raise RuntimeError(
                    f"Print data changed for {name} at 360 × {dpi} dpi. Got {found}."
                )
    print(f"Matched {2 * len(actual)} reference print streams at both resolutions", flush=True)


if __name__ == "__main__":
    check_rendering()
