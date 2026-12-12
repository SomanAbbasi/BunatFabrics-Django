document.querySelectorAll("[data-password-toggle]").forEach((button) => {
    const input = document.getElementById(button.getAttribute("aria-controls"));
    if (!input) return;

    button.hidden = false;
    button.addEventListener("click", () => {
        const visible = input.type === "password";
        input.type = visible ? "text" : "password";
        button.setAttribute("aria-pressed", String(visible));
    });
});

const profileMenu = document.querySelector("[data-profile-menu]");
if (profileMenu) {
    document.addEventListener("click", (event) => {
        if (!profileMenu.contains(event.target)) profileMenu.open = false;
    });
    profileMenu.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && profileMenu.open) {
            profileMenu.open = false;
            profileMenu.querySelector("summary").focus();
        }
    });
}
