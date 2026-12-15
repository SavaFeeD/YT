import assert from "node:assert/strict";
import test from "node:test";
import { serializeCookies } from "../public/chrome-cookie-exporter/netscape.mjs";

const cookie = { domain: ".youtube.com", hostOnly: false, path: "/", secure: true,
  httpOnly: true, session: false, expirationDate: 2000000000.9, name: "example", value: "fake" };

test("Netscape preserves HttpOnly, domain scope, expiry, and empty values", () => {
  const result = serializeCookies([cookie, { ...cookie, domain: "music.youtube.com",
    hostOnly: true, httpOnly: false, session: true, value: "" }]);
  assert.ok(result.startsWith("# Netscape HTTP Cookie File\n"));
  assert.ok(result.includes("#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t2000000000\texample\tfake\n"));
  assert.ok(result.endsWith("music.youtube.com\tFALSE\t/\tTRUE\t0\texample\t\n"));
});

test("other domains and partitioned cookies are excluded", () => {
  const result = serializeCookies([cookie, { ...cookie, domain: "evil-youtube.com", value: "excluded" },
    { ...cookie, domain: "youtube.com.evil.test", value: "excluded" },
    { ...cookie, partitionKey: { topLevelSite: "https://example.com" }, value: "excluded" }]);
  assert.ok(!result.includes("excluded"));
});

test("empty exports and delimiter injection fail instead of producing an invalid file", () => {
  assert.throws(() => serializeCookies([]), /не найдены/);
  assert.throws(() => serializeCookies([{ ...cookie, value: "bad\nvalue" }]), /Netscape/);
});
