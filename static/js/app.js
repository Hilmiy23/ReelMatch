(() => {
  const markFallback = (image) => {
    image.hidden = true;
    const frame = image.closest(".poster");
    if (!frame) {
      return;
    }
    frame.classList.add("poster--fallback");
    if (!frame.hasAttribute("role")) {
      frame.setAttribute("role", "img");
      const label = image.getAttribute("alt") || "Poster film";
      frame.setAttribute("aria-label", label.replace(/^Poster /, "Poster tidak tersedia: "));
    }
  };

  document.querySelectorAll("img[data-poster]").forEach((image) => {
    if (image.complete && image.naturalWidth === 0) {
      markFallback(image);
      return;
    }
    image.addEventListener("error", () => markFallback(image), { once: true });
  });

  const panel = document.getElementById("breakdown-panel");
  const pickerList = document.querySelector(".rec-list");
  if (!panel || !pickerList) {
    return;
  }

  const body = panel.querySelector(".breakdown__body");
  const film = panel.querySelector(".breakdown__film");
  const rows = panel.querySelector(".breakdown__list");
  if (!body || !film || !rows) {
    return;
  }

  const buttons = Array.from(pickerList.querySelectorAll(".rec-item__pick"));
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let swapTimer;

  const formatValue = (value) => {
    const number = Number(value);
    if (!Number.isFinite(number)) {
      return "0%";
    }
    const rounded = Math.round(number * 10) / 10;
    const text = Number.isInteger(rounded)
      ? String(rounded)
      : rounded.toFixed(1).replace(".", ",");
    return text + "%";
  };

  const reveal = () => {
    const bounds = panel.getBoundingClientRect();
    if (bounds.top >= 0 && bounds.bottom <= window.innerHeight) {
      return;
    }
    panel.scrollIntoView({
      behavior: reduceMotion.matches ? "auto" : "smooth",
      block: "start",
    });
  };

  const markSelected = (selected) => {
    buttons.forEach((button) => {
      const active = button === selected;
      button.setAttribute("aria-pressed", active ? "true" : "false");
      button.closest(".rec-item")?.classList.toggle("is-active", active);
    });
  };

  const render = (entry, button) => {
    film.textContent = button.dataset.title || "";
    rows.textContent = "";
    entry.forEach((item) => {
      const row = document.createElement("div");
      row.className = "breakdown__row";
      const label = document.createElement("dt");
      label.textContent = item.label;
      const detail = document.createElement("dd");
      const meter = document.createElement("progress");
      meter.className = "score-meter";
      meter.max = 100;
      meter.value = item.value;
      meter.textContent = formatValue(item.value);
      const value = document.createElement("span");
      value.textContent = formatValue(item.value);
      detail.append(meter, value);
      row.append(label, detail);
      rows.append(row);
    });
    markSelected(button);
  };

  buttons.forEach((button) => {
    button.hidden = false;
    button.addEventListener("click", () => {
      let entry;
      try {
        entry = JSON.parse(button.dataset.breakdown || "[]");
      } catch {
        return;
      }
      if (!Array.isArray(entry) || entry.length === 0) {
        return;
      }
      window.clearTimeout(swapTimer);
      const apply = () => {
        render(entry, button);
        panel.classList.remove("is-updating");
        reveal();
      };
      if (reduceMotion.matches) {
        apply();
        return;
      }
      panel.classList.add("is-updating");
      swapTimer = window.setTimeout(apply, 160);
    });
  });
})();
