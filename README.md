# Yummy things I like making and eating :)

A personal, bilingual (English / French) static recipe website for **caromimo.ca**, built from [recipes.yaml](recipes.yaml) and deployed automatically to GitHub Pages.

## Adding or editing a recipe

1. Add your recipe photo to `static/pictures/`.
2. Add or edit the recipe entry in `recipes.yaml` (you can copy the blank structure from `template.yaml`).
3. Commit and push to `main` — GitHub Actions rebuilds and publishes the site automatically.

## Previewing locally

Install the two build dependencies (if not already installed):

```bash
pip install -r requirements.txt
```

Generate the static site into `dist/` and serve it locally:

```bash
python3 build.py
python3 -m http.server --directory dist 8000
```

Then open http://localhost:8000 (English) or http://localhost:8000/fr/ (French).

## GitHub Pages setup (one-time)

1. In your GitHub repository, go to **Settings → Pages**.
2. Under **Build and deployment → Source**, choose **GitHub Actions**.
3. Under **Custom domain**, enter `caromimo.ca` and enable **Enforce HTTPS** once DNS propagates.
4. Point your domain's DNS records for `caromimo.ca` to GitHub Pages' IP addresses (`185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`, plus a `CNAME` for `www` → `caromimo.github.io`).
