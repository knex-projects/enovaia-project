function freeze(image) {
  const still = document.createElement("canvas");
  still.width = image.naturalWidth;
  still.height = image.naturalHeight;
  still.getContext("2d").drawImage(image, 0, 0);
  still.className = image.className;
  still.dataset.pose = image.dataset.pose;
  still.setAttribute("role", "img");
  still.setAttribute("aria-label", image.alt);
  image.replaceWith(still);
}

export function freezeWattWhenMotionIsReduced() {
  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (const image of document.querySelectorAll("img.watt")) {
    if (image.complete) freeze(image);
    else image.addEventListener("load", () => freeze(image), { once: true });
  }
}
