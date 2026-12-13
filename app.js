import "./gallery.js";

const navigation = document.querySelector(".nav-menu");

if (navigation) {
  const disclosureViewport = window.matchMedia("(max-width: 1100px)");
  const summary = navigation.querySelector("summary");
  const syncNavigation = () => {
    navigation.open = !disclosureViewport.matches;
  };
  const closeNavigation = () => {
    if (disclosureViewport.matches) navigation.open = false;
  };

  syncNavigation();
  disclosureViewport.addEventListener("change", syncNavigation);
  document.addEventListener("click", (event) => {
    if (!navigation.contains(event.target)) closeNavigation();
  });
  navigation.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && disclosureViewport.matches && navigation.open) {
      event.preventDefault();
      closeNavigation();
      summary.focus();
    }
  });

  navigation.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", closeNavigation);
  });
}

const form = document.querySelector("#request-form");

if (form && typeof window.fetch === "function" && typeof window.AbortController === "function") {
  const submit = form.querySelector("#request-submit");
  const newRequest = form.querySelector("#request-new");
  const status = form.querySelector("#form-status");
  const errors = form.querySelector("#form-errors");
  const errorList = errors.querySelector("ul");
  const fields = [
    { input: form.elements.namedItem("name"), message: "Укажите имя." },
    { input: form.elements.namedItem("phone"), message: "Укажите телефон." },
    { input: form.elements.namedItem("consent"), message: "Подтвердите согласие на обработку персональных данных." },
  ];
  let inFlight = false;
  let succeeded = false;
  const phone = form.elements.namedItem("phone");

  function updatePhoneValidity() {
    // Reject clearly non-phone text, without imposing a country, length or format.
    const value = phone.value.trim();
    phone.setCustomValidity(!value ? "Укажите телефон." :
      /\p{Decimal_Number}/u.test(value) ? "" : "Укажите номер телефона с цифрами.");
  }
  phone.addEventListener("input", updatePhoneValidity);

  // Native required validation remains the fallback when enhancement is unavailable.
  form.noValidate = true;

  function clearErrors() {
    errors.hidden = true;
    errorList.replaceChildren();
    fields.forEach(({ input }) => {
      input.removeAttribute("aria-invalid");
      input.removeAttribute("aria-describedby");
      const message = document.getElementById(`${input.id}-error`);
      message.hidden = true;
      message.textContent = "";
    });
  }

  function validate() {
    clearErrors();
    updatePhoneValidity();
    fields.forEach(({ input, message }) => {
      const valid = input.type === "checkbox" ? input.checked :
        Boolean(input.value.trim()) && input.validity.valid;
      if (valid) return;
      const errorText = input === phone ? phone.validationMessage : message;
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", `${input.id}-error`);
      const inlineError = document.getElementById(`${input.id}-error`);
      inlineError.textContent = errorText;
      inlineError.hidden = false;
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = `#${input.id}`;
      link.textContent = errorText;
      link.addEventListener("click", (event) => {
        event.preventDefault();
        input.focus();
      });
      item.append(link);
      errorList.append(item);
    });
    if (!errorList.children.length) return true;
    errors.hidden = false;
    errors.focus();
    return false;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (inFlight || succeeded) return;
    status.textContent = "";
    if (!validate()) {
      form.dataset.state = "idle";
      return;
    }

    const body = new FormData(form);
    const controller = new AbortController();
    inFlight = true;
    form.dataset.state = "submitting";
    form.setAttribute("aria-busy", "true");
    submit.disabled = true;
    submit.textContent = "Отправляем…";
    status.textContent = "Отправляем заявку…";
    const timeout = window.setTimeout(() => controller.abort(), 15000);

    try {
      const response = await fetch(form.action, {
        method: form.method,
        body,
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      if (!response.ok) throw new Error("Unacknowledged request");
      const payload = await response.json();
      if (payload?.ok !== true) throw new Error("Unacknowledged request");
      succeeded = true;
      form.dataset.state = "success";
      status.textContent = "Заявка отправлена.";
      submit.textContent = "Заявка отправлена";
      newRequest.hidden = false;
      // The submitted snapshot must not be confused with unsent subsequent edits.
      fields.forEach(({ input }) => {
        if (input.type !== "checkbox") input.readOnly = true;
      });
      form.querySelector("#request-message").readOnly = true;
    } catch {
      form.dataset.state = "error";
      status.textContent = "Не удалось подтвердить отправку. Проверьте соединение и попробуйте ещё раз или свяжитесь по телефону.";
      submit.textContent = "Повторить отправку";
    } finally {
      window.clearTimeout(timeout);
      inFlight = false;
      form.removeAttribute("aria-busy");
      submit.disabled = succeeded;
    }
  });

  newRequest.addEventListener("click", () => {
    form.reset();
    phone.setCustomValidity("");
    clearErrors();
    succeeded = false;
    form.dataset.state = "idle";
    status.textContent = "";
    submit.disabled = false;
    submit.textContent = "Отправить заявку";
    newRequest.hidden = true;
    form.querySelectorAll("[readonly]").forEach((input) => { input.readOnly = false; });
    fields[0].input.focus();
  });
}
