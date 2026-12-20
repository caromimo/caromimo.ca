# Yummy things I like making and eating :)

A personal, bilingual (English / French) static recipe website for **caromimo.ca**, built from individual YAML files in `recipes/` and deployed automatically to GitHub Pages.

## Adding or editing a recipe

1. Drop your recipe photo (any size `.jpg`, `.png`, or `.webp`) into `static/pictures/` — `build.py` automatically fixes phone orientation, resizes it, and converts it to lightweight WebP on build.
2. Copy `template.yaml` into `recipes/<recipe-name>.yaml` and fill it in:
   - **Slugs are automatic:** `slug_en` and `slug_fr` are generated from `title_en` and `title_fr` (you only need to specify them if you want a custom URL).
   - **Single `source:` field:** Use `source:` when EN and FR share the same credit/link (or `source_en:` / `source_fr:` if they differ).
   - **Auto-detected image:** If your photo filename matches the English slug (e.g. `static/pictures/apple-pie.jpg`), you don't even have to set `image:`.
   - **Drafts:** Any file starting with `_` (like `recipes/_draft.yaml`) is skipped during the build.
3. Commit and push to `main` — GitHub Actions rebuilds and publishes the site automatically.

## Previewing locally

Requires [uv](https://docs.astral.sh/uv/). Generate the static site into `dist/` and serve it locally:

```bash
uv run build.py
uv run python -m http.server --directory dist 8000
```

Then open http://localhost:8000 (English) or http://localhost:8000/fr/ (French).