// Progressive enhancement: every form here also works as a normal page load.
(() => {
  const note = document.getElementById("toast-note");
  let noteTimer;
  const say = (text) => {
    note.textContent = text;
    note.classList.add("show");
    clearTimeout(noteTimer);
    noteTimer = setTimeout(() => note.classList.remove("show"), 3200);
  };

  const send = async (form, button) => {
    const body = new FormData(form);
    if (button?.name) body.set(button.name, button.value);
    const response = await fetch(form.action, {
      method: "POST",
      body,
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    });
    const type = response.headers.get("Content-Type") || "";
    if (!type.includes("json")) throw new Error(`Unexpected response ${response.status}`);
    return [response, await response.json()];
  };

  document.addEventListener("submit", async (event) => {
    const form = event.target;

    if (form.matches(".js-cart")) {
      event.preventDefault();
      if (form.dataset.busy) return;
      form.dataset.busy = "1";
      try {
        const [, data] = await send(form, event.submitter);
        // The same product can be on more than one shelf of the page.
        document.querySelectorAll(`.js-cart[action="${form.getAttribute("action")}"]`).forEach((f) => {
          const hadFocus = f.contains(document.activeElement);
          f.dataset.qty = data.quantity;
          f.querySelector("output").textContent = data.quantity;
          if (hadFocus) f.querySelector(data.quantity ? '.stepper [value="+1"]' : ".add").focus();
        });
        document.querySelectorAll("[data-cart-count]").forEach((el) => (el.textContent = data.count));
        say(data.message);
      } catch {
        say("Could not update your cart. Check your connection and try again.");
      } finally {
        delete form.dataset.busy;
      }
    } else if (form.matches(".js-wish")) {
      event.preventDefault();
      try {
        const [response, data] = await send(form);
        if (response.ok) form.querySelector("button").setAttribute("aria-pressed", data.saved);
        say(data.message || data.error);
      } catch {
        say("Could not update your list. Check your connection and try again.");
      }
    } else if (form.matches("[data-confirm]") && !window.confirm(form.dataset.confirm)) {
      event.preventDefault();
    } else if (form.matches("[data-once]")) {
      if (form.dataset.sent) event.preventDefault();
      form.dataset.sent = "1";
    }
  });
  // Coming back with the Back button must not leave a form locked.
  window.addEventListener("pageshow", () =>
    document.querySelectorAll("[data-once]").forEach((f) => delete f.dataset.sent),
  );

  document.querySelectorAll("[data-print]").forEach((el) =>
    el.addEventListener("click", () => window.print()),
  );

  // Go straight on to the payment site; the form's button does it without script
  document.querySelector("[data-send-now]")?.submit();

  // Suggest a web address from the store's name until the owner types one
  document.querySelectorAll("[data-slug-from]").forEach((slug) => {
    const name = document.getElementById(slug.dataset.slugFrom);
    let own = Boolean(slug.value);
    slug.addEventListener("input", () => (own = Boolean(slug.value)));
    name.addEventListener("input", () => {
      if (own) return;
      slug.value = name.value
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .slice(0, 40)
        .replace(/^-|-$/g, "");
    });
  });

  // Selects that apply at once
  document.querySelectorAll("[data-autosubmit]").forEach((el) =>
    el.addEventListener("change", () => el.form.requestSubmit()),
  );

  // Filters are closed on a phone, open beside the shelf on a wide screen
  const filters = document.querySelector(".filters");
  if (filters) {
    const wide = window.matchMedia("(min-width: 62.01rem)");
    const fit = () => (filters.open = wide.matches);
    fit();
    wide.addEventListener("change", fit);
  }

  // Department menu closes on Escape or a click outside
  const menu = document.querySelector(".aisles-menu");
  if (menu) {
    document.addEventListener("click", (e) => !menu.contains(e.target) && (menu.open = false));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && menu.open) {
        menu.open = false;
        menu.querySelector("summary").focus();
      }
    });
  }

  // Search suggestions
  const box = document.querySelector(".search input");
  const list = document.querySelector(".suggest");
  if (box && list) {
    let timer;
    let latest = 0;
    const link = (url, ...children) => {
      const a = document.createElement("a");
      a.href = url;
      a.append(...children);
      return a;
    };
    const drawing = (item) => {
      const ns = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(ns, "svg");
      svg.setAttribute("viewBox", "0 0 200 200");
      svg.setAttribute("aria-hidden", "true");
      svg.style.setProperty("--a", item.colors[0]);
      svg.style.setProperty("--b", item.colors[1]);
      const use = document.createElementNS(ns, "use");
      use.setAttribute("href", item.art);
      svg.append(use);
      return svg;
    };
    const text = (tag, value) => Object.assign(document.createElement(tag), { textContent: value });
    const look = async () => {
      const q = box.value.trim();
      const turn = ++latest;
      if (q.length < 2) return void (list.hidden = true);
      try {
        const reply = await fetch(`${list.dataset.url}?q=${encodeURIComponent(q)}`);
        const data = await reply.json();
        if (turn !== latest) return; // a newer search has started
        list.replaceChildren(
          ...data.categories.map((c) => link(c.url, text("span", `All ${c.name}`))),
          ...data.products.map((p) =>
            link(p.url, drawing(p), text("span", `${p.name}, ${p.size}`), text("b", p.price)),
          ),
        );
        list.hidden = !list.childElementCount;
      } catch {
        list.hidden = true; // the search button still works
      }
    };
    box.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(look, 180);
    });
    document.addEventListener("click", (e) => !e.target.closest(".search") && (list.hidden = true));
    document.querySelector(".search").addEventListener("keydown", (e) => {
      const links = [...list.querySelectorAll("a")];
      const at = links.indexOf(document.activeElement);
      if (e.key === "Escape") {
        list.hidden = true;
        box.focus();
      } else if (!list.hidden && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
        e.preventDefault();
        const next = at + (e.key === "ArrowDown" ? 1 : -1);
        (links[next] || box).focus();
      }
    });
  }

  // Checkout: show the fields for the chosen method and preview the total
  const checkout = document.getElementById("checkout");
  if (checkout) {
    const pricing = JSON.parse(document.getElementById("pricing").textContent);
    const { symbol, locale } = pricing.currency;
    // Whole amounts have no decimals and others have two, as on the server
    const money = (n) =>
      symbol + n.toLocaleString(locale, { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 });
    const put = (id, value) => (document.getElementById(id).textContent = value);
    const refresh = () => {
      const data = new FormData(checkout);
      const method = data.get("method");
      document.querySelectorAll("[data-for]").forEach((el) => (el.hidden = el.dataset.for !== method));
      const usesPoints = data.has("use_points");
      const afterCoupon = pricing.goods - pricing.coupon;
      const points = usesPoints ? pricing.points : 0;
      const area = pricing.areas[data.get("area")];
      let fee = 0;
      if (method === "pickup") put("bill-delivery", "Free pickup");
      else if (!area) put("bill-delivery", "Choose an area");
      else {
        fee = area.freeOver !== null && afterCoupon >= area.freeOver ? 0 : area.fee;
        put("bill-delivery", fee ? money(fee) : "Free");
      }
      document.querySelectorAll(".bill-points").forEach((el) => (el.hidden = !usesPoints));
      put("bill-total", money(afterCoupon - points + fee));
    };
    checkout.addEventListener("change", refresh);
    refresh();
  }
})();
