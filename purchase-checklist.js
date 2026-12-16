const checks = [...document.querySelectorAll("[data-check]")];
const progress = document.querySelector("#check-progress");
const print = document.querySelector("#print-checklist");

function update() {
  const count = checks.filter((check) => check.checked).length;
  progress.textContent = `Проверено ${count} из ${checks.length}. Отметки сохраняются только до закрытия страницы.`;
}

checks.forEach((check) => check.addEventListener("change", update));
print.hidden = false;
print.addEventListener("click", () => window.print());
update();
