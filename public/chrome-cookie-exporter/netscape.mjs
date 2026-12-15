// Netscape has no representation for partitioned cookies or tab/newline delimiters.
export function serializeCookies(cookies) {
  const lines = [];
  for (const cookie of cookies) {
    const host = cookie.domain.replace(/^\./, "").toLowerCase();
    if (host !== "youtube.com" && !host.endsWith(".youtube.com")) continue;
    if (cookie.partitionKey) continue;
    const domain = cookie.hostOnly ? host : `.${host}`;
    const fields = [
      (cookie.httpOnly ? "#HttpOnly_" : "") + domain,
      cookie.hostOnly ? "FALSE" : "TRUE",
      cookie.path || "/",
      cookie.secure ? "TRUE" : "FALSE",
      cookie.session ? "0" : String(Math.floor(cookie.expirationDate || 0)),
      cookie.name,
      cookie.value,
    ];
    if (fields.some((field) => /[\t\r\n]/.test(field))) {
      throw new Error("Cookie содержит символы, несовместимые с форматом Netscape.");
    }
    lines.push(fields.join("\t"));
  }
  if (!lines.length) {
    throw new Error("Cookies YouTube не найдены. Откройте YouTube в этом профиле Chrome и войдите в аккаунт.");
  }
  return "# Netscape HTTP Cookie File\n# Exported locally by YT. Keep this file private.\n" + lines.join("\n") + "\n";
}
