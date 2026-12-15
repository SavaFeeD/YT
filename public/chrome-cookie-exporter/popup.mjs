import { serializeCookies } from "./netscape.mjs";

const button = document.querySelector("#export");
const status = document.querySelector("#status");

button.addEventListener("click", async () => {
  button.disabled = true;
  status.textContent = "Подготавливаю файл…";
  try {
    const cookies = await chrome.cookies.getAll({ domain: "youtube.com" });
    const text = serializeCookies(cookies);
    await chrome.downloads.download({
      url: "data:text/plain;charset=utf-8," + encodeURIComponent(text),
      filename: "youtube-cookies.txt",
      saveAs: true,
      conflictAction: "uniquify",
    });
    status.textContent = "Файл передан в загрузки Chrome. После сохранения выберите его кнопкой «Cookies…» в YT.";
  } catch (error) {
    status.textContent = error.message || "Экспорт не выполнен. Проверьте разрешения расширения.";
  } finally {
    button.disabled = false;
  }
});
