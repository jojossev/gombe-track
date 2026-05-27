(function (global) {
  const GTSearch = {};

  function normalize(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toUpperCase()
      .replace(/[^A-Z0-9\s-]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function debounce(fn, delay = 300) {
    let timer = null;
    const debounced = function (...args) {
      clearTimeout(timer);
      timer = setTimeout(() => fn.apply(this, args), delay);
    };
    debounced.cancel = () => {
      if (timer) clearTimeout(timer);
      timer = null;
    };
    debounced.flush = function (...args) {
      debounced.cancel();
      return fn.apply(this, args);
    };
    return debounced;
  }

  function extractPlaque(value) {
    const raw = String(value || "").trim();
    if (!raw) return "";
    const firstPart = raw.split("–")[0].split("-")[0].trim();
    return firstPart.split(/\s+/)[0] || raw;
  }

  function vehicleLabel(vehicle = {}) {
    const plaque = vehicle.plaque || vehicle.label || "";
    const parts = [vehicle.marque, vehicle.modele].filter(Boolean);
    if (vehicle.label && !vehicle.plaque) return vehicle.label;
    return parts.length ? `${plaque} – ${parts.join(" ")}` : plaque;
  }

  function ownerLabel(owner = {}) {
    const fullName = `${owner.prenom || ""} ${owner.nom || ""}`.trim();
    if (owner.telephone) return `${fullName} (${owner.telephone})`;
    return fullName || `ID ${owner.id || ""}`;
  }

  function fuzzyScore(query, text) {
    const q = normalize(query);
    const t = normalize(text);
    if (!q) return 0;
    if (!t) return 999;
    if (t === q) return 0;
    if (t.startsWith(q)) return 1;
    if (t.includes(q)) return 2;
    let qi = 0;
    for (let i = 0; i < t.length && qi < q.length; i += 1) {
      if (t[i] === q[qi]) qi += 1;
    }
    if (qi === q.length) return 3;
    return 999;
  }

  function filterLocalItems(items, query, getText) {
    const q = String(query || "").trim();
    if (!q) return items.slice();
    return items
      .map((item) => ({ item, score: fuzzyScore(q, getText(item)) }))
      .filter(({ score }) => score < 999)
      .sort((a, b) => a.score - b.score || String(getText(a.item)).localeCompare(String(getText(b.item)), "fr"))
      .map(({ item }) => item);
  }

  function bindLiveSearch(input, callback, options = {}) {
    if (!input || typeof callback !== "function") return { cancel() {} };
    const delay = options.delay ?? 300;
    const minLength = options.minLength ?? 0;
    const run = debounce((value) => {
      if (minLength > 0 && value.length < minLength) return;
      callback(value, input);
    }, delay);

    input.addEventListener("input", () => run(input.value.trim()));
    if (options.triggerOnEnter !== false) {
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          const value = input.value.trim();
          if (minLength > 0 && value.length < minLength) return;
          run.flush(value);
        }
      });
    }
    return run;
  }

  async function fetchVehicleSuggestions(query, options = {}) {
    const limit = options.limit ?? 10;
    const url =
      options.url ??
      `/api/suggest/vehicles?q=${encodeURIComponent(query)}&limit=${encodeURIComponent(String(limit))}`;
    const response = await fetch(url);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Erreur ${response.status}`);
    return data.items || [];
  }

  async function fetchOwnerSuggestions(query, options = {}) {
    const limit = options.limit ?? 10;
    const url =
      options.url ??
      `/api/suggest/proprietaires?q=${encodeURIComponent(query)}&limit=${encodeURIComponent(String(limit))}`;
    const response = await fetch(url);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Erreur ${response.status}`);
    return data.items || [];
  }

  function ensureWrap(input) {
    if (!input.parentElement) return input;
    if (input.parentElement.classList.contains("gt-search-wrap")) {
      return input.parentElement;
    }
    const wrap = document.createElement("div");
    wrap.className = "gt-search-wrap";
    input.parentElement.insertBefore(wrap, input);
    wrap.appendChild(input);
    return wrap;
  }

  function createAutocomplete(input, options = {}) {
    const wrap = ensureWrap(input);
    const menu = document.createElement("div");
    menu.className = "gt-search-menu d-none";
    menu.setAttribute("role", "listbox");
    wrap.appendChild(menu);

    const minLength = options.minLength ?? 2;
    const limit = options.limit ?? 10;
    const delay = options.delay ?? 250;
    const fetchItems = options.fetchItems || ((query) => fetchVehicleSuggestions(query, { limit, url: options.url }));
    const getLabel = options.getLabel || vehicleLabel;
    const onSelect = options.onSelect || null;

    let items = [];
    let activeIndex = -1;
    let requestId = 0;

    function closeMenu() {
      menu.classList.add("d-none");
      menu.innerHTML = "";
      items = [];
      activeIndex = -1;
    }

    function renderMenu() {
      menu.innerHTML = "";
      if (!items.length) {
        closeMenu();
        return;
      }
      items.forEach((item, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "gt-search-item";
        button.setAttribute("role", "option");
        button.textContent = getLabel(item);
        if (index === activeIndex) button.classList.add("is-active");
        button.addEventListener("mousedown", (event) => {
          event.preventDefault();
          selectItem(item);
        });
        menu.appendChild(button);
      });
      menu.classList.remove("d-none");
    }

    function selectItem(item) {
      const label = getLabel(item);
      input.value = options.fillWithPlaque ? extractPlaque(label) : label;
      closeMenu();
      if (typeof onSelect === "function") onSelect(item, input);
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function setActive(index) {
      if (!items.length) return;
      activeIndex = ((index % items.length) + items.length) % items.length;
      renderMenu();
      const activeEl = menu.querySelector(".gt-search-item.is-active");
      activeEl?.scrollIntoView({ block: "nearest" });
    }

    const loadSuggestions = debounce(async () => {
      const query = input.value.trim();
      if (query.length < minLength) {
        closeMenu();
        return;
      }
      const currentRequest = ++requestId;
      try {
        const nextItems = await fetchItems(query);
        if (currentRequest !== requestId) return;
        items = nextItems;
        activeIndex = items.length ? 0 : -1;
        renderMenu();
      } catch (_) {
        if (currentRequest === requestId) closeMenu();
      }
    }, delay);

    input.addEventListener("input", () => loadSuggestions());
    input.addEventListener("focus", () => {
      if (input.value.trim().length >= minLength && !items.length) loadSuggestions.flush();
    });
    input.addEventListener("keydown", (event) => {
      if (menu.classList.contains("d-none")) return;
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActive(activeIndex + 1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setActive(activeIndex - 1);
      } else if (event.key === "Enter" && activeIndex >= 0) {
        event.preventDefault();
        selectItem(items[activeIndex]);
      } else if (event.key === "Escape") {
        closeMenu();
      }
    });
    input.addEventListener("blur", () => {
      setTimeout(closeMenu, 120);
    });

    return { close: closeMenu };
  }

  function bindVehicleAutocomplete(input, options = {}) {
    return createAutocomplete(input, {
      fillWithPlaque: options.fillWithPlaque !== false,
      getLabel: vehicleLabel,
      fetchItems: (query) => fetchVehicleSuggestions(query, options),
      ...options,
    });
  }

  function bindOwnerAutocomplete(input, options = {}) {
    return createAutocomplete(input, {
      fillWithPlaque: false,
      getLabel: ownerLabel,
      fetchItems: (query) => fetchOwnerSuggestions(query, options),
      ...options,
    });
  }

  function enhanceSelectFilter(filterInput, select, getItems, options = {}) {
    if (!filterInput || !select || typeof getItems !== "function") return;
    const getLabel = options.getLabel || vehicleLabel;
    const getValue = options.getValue || ((item) => String(item.id ?? ""));
    const placeholder = options.placeholder || "Sélectionner";

    function renderSelect(items, selectedValue = "") {
      const selected = String(selectedValue ?? select.value ?? "");
      select.innerHTML = `<option value="">${placeholder}</option>`;
      for (const item of items) {
        const option = document.createElement("option");
        option.value = getValue(item);
        option.textContent = getLabel(item);
        select.appendChild(option);
      }
      if (selected && [...select.options].some((opt) => opt.value === selected)) {
        select.value = selected;
      }
    }

    bindLiveSearch(
      filterInput,
      (query) => {
        const source = getItems() || [];
        const filtered = filterLocalItems(source, query, getLabel);
        renderSelect(filtered, select.value);
      },
      { delay: options.delay ?? 200, minLength: 0 }
    );

    renderSelect(getItems(), select.value);
    return { renderSelect };
  }

  GTSearch.normalize = normalize;
  GTSearch.debounce = debounce;
  GTSearch.extractPlaque = extractPlaque;
  GTSearch.vehicleLabel = vehicleLabel;
  GTSearch.ownerLabel = ownerLabel;
  GTSearch.fuzzyScore = fuzzyScore;
  GTSearch.filterLocalItems = filterLocalItems;
  GTSearch.bindLiveSearch = bindLiveSearch;
  GTSearch.fetchVehicleSuggestions = fetchVehicleSuggestions;
  GTSearch.fetchOwnerSuggestions = fetchOwnerSuggestions;
  GTSearch.bindVehicleAutocomplete = bindVehicleAutocomplete;
  GTSearch.bindOwnerAutocomplete = bindOwnerAutocomplete;
  GTSearch.enhanceSelectFilter = enhanceSelectFilter;

  global.GTSearch = GTSearch;
})(window);
