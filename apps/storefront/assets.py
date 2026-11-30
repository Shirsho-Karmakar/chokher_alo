import json

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.templatetags.static import static


def vite_assets():
    server = settings.STOREFRONT_VITE_DEV_SERVER
    if server:
        return {"dev_server": server, "scripts": [], "styles": [], "preloads": []}
    try:
        manifest = json.loads(settings.STOREFRONT_MANIFEST.read_text())
        entry = manifest["main.tsx"]
    except (OSError, ValueError, KeyError) as exc:
        raise ImproperlyConfigured(
            "Build with npm run build in frontend/, or set "
            "STOREFRONT_VITE_DEV_SERVER=http://localhost:5173 for development."
        ) from exc
    styles, preloads, visited = [], [], set()

    def visit(key):
        if key in visited:
            return
        visited.add(key)
        chunk = manifest[key]
        for dependency in chunk.get("imports", []):
            visit(dependency)
            url = static("storefront/" + manifest[dependency]["file"])
            if url not in preloads:
                preloads.append(url)
        for filename in chunk.get("css", []):
            url = static("storefront/" + filename)
            if url not in styles:
                styles.append(url)

    visit("main.tsx")
    return {"dev_server": "", "scripts": [static("storefront/" + entry["file"])],
            "styles": styles, "preloads": preloads}
