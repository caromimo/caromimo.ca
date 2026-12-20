(() => {
  const normalize = (str) =>
    (str || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .trim();

  // --- Index page: instant category filter & live search ---
  const indexPage = document.querySelector('[data-page="index"]');
  if (indexPage) {
    const searchInput = document.getElementById("searchInput");
    const clearSearchBtn = document.getElementById("clearSearchBtn");
    const categoryButtons = Array.from(document.querySelectorAll(".category-pill"));
    const cards = Array.from(document.querySelectorAll("#recipeGrid .recipe-card"));
    const resultCount = document.getElementById("resultCount");
    const resetFiltersBtn = document.getElementById("resetFiltersBtn");
    const emptyState = document.getElementById("emptyState");
    const emptyResetBtn = document.getElementById("emptyResetBtn");

    const total = Number(indexPage.dataset.total || cards.length);
    const countAllTpl = indexPage.dataset.countAll || "{total}";
    const countFilteredTpl = indexPage.dataset.countFiltered || "{shown} / {total}";

    const params = new URLSearchParams(window.location.search);
    const validCategories = new Set(categoryButtons.map((btn) => btn.dataset.category || ""));

    let activeCategory = params.get("category") || "";
    if (!validCategories.has(activeCategory)) activeCategory = "";
    let activeQuery = params.get("q") || "";

    if (searchInput && activeQuery) {
      searchInput.value = activeQuery;
    }

    const syncUrl = () => {
      const next = new URLSearchParams();
      if (activeCategory) next.set("category", activeCategory);
      if (activeQuery.trim()) next.set("q", activeQuery.trim());
      const queryString = next.toString();
      const target = queryString
        ? `${window.location.pathname}?${queryString}`
        : window.location.pathname;
      window.history.replaceState(null, "", target);
    };

    const applyFilters = () => {
      const q = normalize(activeQuery);
      let shown = 0;

      cards.forEach((card) => {
        const cats = (card.dataset.categories || "").split("|").filter(Boolean);
        const searchBlob = card.dataset.search || "";
        const matchesCategory = !activeCategory || cats.includes(activeCategory);
        const matchesQuery = !q || searchBlob.includes(q);
        const visible = matchesCategory && matchesQuery;

        card.classList.toggle("is-hidden", !visible);
        if (visible) shown += 1;
      });

      categoryButtons.forEach((btn) => {
        const isCurrent = (btn.dataset.category || "") === activeCategory;
        btn.classList.toggle("is-active", isCurrent);
        btn.setAttribute("aria-pressed", String(isCurrent));
      });

      if (clearSearchBtn) {
        clearSearchBtn.classList.toggle("is-hidden", !activeQuery);
      }

      const hasFilters = Boolean(activeCategory || q);
      if (resetFiltersBtn) {
        resetFiltersBtn.classList.toggle("is-hidden", !hasFilters);
      }

      if (resultCount) {
        const text =
          shown === total && !hasFilters
            ? countAllTpl.replace("{total}", String(total))
            : countFilteredTpl
                .replace("{shown}", String(shown))
                .replace("{total}", String(total));
        resultCount.textContent = text;
      }

      if (emptyState) {
        emptyState.classList.toggle("is-hidden", shown > 0);
      }

      syncUrl();
    };

    categoryButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const chosen = btn.dataset.category || "";
        activeCategory = activeCategory === chosen ? "" : chosen;
        applyFilters();
      });
    });

    if (searchInput) {
      searchInput.addEventListener("input", (event) => {
        activeQuery = event.target.value;
        applyFilters();
      });
    }

    if (clearSearchBtn && searchInput) {
      clearSearchBtn.addEventListener("click", () => {
        activeQuery = "";
        searchInput.value = "";
        searchInput.focus();
        applyFilters();
      });
    }

    const resetAll = () => {
      activeCategory = "";
      activeQuery = "";
      if (searchInput) searchInput.value = "";
      applyFilters();
    };

    if (resetFiltersBtn) resetFiltersBtn.addEventListener("click", resetAll);
    if (emptyResetBtn) emptyResetBtn.addEventListener("click", resetAll);

    applyFilters();
  }

  // --- Recipe page: print button & checkable ingredients ---
  const recipePage = document.querySelector('[data-page="recipe"]');
  if (recipePage) {
    const printBtn = document.getElementById("printBtn");
    if (printBtn) {
      printBtn.addEventListener("click", () => window.print());
    }

    const checkboxes = recipePage.querySelectorAll(".ingredient-check");
    checkboxes.forEach((box) => {
      box.addEventListener("change", () => {
        const label = box.closest(".ingredient-item");
        if (label) {
          label.classList.toggle("is-checked", box.checked);
        }
      });
    });
  }
})();
