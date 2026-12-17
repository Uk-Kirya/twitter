// Сохраняем вид профиля, если внешние сервисы картинок недоступны.
document.addEventListener("error", ({target: img}) => {
  if (!(img instanceof HTMLImageElement)) return;
  const host = new URL(img.src, document.baseURI).hostname;
  if (host === "i.ibb.co" && img.closest(".profile-cover-pic")) {
    img.src = "data:image/svg+xml," + encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="500">' +
      '<linearGradient id="sky" x2="1" y2="1"><stop stop-color="#203a68"/>' +
      '<stop offset="1" stop-color="#1987a7"/></linearGradient>' +
      '<rect width="100%" height="100%" fill="url(#sky)"/></svg>'
    );
    return;
  }
  if (host !== "avataaars.io") return;

  const name = img.closest(".tweet")?.querySelector(".tweet-content-header p")?.firstChild?.textContent
    || img.closest(".profile-header")?.querySelector(".profile-info-name")?.textContent
    || document.querySelector(".sidebar-profile .profile-info p")?.textContent || "";
  const letters = name.trim().split(/\s+/).slice(0, 2).map(word => word[0]).join("");
  const hue = [...name.trim()].reduce((sum, ch) => (sum * 31 + ch.charCodeAt(0)) % 360, 0);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = `hsl(${hue} 52% 38%)`;
  ctx.fillRect(0, 0, 256, 256);
  ctx.fillStyle = "#fff";
  ctx.textAlign = "center";
  ctx.font = "600 96px system-ui";
  ctx.fillText(letters.toUpperCase() || "•", 128, 163);
  img.src = canvas.toDataURL();
}, true);
