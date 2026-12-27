"use strict";

const page = document.querySelector("#page");
const query = document.querySelector(".search");
const params = new URLSearchParams(location.search);
const icons = {
  arrow: "M5 12h14m-7-7 7 7-7 7",
  screen: "M4 3h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V5q0-2 2-2M8 21h8m-4-4v4",
  cpu: "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  gpu: "M2 4v16m0-14h20v11H2m4 0v2h8v-2m-2-5.5a3 3 0 1 1-6 0 3 3 0 1 1 6 0M16 10h2m-2 3h2",
  ram: "M2 6h20v10H2zM5 16v2m4-2v2m6-2v2m4-2v2M6 10v2m4-2v2m4-2v2m4-2v2",
  ssd: "M2 14l3-9h14l3 9v5H2zm0 0h20M6 16.5h.2m3 0h.2",
  filter: "M3 7h3m5 0h10M3 17h10m5 0h3 M11 7a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0M18 17a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0",
  sort: "M7 20V4L3 8m4-4 4 4m6-4v16l4-4m-4 4-4-4",
  down: "m6 9 6 6 6-6",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  list: "M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12",
};
const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
const escapeHTML = value => String(value ?? "—").replace(/[&<>"']/g, c =>
  ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[c]);
const money = amount => amount == null ? "—" : (amount / 100).toLocaleString("ru-RU") + " ₽";
const countLabel = n => n + " " + ({one:"предложение",few:"предложения",many:"предложений"})[new Intl.PluralRules("ru").select(n)];
const get = key => params.get(key) || "";
const suffix = () => params.size ? "?" + params : "";
const nameOf = item => /^MSI\b/i.test(item.model) ? item.model : "MSI " + (item.model || "без названия");
const amount = (value, key) => {
  if (value == null) return "—";
  if (key === "screen") return String(value).replace(".", ",") + "″";
  if (key === "ssd" && value % 1024 === 0) return value / 1024 + " ТБ";
  return value + " ГБ";
};

function photo(item) {
  return `<div class="photo">
    <img title="Условная иллюстрация" alt="" src="/static/${Number(item.image)}.webp">
    <span>${icon("screen")}${amount(Number(item.screen) || null,"screen")}</span>
  </div>`;
}
function specs(item) {
  return `<div class="specs">
    <span>${icon("cpu")}${escapeHTML(item.cpu)}</span>
    <span>${icon("gpu")}${escapeHTML(item.gpu)}</span>
    <div><span>${icon("ram")}${escapeHTML(amount(item.ram))}</span>
    <span>${icon("ssd")}${escapeHTML(amount(item.ssd,"ssd"))}</span></div>
  </div>`;
}
function price(item) {
  return `<div class="price">${item.price == null ? '<b>Нет подтверждённой цены</b>' :
    `<strong>${money(item.price)}</strong>`}<small>${countLabel(Number(item.count))}</small></div>`;
}
function card(item) {
  return `<a class="card" href="/laptop/${encodeURIComponent(item.id)}${suffix()}">
    ${photo(item)}
    <div class="description">
      <h2>${escapeHTML(nameOf(item))}</h2>
      <span class="sku">${escapeHTML(item.sku)}</span>
      ${specs(item)}
    </div>
    <div class="buy">${price(item)}<span class="go">${icon("arrow")}</span></div>
  </a>`;
}

const titles = {cpu:"Процессор",gpu:"Видеокарта",ram:"Оперативная память",ssd:"Объём SSD",screen:"Диагональ экрана"};
const defaults = {cpu:"Все процессоры",gpu:"Все видеокарты",screen:"Все диагонали"};
function field(items,key) {
  const values = [...new Set(items.map(item => item[key]).filter(v => v != null).map(String))]
    .sort((a,b) => a.localeCompare(b,"ru",{numeric:true}));
  const display = value => escapeHTML(["ram","ssd","screen"].includes(key) ? amount(value,key) : value);
  if (["ram","ssd"].includes(key) && values.length) {
    return `<fieldset><legend>${titles[key]}</legend><div class="chips">${values.map(v =>
      `<button type="button" data-key="${key}" value="${escapeHTML(v)}" aria-pressed="${get(key) === v}">${display(v)}</button>`
    ).join("")}</div></fieldset>`;
  }
  return `<label>${titles[key]}<span class="select"><select name="${key}">
    <option value="">${defaults[key] || "Все варианты"}</option>${values.map(v =>
      `<option value="${escapeHTML(v)}">${display(v)}</option>`).join("")}</select>${icon("down")}</span></label>`;
}
function filters(items) {
  const ceiling = Math.ceil(Math.max(10000,...items.map(i => i.price / 100 || 0)) / 10000) * 10000;
  return `<form id="filters">
    <div class="row"><h2>${icon("filter")}Фильтры</h2><a href="/">Сбросить</a></div>
    <fieldset><legend>Цена, ₽</legend>
      <div class="row bounds">${["min","max"].map((key,i) => `<label>${i ? "до" : "от"}
        <input type="number" step="any" min="0" name="${key}" aria-label="Цена ${i ? "до" : "от"}" inputmode="decimal" placeholder="${i ? "∞" : "0"}"></label>`).join("")}</div>
      <div class="ranges">${["min","max"].map((key,i) =>
        `<input type="range" min="0" max="${ceiling}" step="100" data-bound="${key}" aria-label="${i ? "Верхняя" : "Нижняя"} граница цены">`).join("")}
      </div>
    </fieldset>
    ${Object.keys(titles).map(key => field(items,key)).join("")}
    <label class="row stock">В наличии<input type="checkbox" name="stock" role="switch"></label>
    <button class="mobile" id="apply">Показать</button>
  </form>`;
}

function matches(item) {
  const text = (nameOf(item) + " " + (item.sku || "")).toLowerCase();
  if (!text.includes(get("q").trim().toLowerCase())) return false;
  if (get("min") && (item.price == null || item.price < Math.round(Number(get("min"))*100))) return false;
  if (get("max") && (item.price == null || item.price > Math.round(Number(get("max"))*100))) return false;
  if (get("stock") && !item.offers.some(o => o.available && o.stock_confirmed && !o.stale && o.region?.toLowerCase() === "москва")) return false;
  return Object.keys(titles).every(key => !get(key) || get(key) === String(item[key]));
}
function catalog(items) {
  page.innerHTML = `
    <div class="toolbar">
      <h1>Ноутбуки MSI <span id="count" aria-live="polite"></span></h1>
      <button class="mobile" id="toggle" aria-expanded="false" aria-controls="filters">${icon("filter")}Фильтры</button>
      <label class="select sort">${icon("sort")}<select name="sort" aria-label="Сортировка">
        <option value="">Сначала дешевле</option><option value="desc">Сначала дороже</option>
      </select>${icon("down")}</label>
      <div class="view"><button value="" aria-label="Плитка">${icon("grid")}</button><button value="list" aria-label="Список">${icon("list")}</button></div>
    </div>
    <div class="layout">${filters(items)}<section id="results" aria-label="Результаты"></section></div>`;
  const form = document.querySelector("#filters");

  const toggle = document.querySelector("#toggle");
  const results = document.querySelector("#results");
  const [low,high] = form.querySelectorAll("[type=range]");
  const ceiling = Number(high.max);
  function paint() {
    low.value = get("min") || 0;
    high.value = get("max") || ceiling;
    low.parentNode.style.setProperty("--low", 100*low.value/ceiling + "%");
    low.parentNode.style.setProperty("--high", 100*high.value/ceiling + "%");
    low.style.zIndex = Number(low.value) === ceiling ? 2 : 0;
    const filtered = items.filter(matches).sort((a,b) =>
      Number(a.price == null) - Number(b.price == null) || (a.price-b.price)*(get("sort") === "desc" ? -1 : 1));
    document.querySelector("#count").textContent = filtered.length;
    document.querySelector("#apply").textContent = "Показать · " + filtered.length;
    results.classList.toggle("list",get("view") === "list");
    results.innerHTML = filtered.map(card).join("") || (items.length ?
      '<div class="empty"><h2>Ничего не найдено</h2><a href="/">Сбросить фильтры</a></div>' :
      '<div class="empty"><h2>Каталог пуст</h2>Загрузите предложения через импорт CSV.</div>');
  }
  function update(key,value) {
    if (value) params.set(key,value); else params.delete(key);
    history.replaceState(null,"","/" + suffix());
    paint();
  }
  for (const input of document.querySelectorAll("[name]:is(select,input)")) {
    if (input.type === "checkbox") input.checked = !!get(input.name);
    else input.value = get(input.name);
    input.oninput = () => update(input.name,input.type === "checkbox" ? (input.checked ? "1" : "") : input.value);
  }
  for (const slider of [low,high]) {
    slider.oninput = () => {
      if (+low.value > +high.value) slider.value = slider === low ? high.value : low.value;
      const key = slider.dataset.bound;
      const value = Number(slider.value) === (slider === low ? 0 : ceiling) ? "" : slider.value;
      form.elements[key].value = value;
      update(key,value);
    };
  }
  for (const button of document.querySelectorAll("[data-key],.view button")) {
    const key = button.dataset.key || "view";
    button.setAttribute("aria-pressed",get(key) === button.value);
    button.onclick = () => {
      update(key,get(key) === button.value ? "" : button.value);
      for (const other of button.parentNode.children) other.setAttribute("aria-pressed",other.value === get(key));
    };
  }
  toggle.onclick = () => toggle.setAttribute("aria-expanded",form.classList.toggle("open"));
  form.onsubmit = event => {
    event.preventDefault();
    if (form.classList.contains("open")) {
      toggle.click();
      toggle.focus();
    }
  };
  query.onsubmit = event => event.preventDefault();
  paint();
}
const moscow = new Intl.DateTimeFormat("ru-RU",{timeZone:"Europe/Moscow",dateStyle:"short",timeStyle:"short"});
function offerRow(offer,best) {
  const wins = offer.eligible && best === offer.price;
  const stock = !offer.stock_confirmed || offer.available == null ? "Не подтверждено" : offer.available ? "В наличии" : "Нет в наличии";
  const link = /^https?:\/\//i.test(offer.url) ?
    `<a href="${escapeHTML(offer.url)}" target="_blank" rel="noopener noreferrer">В магазин ↗</a>` : "—";
  return `<tr class="${wins ? "wins" : ""}">
    <td data-label="Магазин"><b>${escapeHTML(offer.store)}</b>${wins ? "<small>Лучшая цена</small>" : ""}</td>
    <td data-label="Продавец">${escapeHTML(offer.seller)}</td>
    <td data-label="Обычная цена"><b>${money(offer.price)}</b>${offer.price_confirmed ? "" : '<small class="warn">Не подтверждена</small>'}
      ${offer.special == null ? "" : "<small>Спеццена " + money(offer.special) + "</small>"}</td>
    <td data-label="Наличие" class="${offer.stock_confirmed ? "" : "warn"}">${stock}<small>${escapeHTML(offer.region)}</small></td>
    <td data-label="Доставка">${offer.delivery === 0 ? "Бесплатно" : money(offer.delivery)}</td>
    <td data-label="Проверено (МСК)">${moscow.format(new Date(offer.checked_at))}${offer.stale ? '<small class="warn">Устарело</small>' : ""}</td>
    <td data-label="Ссылка">${link}</td></tr>`;
}
function details(item) {
  const back = `<a class="back" href="/${suffix()}">${icon("arrow")}В каталог</a>`;
  if (!item) {
    page.innerHTML = back + "<h1>Конфигурация не найдена</h1>";
    return;
  }
  document.title = nameOf(item) + " — MSI Radar";
  page.innerHTML = back + `
    <div class="detail">${photo(item)}
      <div class="description"><h1>${escapeHTML(nameOf(item))}</h1>
        <span class="sku">${escapeHTML(item.sku)}</span>${specs(item)}</div>
      ${price(item)}
    </div>
    ${item.conflict ? '<p class="notice">Для этого артикула есть разные характеристики. Конфигурации разделены.</p>' : ""}
    <h2 class="offers-title">Предложения магазинов</h2>
    <p>Сравниваем только актуальные обычные цены в наличии в Москве. Доставка и спеццены не учитываются.</p>
    <table><thead><tr><th>Магазин</th><th>Продавец</th><th>Обычная цена</th><th>Наличие</th><th>Доставка</th><th>Проверено (МСК)</th><th>Ссылка</th></tr></thead>
      <tbody>${item.offers.map(o => offerRow(o,item.price)).join("")}</tbody>
    </table>`;
}
let loading = false;
let snapshot;
async function load() {
  if (loading) return;
  loading = true;
  try {
    const response = await fetch("/api/catalog");
    if (!response.ok) throw new Error();
    const data = await response.text();
    if (snapshot === data) return;
    const {demo,latest,items} = JSON.parse(data);
    document.querySelector("#notice").replaceChildren();
    document.querySelector("#demo").hidden = !demo;
    if (latest && latest.status !== "success") {
      document.querySelector("#notice").innerHTML = '<p class="notice">Не удалось обновить все предложения. Показаны последние доступные данные.</p>';
    }
    if (location.pathname === "/") catalog(items);
    else details(items.find(item => String(item.id) === location.pathname.split("/")[2]));
    snapshot = data;
  } catch {
    snapshot = undefined;
    page.innerHTML = '<div role="alert" class="empty">Не удалось загрузить каталог. <button>Повторить</button></div>';
    page.querySelector("button").onclick = () => location.reload();
  } finally {
    loading = false;
  }
}
load();
setInterval(() => { if (!document.hidden) load(); }, 60000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
