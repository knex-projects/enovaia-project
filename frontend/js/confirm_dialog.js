const dialog = document.querySelector("#confirm-dialog");
const title = document.querySelector("#confirm-title");
const body = document.querySelector("#confirm-body");
const accept = document.querySelector("#confirm-accept");
const cancel = document.querySelector("#confirm-cancel");

accept.addEventListener("click", () => dialog.close("accepted"));
cancel.addEventListener("click", () => dialog.close("cancelled"));

export function confirmWith({ heading, content, acceptLabel, cancelLabel }) {
  title.textContent = heading;
  body.replaceChildren(...content);
  accept.textContent = acceptLabel;
  cancel.textContent = cancelLabel;
  dialog.returnValue = "cancelled";
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "accepted"), {
      once: true,
    });
    dialog.showModal();
  });
}
