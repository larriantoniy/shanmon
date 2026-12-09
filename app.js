const navigation = document.querySelector(".nav-menu");

if (navigation) {
  document.addEventListener("click", (event) => {
    if (!navigation.contains(event.target)) navigation.removeAttribute("open");
  });

  navigation.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => navigation.removeAttribute("open"));
  });
}
