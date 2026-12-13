// Ordinary image links remain usable without JavaScript or native dialog support.
const gallery = document.querySelector("[data-photo-gallery]");

if (gallery && typeof HTMLDialogElement !== "undefined" &&
    typeof HTMLDialogElement.prototype.showModal === "function") {
  const links = [...gallery.querySelectorAll("a")];
  const dialog = document.createElement("dialog");
  dialog.className = "photo-dialog";
  dialog.setAttribute("aria-label", "Фотографии SHANMON 388H");
  dialog.innerHTML = `
    <div class="photo-dialog__toolbar">
      <button type="button" data-previous aria-label="Предыдущее фото">←</button>
      <button type="button" data-next aria-label="Следующее фото">→</button>
      <button type="button" data-close autofocus>Закрыть</button>
    </div>
    <figure>
      <img alt="">
      <figcaption aria-live="polite"></figcaption>
    </figure>`;
  document.body.append(dialog);
  const image = dialog.querySelector("img");
  const caption = dialog.querySelector("figcaption");
  let current = 0;
  let opener;

  function showPhoto(index) {
    current = (index + links.length) % links.length;
    const thumbnail = links[current].querySelector("img");
    image.alt = thumbnail.alt;
    image.width = Number(thumbnail.getAttribute("width"));
    image.height = Number(thumbnail.getAttribute("height"));
    image.src = links[current].href;
    caption.textContent = `${current + 1} / ${links.length} — ${links[current].closest("figure").querySelector("figcaption").textContent}`;
  }

  links.forEach((link, index) => {
    link.setAttribute("aria-haspopup", "dialog");
    link.addEventListener("click", (event) => {
      if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      opener = link;
      showPhoto(index);
      dialog.showModal();
      document.documentElement.classList.add("photo-dialog-open");
    });
  });
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.querySelector("[data-previous]").addEventListener("click", () => showPhoto(current - 1));
  dialog.querySelector("[data-next]").addEventListener("click", () => showPhoto(current + 1));
  dialog.addEventListener("keydown", (event) => {
    if (event.key === "Tab") {
      const buttons = [...dialog.querySelectorAll("button")];
      const first = buttons[0], last = buttons[buttons.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
      return;
    }
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      showPhoto(current + (event.key === "ArrowRight" ? 1 : -1));
    }
  });
  dialog.addEventListener("close", () => {
    document.documentElement.classList.remove("photo-dialog-open");
    image.removeAttribute("src");
    opener?.focus({ preventScroll: true });
  });
}
