"""Image references of the project, read from the root pom.xml: the only place where image versions are set.

The Helm charts, Kubernetes manifests and scripts in src/<image-name> hold placeholders (@vector-db-server.image@);
the Maven build writes the values into its copies in target/<image-name>. The Python tests of every image use
filtered() to read the source files with the same values, and image() for the images they start.
"""

import os
import re
import xml.etree.ElementTree as ET

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
_NS = "{http://maven.apache.org/POM/4.0.0}"


def _properties():
    root = ET.parse(os.path.join(REPO, "pom.xml")).getroot()
    raw = {child.tag.replace(_NS, ""): (child.text or "").strip() for child in root.find(_NS + "properties")}

    def resolve(value, depth=0):
        if depth > 10:
            return value
        return re.sub(r"\$\{([^}]+)\}", lambda m: resolve(raw[m.group(1)], depth + 1) if m.group(1) in raw else m.group(0), value)

    return {name: resolve(value) for name, value in raw.items()}


PROPERTIES = _properties()


def image(name):
    """The image of an image folder, for example image("vector-db-server") -> "pgvector/pgvector:<tag>"."""
    return PROPERTIES[name + ".image"]


def filtered(text):
    """Replaces the @name@ placeholders with the pom.xml values, as the Maven build does."""
    return re.sub(r"@([A-Za-z0-9._-]+)@", lambda m: PROPERTIES.get(m.group(1), m.group(0)), text)


def read_filtered(path):
    with open(path, encoding="utf-8") as f:
        return filtered(f.read())
