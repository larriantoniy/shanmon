const form = document.querySelector("#downtime-form");
const error = document.querySelector("#calc-error");
const warning = document.querySelector("#calc-warning");
const outputs = {
  hours: document.querySelector("#out-hours"),
  revenue: document.querySelector("#out-revenue"),
  margin: document.querySelector("#out-margin"),
  net: document.querySelector("#out-net"),
  extras: document.querySelector("#out-extras"),
  total: document.querySelector("#out-total")
};
const rubles = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const reset = () => {
  Object.values(outputs).forEach((node) => { node.textContent = "не рассчитано"; });
  warning.hidden = true;
  warning.textContent = "";
};
const money = (value) => `${rubles.format(value)} ₽`;
const fields = ["planned", "own", "replacement", "revenue", "variable", "hire", "extras"];
const hours = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 4 });

form.addEventListener("input", () => {
  reset();
  error.hidden = true;
  error.textContent = "";
  fields.forEach((key) => form.elements[key].removeAttribute("aria-invalid"));
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  reset();
  error.hidden = true;
  error.textContent = "";
  const values = {};
  const invalid = [];
  for (const key of fields) {
    const input = form.elements[key];
    const raw = input.value.trim();
    input.removeAttribute("aria-invalid");
    if (!raw) {
      values[key] = null;
      if (["planned", "own", "replacement"].includes(key)) invalid.push(input);
      continue;
    }
    const number = Number(raw);
    if (!input.validity.valid || !Number.isFinite(number) || number < 0) {
      invalid.push(input);
    } else {
      values[key] = number;
    }
  }
  if (!invalid.length && Number((values.own + values.replacement - values.planned).toPrecision(12)) > 0) {
    invalid.push(form.elements.own, form.elements.replacement);
    error.textContent = "Свои и замещённые часы пересекаются или превышают план. Уточните часы заданий.";
  }
  if (invalid.length) {
    invalid.forEach((input) => input.setAttribute("aria-invalid", "true"));
    if (!error.textContent) error.textContent = "Заполните обязательные часы и проверьте значения: только конечные числа от нуля.";
    error.hidden = false;
    invalid[0].focus();
    return;
  }
  const lost = Math.max(0, values.planned - values.own - values.replacement);
  const result = {};
  outputs.hours.textContent = `${hours.format(lost)} ч`;
  if (values.revenue !== null) {
    result.revenue = lost * values.revenue;
    if (Number.isFinite(result.revenue)) outputs.revenue.textContent = money(result.revenue);
  }
  if (values.revenue !== null && values.variable !== null) {
    result.margin = lost * (values.revenue - values.variable);
    if (Number.isFinite(result.margin)) outputs.margin.textContent = money(result.margin);
    if (values.variable > values.revenue) {
      warning.hidden = false;
      warning.textContent = "Переменные затраты за час превышают выручку: работа по указанным ставкам убыточна. Отрицательная маржа не означает, что простой выгоден.";
    }
  }
  if (values.hire !== null && values.variable !== null) {
    result.net = values.hire - values.replacement * values.variable;
    if (Number.isFinite(result.net)) outputs.net.textContent = money(result.net);
  }
  if (values.extras !== null) {
    result.extras = values.extras;
    outputs.extras.textContent = money(result.extras);
  }
  if (["margin", "net", "extras"].every((key) => Number.isFinite(result[key]))) {
    result.total = result.margin + result.net + result.extras;
    if (Number.isFinite(result.total)) outputs.total.textContent = money(result.total);
  }
});

// Keep the form unavailable until its local submit handler is installed.
// Without JS the static formulas and empty CSV remain readable/downloadable.
form.querySelector('button[type="submit"]').disabled = false;
form.hidden = false;
