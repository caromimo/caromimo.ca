#!/usr/bin/env python3
"""Static site generator for caromimo.ca.

Reads individual recipe YAML files from recipes/ and renders a bilingual (EN/FR)
static website into dist/ ready for GitHub Pages.
"""

from __future__ import annotations

import argparse
import re
import shutil
import unicodedata
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, urlparse

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

try:
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover - optional fallback for minimal local envs
    Image = None
    ImageOps = None

ROOT = Path(__file__).resolve().parent
RECIPES_DIR = ROOT / "recipes"
TEMPLATES_DIR = ROOT / "templates"
STATIC_DIR = ROOT / "static"
PICTURES_DIR = STATIC_DIR / "pictures"
DIST_DIR = ROOT / "dist"
SITE_DOMAIN = "caromimo.ca"
SITE_ORIGIN = f"https://{SITE_DOMAIN}"

MAX_IMAGE_WIDTH = 1200
WEBP_QUALITY = 82
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")

UI = {
    "en": {
        "brand": "FORK YEAH",
        "brand_full": "Fork Yeah",
        "eyebrow": "Homemade & Wholesome",
        "heading": "Recipes",
        "subheading": "Real food from family, friends, and my kitchen.",
        "search_placeholder": "Search recipes or ingredients...",
        "clear_search": "Clear search",
        "categories_label": "Recipe categories",
        "all_category": "All",
        "count_all": "{total} recipes",
        "count_filtered": "Showing {shown} of {total} recipes",
        "reset_filters": "Reset filters",
        "empty_title": "No matching recipes",
        "empty_desc": "Try a different ingredient, keyword, or category.",
        "back": "All recipes",
        "print": "Print",
        "prep": "Prep time",
        "cook": "Cook time",
        "servings": "Servings",
        "credit": "Credit",
        "ingredients": "Ingredients",
        "ingredients_hint": "Tap to check off",
        "instructions": "Method",
        "more": "More from the kitchen",
        "lang_label": "Language",
        "switch_lang_text": "Voir en français",
    },
    "fr": {
        "brand": "FOURCHETTES EN FOLIE",
        "brand_full": "Fourchettes en folie",
        "eyebrow": "Cuisine maison & saine",
        "heading": "Recettes",
        "subheading": "De vrais plats de famille, d'amis et de ma cuisine.",
        "search_placeholder": "Rechercher une recette ou un ingrédient...",
        "clear_search": "Effacer la recherche",
        "categories_label": "Catégories de recettes",
        "all_category": "Tout",
        "count_all": "{total} recettes",
        "count_filtered": "{shown} sur {total} recettes",
        "reset_filters": "Réinitialiser",
        "empty_title": "Aucune recette trouvée",
        "empty_desc": "Essayez un autre ingrédient, mot-clé ou catégorie.",
        "back": "Toutes les recettes",
        "print": "Imprimer",
        "prep": "Préparation",
        "cook": "Cuisson",
        "servings": "Portions",
        "credit": "Source",
        "ingredients": "Ingrédients",
        "ingredients_hint": "Cliquer pour cocher",
        "instructions": "Préparation",
        "more": "Autres recettes",
        "lang_label": "Langue",
        "switch_lang_text": "View in English",
    },
}


def clean_str(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_key(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip().lower())
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return " ".join(without_accents.split())


def slugify(text: str) -> str:
    base = normalize_key(text)
    slug = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return slug


def parse_date_key(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = clean_str(value)
    return text if text else ""


def format_quantity(value: object) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def format_minutes(minutes: object, lang: str) -> str:
    if minutes is None or minutes == "":
        return "—"
    total = int(minutes)
    if total <= 0:
        return "—"
    hours, mins = divmod(total, 60)
    if hours == 0:
        return f"{mins} min"
    if mins == 0:
        return f"{hours} h" if lang == "fr" else f"{hours} hr"
    return f"{hours} h {mins}" if lang == "fr" else f"{hours}h {mins}m"


def format_ingredient(ing: dict, lang: str) -> str:
    qty = format_quantity(ing.get("quantity"))
    unit = clean_str(ing.get(f"unit_{lang}"))
    name = clean_str(ing.get(f"name_{lang}"))
    return " ".join(part for part in (qty, unit, name) if part)


def parse_instructions(raw: object) -> list[str]:
    text = clean_str(raw)
    return [line.strip() for line in text.splitlines() if line.strip()]


def resolve_slug(raw: dict, lang: str) -> str:
    explicit = clean_str(raw.get(f"slug_{lang}"))
    if explicit:
        return explicit
    return slugify(clean_str(raw.get(f"title_{lang}")))


def resolve_image_info(raw: dict, slug_en: str, file_stem: str = "") -> tuple[str, str, str]:
    """Return (image_filename, caption_en, caption_fr) supporting both new and legacy formats."""
    image_field = raw.get("image")
    if isinstance(image_field, dict):
        filename = clean_str(image_field.get("path") or image_field.get("image_path"))
        cap_en = clean_str(image_field.get("caption_en"))
        cap_fr = clean_str(image_field.get("caption_fr"))
        if filename:
            return filename, cap_en, cap_fr
    elif isinstance(image_field, str) and image_field.strip():
        return (
            image_field.strip(),
            clean_str(raw.get("image_caption_en")),
            clean_str(raw.get("image_caption_fr")),
        )

    # Legacy list format: images: [{ image_path, caption_en, caption_fr }]
    images = raw.get("images") or []
    if images:
        first = images[0] or {}
        filename = clean_str(first.get("image_path") or first.get("path"))
        if filename:
            return filename, clean_str(first.get("caption_en")), clean_str(first.get("caption_fr"))

    # Auto-detect static/pictures/<slug_en>.<ext> or <yaml_stem>.<ext> when image field is omitted
    stems = [slug_en] + ([file_stem] if file_stem and file_stem != slug_en else [])
    for stem in stems:
        for ext in IMAGE_EXTENSIONS:
            candidate = PICTURES_DIR / f"{stem}{ext}"
            if candidate.is_file():
                return candidate.name, clean_str(raw.get("image_caption_en")), clean_str(raw.get("image_caption_fr"))

    return "", "", ""


def load_recipes() -> list[tuple[Path, dict]]:
    if not RECIPES_DIR.is_dir():
        raise FileNotFoundError(f"Recipes directory not found: {RECIPES_DIR}")

    paths = sorted(
        p for p in RECIPES_DIR.iterdir()
        if p.is_file()
        and p.suffix.lower() in {".yaml", ".yml"}
        and not p.name.startswith(("_", "."))
    )
    if not paths:
        raise ValueError(f"No recipe YAML files found in {RECIPES_DIR}")

    loaded: list[tuple[Path, dict]] = []
    for path in paths:
        with path.open("r", encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        if not isinstance(doc, dict):
            raise ValueError(f"{path.name}: expected a YAML mapping for a single recipe")
        loaded.append((path, doc))
    return loaded


def validate_recipes(loaded: list[tuple[Path, dict]]) -> None:
    seen_en: dict[str, str] = {}
    seen_fr: dict[str, str] = {}

    for path, recipe in loaded:
        label = f"recipes/{path.name}"
        for field in ("title_en", "title_fr", "instructions_en", "instructions_fr"):
            if not clean_str(recipe.get(field)):
                raise ValueError(f"{label} is missing required field '{field}'")

        slug_en = resolve_slug(recipe, "en")
        slug_fr = resolve_slug(recipe, "fr")
        if not slug_en or not slug_fr:
            raise ValueError(f"{label}: could not derive slugs from titles")

        if slug_en in seen_en:
            raise ValueError(f"{label}: duplicate English slug '{slug_en}' (also in {seen_en[slug_en]})")
        if slug_fr in seen_fr:
            raise ValueError(f"{label}: duplicate French slug '{slug_fr}' (also in {seen_fr[slug_fr]})")
        seen_en[slug_en] = label
        seen_fr[slug_fr] = label

        image_file, _, _ = resolve_image_info(recipe, slug_en, path.stem)
        if not image_file:
            raise FileNotFoundError(
                f"{label}: no image specified and no matching static/pictures/{slug_en}.* file found"
            )
        if not (PICTURES_DIR / image_file).is_file():
            raise FileNotFoundError(f"{label}: image not found at static/pictures/{image_file}")


def optimize_images(image_filenames: set[str], out_pictures_dir: Path) -> dict[str, str]:
    """Resize & compress recipe photos to WebP in dist/static/pictures/.

    Returns a mapping of {source_filename: output_filename}.
    """
    out_pictures_dir.mkdir(parents=True, exist_ok=True)
    mapping: dict[str, str] = {}
    total_src_bytes = 0
    total_out_bytes = 0

    for filename in sorted(image_filenames):
        src_path = PICTURES_DIR / filename
        total_src_bytes += src_path.stat().st_size

        if Image is None:
            dest_path = out_pictures_dir / filename
            shutil.copy2(src_path, dest_path)
            mapping[filename] = filename
            total_out_bytes += dest_path.stat().st_size
            continue

        out_name = f"{src_path.stem}.webp"
        dest_path = out_pictures_dir / out_name

        with Image.open(src_path) as opened:
            img = ImageOps.exif_transpose(opened) if ImageOps is not None else opened
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                bg = Image.new("RGB", img.size, (250, 247, 242))
                rgba = img.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            if img.width > MAX_IMAGE_WIDTH:
                new_height = round(img.height * (MAX_IMAGE_WIDTH / img.width))
                img = img.resize((MAX_IMAGE_WIDTH, new_height), Image.Resampling.LANCZOS)

            img.save(dest_path, format="WEBP", quality=WEBP_QUALITY, method=6)

        mapping[filename] = out_name
        total_out_bytes += dest_path.stat().st_size

    if image_filenames and Image is not None:
        src_mb = total_src_bytes / (1024 * 1024)
        out_mb = total_out_bytes / (1024 * 1024)
        pct = (1 - total_out_bytes / total_src_bytes) * 100 if total_src_bytes else 0
        print(f"Optimized {len(image_filenames)} images to WebP: {src_mb:.2f} MB -> {out_mb:.2f} MB (-{pct:.0f}%)")

    return mapping


def build_recipe_view(
    raw: dict, lang: str, base_path: str, image_map: dict[str, str], file_stem: str = ""
) -> dict:
    slug_en = resolve_slug(raw, "en")
    slug_fr = resolve_slug(raw, "fr")
    slug = slug_en if lang == "en" else slug_fr
    title = clean_str(raw[f"title_{lang}"])
    description = clean_str(raw.get(f"description_{lang}"))
    source = clean_str(raw.get(f"source_{lang}")) or clean_str(raw.get("source"))

    source_is_url = source.startswith(("http://", "https://"))
    source_label = ""
    if source_is_url:
        host = urlparse(source).netloc
        source_label = host.removeprefix("www.") or source

    src_image, cap_en, cap_fr = resolve_image_info(raw, slug_en, file_stem)
    image_path = image_map.get(src_image, src_image)
    image_caption = cap_en if lang == "en" else cap_fr

    raw_cats = raw.get("categories") or []
    categories: list[str] = []
    category_keys: list[str] = []
    seen_cat_keys: set[str] = set()
    for cat in raw_cats:
        label = clean_str(cat.get(f"name_{lang}"))
        key = normalize_key(label)
        if label and key not in seen_cat_keys:
            seen_cat_keys.add(key)
            categories.append(label)
            category_keys.append(key)

    en_cat_keys = {normalize_key(clean_str(cat.get("name_en"))) for cat in raw_cats}
    is_vegetarian = "vegetarian" in en_cat_keys

    ingredients = [
        formatted
        for ing in (raw.get("ingredients") or [])
        if (formatted := format_ingredient(ing, lang))
    ]
    instructions = parse_instructions(raw.get(f"instructions_{lang}"))

    prep = raw.get("prep_time_minutes")
    cook = raw.get("cook_time_minutes")
    total_mins = (int(prep) if prep else 0) + (int(cook) if cook else 0)

    home_url = f"{base_path}/" if lang == "en" else f"{base_path}/fr/"
    url = f"{base_path}/recipes/{slug_en}/" if lang == "en" else f"{base_path}/recettes/{slug_fr}/"
    en_url = f"{base_path}/recipes/{slug_en}/"
    fr_url = f"{base_path}/recettes/{slug_fr}/"

    category_links = [
        {
            "label": label,
            "key": key,
            "url": f"{home_url}?category={quote(key)}",
        }
        for label, key in zip(categories, category_keys)
    ]

    search_blob = " ".join([title, description, *categories, *ingredients])

    return {
        "slug": slug,
        "slug_en": slug_en,
        "slug_fr": slug_fr,
        "title": title,
        "description": description,
        "date_key": parse_date_key(raw.get("date")),
        "source": source,
        "source_is_url": source_is_url,
        "source_label": source_label,
        "image_path": image_path,
        "image_caption": image_caption,
        "categories": categories,
        "category_keys": category_keys,
        "category_links": category_links,
        "is_vegetarian": is_vegetarian,
        "ingredients": ingredients,
        "instructions": instructions,
        "prep_display": format_minutes(prep, lang),
        "cook_display": format_minutes(cook, lang),
        "total_time_display": format_minutes(total_mins, lang) if total_mins > 0 else "",
        "servings": raw.get("servings"),
        "url": url,
        "en_url": en_url,
        "fr_url": fr_url,
        "search_text": normalize_key(search_blob),
    }


def sort_recipes(recipes: list[dict]) -> list[dict]:
    """Newest dated recipes first, then alphabetical by localized title."""
    dated = sorted(
        (r for r in recipes if r["date_key"]),
        key=lambda r: (r["date_key"], normalize_key(r["title"])),
        reverse=True,
    )
    undated = sorted(
        (r for r in recipes if not r["date_key"]),
        key=lambda r: normalize_key(r["title"]),
    )
    return dated + undated


def collect_categories(recipes: list[dict]) -> list[dict]:
    counts: Counter[str] = Counter()
    labels: dict[str, str] = {}
    for recipe in recipes:
        for label, key in zip(recipe["categories"], recipe["category_keys"]):
            counts[key] += 1
            labels.setdefault(key, label[0].upper() + label[1:] if label else label)

    sorted_keys = sorted(counts.keys(), key=lambda k: (-counts[k], k))
    return [{"key": key, "label": labels[key], "count": counts[key]} for key in sorted_keys]


def pick_more_recipes(current: dict, all_recipes: list[dict], limit: int = 3) -> list[dict]:
    current_cats = set(current["category_keys"])
    others = [r for r in all_recipes if r["slug_en"] != current["slug_en"]]
    others.sort(key=lambda r: -len(current_cats.intersection(r["category_keys"])))
    return others[:limit]


def copy_static_assets(dist_static: Path) -> None:
    """Copy static/ into dist/static/, excluding pictures/ (handled by optimize_images)."""
    shutil.copytree(
        STATIC_DIR,
        dist_static,
        ignore=shutil.ignore_patterns("pictures"),
    )


def write_output(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")


def build(base_path: str = "", write_cname: bool = True) -> None:
    base_path = base_path.rstrip("/")

    loaded = load_recipes()
    validate_recipes(loaded)
    raw_recipes = [doc for _, doc in loaded]

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    copy_static_assets(DIST_DIR / "static")

    used_images = {
        resolve_image_info(doc, resolve_slug(doc, "en"), path.stem)[0]
        for path, doc in loaded
    }
    used_images.discard("")
    image_map = optimize_images(used_images, DIST_DIR / "static" / "pictures")

    year = datetime.now().year
    index_tpl = env.get_template("index.html")
    recipe_tpl = env.get_template("recipe.html")
    not_found_tpl = env.get_template("404.html")

    for lang in ("en", "fr"):
        recipes = sort_recipes(
            [build_recipe_view(doc, lang, base_path, image_map, path.stem) for path, doc in loaded]
        )
        categories = collect_categories(recipes)

        en_index_url = f"{base_path}/"
        fr_index_url = f"{base_path}/fr/"
        home_url = en_index_url if lang == "en" else fr_index_url
        alt_url = fr_index_url if lang == "en" else en_index_url

        index_html = index_tpl.render(
            lang=lang,
            ui=UI[lang],
            year=year,
            base_path=base_path,
            home_url=home_url,
            en_url=en_index_url,
            fr_url=fr_index_url,
            alt_url=alt_url,
            canonical_url=f"{SITE_ORIGIN}{home_url}",
            en_full_url=f"{SITE_ORIGIN}{en_index_url}",
            fr_full_url=f"{SITE_ORIGIN}{fr_index_url}",
            recipes=recipes,
            categories=categories,
        )
        out_index = DIST_DIR / "index.html" if lang == "en" else DIST_DIR / "fr" / "index.html"
        write_output(out_index, index_html)

        for recipe in recipes:
            recipe_alt_url = recipe["fr_url"] if lang == "en" else recipe["en_url"]
            recipe_html = recipe_tpl.render(
                lang=lang,
                ui=UI[lang],
                year=year,
                base_path=base_path,
                home_url=home_url,
                en_url=recipe["en_url"],
                fr_url=recipe["fr_url"],
                alt_url=recipe_alt_url,
                canonical_url=f"{SITE_ORIGIN}{recipe['url']}",
                en_full_url=f"{SITE_ORIGIN}{recipe['en_url']}",
                fr_full_url=f"{SITE_ORIGIN}{recipe['fr_url']}",
                recipe=recipe,
                more_recipes=pick_more_recipes(recipe, recipes, limit=3),
            )
            section_dir = "recipes" if lang == "en" else "recettes"
            out_recipe = DIST_DIR / section_dir / recipe["slug"] / "index.html"
            write_output(out_recipe, recipe_html)

    # Bilingual 404 page
    not_found_html = not_found_tpl.render(
        lang="en",
        ui=UI["en"],
        year=year,
        base_path=base_path,
        home_url=f"{base_path}/",
        en_url=f"{base_path}/",
        fr_url=f"{base_path}/fr/",
        alt_url=f"{base_path}/fr/",
        canonical_url="",
        en_full_url="",
        fr_full_url="",
    )
    write_output(DIST_DIR / "404.html", not_found_html)

    # GitHub Pages config files
    (DIST_DIR / ".nojekyll").write_text("", encoding="utf-8")
    if write_cname and not base_path:
        (DIST_DIR / "CNAME").write_text(f"{SITE_DOMAIN}\n", encoding="utf-8")

    print(f"Built {len(raw_recipes)} bilingual recipes into {DIST_DIR}/")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the static caromimo.ca site.")
    parser.add_argument(
        "--base-path",
        default="",
        help="Optional URL base path (e.g. /caromimo.ca for project Pages without a custom domain).",
    )
    parser.add_argument(
        "--no-cname",
        action="store_true",
        help="Skip writing the dist/CNAME file.",
    )
    args = parser.parse_args()
    build(base_path=args.base_path, write_cname=not args.no_cname)


if __name__ == "__main__":
    main()
