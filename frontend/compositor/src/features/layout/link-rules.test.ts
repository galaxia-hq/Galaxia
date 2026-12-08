// Which links clicked in a pane the page opens itself (link-rules.ts).
import { describe, expect, it } from "vitest";
import { googleConsent, webLink } from "./link-rules";

describe("link-rules", () => {
  const base = "http://127.0.0.1:4200/";
  it("takes a web page outside this platform, whole", () => {
    expect(webLink("https://example.com/a?b#c", base)).toBe("https://example.com/a?b#c");
    expect(webLink("http://example.com", base)).toBe("http://example.com/");
  });
  it("leaves this platform's own, other schemes, and what is no address", () => {
    expect(webLink("/api/image?x", base)).toBe("");
    expect(webLink("http://127.0.0.1:4200/x", base)).toBe("");
    expect(webLink("mailto:a@b.c", base)).toBe("");
    expect(webLink("file:///etc/hosts", base)).toBe("");
    expect(webLink("http://[", base)).toBe("");
  });
  it("tells Google's OAuth consent, the system's browser's (29.6)", () => {
    const g = "https://accounts.google.com";
    expect(googleConsent(`${g}/o/oauth2/auth?client_id=a&redirect_uri=http%3A%2F%2F127.0.0.1%3A5555%2F`)).toBe(true);
    expect(googleConsent(`${g}/o/oauth2/v2/auth?client_id=a&response_type=code`)).toBe(true);
    expect(googleConsent(`${g}/signin/oauth/consent?authuser=0&part=x`)).toBe(true);
    expect(googleConsent(`${g}/signin/oauth`)).toBe(true);
    expect(googleConsent(`${g}/v3/signin/identifier?client_id=a&flowName=GeneralOAuthLite`)).toBe(true);
    expect(googleConsent(`${g}/v3/signin/identifier?continue=https%3A%2F%2Fmail.google.com`)).toBe(false); // (no app's)
    expect(googleConsent(`${g}/`)).toBe(false);
    expect(googleConsent("https://console.cloud.google.com/auth/clients/create")).toBe(false); // (either browser)
    expect(googleConsent("https://example.com/o/oauth2/auth?client_id=a")).toBe(false);
    expect(googleConsent("http://accounts.google.com/o/oauth2/auth")).toBe(false);
    expect(googleConsent("not a url")).toBe(false);
  });
});
